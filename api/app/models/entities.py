"""Todas as tabelas do sistema."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SyncMixin

# --------------------------------------------------------------------------
# Identidade
# --------------------------------------------------------------------------


class UserAccount(SyncMixin, Base):
    __tablename__ = "user_account"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # 'user' | 'admin' | 'demo'
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    display_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def is_demo(self) -> bool:
        return self.role == "demo"


class RefreshToken(Base):
    """Guardado como hash. Rotacionado a cada uso.

    `family_id` agrupa os tokens descendentes de um mesmo login: se um token
    já revogado for reapresentado, é sinal de vazamento e a família inteira
    é revogada de uma vez.
    """

    __tablename__ = "refresh_token"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    family_id: Mapped[uuid.UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class IdempotencyRecord(Base):
    """Resposta já devolvida para uma Idempotency-Key.

    Com o servidor hibernando, o retry é rotina: o pedido chega, é aplicado,
    e a resposta se perde no timeout. Sem este registro o retry duplicaria
    todas as séries do lote.
    """

    __tablename__ = "idempotency_record"

    key: Mapped[uuid.UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False
    )
    response_body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


# --------------------------------------------------------------------------
# Catálogo de exercícios
# --------------------------------------------------------------------------


class Exercise(SyncMixin, Base):
    __tablename__ = "exercise"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    muscle_group: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    equipment: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    # Pontos de execução. Fica disponível offline porque viaja no sync.
    instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Nome do arquivo embutido no bundle do app, não uma URL.
    gif_asset: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    # Botão "Vídeo", ativo apenas quando há internet.
    video_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Músculos que o exercício carrega sem ser o alvo, no formato
    # "biceps:0.5;antebraco:0.5". É o que permite calcular volume EFETIVO:
    # numa divisão de 7 dias, o braço recebe muito mais estímulo do que a
    # planilha mostra, e sem isto o excesso é invisível.
    secondary_muscles: Mapped[str] = mapped_column(String(200), nullable=False, default="")

    sets: Mapped[list["SetLog"]] = relationship(back_populates="exercise")


# --------------------------------------------------------------------------
# Treinos
# --------------------------------------------------------------------------


class WorkoutSession(SyncMixin, Base):
    __tablename__ = "workout_session"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    sets: Mapped[list["SetLog"]] = relationship(back_populates="session")

    __table_args__ = (Index("ix_session_user_started", "user_id", "started_at"),)


class SetLog(SyncMixin, Base):
    __tablename__ = "set_log"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workout_session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercise.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    set_number: Mapped[int] = mapped_column(Integer, nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    reps: Mapped[int] = mapped_column(Integer, nullable=False)
    rpe: Mapped[Decimal | None] = mapped_column(Numeric(3, 1), nullable=True)
    # Repetições que ainda dariam para fazer antes da falha. Campo separado
    # do RPE de propósito: converter de cabeça (RIR = 10 - RPE) no meio da
    # série é fonte de erro, e a proximidade da falha é a variável que
    # governa o estímulo.
    rir: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Amplitude usada. Duas séries idênticas no papel são estímulos
    # diferentes conforme onde a carga age: a vantagem da amplitude alongada
    # é o achado mais replicado da literatura de seleção de exercício.
    rom_tipo: Mapped[str] = mapped_column(String(24), nullable=False, default="completa")
    # Parciais feitas DEPOIS da falha, contadas à parte para não poluir reps.
    parciais_extra: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rest_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_warmup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    session: Mapped[WorkoutSession] = relationship(back_populates="sets")
    exercise: Mapped[Exercise] = relationship(back_populates="sets")

    # Sustenta os gráficos de 15, 30, 60 e 90 dias. Sem ele cada abertura
    # de gráfico varre a tabela inteira.
    __table_args__ = (Index("ix_setlog_exercise_performed", "exercise_id", "performed_at"),)


class PersonalRecord(SyncMixin, Base):
    """Materializado de propósito: permite mostrar a data da conquista e
    detectar um PR no momento em que acontece, sem varrer o histórico."""

    __tablename__ = "personal_record"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercise.id", ondelete="CASCADE"), nullable=False
    )
    # 'max_weight' | 'max_reps' | 'estimated_1rm' | 'max_volume'
    record_type: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    reps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    achieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    set_log_id: Mapped[uuid.UUID | None] = mapped_column(PgUUID(as_uuid=True), nullable=True)

    __table_args__ = (Index("ix_pr_user_exercise_type", "user_id", "exercise_id", "record_type"),)


# --------------------------------------------------------------------------
# Peso corporal
# --------------------------------------------------------------------------


class BodyWeight(SyncMixin, Base):
    __tablename__ = "body_weight"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (Index("ix_bodyweight_user_measured", "user_id", "measured_at"),)


# --------------------------------------------------------------------------
# Health Connect
# --------------------------------------------------------------------------


class HealthMetric(SyncMixin, Base):
    __tablename__ = "health_metric"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # 'steps' | 'heart_rate' | 'sleep_minutes' | 'active_calories'
    metric_type: Mapped[str] = mapped_column(String(24), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # É por este id que uma exclusão feita no Samsung Health é propagada.
    # Sem ele, dados apagados lá ficariam órfãos aqui para sempre.
    health_connect_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    data_origin: Mapped[str | None] = mapped_column(String(120), nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "health_connect_id", name="uq_health_metric_hc_id"),
        Index("ix_health_user_type_recorded", "user_id", "metric_type", "recorded_at"),
    )


# Tabelas que o protocolo de sincronização transporta, na ordem em que
# precisam ser aplicadas para não violar chave estrangeira.
# `Any` e deliberado: este dicionario faz despacho dinamico por nome de
# tabela, e `type` nu nao expoe as colunas (user_id, updated_at), o que
# faria o mypy recusar todo o router de sincronizacao. A garantia aqui e
# a validacao do nome contra as chaves, feita em schemas/sync.py.
SYNCABLE_MODELS: dict[str, Any] = {
    "exercise": Exercise,
    "workout_session": WorkoutSession,
    "set_log": SetLog,
    "personal_record": PersonalRecord,
    "body_weight": BodyWeight,
    "health_metric": HealthMetric,
}
