"""O que este grupo protege: as contas nascem uma vez só. Um deploy (ou a volta
da hibernação) não pode trocar a senha do dono nem reapagar a demo."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.bootstrap import garantir_contas
from app.config import Settings
from app.models import UserAccount, WorkoutSession
from app.seed_demo import EMAIL_DEMO


def _s() -> Settings:
    return Settings(
        owner_email="Eu@Exemplo.com",
        owner_password="segredo-forte",
        argon2_memory_cost=8192,
        argon2_time_cost=1,
    )


def test_cria_dono_e_demo(db_session: Session) -> None:
    garantir_contas(db_session, _s())
    dono = db_session.scalar(select(UserAccount).where(UserAccount.email == "eu@exemplo.com"))
    assert dono is not None and dono.role == "admin"
    assert db_session.scalar(select(UserAccount).where(UserAccount.email == EMAIL_DEMO))


def test_segunda_subida_nao_muda_nada(db_session: Session) -> None:
    garantir_contas(db_session, _s())
    hash_antes = db_session.scalar(
        select(UserAccount.password_hash).where(UserAccount.email == "eu@exemplo.com")
    )
    treinos = db_session.scalar(select(func.count()).select_from(WorkoutSession))

    garantir_contas(db_session, _s())

    assert (
        db_session.scalar(
            select(UserAccount.password_hash).where(UserAccount.email == "eu@exemplo.com")
        )
        == hash_antes
    )
    assert db_session.scalar(select(func.count()).select_from(WorkoutSession)) == treinos


def test_sem_variaveis_so_cria_a_demo(db_session: Session) -> None:
    garantir_contas(db_session, Settings())
    assert db_session.scalar(select(func.count()).select_from(UserAccount)) == 1
