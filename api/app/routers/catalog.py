"""Catálogo e resumo: o que o painel web consome fora de /v1/stats.

Estes endpoints nasceram da integração. A camada web e a de estatísticas
foram escritas em paralelo e a web precisava de três coisas que não cabiam
em nenhuma das duas: a lista de exercícios, a lista de treinos e o resumo
do topo do painel. Ficam aqui em vez de inchar o router de estatísticas,
que trata só de séries temporais.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain.animacoes import padrao_do_nome
from app.models import BodyWeight, Exercise, PersonalRecord, SetLog, UserAccount, WorkoutSession
from app.security import get_current_user

router = APIRouter(prefix="/v1", tags=["catalogo"])


# --------------------------------------------------------------------------
# Esquemas
# --------------------------------------------------------------------------


class ExercicioOut(BaseModel):
    id: uuid.UUID
    nome: str
    grupo_muscular: str
    equipamento: str
    instrucoes: str
    gif_asset: str
    # Só o app mostra o botão "Vídeo", e só quando há internet. Na web o link
    # é sempre clicável, porque o navegador já está online por definição.
    video_url: str | None


class TreinoOut(BaseModel):
    id: uuid.UUID
    data: datetime
    duracao_min: int | None
    series: int
    volume_kg: float


class PrRecenteOut(BaseModel):
    exercicio: str
    record_type: str
    value: float
    achieved_at: datetime


class ResumoOut(BaseModel):
    ultimo_treino: datetime | None
    treinos_30_dias: int
    peso_atual_kg: float | None
    prs_recentes: list[PrRecenteOut]


# --------------------------------------------------------------------------
# Rotas
# --------------------------------------------------------------------------


@router.get("/exercises", response_model=list[ExercicioOut], summary="Catálogo de exercícios")
def listar_exercicios(
    usuario: Annotated[UserAccount, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    incluir_arquivados: bool = False,
) -> list[ExercicioOut]:
    consulta = select(Exercise).where(
        Exercise.user_id == usuario.id,
        Exercise.deleted_at.is_(None),
    )
    if not incluir_arquivados:
        consulta = consulta.where(Exercise.is_archived.is_(False))

    return [
        ExercicioOut(
            id=e.id,
            nome=e.name,
            grupo_muscular=e.muscle_group,
            equipamento=e.equipment,
            instrucoes=e.instructions,
            # Sem escolha explícita, o padrão de movimento vem do nome:
            # assim o catálogo que já existe ganha animação sem migração e
            # sem edição exercício por exercício.
            gif_asset=e.gif_asset or padrao_do_nome(e.name),
            video_url=e.video_url,
        )
        for e in db.scalars(consulta.order_by(Exercise.name)).all()
    ]


@router.get("/workouts", response_model=list[TreinoOut], summary="Histórico de treinos")
def listar_treinos(
    usuario: Annotated[UserAccount, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TreinoOut]:
    """Treinos mais recentes, com volume e contagem de séries já agregados.

    A agregação é feita no banco, numa consulta só. Trazer as séries para a
    aplicação e somar aqui seria um N+1 que, em 0,1 vCPU, aparece na tela.
    """
    agregado = (
        select(
            SetLog.session_id.label("sid"),
            func.count(SetLog.id).label("series"),
            func.coalesce(func.sum(SetLog.weight_kg * SetLog.reps), 0).label("volume"),
        )
        .where(SetLog.user_id == usuario.id, SetLog.deleted_at.is_(None))
        .group_by(SetLog.session_id)
        .subquery()
    )

    consulta = (
        select(WorkoutSession, agregado.c.series, agregado.c.volume)
        .outerjoin(agregado, agregado.c.sid == WorkoutSession.id)
        .where(WorkoutSession.user_id == usuario.id, WorkoutSession.deleted_at.is_(None))
        .order_by(WorkoutSession.started_at.desc())
        .limit(limit)
    )

    resultado: list[TreinoOut] = []
    for sessao, series, volume in db.execute(consulta).all():
        duracao = None
        if sessao.finished_at is not None:
            duracao = int((sessao.finished_at - sessao.started_at).total_seconds() // 60)
        resultado.append(
            TreinoOut(
                id=sessao.id,
                data=sessao.started_at,
                duracao_min=duracao,
                series=int(series or 0),
                volume_kg=float(volume or 0),
            )
        )
    return resultado


@router.get("/stats/summary", response_model=ResumoOut, summary="Resumo do painel")
def resumo(
    usuario: Annotated[UserAccount, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ResumoOut:
    agora = datetime.now(UTC)
    limite_30 = agora - timedelta(days=30)

    ultimo = db.scalar(
        select(func.max(WorkoutSession.started_at)).where(
            WorkoutSession.user_id == usuario.id,
            WorkoutSession.deleted_at.is_(None),
        )
    )

    treinos_30 = db.scalar(
        select(func.count(WorkoutSession.id)).where(
            WorkoutSession.user_id == usuario.id,
            WorkoutSession.deleted_at.is_(None),
            WorkoutSession.started_at >= limite_30,
        )
    )

    # A pesagem mais recente, bruta. A média móvel de 7 dias fica em
    # /v1/stats/body-weight: aqui o usuário quer o número de hoje.
    peso = db.scalar(
        select(BodyWeight.weight_kg)
        .where(BodyWeight.user_id == usuario.id, BodyWeight.deleted_at.is_(None))
        .order_by(BodyWeight.measured_at.desc())
        .limit(1)
    )

    prs = db.execute(
        select(PersonalRecord, Exercise.name)
        .join(Exercise, Exercise.id == PersonalRecord.exercise_id)
        .where(PersonalRecord.user_id == usuario.id, PersonalRecord.deleted_at.is_(None))
        .order_by(PersonalRecord.achieved_at.desc())
        .limit(5)
    ).all()

    return ResumoOut(
        ultimo_treino=ultimo,
        treinos_30_dias=int(treinos_30 or 0),
        peso_atual_kg=float(peso) if peso is not None else None,
        prs_recentes=[
            PrRecenteOut(
                exercicio=nome,
                record_type=pr.record_type,
                value=float(pr.value),
                achieved_at=pr.achieved_at,
            )
            for pr, nome in prs
        ],
    )
