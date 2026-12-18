"""Protege o fluxo de autenticação: login, bloqueio de conta, rate limit e a
rotação do refresh token com detecção de reúso.

Se algum teste daqui quebrar, o estrago é direto: ou dá para entrar sem
credencial, ou dá para ficar tentando senha à vontade, ou um refresh token
vazado continua valendo para sempre.

POR QUE SQLITE AQUI E POSTGRES NO CI
------------------------------------
Estes testes rodam em SQLite na memória porque é instantâneo e não precisa de
serviço nenhum rodando na máquina. Mas o alvo de verdade é Postgres (Neon), e
no CI (GitHub Actions) a mesma suíte roda contra um Postgres em container,
porque SQLite esconde classes inteiras de bug:

- Tipos: Numeric volta float no SQLite e Decimal no Postgres; DateTime perde o
  fuso no SQLite (é por isso que o código normaliza com _aware/tzinfo) e UUID
  vira texto.
- Transação: o SQLite não tem o mesmo isolamento nem SELECT ... FOR UPDATE, e
  erros de constraint aparecem em momentos diferentes do flush.
- Concorrência: o bloqueio de conta e a rotação de refresh dependem de duas
  requisições não se atropelarem — só Postgres mostra isso.

Ou seja: SQLite dá o feedback rápido durante o desenvolvimento, Postgres no CI
é quem diz a verdade.
"""

from __future__ import annotations

import os
import uuid

# Argon2 fraco de propósito, e ANTES de importar o app: com os parâmetros de
# produção cada verificação custa ~100 ms, e o teste de bloqueio faz onze.
os.environ.setdefault("ARGON2_TIME_COST", "1")
os.environ.setdefault("ARGON2_MEMORY_COST", "8192")
os.environ.setdefault("ARGON2_PARALLELISM", "1")
os.environ.setdefault("JWT_SECRET", "segredo-de-teste")

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import get_db  # noqa: E402
from app.models import Base, UserAccount  # noqa: E402
from app.routers import auth as auth_router  # noqa: E402
from app.security import hash_password  # noqa: E402

get_settings.cache_clear()  # a config é cacheada; força reler o ambiente acima

SENHA = "senha-correta-123"


@pytest.fixture
def db_session():
    """Banco novo a cada teste.

    StaticPool + connection string ":memory:" compartilhada é obrigatório:
    sem isso cada conexão do pool abriria um banco vazio diferente e as
    tabelas criadas aqui sumiriam na próxima query.
    """
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    sessao = Session()
    try:
        yield sessao
    finally:
        sessao.close()
        engine.dispose()


@pytest.fixture
def client(db_session):
    """App mínimo só com o router de auth.

    Não usamos app.main de propósito: ele inclui routers de outros módulos
    que estão sendo escritos em paralelo, e um ImportError lá derrubaria
    testes que não têm nada a ver com o assunto.
    """
    app = FastAPI()
    app.include_router(auth_router.router)
    app.dependency_overrides[get_db] = lambda: db_session
    auth_router.limiter.reset()  # o contador de rate limit é global ao processo
    with TestClient(app) as c:
        yield c


def criar_usuario(db, email="eu@exemplo.com", role="user", senha=SENHA) -> UserAccount:
    user = UserAccount(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password(senha),
        role=role,
        display_name="Teste",
    )
    db.add(user)
    db.commit()
    return user


def sem_rate_limit(monkeypatch) -> None:
    """Afrouxa o limite por IP para testar o bloqueio de conta isoladamente."""
    from limits import parse

    monkeypatch.setattr(auth_router, "LIMITE_LOGIN", parse("1000/minute"))


# --------------------------------------------------------------------------
# Login
# --------------------------------------------------------------------------


def test_login_valido_devolve_par_de_tokens(client, db_session):
    criar_usuario(db_session)
    r = client.post("/v1/auth/login", json={"email": "eu@exemplo.com", "password": SENHA})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["token_type"] == "bearer"
    assert corpo["access_token"] and corpo["refresh_token"]
    assert corpo["expires_in"] == get_settings().access_token_minutes * 60


def test_senha_errada_e_email_inexistente_sao_indistinguiveis(client, db_session):
    """O ponto do teste é a IGUALDADE das duas respostas: se um dia alguém
    escrever "usuário não encontrado", o login vira um validador de e-mails."""
    criar_usuario(db_session)

    errada = client.post("/v1/auth/login", json={"email": "eu@exemplo.com", "password": "nao-e"})
    inexistente = client.post(
        "/v1/auth/login", json={"email": "ninguem@exemplo.com", "password": "nao-e"}
    )

    assert errada.status_code == inexistente.status_code == 401
    assert errada.json() == inexistente.json()
    assert errada.json()["detail"] == "Credenciais inválidas."
    assert errada.headers["content-type"].startswith("application/problem+json")
    assert set(errada.json()) == {"type", "title", "status", "detail"}  # RFC 9457


