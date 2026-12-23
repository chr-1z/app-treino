"""A divisão de 7 dias que o levantamento de evidência propôs.

É a Divisão A do relatório: upper/lower alternado com dois dias leves e um
full-body curto. Fica em código, e não num documento solto, porque é a única
forma de o app conferir o volume planejado contra a faixa recomendada — e foi
justamente essa conferência que pegou o estouro de ombro no relatório
original.

NÃO é prescrição. É o plano de referência contra o qual o treino realizado é
comparado; o dono muda o que quiser, e a tela mostra a diferença.

Escolhas que o relatório justifica e que explicam o que parece estranho:
- Dia leve existe para panturrilha e antebraço terem conteúdo próprio. No fim
  de uma sessão grande, são os dois primeiros a serem cortados.
- Flexora SENTADA, não deitada: quadril flexionado alonga os três feixes
  biarticulares, e a sentada produziu cerca de o dobro de crescimento neles.
- Tríceps overhead como principal: a cabeça longa cruza o ombro e só é
  alongada com o braço acima da cabeça.
- Barra hexagonal no stiff/terra: momento lombar menor, o que importa com
  tronco longo.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.volume import SerieParaVolume, VolumeDoGrupo, calcular_volume, sugerir_secundarios


@dataclass(frozen=True)
class ExercicioPlanejado:
    grupo: str
    exercicio: str
    series: int
    rep_min: int
    rep_max: int
    observacao: str


@dataclass(frozen=True)
class DiaPlanejado:
    numero: int
    nome: str
    tipo: str  # "pesado" ou "leve"
    exercicios: tuple[ExercicioPlanejado, ...]

    @property
    def total_series(self) -> int:
        return sum(e.series for e in self.exercicios)


def _e(
    grupo: str, exercicio: str, series: int, rmin: int, rmax: int, obs: str = ""
) -> ExercicioPlanejado:
    return ExercicioPlanejado(grupo, exercicio, series, rmin, rmax, obs)


DIVISAO_A: tuple[DiaPlanejado, ...] = (
    DiaPlanejado(
        1,
        "Upper A — ênfase empurrar",
        "pesado",
        (
            _e(
                "peito",
                "Supino inclinado com halteres",
                4,
                6,
                10,
                "Halter em vez de barra: amplitude livre para braço longo.",
            ),
            _e(
                "peito",
                "Crucifixo em cabo (polia média)",
                3,
                12,
                16,
                "Cabo mantém tensão no alongamento; não forçar a abertura.",
            ),
            _e(
                "ombro",
                "Elevação lateral em cabo",
                2,
                12,
                16,
                "Polia baixa atrás do corpo: o torque começa onde o halter tem zero.",
            ),
            _e(
                "triceps",
                "Extensão overhead em cabo",
                3,
                10,
                14,
                "Cotovelo apontado para cima: é o que alonga a cabeça longa.",
            ),
            _e(
                "costas",
                "Remada com apoio no peito",
                3,
                8,
                12,
                "O apoio tira a lombar da equação — relevante com tronco longo.",
            ),
        ),
    ),
    DiaPlanejado(
        2,
        "Lower A — ênfase quadríceps",
        "pesado",
        (
            _e(
                "quadriceps",
                "Hack squat ou agachamento frontal",
                4,
                5,
                8,
                "Tronco vertical. Frontal antes de barra baixa.",
            ),
            _e(
                "quadriceps",
                "Leg press",
                3,
                10,
                14,
                "Parar antes de a lombar sair do encosto, mesmo que o curso permita.",
            ),
            _e(
                "posterior",
                "Flexora sentada",
                3,
                10,
                14,
                "Sentada, não deitada: alonga os três feixes biarticulares.",
            ),
            _e(
                "gluteo",
                "Hip thrust ou extensão de quadril 45°",
                2,
                10,
                15,
                "Pausa de 1 s no topo, sem hiperextensão lombar.",
            ),
            _e(
                "panturrilha",
                "Panturrilha em pé",
                3,
                12,
                20,
                "Descer até o fim, pausa de 1–2 s, sem quicar no tendão.",
            ),
        ),
    ),
    DiaPlanejado(
        3,
        "Leve 1 — panturrilha, antebraço e ombro posterior",
        "leve",
        (
            _e(
                "panturrilha",
                "Panturrilha em pé",
                4,
                12,
                20,
                "Última série: 4–6 parciais na porção alongada após a falha.",
            ),
            _e(
                "panturrilha",
                "Panturrilha sentada",
                3,
                15,
                20,
                "Joelho flexionado é sóleo: outro músculo, não repetição.",
            ),
            _e(
                "antebraco",
                "Flexão de punho com barra",
                3,
                15,
                20,
                "Deixar a barra rolar até os dedos e fechar.",
            ),
            _e(
                "antebraco",
                "Extensão de punho",
                3,
                15,
                20,
                "Carga baixa. É o trabalho que nenhum outro exercício cobre.",
            ),
            _e(
                "ombro",
                "Crucifixo invertido em cabo",
                3,
                15,
                20,
                "Puxar com o cotovelo, não com a mão.",
            ),
        ),
    ),
    DiaPlanejado(
        4,
        "Upper B — ênfase puxar",
        "pesado",
        (
            _e(
                "costas",
                "Puxada alta",
                4,
                8,
                12,
                "Começar com o ombro em flexão completa; não encurtar o início.",
            ),
            _e(
                "costas",
                "Remada com halter unilateral",
                3,
                8,
                12,
                "Unilateral resolve banco curto e alavanca longa.",
            ),
            _e(
                "peito",
                "Pressão reta em máquina",
                3,
                8,
                12,
                "Pegada abaixo de 1,5× a largura dos ombros.",
            ),
            _e(
                "ombro",
                "Elevação lateral em máquina",
                2,
                12,
                16,
                "Varia o perfil de resistência em relação ao cabo.",
            ),
            _e(
                "biceps",
                "Rosca inclinada",
                3,
                10,
                14,
                "Banco a ~60°; descer até a extensão completa do cotovelo.",
            ),
            _e(
                "triceps", "Pushdown em cabo", 2, 12, 16, "Complementa o overhead, não o substitui."
            ),
        ),
    ),
    DiaPlanejado(
        5,
        "Lower B — ênfase posterior e glúteo",
        "pesado",
        (
            _e(
                "posterior",
                "Stiff com barra hexagonal",
                4,
                6,
                10,
                "Hex bar reduz o momento lombar; parar com o tronco controlado.",
            ),
            _e("posterior", "Flexora sentada", 3, 12, 16, "Segunda exposição semanal."),
            _e(
                "gluteo",
                "Hip thrust",
                3,
                8,
                12,
                "Carrega o glúteo encurtado; complementa o agachamento.",
            ),
            _e("quadriceps", "Agachamento búlgaro", 2, 10, 14, "Unilateral: menos carga lombar."),
            _e(
                "quadriceps",
                "Cadeira extensora",
                3,
                12,
                16,
                "Ajustar o eixo ao joelho; aceitar amplitude menor se não couber.",
            ),
            _e(
                "panturrilha",
                "Panturrilha no leg press",
                3,
                12,
                20,
                "Joelho quase estendido, amplitude completa.",
            ),
        ),
    ),
    DiaPlanejado(
        6,
        "Leve 2 — panturrilha, antebraço e braços",
        "leve",
        (
            _e("panturrilha", "Panturrilha sentada", 3, 15, 20, "Segunda exposição do sóleo."),
            _e("antebraco", "Flexão de punho", 2, 15, 20, ""),
            _e("antebraco", "Rosca inversa", 2, 12, 16, "Pega extensores e braquiorradial."),
            _e(
                "biceps",
                "Rosca em cabo ou martelo",
                3,
                12,
                16,
                "Carga moderada: dia leve não é dia de recorde.",
            ),
            _e("triceps", "Extensão overhead", 2, 12, 16, ""),
        ),
    ),
    DiaPlanejado(
        7,
        "Full-body curto",
        "leve",
        (
            _e("costas", "Puxada ou remada (alternar)", 3, 10, 14, ""),
            _e("peito", "Crucifixo ou pressão em máquina", 2, 12, 16, ""),
            _e(
                "quadriceps",
                "Agachamento, carga moderada",
                2,
                10,
                14,
                "Terceira exposição: técnica, não carga máxima.",
            ),
            _e("posterior", "Flexora sentada", 2, 12, 16, ""),
            _e(
                "ombro",
                "Pressão de ombro em máquina",
                2,
                10,
                14,
                "Única pressão vertical da semana.",
            ),
            _e("biceps", "Rosca", 2, 12, 16, ""),
            _e("triceps", "Extensão em cabo", 2, 12, 16, ""),
        ),
    ),
)


def series_planejadas_por_grupo(
    dias: tuple[DiaPlanejado, ...] = DIVISAO_A,
) -> dict[str, int]:
    """Séries DIRETAS por grupo na semana, somadas do plano.

    É esta soma que se confere contra a faixa recomendada. No relatório
    original, foi ela que mostrou o ombro estourando — e o ajuste veio daí,
    não de impressão.
    """
    total: dict[str, int] = {}
    for dia in dias:
        for ex in dia.exercicios:
            total[ex.grupo] = total.get(ex.grupo, 0) + ex.series
    return dict(sorted(total.items(), key=lambda item: item[1], reverse=True))


def volume_efetivo_planejado(
    dias: tuple[DiaPlanejado, ...] = DIVISAO_A,
) -> list[VolumeDoGrupo]:
    """O volume do plano pela MESMA conta que a tela aplica ao treino real.

    Conferir só o volume direto engana: no plano, glúteo tem 5 séries
    dirigidas a ele e ombro tem 9, os dois abaixo da faixa. Mas o glúteo
    recebe das 14 séries de agachamento e das 4 de stiff, e o ombro recebe
    das pressões. Pela conta direta o plano parece furado; pela efetiva, não.

    Usar a mesma função dos dois lados é o que impede o plano e o
    acompanhamento de divergirem — a divergência entre duas camadas que
    deveriam concordar já custou tempo neste projeto mais de uma vez.
    """
    series = [
        SerieParaVolume(
            exercicio=ex.exercicio,
            grupo_primario=ex.grupo,
            secundarios=sugerir_secundarios(ex.exercicio),
            is_warmup=False,
        )
        for dia in dias
        for ex in dia.exercicios
        for _ in range(ex.series)
    ]
    return calcular_volume(series)
