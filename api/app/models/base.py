"""Base declarativa e o mixin que torna uma tabela sincronizável.

Os quatro campos de SyncMixin são o que permite a sincronização offline:
sem eles não há como saber o que mudou, o que foi apagado, nem resolver
conflito entre a escrita do celular e a da web.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, func
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class SyncMixin:
    """Campos exigidos de toda tabela que o app sincroniza."""

    # Gerado no cliente. O app cria registros offline, sem poder consultar
    # o servidor, então um autoincremento tornaria a sincronização impossível.
    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Base do cursor de sincronização e da resolução de conflito.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=utcnow,
        nullable=False,
        index=True,
    )
    # Exclusão lógica: um DELETE físico seria invisível para o outro lado.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Incrementado a cada escrita; detecta escrita concorrente.
    sync_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
