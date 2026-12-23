"""rir, amplitude e musculos secundarios

Acrescenta o que o levantamento de evidencia aponta como as duas variaveis
que governam o estimulo e hoje nao sao registradas:

- set_log.rir: quantas repeticoes ainda dariam antes da falha. Campo proprio
  e nao derivado do RPE porque converter de cabeca no meio da serie erra.
- set_log.rom_tipo: amplitude usada. Duas series identicas no papel sao
  estimulos diferentes conforme onde a carga age.
- set_log.parciais_extra: parciais apos a falha, contadas a parte para nao
  poluir o numero de repeticoes.
- exercise.secondary_muscles: quais musculos o exercicio carrega sem ser o
  alvo. E o que permite calcular volume EFETIVO.

Escrita a mao em vez de autogenerate: o autogenerate erra com frequencia em
server_default, e aqui todas as colunas novas precisam de default no banco
porque as linhas existentes ja tem dado.

Revision ID: b1c2d3e4f5a6
Revises: 279aaebddec7
Create Date: 2026-12-23 03:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b1c2d3e4f5a6"
down_revision: str | None = "279aaebddec7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # RIR e nullable: as series ja registradas nao tem esse dado, e inventar
    # um valor seria pior que a ausencia dele.
    op.add_column("set_log", sa.Column("rir", sa.Integer(), nullable=True))

    # rom_tipo e parciais_extra sao NOT NULL com server_default porque a
    # tabela ja tem linhas. O default "completa" e a leitura honesta do que
    # foi feito antes de o campo existir.
    op.add_column(
        "set_log",
        sa.Column(
            "rom_tipo",
            sa.String(length=24),
            nullable=False,
            server_default="completa",
        ),
    )
    op.add_column(
        "set_log",
        sa.Column("parciais_extra", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "exercise",
        sa.Column(
            "secondary_muscles",
            sa.String(length=200),
            nullable=False,
            server_default="",
        ),
    )


def downgrade() -> None:
    # Ordem inversa da criacao. A exclusao e destrutiva por natureza: volta
    # ao schema anterior e o dado dessas colunas se perde, o que e o
    # comportamento correto de um downgrade.
    op.drop_column("exercise", "secondary_muscles")
    op.drop_column("set_log", "parciais_extra")
    op.drop_column("set_log", "rom_tipo")
    op.drop_column("set_log", "rir")
