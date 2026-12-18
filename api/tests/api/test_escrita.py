"""Testes da escrita pelo painel web.

O que este grupo protege: que dê para registrar um treino inteiro pelo
navegador sem corromper nada que o app ou os gráficos dependem. Em especial:
a conta demo continua somente leitura, um usuário nunca toca no dado de
outro, exclusão deixa lápide para o celular, e PR acompanha cada correção.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Exercise, PersonalRecord, SetLog, UserAccount, WorkoutSession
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
def outro(db_session: Session) -> UserAccount:
    u = UserAccount(email="outro@exemplo.com", password_hash="x", role="user", sync_version=1)
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture
def demo(db_session: Session) -> UserAccount:
    u = UserAccount(email="demo@apptreino.dev", password_hash="x", role="demo", sync_version=1)
    db_session.add(u)
    db_session.commit()
    return u


def _exercicio(c: Any, nome: str = "Supino reto") -> str:
    r = c.post("/v1/exercises", json={"nome": nome, "grupo_muscular": "peito"})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def _treino(c: Any) -> str:
    r = c.post("/v1/workouts", json={"notas": "peito e tríceps"})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


# --------------------------------------------------------------------------
# Fluxo feliz: é isto que o dono faz toda vez que treina
# --------------------------------------------------------------------------


def test_registrar_treino_completo(como: Any, usuario: UserAccount) -> None:
    c = como(usuario)
    ex = _exercicio(c)
    tr = _treino(c)

    c.post(
        f"/v1/workouts/{tr}/sets",
        json={"exercise_id": ex, "peso_kg": 40, "reps": 12, "aquecimento": True},
    )
    r = c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 80, "reps": 8})

    assert r.status_code == 201
    series = r.json()["series"]
    # A numeração é do servidor: o formulário não precisa saber quantas já há.
    assert [s["numero"] for s in series] == [1, 2]
    assert series[1]["exercicio"] == "Supino reto"

    fim = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    assert c.patch(f"/v1/workouts/{tr}", json={"finalizado_em": fim}).status_code == 200


def test_serie_nova_gera_pr_na_hora(como: Any, usuario: UserAccount, db_session: Session) -> None:
    c = como(usuario)
    ex, tr = _exercicio(c), _treino(c)
    c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 100, "reps": 5})

    prs = db_session.scalars(
        select(PersonalRecord).where(PersonalRecord.record_type == "max_weight")
    ).all()
    assert len(prs) == 1
    assert float(prs[0].value) == 100


def test_corrigir_peso_errado_derruba_pr_falso(
    como: Any, usuario: UserAccount, db_session: Session
) -> None:
    """Digitar 1000 em vez de 100 não pode deixar um recorde fantasma."""
    c = como(usuario)
    ex, tr = _exercicio(c), _treino(c)
    r = c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 999, "reps": 5})
    serie = r.json()["series"][0]["id"]

    c.patch(f"/v1/sets/{serie}", json={"peso_kg": 99})

    pr = db_session.scalar(select(PersonalRecord).where(PersonalRecord.record_type == "max_weight"))
    assert pr is not None and float(pr.value) == 99


def test_edicao_avanca_versao_para_o_app_sincronizar(
    como: Any, usuario: UserAccount, db_session: Session
) -> None:
    c = como(usuario)
    ex = _exercicio(c)
    antes = db_session.get(Exercise, uuid.UUID(ex))
    assert antes is not None
    versao, momento = antes.sync_version, antes.updated_at

    c.patch(f"/v1/exercises/{ex}", json={"nome": "Supino inclinado"})
    db_session.refresh(antes)

    assert antes.sync_version == versao + 1
    assert antes.updated_at >= momento
    assert antes.name == "Supino inclinado"


# --------------------------------------------------------------------------
# Exclusão: sempre lápide, nunca sumiço
# --------------------------------------------------------------------------


def test_excluir_treino_deixa_lapide_nele_e_nas_series(
    como: Any, usuario: UserAccount, db_session: Session
) -> None:
    c = como(usuario)
    ex, tr = _exercicio(c), _treino(c)
    c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 60, "reps": 10})

    assert c.delete(f"/v1/workouts/{tr}").status_code == 204

    treino = db_session.get(WorkoutSession, uuid.UUID(tr))
    assert treino is not None and treino.deleted_at is not None
    series = db_session.scalars(select(SetLog)).all()
    assert all(s.deleted_at is not None for s in series)
    # Excluído some da API como se não existisse.
    assert c.get(f"/v1/workouts/{tr}").status_code == 404


def test_excluir_serie_recalcula_pr(como: Any, usuario: UserAccount, db_session: Session) -> None:
    c = como(usuario)
    ex, tr = _exercicio(c), _treino(c)
    c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 60, "reps": 10})
    r = c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 90, "reps": 3})
    pesada = r.json()["series"][1]["id"]

    assert c.delete(f"/v1/sets/{pesada}").status_code == 204

    pr = db_session.scalar(
        select(PersonalRecord).where(
            PersonalRecord.record_type == "max_weight", PersonalRecord.deleted_at.is_(None)
        )
    )
    assert pr is not None and float(pr.value) == 60


def test_exercicio_com_historico_nao_pode_ser_excluido(como: Any, usuario: UserAccount) -> None:
    c = como(usuario)
    ex, tr = _exercicio(c), _treino(c)
    c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 60, "reps": 10})

    r = c.delete(f"/v1/exercises/{ex}")
    assert r.status_code == 409
    # Arquivar é o caminho oferecido, e precisa funcionar.
    assert c.patch(f"/v1/exercises/{ex}", json={"arquivado": True}).status_code == 200


def test_exercicio_sem_historico_e_excluido(como: Any, usuario: UserAccount) -> None:
    c = como(usuario)
    ex = _exercicio(c)
    assert c.delete(f"/v1/exercises/{ex}").status_code == 204
    assert c.patch(f"/v1/exercises/{ex}", json={"nome": "x"}).status_code == 404


# --------------------------------------------------------------------------
# Fronteiras: demo, outro usuário, dado inválido
# --------------------------------------------------------------------------


def test_demo_nao_escreve_mas_le(como: Any, demo: UserAccount, db_session: Session) -> None:
    c = como(demo)
    r = c.post("/v1/exercises", json={"nome": "Agachamento"})
    assert r.status_code == 403
    assert r.headers["content-type"].startswith("application/problem+json")

    treino = WorkoutSession(user_id=demo.id, started_at=datetime.now(UTC), sync_version=1)
    db_session.add(treino)
    db_session.commit()
    assert c.get(f"/v1/workouts/{treino.id}").status_code == 200


@pytest.mark.parametrize(
    ("metodo", "caminho"),
    [
        ("patch", "/v1/exercises/{ex}"),
        ("delete", "/v1/exercises/{ex}"),
        ("get", "/v1/workouts/{tr}"),
        ("patch", "/v1/workouts/{tr}"),
        ("delete", "/v1/workouts/{tr}"),
        ("patch", "/v1/sets/{se}"),
        ("delete", "/v1/sets/{se}"),
    ],
)
def test_dado_de_outro_usuario_responde_404(
    como: Any, usuario: UserAccount, outro: UserAccount, metodo: str, caminho: str
) -> None:
    c = como(usuario)
    ex, tr = _exercicio(c), _treino(c)
    r = c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, "peso_kg": 50, "reps": 5})
    se = r.json()["series"][0]["id"]

    c = como(outro)
    url = caminho.format(ex=ex, tr=tr, se=se)
    kwargs = {"json": {}} if metodo == "patch" else {}
    assert getattr(c, metodo)(url, **kwargs).status_code == 404


def test_serie_com_exercicio_alheio_responde_404(
    como: Any, usuario: UserAccount, outro: UserAccount
) -> None:
    ex_alheio = _exercicio(como(outro))
    c = como(usuario)
    tr = _treino(c)
    r = c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex_alheio, "peso_kg": 50, "reps": 5})
    assert r.status_code == 404


@pytest.mark.parametrize(
    "corpo",
    [
        {"peso_kg": 0, "reps": 5},
        {"peso_kg": 50, "reps": 0},
        {"peso_kg": 5000, "reps": 5},
        {"peso_kg": 50, "reps": 5, "rpe": 11},
    ],
)
def test_serie_invalida_e_recusada(como: Any, usuario: UserAccount, corpo: dict[str, Any]) -> None:
    c = como(usuario)
    ex, tr = _exercicio(c), _treino(c)
    r = c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": ex, **corpo})
    assert r.status_code == 422


def test_fim_antes_do_inicio_e_recusado(como: Any, usuario: UserAccount) -> None:
    c = como(usuario)
    tr = _treino(c)
    ontem = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert c.patch(f"/v1/workouts/{tr}", json={"finalizado_em": ontem}).status_code == 422


def test_mudar_serie_de_exercicio_recalcula_os_dois(
    como: Any, usuario: UserAccount, db_session: Session
) -> None:
    c = como(usuario)
    supino, remada = _exercicio(c, "Supino"), _exercicio(c, "Remada")
    tr = _treino(c)
    r = c.post(f"/v1/workouts/{tr}/sets", json={"exercise_id": supino, "peso_kg": 70, "reps": 8})
    serie = r.json()["series"][0]["id"]

    r = c.patch(
        f"/v1/sets/{serie}",
        json={"exercise_id": remada, "rpe": 8, "descanso_s": 90, "aquecimento": False, "reps": 9},
    )
    assert r.status_code == 200

    vivos = db_session.scalars(
        select(PersonalRecord).where(PersonalRecord.deleted_at.is_(None))
    ).all()
    assert {str(p.exercise_id) for p in vivos} == {remada}
