"""Escrita pelo painel web: exercícios, treinos e séries.

Até aqui só o app escrevia, via /v1/sync/push. Estas rotas existem para dar
para registrar e corrigir treinos no navegador sem depender do celular.

Três regras valem para todas as rotas deste arquivo:

* `block_demo_writes` no lugar de `get_current_user`: autentica e barra a
  conta demo com o 403 explicativo, numa dependência só.
* Recurso de outro usuário responde 404, nunca 403. O 403 confirmaria que o
  id existe, o que já é vazar informação.
* Exclusão é lógica (`deleted_at`). Um DELETE físico sumiria sem deixar
  lápide e o celular nunca saberia que precisa apagar a cópia local.

Toda escrita incrementa `sync_version` e grava `updated_at` com o relógio do
servidor. É esse `updated_at` novo que faz a mudança aparecer no próximo
pull do app.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain.records import recalcular_prs
from app.models import BodyWeight, Exercise, SetLog, UserAccount, WorkoutSession
from app.routers.catalog import ExercicioOut
from app.security import ProblemException, block_demo_writes

router = APIRouter(prefix="/v1", tags=["escrita"])

Usuario = Annotated[UserAccount, Depends(block_demo_writes)]
Banco = Annotated[Session, Depends(get_db)]

# --------------------------------------------------------------------------
# Esquemas de entrada
# --------------------------------------------------------------------------


class ExercicioIn(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    grupo_muscular: str = Field(default="", max_length=40)
    equipamento: str = Field(default="", max_length=40)
    instrucoes: str = ""
    gif_asset: str = Field(default="", max_length=120)
    video_url: str | None = Field(default=None, max_length=300)


class ExercicioPatch(BaseModel):
    # Tudo opcional: o PATCH altera só o que veio. `exclude_unset` lá embaixo
    # é o que distingue "não mandou" de "mandou vazio".
    nome: str | None = Field(default=None, min_length=1, max_length=120)
    grupo_muscular: str | None = Field(default=None, max_length=40)
    equipamento: str | None = Field(default=None, max_length=40)
    instrucoes: str | None = None
    gif_asset: str | None = Field(default=None, max_length=120)
    video_url: str | None = Field(default=None, max_length=300)
    arquivado: bool | None = None


class TreinoIn(BaseModel):
    # Opcional para permitir lançar um treino de ontem que ficou sem registro.
    iniciado_em: datetime | None = None
    notas: str = ""


class TreinoPatch(BaseModel):
    iniciado_em: datetime | None = None
    finalizado_em: datetime | None = None
    notas: str | None = None


class SerieIn(BaseModel):
    exercise_id: uuid.UUID
    # Limites largos de propósito: servem para pegar erro de digitação
    # (1000 em vez de 100), não para julgar o treino de ninguém.
    peso_kg: Decimal = Field(gt=0, le=1000, max_digits=6, decimal_places=2)
    reps: int = Field(ge=1, le=1000)
    rpe: Decimal | None = Field(default=None, ge=1, le=10, max_digits=3, decimal_places=1)
    descanso_s: int | None = Field(default=None, ge=0, le=3600)
    aquecimento: bool = False
    feita_em: datetime | None = None


class PesagemIn(BaseModel):
    # Faixa larga de propósito: barra erro de digitação (8,24 ou 824 em vez de
    # 82,4), não julga o peso de ninguém.
    peso_kg: Decimal = Field(gt=20, le=400, max_digits=5, decimal_places=2)
    # Opcional para lançar a pesagem de ontem que ficou esquecida.
    medido_em: datetime | None = None


class SeriePatch(BaseModel):
    exercise_id: uuid.UUID | None = None
    peso_kg: Decimal | None = Field(default=None, gt=0, le=1000, max_digits=6, decimal_places=2)
    reps: int | None = Field(default=None, ge=1, le=1000)
    rpe: Decimal | None = Field(default=None, ge=1, le=10, max_digits=3, decimal_places=1)
    descanso_s: int | None = Field(default=None, ge=0, le=3600)
    aquecimento: bool | None = None


# --------------------------------------------------------------------------
# Esquemas de saída
# --------------------------------------------------------------------------


class SerieOut(BaseModel):
    id: uuid.UUID
    exercise_id: uuid.UUID
    exercicio: str
    numero: int
    peso_kg: float
    reps: int
    rpe: float | None
    descanso_s: int | None
    aquecimento: bool
    feita_em: datetime


class PesagemOut(BaseModel):
    id: uuid.UUID
    peso_kg: float
    medido_em: datetime


class TreinoDetalheOut(BaseModel):
    id: uuid.UUID
    iniciado_em: datetime
    finalizado_em: datetime | None
    notas: str
    series: list[SerieOut]


# --------------------------------------------------------------------------
# Ajudantes
# --------------------------------------------------------------------------


def _agora() -> datetime:
    return datetime.now(UTC)


def _nao_encontrado(o_que: str) -> ProblemException:
    return ProblemException(
        status=404,
        title="Não encontrado",
        detail=f"{o_que} não encontrado.",
        tipo="nao-encontrado",
    )


def _buscar[M: (Exercise, WorkoutSession, SetLog, BodyWeight)](
    db: Session, modelo: type[M], id_: uuid.UUID, usuario: UserAccount, nome: str
) -> M:
    """Carrega um registro vivo do usuário, ou levanta 404.

    O filtro por user_id vai na própria consulta, e não numa checagem
    depois: assim é impossível esquecer a checagem em alguma rota nova.
    """
    registro = db.scalar(
        select(modelo).where(
            modelo.id == id_,
            modelo.user_id == usuario.id,
            modelo.deleted_at.is_(None),
        )
    )
    if registro is None:
        raise _nao_encontrado(nome)
    return registro


def _tocar(registro: Any, momento: datetime) -> None:
    """Marca o registro como alterado para a sincronização enxergar."""
    registro.updated_at = momento
    registro.sync_version = (registro.sync_version or 0) + 1


def _exercicio_out(e: Exercise) -> ExercicioOut:
    return ExercicioOut(
        id=e.id,
        nome=e.name,
        grupo_muscular=e.muscle_group,
        equipamento=e.equipment,
        instrucoes=e.instructions,
        gif_asset=e.gif_asset,
        video_url=e.video_url,
    )


def _serie_out(s: SetLog, nome_exercicio: str) -> SerieOut:
    return SerieOut(
        id=s.id,
        exercise_id=s.exercise_id,
        exercicio=nome_exercicio,
        numero=s.set_number,
        peso_kg=float(s.weight_kg),
        reps=s.reps,
        rpe=float(s.rpe) if s.rpe is not None else None,
        descanso_s=s.rest_seconds,
        aquecimento=s.is_warmup,
        feita_em=s.performed_at,
    )


def _detalhe(db: Session, treino: WorkoutSession) -> TreinoDetalheOut:
    # Um JOIN só, em vez de buscar o exercício série a série: no Render Free
    # (0,1 vCPU) um N+1 aqui seria visível na tela de um treino longo.
    linhas = db.execute(
        select(SetLog, Exercise.name)
        .join(Exercise, Exercise.id == SetLog.exercise_id)
        .where(SetLog.session_id == treino.id, SetLog.deleted_at.is_(None))
        .order_by(SetLog.set_number)
    ).all()
    return TreinoDetalheOut(
        id=treino.id,
        iniciado_em=treino.started_at,
        finalizado_em=treino.finished_at,
        notas=treino.notes,
        series=[_serie_out(s, nome) for s, nome in linhas],
    )


# --------------------------------------------------------------------------
# Exercícios
# --------------------------------------------------------------------------


@router.post("/exercises", response_model=ExercicioOut, status_code=status.HTTP_201_CREATED)
def criar_exercicio(corpo: ExercicioIn, db: Banco, usuario: Usuario) -> ExercicioOut:
    agora = _agora()
    exercicio = Exercise(
        id=uuid.uuid4(),
        user_id=usuario.id,
        name=corpo.nome.strip(),
        muscle_group=corpo.grupo_muscular,
        equipment=corpo.equipamento,
        instructions=corpo.instrucoes,
        gif_asset=corpo.gif_asset,
        video_url=corpo.video_url or None,
        created_at=agora,
        updated_at=agora,
        sync_version=1,
    )
    db.add(exercicio)
    db.commit()
    return _exercicio_out(exercicio)


@router.patch("/exercises/{exercise_id}", response_model=ExercicioOut)
def editar_exercicio(
    exercise_id: uuid.UUID, corpo: ExercicioPatch, db: Banco, usuario: Usuario
) -> ExercicioOut:
    exercicio = _buscar(db, Exercise, exercise_id, usuario, "Exercício")
    mudancas = corpo.model_dump(exclude_unset=True)
    mapa = {
        "nome": "name",
        "grupo_muscular": "muscle_group",
        "equipamento": "equipment",
        "instrucoes": "instructions",
        "gif_asset": "gif_asset",
        "video_url": "video_url",
        "arquivado": "is_archived",
    }
    for campo, valor in mudancas.items():
        if campo == "nome" and valor is None:
            continue  # nome é obrigatório no banco; null não apaga o nome
        setattr(exercicio, mapa[campo], valor.strip() if campo == "nome" else valor)
    _tocar(exercicio, _agora())
    db.commit()
    return _exercicio_out(exercicio)


@router.delete("/exercises/{exercise_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_exercicio(exercise_id: uuid.UUID, db: Banco, usuario: Usuario) -> Response:
    exercicio = _buscar(db, Exercise, exercise_id, usuario, "Exercício")
    em_uso = db.scalar(
        select(func.count())
        .select_from(SetLog)
        .where(SetLog.exercise_id == exercicio.id, SetLog.deleted_at.is_(None))
    )
    if em_uso:
        # Apagar um exercício com histórico apagaria junto os gráficos e os
        # PRs dele. Arquivar esconde da lista e preserva o histórico.
        raise ProblemException(
            status=409,
            title="Exercício em uso",
            detail=(
                f"Este exercício tem {em_uso} série(s) registrada(s). "
                "Arquive-o em vez de excluir para manter o histórico."
            ),
            tipo="exercicio-em-uso",
        )
    agora = _agora()
    exercicio.deleted_at = agora
    _tocar(exercicio, agora)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------
# Treinos
# --------------------------------------------------------------------------


@router.post("/workouts", response_model=TreinoDetalheOut, status_code=status.HTTP_201_CREATED)
def criar_treino(corpo: TreinoIn, db: Banco, usuario: Usuario) -> TreinoDetalheOut:
    agora = _agora()
    treino = WorkoutSession(
        id=uuid.uuid4(),
        user_id=usuario.id,
        started_at=corpo.iniciado_em or agora,
        notes=corpo.notas,
        created_at=agora,
        updated_at=agora,
        sync_version=1,
    )
    db.add(treino)
    db.commit()
    return _detalhe(db, treino)


@router.get("/workouts/{workout_id}", response_model=TreinoDetalheOut)
def ver_treino(workout_id: uuid.UUID, db: Banco, usuario: Usuario) -> TreinoDetalheOut:
    # GET passa pelo block_demo_writes sem bloqueio: a demo pode ver.
    return _detalhe(db, _buscar(db, WorkoutSession, workout_id, usuario, "Treino"))


@router.patch("/workouts/{workout_id}", response_model=TreinoDetalheOut)
def editar_treino(
    workout_id: uuid.UUID, corpo: TreinoPatch, db: Banco, usuario: Usuario
) -> TreinoDetalheOut:
    treino = _buscar(db, WorkoutSession, workout_id, usuario, "Treino")
    mudancas = corpo.model_dump(exclude_unset=True)
    if mudancas.get("iniciado_em") is not None:
        treino.started_at = mudancas["iniciado_em"]
    if "finalizado_em" in mudancas:
        treino.finished_at = mudancas["finalizado_em"]
    if mudancas.get("notas") is not None:
        treino.notes = mudancas["notas"]
    if treino.finished_at is not None and _utc(treino.finished_at) < _utc(treino.started_at):
        raise ProblemException(
            status=422,
            title="Horário inválido",
            detail="O fim do treino não pode ser antes do início.",
            tipo="horario-invalido",
        )
    _tocar(treino, _agora())
    db.commit()
    return _detalhe(db, treino)


@router.delete("/workouts/{workout_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_treino(workout_id: uuid.UUID, db: Banco, usuario: Usuario) -> Response:
    treino = _buscar(db, WorkoutSession, workout_id, usuario, "Treino")
    agora = _agora()
    series = db.scalars(
        select(SetLog).where(SetLog.session_id == treino.id, SetLog.deleted_at.is_(None))
    ).all()
    # As séries viram lápide junto. Sem isso elas continuariam contando nos
    # gráficos e nos PRs de um treino que, para o dono, não existe mais.
    for s in series:
        s.deleted_at = agora
        _tocar(s, agora)
    treino.deleted_at = agora
    _tocar(treino, agora)
    for exercise_id in {s.exercise_id for s in series}:
        recalcular_prs(db, usuario.id, exercise_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------
# Séries
# --------------------------------------------------------------------------


def _utc(momento: datetime) -> datetime:
    # SQLite devolve datetime sem fuso; Postgres devolve com. Comparar os dois
    # tipos levanta TypeError, então normalizamos antes.
    return momento if momento.tzinfo else momento.replace(tzinfo=UTC)


@router.post(
    "/workouts/{workout_id}/sets",
    response_model=TreinoDetalheOut,
    status_code=status.HTTP_201_CREATED,
)
def adicionar_serie(
    workout_id: uuid.UUID, corpo: SerieIn, db: Banco, usuario: Usuario
) -> TreinoDetalheOut:
    treino = _buscar(db, WorkoutSession, workout_id, usuario, "Treino")
    # Exercício de outro usuário também é 404: senão daria para ligar uma
    # série própria a um exercício alheio e ler o nome dele na resposta.
    _buscar(db, Exercise, corpo.exercise_id, usuario, "Exercício")

    ultimo = db.scalar(
        select(func.max(SetLog.set_number)).where(
            SetLog.session_id == treino.id, SetLog.deleted_at.is_(None)
        )
    )
    agora = _agora()
    db.add(
        SetLog(
            id=uuid.uuid4(),
            session_id=treino.id,
            exercise_id=corpo.exercise_id,
            user_id=usuario.id,
            set_number=(ultimo or 0) + 1,
            weight_kg=corpo.peso_kg,
            reps=corpo.reps,
            rpe=corpo.rpe,
            rest_seconds=corpo.descanso_s,
            is_warmup=corpo.aquecimento,
            performed_at=corpo.feita_em or agora,
            created_at=agora,
            updated_at=agora,
            sync_version=1,
        )
    )
    db.flush()
    # PR recalculado na hora: a tela de recordes não pode esperar o celular
    # sincronizar para mostrar um recorde batido pela web.
    recalcular_prs(db, usuario.id, corpo.exercise_id)
    db.commit()
    return _detalhe(db, treino)


@router.patch("/sets/{set_id}", response_model=TreinoDetalheOut)
def editar_serie(
    set_id: uuid.UUID, corpo: SeriePatch, db: Banco, usuario: Usuario
) -> TreinoDetalheOut:
    serie = _buscar(db, SetLog, set_id, usuario, "Série")
    mudancas = corpo.model_dump(exclude_unset=True)
    exercicio_antigo = serie.exercise_id

    if mudancas.get("exercise_id") is not None:
        _buscar(db, Exercise, mudancas["exercise_id"], usuario, "Exercício")
        serie.exercise_id = mudancas["exercise_id"]
    if mudancas.get("peso_kg") is not None:
        serie.weight_kg = mudancas["peso_kg"]
    if mudancas.get("reps") is not None:
        serie.reps = mudancas["reps"]
    if "rpe" in mudancas:
        serie.rpe = mudancas["rpe"]
    if "descanso_s" in mudancas:
        serie.rest_seconds = mudancas["descanso_s"]
    if mudancas.get("aquecimento") is not None:
        serie.is_warmup = mudancas["aquecimento"]

    _tocar(serie, _agora())
    db.flush()
    # Corrigir um peso digitado errado pode derrubar um PR falso. Se a série
    # mudou de exercício, os dois exercícios precisam ser recalculados.
    for exercise_id in {exercicio_antigo, serie.exercise_id}:
        recalcular_prs(db, usuario.id, exercise_id)
    db.commit()
    treino = db.get(WorkoutSession, serie.session_id)
    assert treino is not None  # FK garante; o assert só informa o mypy
    return _detalhe(db, treino)


@router.delete("/sets/{set_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_serie(set_id: uuid.UUID, db: Banco, usuario: Usuario) -> Response:
    serie = _buscar(db, SetLog, set_id, usuario, "Série")
    agora = _agora()
    serie.deleted_at = agora
    _tocar(serie, agora)
    db.flush()
    recalcular_prs(db, usuario.id, serie.exercise_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------
# Peso corporal
# --------------------------------------------------------------------------
#
# A leitura agregada (média móvel de 7 dias) já existe em
# /v1/stats/body-weight. O que falta aqui é registrar, listar as pesagens uma
# a uma e apagar a que foi digitada errada — a média esconde o ponto errado,
# mas não o conserta.


def _pesagem_out(p: BodyWeight) -> PesagemOut:
    return PesagemOut(id=p.id, peso_kg=float(p.weight_kg), medido_em=p.measured_at)


@router.get("/body-weight", response_model=list[PesagemOut], summary="Pesagens registradas")
def listar_pesagens(
    db: Banco,
    usuario: Usuario,
    limit: int = 60,
) -> list[PesagemOut]:
    # LIMIT sempre, nunca a tabela inteira: o Neon Free cobra por CU-hour e
    # varredura completa aqui cresce para sempre, junto com o histórico.
    limite = max(1, min(limit, 200))
    linhas = db.scalars(
        select(BodyWeight)
        .where(BodyWeight.user_id == usuario.id, BodyWeight.deleted_at.is_(None))
        .order_by(BodyWeight.measured_at.desc())
        .limit(limite)
    )
    return [_pesagem_out(p) for p in linhas]


@router.post(
    "/body-weight",
    response_model=PesagemOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar pesagem",
)
def registrar_pesagem(corpo: PesagemIn, db: Banco, usuario: Usuario) -> PesagemOut:
    agora = _agora()
    pesagem = BodyWeight(
        id=uuid.uuid4(),
        user_id=usuario.id,
        weight_kg=corpo.peso_kg,
        measured_at=_utc(corpo.medido_em) if corpo.medido_em else agora,
        created_at=agora,
        updated_at=agora,
        sync_version=1,
    )
    db.add(pesagem)
    db.commit()
    return _pesagem_out(pesagem)


@router.delete("/body-weight/{weight_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_pesagem(weight_id: uuid.UUID, db: Banco, usuario: Usuario) -> Response:
    pesagem = _buscar(db, BodyWeight, weight_id, usuario, "Pesagem")
    agora = _agora()
    # Lógica, como todo o resto: um DELETE físico sumiria sem lápide e o
    # celular continuaria com a pesagem errada para sempre.
    pesagem.deleted_at = agora
    _tocar(pesagem, agora)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
