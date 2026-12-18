"""Protege as regras de autorização: o que a conta demo pode fazer, o que
require_role exige, e o isolamento dos dados entre contas.

É o grupo de testes que impede os dois piores vexames do app: a conta de
demonstração conseguindo escrever no banco, e um usuário enxergando o treino
de outro porque alguém esqueceu o filtro por user_id numa query.

Vale o mesmo aviso do test_auth.py: aqui roda SQLite em memória pela
velocidade, mas no CI a suíte roda contra Postgres em container, porque
diferenças de tipo (UUID, Numeric, DateTime com fuso) e de transação escondem
bugs que só aparecem no banco de verdade.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Exercise, UserAccount
from app.routers import auth as auth_router
from app.security import ProblemRoute, require_role, usuario_atual

# Reaproveita as fixtures e os helpers do test_auth: não existe conftest.py
# neste pacote e duplicar a montagem do banco só criaria duas verdades.
from tests.api.test_auth import SENHA, criar_usuario, db_session  # noqa: F401


@pytest.fixture
def app_com_rotas_protegidas(db_session):  # noqa: F811
    """Router de brinquedo que usa exatamente as mesmas dependências dos
    routers de verdade. É isso que o teste exercita: a dependência, não um
    endpoint específico que amanhã pode nem existir."""
    app = FastAPI()
    app.include_router(auth_router.router)

    from fastapi import APIRouter

    protegido = APIRouter(prefix="/v1/teste", route_class=ProblemRoute)

    @protegido.get("/exercicios")
    def listar(
        user: UserAccount = Depends(usuario_atual), db: Session = Depends(get_db)
    ) -> list[str]:
        # O filtro por user_id é a linha que este arquivo inteiro protege.
        itens = db.scalars(select(Exercise).where(Exercise.user_id == user.id)).all()
        return [e.name for e in itens]

    @protegido.post("/exercicios")
    def criar(user: UserAccount = Depends(usuario_atual), db: Session = Depends(get_db)) -> dict:
        ex = Exercise(id=uuid.uuid4(), user_id=user.id, name="Novo")
        db.add(ex)
        db.commit()
        return {"id": str(ex.id)}

    @protegido.get("/admin")
    def so_admin(user: UserAccount = Depends(require_role("admin"))) -> dict:
        return {"ok": True}

    app.include_router(protegido)
    app.dependency_overrides[get_db] = lambda: db_session
    auth_router.limiter.reset()
    with TestClient(app) as c:
        yield c


def _entrar(client, email: str) -> dict[str, str]:
    tokens = client.post("/v1/auth/login", json={"email": email, "password": SENHA}).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


# --------------------------------------------------------------------------
# Conta demo: somente leitura
# --------------------------------------------------------------------------


def test_demo_le_mas_nao_escreve(app_com_rotas_protegidas, db_session):  # noqa: F811
    client = app_com_rotas_protegidas
    criar_usuario(db_session, email="demo@exemplo.com", role="demo")
    h = _entrar(client, "demo@exemplo.com")

    assert client.get("/v1/teste/exercicios", headers=h).status_code == 200

    r = client.post("/v1/teste/exercicios", headers=h, json={})
    assert r.status_code == 403
    assert "somente leitura" in r.json()["detail"]
    assert r.headers["content-type"].startswith("application/problem+json")
    # E nada foi gravado.
    assert db_session.scalars(select(Exercise)).all() == []


def test_demo_tambem_le_o_proprio_me(app_com_rotas_protegidas, db_session):  # noqa: F811
    client = app_com_rotas_protegidas
    criar_usuario(db_session, email="demo@exemplo.com", role="demo")
    r = client.get("/v1/auth/me", headers=_entrar(client, "demo@exemplo.com"))
    assert r.status_code == 200 and r.json()["role"] == "demo"


def test_usuario_comum_escreve_normalmente(app_com_rotas_protegidas, db_session):  # noqa: F811
    client = app_com_rotas_protegidas
    criar_usuario(db_session, email="eu@exemplo.com")
    assert (
        client.post("/v1/teste/exercicios", headers=_entrar(client, "eu@exemplo.com"), json={})
    ).status_code == 200


# --------------------------------------------------------------------------
# require_role
# --------------------------------------------------------------------------


def test_require_role_barra_quem_nao_tem_o_papel(app_com_rotas_protegidas, db_session):  # noqa: F811
    client = app_com_rotas_protegidas
    criar_usuario(db_session, email="eu@exemplo.com", role="user")
    criar_usuario(db_session, email="chefe@exemplo.com", role="admin")

    comum = client.get("/v1/teste/admin", headers=_entrar(client, "eu@exemplo.com"))
    admin = client.get("/v1/teste/admin", headers=_entrar(client, "chefe@exemplo.com"))
    assert comum.status_code == 403
    assert admin.status_code == 200


# --------------------------------------------------------------------------
# Isolamento entre contas
# --------------------------------------------------------------------------


def test_um_usuario_nao_enxerga_dado_do_outro(app_com_rotas_protegidas, db_session):  # noqa: F811
    client = app_com_rotas_protegidas
    a = criar_usuario(db_session, email="a@exemplo.com")
    b = criar_usuario(db_session, email="b@exemplo.com")
    db_session.add(Exercise(id=uuid.uuid4(), user_id=a.id, name="Agachamento do A"))
    db_session.add(Exercise(id=uuid.uuid4(), user_id=b.id, name="Supino do B"))
    db_session.commit()

    assert client.get("/v1/teste/exercicios", headers=_entrar(client, "a@exemplo.com")).json() == [
        "Agachamento do A"
    ]
    assert client.get("/v1/teste/exercicios", headers=_entrar(client, "b@exemplo.com")).json() == [
        "Supino do B"
    ]