def test_conta_bloqueia_apos_dez_falhas_seguidas(client, db_session, monkeypatch):
    sem_rate_limit(monkeypatch)
    user = criar_usuario(db_session)

    for _ in range(10):
        r = client.post("/v1/auth/login", json={"email": user.email, "password": "errada"})
        assert r.status_code == 401

    # A 11ª tentativa, mesmo com a senha CERTA, tem de ser recusada.
    r = client.post("/v1/auth/login", json={"email": user.email, "password": SENHA})
    assert r.status_code == 423
    assert "bloqueada" in r.json()["detail"].lower()

    db_session.refresh(user)
    assert user.failed_attempts == 10
    assert user.locked_until is not None


def test_login_bem_sucedido_zera_o_contador_de_falhas(client, db_session, monkeypatch):
    sem_rate_limit(monkeypatch)
    user = criar_usuario(db_session)
    for _ in range(3):
        client.post("/v1/auth/login", json={"email": user.email, "password": "errada"})

    assert (
        client.post("/v1/auth/login", json={"email": user.email, "password": SENHA}).status_code
        == 200
    )
    db_session.refresh(user)
    assert user.failed_attempts == 0


def test_rate_limit_de_cinco_por_minuto_por_ip(client, db_session):
    criar_usuario(db_session)
    codigos = [
        client.post("/v1/auth/login", json={"email": "eu@exemplo.com", "password": "x"}).status_code
        for _ in range(6)
    ]
    assert codigos[:5] == [401] * 5
    assert codigos[5] == 429


# --------------------------------------------------------------------------
# Refresh
# --------------------------------------------------------------------------


def test_refresh_rotaciona_e_invalida_o_anterior(client, db_session):
    criar_usuario(db_session)
    tokens = client.post(
        "/v1/auth/login", json={"email": "eu@exemplo.com", "password": SENHA}
    ).json()

    r = client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    novo = r.json()
    assert novo["refresh_token"] != tokens["refresh_token"]

    # E o novo continua funcionando (a rotação não quebra a cadeia).
    assert (
        client.post("/v1/auth/refresh", json={"refresh_token": novo["refresh_token"]}).status_code
        == 200
    )


def test_reuso_de_token_revogado_derruba_a_familia_inteira(client, db_session):
    """Cenário de vazamento: o ladrão usa o token antes do dono. Quando o dono
    reapresentar o valor antigo, não há como saber quem é quem — a única saída
    segura é invalidar toda a família e exigir login novo."""
    from app.models import RefreshToken

    criar_usuario(db_session)
    t0 = client.post("/v1/auth/login", json={"email": "eu@exemplo.com", "password": SENHA}).json()[
        "refresh_token"
    ]
    t1 = client.post("/v1/auth/refresh", json={"refresh_token": t0}).json()["refresh_token"]

    # Reúso do t0, já revogado pela rotação.
    r = client.post("/v1/auth/refresh", json={"refresh_token": t0})
    assert r.status_code == 401
    assert "sessões" in r.json()["detail"]

    # t1 era válido até agora e tem de cair junto.
    assert client.post("/v1/auth/refresh", json={"refresh_token": t1}).status_code == 401
    vivos = [t for t in db_session.query(RefreshToken).all() if t.revoked_at is None]
    assert vivos == []


def test_refresh_desconhecido_e_recusado(client):
    r = client.post("/v1/auth/refresh", json={"refresh_token": "nao-existe"})
    assert r.status_code == 401


def test_logout_revoga_apenas_o_token_apresentado(client, db_session):
    criar_usuario(db_session)
    a = client.post("/v1/auth/login", json={"email": "eu@exemplo.com", "password": SENHA}).json()
    b = client.post("/v1/auth/login", json={"email": "eu@exemplo.com", "password": SENHA}).json()

    saida = client.post("/v1/auth/logout", json={"refresh_token": a["refresh_token"]})
    assert saida.status_code == 204
    usado = client.post("/v1/auth/refresh", json={"refresh_token": a["refresh_token"]})
    assert usado.status_code == 401
    # A outra sessão (celular x web) continua de pé.
    outra = client.post("/v1/auth/refresh", json={"refresh_token": b["refresh_token"]})
    assert outra.status_code == 200


# --------------------------------------------------------------------------
# /me
# --------------------------------------------------------------------------


def test_me_devolve_o_dono_do_token_e_nao_vaza_hash(client, db_session):
    user = criar_usuario(db_session)
    tokens = client.post("/v1/auth/login", json={"email": user.email, "password": SENHA}).json()
    r = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 200
    assert r.json() == {
        "id": str(user.id),
        "email": user.email,
        "role": "user",
        "display_name": "Teste",
    }


def test_me_sem_token_ou_com_token_invalido_e_401(client):
    assert client.get("/v1/auth/me").status_code == 401
    r = client.get("/v1/auth/me", headers={"Authorization": "Bearer abacaxi"})
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
