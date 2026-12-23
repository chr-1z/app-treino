"""Protege o contrato de /v1/stats/weekly-volume com a página que o consome.

O que este grupo protege: que o volume indireto chegue à tela separado do
direto, que aquecimento não infle a conta, e que o isolamento entre usuários
valha também aqui. É o mesmo tipo de divergência web/API que já custou tempo
neste projeto — nome de campo errado não dá erro, só mostra vazio.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.models import Exercise, SetLog, UserAccount, WorkoutSession
from app.security import get_current_user


@pytest.fixture
def como(client: Any) -> Any:
    from app.main import app

    def _como(usuario: UserAccount) -> Any:
        app.dependency_overrides[get_current_user] = lambda: usuario
        return client

    yield _como
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def c(como: Any, usuario: UserAccount) -> Any:
    return como(usuario)


def _exercicio(db: Session, dono: UserAccount, nome: str, grupo: str, sec: str = "") -> Exercise:
    agora = datetime.now(UTC)
    ex = Exercise(
        id=uuid.uuid4(),
        user_id=dono.id,
        name=nome,
        muscle_group=grupo,
        secondary_muscles=sec,
        created_at=agora,
        updated_at=agora,
        sync_version=1,
    )
    db.add(ex)
    db.commit()
    return ex


def _series(
    db: Session,
    dono: UserAccount,
    ex: Exercise,
    quantas: int,
    aquecimento: bool = False,
    dias_atras: int = 1,
) -> None:
    agora = datetime.now(UTC)
    sessao = WorkoutSession(
        id=uuid.uuid4(),
        user_id=dono.id,
        started_at=agora - timedelta(days=dias_atras),
        created_at=agora,
        updated_at=agora,
        sync_version=1,
    )
    db.add(sessao)
    db.flush()
    for i in range(quantas):
        db.add(
            SetLog(
                id=uuid.uuid4(),
                user_id=dono.id,
                session_id=sessao.id,
                exercise_id=ex.id,
                set_number=i + 1,
                weight_kg=60,
                reps=10,
                is_warmup=aquecimento,
                performed_at=agora - timedelta(days=dias_atras),
                created_at=agora,
                updated_at=agora,
                sync_version=1,
            )
        )
    db.commit()


def grupo(corpo: dict, nome: str) -> dict:
    return next(g for g in corpo["grupos"] if g["grupo"] == nome)


def test_separa_direto_de_indireto(c: Any, db_session: Session, usuario: UserAccount) -> None:
    puxada = _exercicio(db_session, usuario, "Puxada alta", "costas", "biceps:0.5")
    _series(db_session, usuario, puxada, 8)

    corpo = c.get("/v1/stats/weekly-volume").json()

    assert grupo(corpo, "costas")["series_diretas"] == 8
    assert grupo(corpo, "biceps")["series_diretas"] == 0
    assert grupo(corpo, "biceps")["series_indiretas"] == 4.0
    assert grupo(corpo, "biceps")["series_efetivas"] == 4.0


def test_o_braco_estourando_sem_ninguem_ver(
    c: Any, db_session: Session, usuario: UserAccount
) -> None:
    """O caso que motiva a tela inteira."""
    rosca = _exercicio(db_session, usuario, "Rosca direta", "biceps")
    puxada = _exercicio(db_session, usuario, "Puxada alta", "costas", "biceps:0.5")
    remada = _exercicio(db_session, usuario, "Remada curvada", "costas", "biceps:0.5")
    _series(db_session, usuario, rosca, 12)
    _series(db_session, usuario, puxada, 16)
    _series(db_session, usuario, remada, 12)

    biceps = grupo(c.get("/v1/stats/weekly-volume").json(), "biceps")

    # Doze séries dirigidas ao bíceps: bem dentro de qualquer faixa, e é o
    # único número que uma planilha mostraria.
    assert biceps["series_diretas"] == 12
    # Somando o que as 28 séries de puxada e remada entregam, são 26 — acima
    # do teto da faixa efetiva, e invisível sem esta conta.
    assert biceps["series_efetivas"] == 26.0
    assert biceps["situacao"] == "acima_do_alvo"


def test_aquecimento_nao_infla_o_volume(c: Any, db_session: Session, usuario: UserAccount) -> None:
    supino = _exercicio(db_session, usuario, "Supino", "peito", "triceps:0.5")
    _series(db_session, usuario, supino, 5, aquecimento=True)
    _series(db_session, usuario, supino, 3)

    corpo = c.get("/v1/stats/weekly-volume").json()
    assert grupo(corpo, "peito")["series_diretas"] == 3
    assert grupo(corpo, "triceps")["series_indiretas"] == 1.5


def test_janela_corta_o_que_e_antigo(c: Any, db_session: Session, usuario: UserAccount) -> None:
    supino = _exercicio(db_session, usuario, "Supino", "peito")
    _series(db_session, usuario, supino, 4, dias_atras=2)
    _series(db_session, usuario, supino, 4, dias_atras=20)

    assert grupo(c.get("/v1/stats/weekly-volume").json(), "peito")["series_diretas"] == 4
    corpo30 = c.get("/v1/stats/weekly-volume?days=30").json()
    assert grupo(corpo30, "peito")["series_diretas"] == 8


def test_nao_mistura_o_treino_de_outro_usuario(
    c: Any, como: Any, db_session: Session, usuario: UserAccount
) -> None:
    outro = UserAccount(
        email="outro-volume@exemplo.com", password_hash="x", role="user", sync_version=1
    )
    db_session.add(outro)
    db_session.commit()

    meu = _exercicio(db_session, usuario, "Supino", "peito")
    dele = _exercicio(db_session, outro, "Supino dele", "peito")
    _series(db_session, usuario, meu, 3)
    _series(db_session, outro, dele, 9)

    assert (
        grupo(como(usuario).get("/v1/stats/weekly-volume").json(), "peito")["series_diretas"] == 3
    )


def test_sem_treino_devolve_lista_vazia_sem_quebrar(c: Any) -> None:
    corpo = c.get("/v1/stats/weekly-volume").json()
    assert corpo["grupos"] == []
    assert corpo["total_series"] == 0
