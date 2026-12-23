"""Schemas Pydantic v2 das respostas de /v1/stats.

Só respostas: as rotas de estatística não recebem corpo, apenas query params.
Ter o schema declarado dá duas coisas de graça — o /docs mostra o formato
exato para quem for escrever a tela, e o FastAPI corta qualquer campo que
tenha vazado da entidade do banco (um `password_hash` nunca sai por aqui).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class PontoSerie(BaseModel):
    """Um ponto do gráfico. É só isto que o Chart/Compose precisa por ponto."""

    model_config = ConfigDict(from_attributes=True)

    dia: date
    valor: float


class RecordeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    record_type: str = Field(description="max_weight | max_reps | estimated_1rm | max_volume")
    value: float
    reps: int | None = None
    achieved_at: datetime


class RecordesDoExercicioOut(BaseModel):
    """Recordes agrupados por exercício.

    Agrupado porque a tela mostra um cartão por exercício; devolver uma lista
    plana obrigaria o app a reagrupar.
    """

    exercise_id: uuid.UUID
    exercise_name: str
    muscle_group: str = ""
    records: list[RecordeOut] = Field(default_factory=list)


class RecordesOut(BaseModel):
    exercises: list[RecordesDoExercicioOut] = Field(default_factory=list)


class ProgressOut(BaseModel):
    """Evolução de carga de um exercício dentro da janela escolhida."""

    exercise_id: uuid.UUID
    exercise_name: str
    days: int
    unidade: str = "kg"
    # Melhor peso do dia: é o número que o usuário reconhece ("subi para 80").
    peso_maximo: list[PontoSerie] = Field(default_factory=list)
    # Mesma série na escala comparável entre faixas de repetição.
    estimated_1rm: list[PontoSerie] = Field(default_factory=list)
    # Carga total levantada no dia.
    volume_total: list[PontoSerie] = Field(default_factory=list)


class BodyWeightOut(BaseModel):
    """Peso corporal cru e suavizado.

    Os dois vêm juntos de propósito: o gráfico desenha a média como linha e o
    cru como pontinhos, para o usuário ver que a tendência não escondeu dado.
    """

    days: int
    unidade: str = "kg"
    bruto: list[PontoSerie] = Field(default_factory=list)
    media_movel_7d: list[PontoSerie] = Field(default_factory=list)
    variacao_kg: float | None = Field(
        default=None,
        description="Diferença entre o primeiro e o último ponto da média móvel.",
    )


class HealthMetricsOut(BaseModel):
    """Dados vindos do relógio via Health Connect."""

    metric_type: str
    days: int
    unidade: str = ""
    pontos: list[PontoSerie] = Field(default_factory=list)
    media: float | None = None
    total: float | None = None


class VolumeGrupoOut(BaseModel):
    """Volume semanal de um grupo muscular, direto e indireto separados."""

    grupo: str
    # Rótulo acentuado para a tela. Campo separado porque `grupo` é a chave
    # canônica sem acento e precisa continuar sendo — é por ela que a web e
    # o app casam o grupo com o alvo.
    grupo_rotulo: str
    series_diretas: float
    series_indiretas: float
    series_efetivas: float
    alvo_min: int
    alvo_max: int
    # "dentro_do_alvo", "acima_do_alvo", "abaixo_do_alvo",
    # "abaixo_da_dose_minima" ou "acima_do_teto".
    situacao: str
    exercicios: list[str]


class VolumeSemanalOut(BaseModel):
    """Resposta de /v1/stats/weekly-volume."""

    dias: int
    inicio: date
    fim: date
    total_series: float
    grupos: list[VolumeGrupoOut]


class AlternativaOut(BaseModel):
    nome: str
    motivo: str


class ExercicioPlanoOut(BaseModel):
    """Um slot do plano: o exercício padrão mais o que pode ocupar o lugar dele.

    `slug` identifica o SLOT, não o exercício. É ele que a escolha do dono
    referencia, por isso vai no corpo mesmo sendo dado interno: sem ele a
    troca não tem onde se ancorar.
    """

    slug: str
    grupo: str
    # Rótulo acentuado. Nasce com default porque campo novo OBRIGATÓRIO foi
    # exatamente o que quebrou a tela do plano no app hoje: a guarda do
    # cliente recusava a resposta inteira de uma API mais antiga.
    grupo_rotulo: str = ""
    exercicio: str
    series: int
    rep_min: int
    rep_max: int
    observacao: str
    alternativas: list[AlternativaOut]


class DiaPlanoOut(BaseModel):
    numero: int
    nome: str
    tipo: str
    total_series: int
    exercicios: list[ExercicioPlanoOut]


class PlanoOut(BaseModel):
    """A divisão de referência mais a conferência do volume que ela produz."""

    dias: list[DiaPlanoOut]
    total_series: int
    conferencia: list[VolumeGrupoOut]
