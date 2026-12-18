"""Contratos de entrada e saída do protocolo de sincronização.

Por que Pydantic aqui e não validação solta dentro da rota: o corpo de um
push vem do celular, que pode estar rodando uma versão antiga do app. Se um
campo vier com nome ou tipo errado, é muito melhor descobrir na borda (erro
422, nada aplicado) do que no meio de uma transação com meio lote escrito.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.models.entities import SYNCABLE_MODELS

# As tabelas válidas são exatamente as que o protocolo transporta. A lista
# vive em SYNCABLE_MODELS (models/entities.py) e é lida daqui, nunca copiada:
# se um dia entrar uma tabela nova lá, ela passa a ser aceita aqui sozinha,
# sem o risco de as duas listas divergirem em silêncio.
NOMES_DE_TABELA_VALIDOS: frozenset[str] = frozenset(SYNCABLE_MODELS)


class SyncOperation(BaseModel):
    """Uma única alteração que o celular quer aplicar no servidor."""

    table: str
    op: Literal["upsert", "delete"]
    # O id é gerado no celular (uuid4). É o que permite criar um treino em
    # modo avião: o registro já nasce com identidade definitiva, então quando
    # a rede volta é um upsert e não uma inserção que ganharia um id novo.
    id: str
    # Em "delete" o corpo não interessa, por isso o padrão é dicionário vazio.
    data: dict[str, Any] = Field(default_factory=dict)
    # Momento em que o celular gravou a alteração. É a metade do cliente na
    # comparação de conflito; sem ela o servidor não teria como saber se a
    # versão que chegou é mais nova ou mais velha que a que ele já tem.
    client_updated_at: datetime

    @field_validator("table")
    @classmethod
    def _tabela_precisa_existir(cls, valor: str) -> str:
        if valor not in NOMES_DE_TABELA_VALIDOS:
            validas = ", ".join(sorted(NOMES_DE_TABELA_VALIDOS))
            raise ValueError(f"tabela desconhecida: {valor!r}. Válidas: {validas}")
        return valor


class PushRequest(BaseModel):
    """O lote inteiro que o app envia quando reencontra a rede."""

    operations: list[SyncOperation] = Field(default_factory=list)
    # Sinalização de origem. O app manda "app"; o painel web manda "web".
    # Serve só para o desempate: quando os dois relógios marcam exatamente o
    # mesmo instante, quem registrou na academia (o celular) tem mais contexto.
    # Se vier ausente, tratamos como "app", porque um push sem sinalização
    # historicamente vem do celular.
    origin: Literal["app", "web"] = "app"


class RejectedOperation(BaseModel):
    """Operação que o servidor não aplicou, e o motivo em português.

    O motivo vai para a tela de diagnóstico do app: o dono precisa conseguir
    ler por que aquela série não subiu, sem abrir o log do servidor.
    """

    id: str
    table: str | None = None
    reason: str


class PushResponse(BaseModel):
    applied: int
    rejected: list[RejectedOperation] = Field(default_factory=list)
    # Cursor para o próximo pull. Vem no push para o app poder puxar logo em
    # seguida sem ter que adivinhar de onde recomeçar.
    server_cursor: datetime | None = None


class PullResponse(BaseModel):
    # Uma chave por tabela, sempre todas as chaves presentes (mesmo vazias),
    # para o app não precisar testar a existência de cada uma.
    changes: dict[str, list[dict[str, Any]]]
    # O MAIOR updated_at do lote. Nunca um offset — ver o comentário no
    # router (routers/sync.py), que explica por que offset perde linhas.
    next_cursor: datetime | None = None
    has_more: bool = False


# Limite de itens por página, com teto. O teto existe porque o Render Free
# tem 512 MB: um pull sem limite serializaria o histórico inteiro na memória.
LimiteDePagina = Annotated[int, Field(ge=1, le=2000)]
