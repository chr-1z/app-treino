"""Rotas de estatística: recordes e as séries dos gráficos.

Tudo aqui é somente leitura e sempre filtrado por `user_id`. O filtro não é
opcional nem "por garantia": sem ele, qualquer usuário autenticado leria o
histórico de treino de outro só trocando um UUID na URL.

As contas em si não ficam neste arquivo — ficam em app/domain. O router
apenas consulta o banco, chama o domínio e monta a resposta.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import false, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain.alternativas import alternativas_do_slot, slug_do_slot
from app.domain.metrics import (
    PERIODOS_PERMITIDOS,
    TIPOS_DE_METRICA,
    estimated_1rm,
    moving_average,
    series_por_periodo,
    volume,
)
from app.domain.plano import DIVISAO_A, volume_efetivo_planejado
from app.domain.records import detectar_prs
from app.domain.volume import SerieParaVolume, calcular_volume, nome_exibido
from app.models.entities import BodyWeight, Exercise, HealthMetric, SetLog, UserAccount
from app.schemas.stats import (
    AlternativaOut,
    BodyWeightOut,
    DiaPlanoOut,
    ExercicioPlanoOut,
    HealthMetricsOut,
    PlanoOut,
    PontoSerie,
    ProgressOut,
    RecordeOut,
    RecordesDoExercicioOut,
    RecordesOut,
    VolumeGrupoOut,
    VolumeSemanalOut,
)
from app.security import get_current_user


@dataclass(frozen=True)
class SerieParaPR:
    """O mínimo que `detectar_prs` lê de uma série.

    Existe para a consulta de recordes trazer colunas em vez de objetos
    mapeados: o histórico de recorde não tem recorte de tempo por natureza, e
    carregar SetLog inteiro de uma tabela que só cresce é o que pesa em
    0,1 vCPU. Satisfaz o Protocol `SerieLike`.
    """

    weight_kg: Decimal
    reps: int
    is_warmup: bool
    performed_at: datetime


router = APIRouter(prefix="/v1/stats", tags=["stats"])

# Unidade exibida por tipo de métrica do relógio.
_UNIDADES = {
    "steps": "passos",
    "heart_rate": "bpm",
    "sleep_minutes": "min",
    "active_calories": "kcal",
}

# Como colapsar várias medições do mesmo dia, por tipo de métrica.
# Passos e calorias são acumulados ao longo do dia (soma); frequência cardíaca
# é a mesma grandeza medida repetidas vezes (média); sono já vem totalizado por
# noite, então o registro mais recente é o que vale.
_AGREGACAO = {
    "steps": "sum",
    "active_calories": "sum",
    "heart_rate": "mean",
    "sleep_minutes": "last",
}


def validar_days(days: int) -> int:
    """Aceita apenas as janelas que a interface oferece.

    Devolvemos 422 com a lista inteira na mensagem em vez de só "valor
    inválido": quem estiver escrevendo a tela descobre o valor certo lendo o
    erro, sem precisar abrir o código.

    Limitar o conjunto também protege o banco: `days=100000` varreria o
    histórico todo num serviço Free de 0,1 vCPU.
    """
    if days not in PERIODOS_PERMITIDOS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(f"days deve ser um de {list(PERIODOS_PERMITIDOS)}; recebido {days}."),
        )
    return days


def _hoje_utc() -> date:
    return datetime.now(UTC).date()


def _janela_inicio(days: int, hoje: date) -> datetime:
    """Instante a partir do qual a consulta busca dados.

    A janela é inclusiva nas duas pontas (15 dias = hoje + 14 anteriores), e
    começa à meia-noite UTC do primeiro dia para não cortar pela metade o
    treino mais antigo da faixa.
    """
    primeiro_dia = hoje - timedelta(days=days - 1)
    return datetime.combine(primeiro_dia, datetime.min.time(), tzinfo=UTC)


def _pontos(pares: list[tuple[date, float]]) -> list[PontoSerie]:
    return [PontoSerie(dia=d, valor=round(v, 2)) for d, v in pares]


@router.get("/records", response_model=RecordesOut, summary="Recordes por exercício")
def listar_records(
    db: Session = Depends(get_db),
    usuario: UserAccount = Depends(get_current_user),
) -> RecordesOut:
    """Recordes de todos os exercícios com histórico.

    Calculado na hora a partir dos SetLog, em vez de ler a tabela
    personal_record: assim a tela nunca mostra um recorde defasado porque um
    recálculo falhou. A tabela materializada continua existindo para o app
    offline e para o sync.
    """
    # Só as colunas que `detectar_prs` lê, e não o objeto SetLog inteiro.
    #
    # Recorde é marca de TODA a vida: pôr uma janela de tempo aqui faria um
    # PR de dois anos atrás sumir da tela, que é mudar o significado da
    # palavra, não otimizar. Então o histórico continua inteiro e o que se
    # corta é o peso de cada linha — em 0,1 vCPU e 512 MB, materializar
    # objetos mapeados de um histórico que só cresce é o que acaba doendo.
    #
    # A ordem cronológica importa: `detectar_prs` resolve empate pela série
    # MAIS ANTIGA percorrendo a lista em ordem e trocando só com `>`.
    linhas = db.execute(
        select(
            SetLog.exercise_id,
            SetLog.weight_kg,
            SetLog.reps,
            SetLog.is_warmup,
            SetLog.performed_at,
        )
        .where(SetLog.user_id == usuario.id, SetLog.deleted_at.is_(None))
        .order_by(SetLog.performed_at)
    ).all()

    por_exercicio: dict[uuid.UUID, list[SerieParaPR]] = defaultdict(list)
    for exercise_id, weight_kg, reps, is_warmup, performed_at in linhas:
        por_exercicio[exercise_id].append(SerieParaPR(weight_kg, reps, is_warmup, performed_at))

    exercicios = {
        ex.id: ex
        for ex in db.scalars(
            select(Exercise).where(
                Exercise.user_id == usuario.id,
                # `false()` e a expressao SQL; um `False` nu do Python nao e
                # aceito por where() e quebra a tipagem.
                Exercise.id.in_(por_exercicio.keys()) if por_exercicio else false(),
            )
        )
    }

    saida: list[RecordesDoExercicioOut] = []
    for exercise_id, lista in por_exercicio.items():
        exercicio = exercicios.get(exercise_id)
        if exercicio is None:
            # Série de um exercício que não é deste usuário (ou foi removido):
            # não aparece. Nunca vaze dado que o filtro por user_id rejeitou.
            continue
        detectados = detectar_prs(lista)
        if not detectados:
            continue
        saida.append(
            RecordesDoExercicioOut(
                exercise_id=exercise_id,
                exercise_name=exercicio.name,
                muscle_group=exercicio.muscle_group,
                records=[
                    RecordeOut(
                        record_type=pr.record_type,
                        value=round(pr.value, 2),
                        reps=pr.reps,
                        achieved_at=pr.achieved_at,
                    )
                    for pr in detectados
                ],
            )
        )

    saida.sort(key=lambda e: e.exercise_name.lower())
    return RecordesOut(exercises=saida)


@router.get("/progress", response_model=ProgressOut, summary="Evolução de carga")
def progresso(
    exercise_id: uuid.UUID = Query(description="Exercício a ser plotado"),
    days: int = Query(default=30, description="15, 30, 60 ou 90"),
    db: Session = Depends(get_db),
    usuario: UserAccount = Depends(get_current_user),
) -> ProgressOut:
    """Três séries diárias do exercício: peso máximo, 1RM estimado e volume.

    As três voltam juntas porque uma só não conta a história: dá para o peso
    máximo ficar parado enquanto o volume sobe (mais séries na mesma carga),
    e isso é progresso.
    """
    days = validar_days(days)

    exercicio = db.scalar(
        select(Exercise).where(
            Exercise.id == exercise_id,
            Exercise.user_id == usuario.id,
            Exercise.deleted_at.is_(None),
        )
    )
    if exercicio is None:
        # 404, e não 403: confirmar que o exercício existe mas é de outro
        # usuário já seria vazamento de informação.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exercício não encontrado.")

    hoje = _hoje_utc()
    inicio = _janela_inicio(days, hoje)

    series = list(
        db.scalars(
            select(SetLog)
            .where(
                SetLog.user_id == usuario.id,
                SetLog.exercise_id == exercise_id,
                SetLog.deleted_at.is_(None),
                SetLog.is_warmup.is_(False),  # aquecimento não entra no gráfico
                SetLog.performed_at >= inicio,
            )
            .order_by(SetLog.performed_at)
        )
    )

    pesos: list[tuple[date, float]] = []
    rms: list[tuple[date, float]] = []
    volumes: list[tuple[date, float]] = []
    for s in series:
        if float(s.weight_kg) <= 0 or s.reps <= 0:
            continue  # dado sujo do sync não derruba o gráfico
        dia = s.performed_at.astimezone(UTC).date()
        pesos.append((dia, float(s.weight_kg)))
        rms.append((dia, estimated_1rm(s.weight_kg, s.reps)))
        volumes.append((dia, volume(s.weight_kg, s.reps)))

    return ProgressOut(
        exercise_id=exercise_id,
        exercise_name=exercicio.name,
        days=days,
        peso_maximo=_pontos(series_por_periodo(pesos, days, hoje, "max")),
        estimated_1rm=_pontos(series_por_periodo(rms, days, hoje, "max")),
        volume_total=_pontos(series_por_periodo(volumes, days, hoje, "sum")),
    )


@router.get("/body-weight", response_model=BodyWeightOut, summary="Peso corporal")
def peso_corporal(
    days: int = Query(default=30, description="15, 30, 60 ou 90"),
    db: Session = Depends(get_db),
    usuario: UserAccount = Depends(get_current_user),
) -> BodyWeightOut:
    """Peso bruto e média móvel de 7 dias.

    A pesagem é noturna e oscila muito; a média de 7 dias é o que mostra
    tendência. Ver a explicação completa em app/domain/metrics.moving_average.
    """
    days = validar_days(days)
    hoje = _hoje_utc()
    inicio = _janela_inicio(days, hoje)

    medicoes = list(
        db.scalars(
            select(BodyWeight)
            .where(
                BodyWeight.user_id == usuario.id,
                BodyWeight.deleted_at.is_(None),
                BodyWeight.measured_at >= inicio,
            )
            .order_by(BodyWeight.measured_at)
        )
    )

    brutos = [(m.measured_at.astimezone(UTC).date(), float(m.weight_kg)) for m in medicoes]
    # Média do dia antes da média móvel: se o usuário se pesou duas vezes num
    # dia, isso é um ponto só, senão aquele dia pesaria o dobro na janela.
    diarios = series_por_periodo(brutos, days, hoje, "mean")
    media = moving_average(diarios, janela=7)

    variacao = round(media[-1][1] - media[0][1], 2) if len(media) >= 2 else None

    return BodyWeightOut(
        days=days,
        bruto=_pontos(diarios),
        media_movel_7d=_pontos(media),
        variacao_kg=variacao,
    )


@router.get("/health-metrics", response_model=HealthMetricsOut, summary="Dados do relógio")
def metricas_de_saude(
    metric_type: str = Query(description="steps | heart_rate | sleep_minutes | active_calories"),
    days: int = Query(default=30, description="15, 30, 60 ou 90"),
    db: Session = Depends(get_db),
    usuario: UserAccount = Depends(get_current_user),
) -> HealthMetricsOut:
    """Série diária de uma métrica vinda do Samsung Health / Health Connect."""
    days = validar_days(days)
    if metric_type not in TIPOS_DE_METRICA:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"metric_type deve ser um de {list(TIPOS_DE_METRICA)}; recebido {metric_type!r}.",
        )

    hoje = _hoje_utc()
    inicio = _janela_inicio(days, hoje)

    registros = list(
        db.scalars(
            select(HealthMetric)
            .where(
                HealthMetric.user_id == usuario.id,
                HealthMetric.metric_type == metric_type,
                HealthMetric.deleted_at.is_(None),
                HealthMetric.recorded_at >= inicio,
            )
            .order_by(HealthMetric.recorded_at)
        )
    )

    brutos = [(r.recorded_at.astimezone(UTC).date(), float(r.value)) for r in registros]
    pontos = series_por_periodo(brutos, days, hoje, _AGREGACAO[metric_type])

    valores = [v for _, v in pontos]
    unidade = next((r.unit for r in registros if r.unit), _UNIDADES[metric_type])

    return HealthMetricsOut(
        metric_type=metric_type,
        days=days,
        unidade=unidade,
        pontos=_pontos(pontos),
        media=round(sum(valores) / len(valores), 2) if valores else None,
        # Total só faz sentido para o que é acumulável: somar bpm não
        # significa nada.
        total=(round(sum(valores), 2) if valores and _AGREGACAO[metric_type] == "sum" else None),
    )


@router.get(
    "/weekly-volume",
    response_model=VolumeSemanalOut,
    summary="Séries por grupo muscular, direto e indireto",
)
def volume_semanal(
    days: int = Query(default=7, description="Janela em dias; 7 é a semana"),
    db: Session = Depends(get_db),
    usuario: UserAccount = Depends(get_current_user),
) -> VolumeSemanalOut:
    """Quantas séries cada grupo recebeu, somando o que não é dirigido a ele.

    O volume INDIRETO é o ponto. Numa divisão de 7 dias com exercício
    composto todo dia, o bíceps e o tríceps recebem muito mais do que a
    planilha mostra, e sem esta conta o excesso só aparece quando o progresso
    para em tudo ao mesmo tempo.

    A agregação final é feita em Python, não em SQL, e isso é deliberado: os
    fatores de contribuição moram num campo de texto do exercício, e
    interpretá-lo em SQL seria pior em toda dimensão. O custo é baixo porque
    a janela é de uma semana — algumas dezenas de linhas, não a tabela.
    """
    janela = max(1, min(days, 90))
    corte = datetime.now(UTC) - timedelta(days=janela)

    # Um JOIN só, com os campos que a conta precisa. Sem isto seria uma
    # consulta por série para descobrir o grupo do exercício.
    linhas = db.execute(
        select(
            Exercise.name,
            Exercise.muscle_group,
            Exercise.secondary_muscles,
            SetLog.is_warmup,
        )
        .join(Exercise, Exercise.id == SetLog.exercise_id)
        .where(
            SetLog.user_id == usuario.id,
            SetLog.deleted_at.is_(None),
            SetLog.performed_at >= corte,
        )
    ).all()

    series = [
        SerieParaVolume(
            exercicio=nome,
            grupo_primario=grupo,
            secundarios=secundarios or "",
            is_warmup=bool(aquecimento),
        )
        for nome, grupo, secundarios, aquecimento in linhas
    ]

    grupos = calcular_volume(series)
    hoje = _hoje_utc()

    return VolumeSemanalOut(
        dias=janela,
        inicio=corte.date(),
        fim=hoje,
        total_series=round(sum(g.series_diretas for g in grupos), 1),
        grupos=[
            VolumeGrupoOut(
                grupo=g.grupo,
                grupo_rotulo=nome_exibido(g.grupo),
                series_diretas=g.series_diretas,
                series_indiretas=g.series_indiretas,
                series_efetivas=g.series_efetivas,
                alvo_min=g.alvo_min,
                alvo_max=g.alvo_max,
                situacao=g.situacao,
                exercicios=sorted(g.exercicios),
            )
            for g in grupos
        ],
    )


@router.get("/plan", response_model=PlanoOut, summary="Divisão de referência de 7 dias")
def plano_de_referencia() -> PlanoOut:
    """A divisão proposta pelo levantamento de evidência, com a conferência.

    Sem autenticação de propósito: é conteúdo de referência, igual para
    qualquer um, e não toca dado de ninguém.

    A conferência usa a MESMA função que calcula o volume do treino
    realizado. Plano e acompanhamento divergirem por usarem contas
    diferentes seria a repetição de um erro que este projeto já pagou.
    """
    grupos = volume_efetivo_planejado()
    return PlanoOut(
        dias=[
            DiaPlanoOut(
                numero=d.numero,
                nome=d.nome,
                tipo=d.tipo,
                total_series=d.total_series,
                exercicios=[
                    ExercicioPlanoOut(
                        slug=slug_do_slot(d, i),
                        grupo=e.grupo,
                        grupo_rotulo=nome_exibido(e.grupo),
                        exercicio=e.exercicio,
                        series=e.series,
                        rep_min=e.rep_min,
                        rep_max=e.rep_max,
                        observacao=e.observacao,
                        alternativas=[
                            AlternativaOut(nome=a.nome, motivo=a.motivo)
                            for a in alternativas_do_slot(slug_do_slot(d, i))
                        ],
                    )
                    for i, e in enumerate(d.exercicios)
                ],
            )
            for d in DIVISAO_A
        ],
        total_series=sum(d.total_series for d in DIVISAO_A),
        conferencia=[
            VolumeGrupoOut(
                grupo=g.grupo,
                grupo_rotulo=nome_exibido(g.grupo),
                series_diretas=g.series_diretas,
                series_indiretas=g.series_indiretas,
                series_efetivas=g.series_efetivas,
                alvo_min=g.alvo_min,
                alvo_max=g.alvo_max,
                situacao=g.situacao,
                exercicios=sorted(g.exercicios),
            )
            for g in grupos
        ],
    )
