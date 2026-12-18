"""Testes do registro de peso corporal pela web.

O que este grupo protege: que a pesagem registrada pelo navegador entre com o
valor certo, apareça na média móvel que os gráficos usam, não vaze entre
usuários, deixe lápide ao ser apagada e continue barrada na conta demo.

A pesagem é o dado mais fácil de digitar errado do app — 8,24 em vez de 82,4 —
e o mais difícil de notar depois, porque a média de 7 dias dilui o erro.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.models import BodyWeight, UserAccount
from app.security import get_current_user


@pytest.fixture
def como(client: Any) -> Any:
    """Troca o usuário autenticado. Devolve o próprio client."""
    from app.main import app

    def _como(usuario: UserAccount) -> Any:
        app.dependency_overrides[get_current_user] = lambda: usuario
        return client

    yield _como
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def c(como: Any, usuario: UserAccount) -> Any:
    """Cliente já autenticado como o dono dos dados."""
    return como(usuario)


@pytest.fixture
def outro(db_session: Session) -> UserAccount:
    u = UserAccount(email="outro-peso@exemplo.com", password_hash="x", role="user", sync_version=1)
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture
def demo(db_session: Session) -> UserAccount:
    u = UserAccount(email="demo@apptreino.dev", password_hash="x", role="demo", sync_version=1)
    db_session.add(u)
    db_session.commit()
    return u


def test_registra_e_lista_a_pesagem(c: Any) -> None:
    r = c.post("/v1/body-weight", json={"peso_kg": "82.40"})
    assert r.status_code == 201, r.text
    assert r.json()["peso_kg"] == 82.4

    lista = c.get("/v1/body-weight")
    assert lista.status_code == 200
    assert [p["peso_kg"] for p in lista.json()] == [82.4]


def test_aceita_pesagem_de_outro_dia(c: Any) -> None:
    # Lançar a pesagem esquecida de ontem é o caso de uso que justifica o
    # campo opcional; sem ele a correção entraria com a data errada.
    ontem = datetime.now(UTC) - timedelta(days=1)
    r = c.post(
        "/v1/body-weight",
        json={"peso_kg": "81.00", "medido_em": ontem.isoformat()},
    )
    assert r.status_code == 201
    assert r.json()["medido_em"].startswith(ontem.date().isoformat())


def test_a_pesagem_entra_na_media_movel_dos_graficos(c: Any) -> None:
    # Este é o contrato que importa: escrever pela web tem que aparecer na
    # mesma leitura que o app e o painel consomem.
    c.post("/v1/body-weight", json={"peso_kg": "80.00"})

    r = c.get("/v1/stats/body-weight?days=30")
    assert r.status_code == 200
    corpo = r.json()
    brutos = [p for p in corpo["bruto"] if p["valor"] is not None]
    assert brutos, r.text
    assert brutos[-1]["valor"] == pytest.approx(80.0)
    # E também na média suavizada, que é a linha que o painel desenha.
    suavizados = [p for p in corpo["media_movel_7d"] if p["valor"] is not None]
    assert suavizados[-1]["valor"] == pytest.approx(80.0)


@pytest.mark.parametrize("peso", ["0", "19.99", "400.01", "-5"])
def test_recusa_peso_fora_da_faixa_plausivel(c: Any, peso: str) -> None:
    # A faixa existe para pegar erro de digitação, que é o modo de falha real
    # deste campo — não para julgar o peso de ninguém.
    r = c.post("/v1/body-weight", json={"peso_kg": peso})
    assert r.status_code == 422


def test_exclusao_deixa_lapide_para_o_celular(c: Any, db_session: Session) -> None:
    criada = c.post("/v1/body-weight", json={"peso_kg": "82.40"}).json()

    r = c.delete(f"/v1/body-weight/{criada['id']}")
    assert r.status_code == 204

    # A linha continua na tabela, com deleted_at: um DELETE físico sumiria sem
    # avisar o app, que ficaria com a pesagem errada para sempre.
    linha = db_session.get(BodyWeight, uuid.UUID(criada["id"]))
    assert linha is not None
    assert linha.deleted_at is not None
    assert linha.sync_version == 2

    assert c.get("/v1/body-weight").json() == []


def test_pesagem_de_outro_usuario_responde_404(
    c: Any, como: Any, outro: UserAccount, usuario: UserAccount
) -> None:
    alheia = como(outro).post("/v1/body-weight", json={"peso_kg": "70.00"}).json()

    dono = como(usuario)
    # 404 e não 403: o 403 confirmaria que o id existe.
    assert dono.delete(f"/v1/body-weight/{alheia['id']}").status_code == 404
    assert dono.get("/v1/body-weight").json() == []


def test_demo_nao_registra_pesagem(como: Any, demo: UserAccount) -> None:
    r = como(demo).post("/v1/body-weight", json={"peso_kg": "82.40"})
    # 403 explicativo, não 500: depende do tratador global de ProblemException
    # registrado em main.py.
    assert r.status_code == 403
    assert "demo" in r.text.lower()


def test_lista_respeita_o_limite_maximo(c: Any, db_session: Session, usuario: UserAccount) -> None:
    # Varredura de tabela inteira aqui cresceria junto com o histórico, e o
    # Neon Free cobra por CU-hour.
    agora = datetime.now(UTC)
    for i in range(5):
        db_session.add(
            BodyWeight(
                id=uuid.uuid4(),
                user_id=usuario.id,
                weight_kg=80 + i,
                measured_at=agora - timedelta(days=i),
                created_at=agora,
                updated_at=agora,
                sync_version=1,
            )
        )
    db_session.commit()

    assert len(c.get("/v1/body-weight?limit=2").json()) == 2
    # Pedido absurdo é aparado, não aceito.
    assert len(c.get("/v1/body-weight?limit=99999").json()) == 5
