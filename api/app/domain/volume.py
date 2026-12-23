"""Volume semanal por grupo muscular, direto e indireto.

POR QUE ISTO EXISTE: numa divisão de 7 dias com exercício composto todo dia,
o braço recebe muito mais estímulo do que a planilha mostra. Na puxada o
bíceps leva carga alta; na pressão, o tríceps. Doze séries diretas de bíceps
viram perto de vinte efetivas sem ninguém perceber — e aí o braço vira o
gargalo de recuperação de todo o resto do programa.

Este é o modo de falha específico de quem treina todos os dias, e é invisível
sem esta conta.

RESSALVA HONESTA, que o próprio levantamento de literatura registra: **não
existe método validado de contagem de volume indireto**. As meta-análises
variam entre ignorar as séries indiretas e contá-las fracionariamente, sem
padronização. Os fatores abaixo são convenção prática, não achado — servem
para tornar o problema visível, não para dar um número exato.

Alvos por grupo: metade de baixo da faixa de 10–20 séries, porque em déficit
calórico a recuperação é mais escassa.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

# Quanto uma série de um exercício conta para um músculo que não é o alvo.
# Convenção prática; ver ressalva no topo.
FATOR_PADRAO = 0.5  # usado só como sugestão no cadastro, nunca como palpite no parse

# Alvos de séries EFETIVAS por semana (direto + indireto), em déficit.
#
# A BASE IMPORTA e é fácil de errar. O levantamento declara os alvos de braço
# como "8–12 diretas MAIS 4–8 indiretas". Comparar o total efetivo contra o
# número de diretas marca o braço como estourado em qualquer programa com
# composto — falso alarme garantido, e ferramenta que grita sem motivo deixa
# de ser olhada justamente quando acerta.
#
# Por isso a tabela abaixo é toda na base EFETIVA, que é o que `situacao`
# compara. Onde o relatório deu o alvo em diretas, a faixa indireta esperada
# foi somada e o cálculo está anotado.
#
# Fonte: faixa 10–20 da meta-regressão de volume, puxada para a metade de
# baixo porque o déficit reduz a recuperação disponível.
ALVOS: dict[str, tuple[int, int]] = {
    # Grupos que quase não recebem indireto: efetivo ≈ direto.
    "peito": (12, 16),
    "costas": (12, 16),
    "quadriceps": (12, 16),
    "posterior": (10, 14),
    "panturrilha": (12, 18),
    # Glúteo recebe muito de agachamento e dobradiça de quadril; o
    # relatório conta com isso para chegar ao alvo com poucas diretas.
    "gluteo": (10, 14),
    # Ombro: 12–16 diretas somando medial e posterior, mais o que vem das
    # pressões. O relatório aceitou ~15,5 efetivas como limite superior.
    "ombro": (12, 18),
    # Braço: 8–12 diretas + 4–8 indiretas das puxadas e pressões.
    "biceps": (12, 20),
    "triceps": (12, 20),
    # Antebraço: 8–12 diretas + ~5 indiretas de pegada em puxada e terra.
    "antebraco": (10, 17),
}

# Piso abaixo do qual o estímulo é insuficiente para a maioria dos grupos.
DOSE_MINIMA = 4
# Acima disto o ganho adicional é pequeno e o custo de recuperação, alto.
TETO_SEM_EVIDENCIA = 30


@dataclass
class VolumeDoGrupo:
    grupo: str
    series_diretas: float = 0.0
    series_indiretas: float = 0.0
    alvo_min: int = 0
    alvo_max: int = 0
    exercicios: set[str] = field(default_factory=set)

    @property
    def series_efetivas(self) -> float:
        return round(self.series_diretas + self.series_indiretas, 1)

    @property
    def situacao(self) -> str:
        """Classificação para a tela. Olha o EFETIVO, não o direto.

        É a leitura que importa: o grupo pode estar dentro do alvo olhando só
        o trabalho dirigido a ele e muito acima quando se soma o indireto.
        """
        efetivas = self.series_efetivas
        if efetivas < DOSE_MINIMA:
            return "abaixo_da_dose_minima"
        if efetivas > TETO_SEM_EVIDENCIA:
            return "acima_do_teto"
        if self.alvo_max and efetivas > self.alvo_max:
            return "acima_do_alvo"
        if self.alvo_min and efetivas < self.alvo_min:
            return "abaixo_do_alvo"
        return "dentro_do_alvo"


# Sinônimos e plurais que o cadastro usa de fato.
#
# Acento e caixa não bastam: a conta de volume dividia "Ombros" (como o
# catálogo escreve) de "ombro" (como os fatores de secundário escrevem) em
# dois grupos, um com alvo e outro sem — e nenhum dos dois chegava à faixa.
# O erro não dá mensagem nenhuma: só mostra dois grupos onde há um.
SINONIMOS: dict[str, str] = {
    "ombros": "ombro",
    "deltoide": "ombro",
    "deltoides": "ombro",
    "biceps braquial": "biceps",
    "triceps braquial": "triceps",
    "peitoral": "peito",
    "peitorais": "peito",
    "dorsal": "costas",
    "dorsais": "costas",
    "latissimo": "costas",
    # "Pernas" no catálogo cobre agachamento e leg press, cujo alvo é o
    # quadríceps. Posterior e glúteo têm entradas próprias.
    "pernas": "quadriceps",
    "perna": "quadriceps",
    "quadricipes": "quadriceps",
    "quadriceps femoral": "quadriceps",
    "isquiotibiais": "posterior",
    "posterior de coxa": "posterior",
    "posteriores": "posterior",
    "gluteos": "gluteo",
    "panturrilhas": "panturrilha",
    "antebracos": "antebraco",
    "gemeos": "panturrilha",
}


# Nome de exibição por grupo canônico.
#
# A chave é sem acento DE PROPÓSITO: ela vem de `normalizar`, que tira acento
# para "Bíceps", "biceps" e "BICEPS" caírem no mesmo balde. Mas a chave
# vazava para a tela, e um painel inteiro em português mostrava "Triceps",
# "Gluteo" e "Antebraco". Separar a chave do rótulo resolve sem mexer na
# normalização, que precisa continuar sem acento.
NOMES_EXIBIDOS: dict[str, str] = {
    "biceps": "Bíceps",
    "triceps": "Tríceps",
    "gluteo": "Glúteo",
    "antebraco": "Antebraço",
    "quadriceps": "Quadríceps",
    "ombro": "Ombro",
    "peito": "Peito",
    "costas": "Costas",
    "posterior": "Posterior",
    "panturrilha": "Panturrilha",
}


def nome_exibido(grupo: str) -> str:
    """Rótulo do grupo para a tela. Grupo não cadastrado volta capitalizado."""
    return NOMES_EXIBIDOS.get(grupo, grupo.capitalize())


def normalizar(grupo: str) -> str:
    """Grupo muscular em forma canônica.

    O nome é texto livre no cadastro, então "Bíceps", "biceps" e "BICEPS"
    precisam cair no mesmo balde — senão a conta de volume se divide em
    grupos fantasma e nunca passa do alvo. Plural e sinônimo também, via
    SINONIMOS: "Ombros" e "ombro" são o mesmo músculo.
    """
    base = (
        grupo.strip()
        .lower()
        .replace("á", "a")
        .replace("â", "a")
        .replace("ã", "a")
        .replace("é", "e")
        .replace("ê", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ô", "o")
        .replace("õ", "o")
        .replace("ú", "u")
        .replace("ç", "c")
    )
    return SINONIMOS.get(base, base)


def parse_secundarios(spec: str) -> dict[str, float]:
    """Lê `"biceps:0.5;antebraco:0.5"` do cadastro do exercício.

    O separador de itens é PONTO E VÍRGULA, não vírgula, por um motivo
    concreto: num teclado brasileiro se digita `0,5`. Com vírgula separando
    itens, `ombro:0,3` virava `ombro:0` mais um pedaço solto `3`, e o fator
    sumia sem erro nenhum. Ponto e vírgula libera a vírgula para o decimal.

    Formato de texto e não tabela de ligação: são poucas dezenas de
    exercícios de um usuário só, e uma tabela nova custaria os sete passos da
    sincronização sem ganho proporcional.

    Entrada malformada é ignorada em silêncio de propósito — um erro de
    digitação no cadastro não pode derrubar a tela de volume inteira. Note
    que ignorar é diferente de adivinhar: `biceps:` sem valor é descartado,
    não tratado como 0,5, porque chutar um fator inventa volume que ninguém
    pediu.
    """
    saida: dict[str, float] = {}
    if not spec:
        return saida

    for parte in spec.split(";"):
        if ":" not in parte:
            continue
        nome, _, valor = parte.partition(":")
        grupo = normalizar(nome)
        if not grupo:
            continue
        try:
            fator = float(valor.strip().replace(",", "."))
        except ValueError:
            continue
        # Fator fora de (0, 1] é erro de digitação, não intenção.
        if 0 < fator <= 1:
            saida[grupo] = fator
    return saida


@dataclass
class SerieParaVolume:
    """O mínimo que a conta precisa de cada série."""

    exercicio: str
    grupo_primario: str
    secundarios: str
    is_warmup: bool


def calcular_volume(series: list[SerieParaVolume]) -> list[VolumeDoGrupo]:
    """Séries semanais por grupo, separando direto de indireto.

    AQUECIMENTO NÃO CONTA. Série de aquecimento entra no volume de carga
    movida, mas não é estímulo de hipertrofia — contá-la aqui inflaria o
    volume e esconderia justamente o que esta tela existe para mostrar.
    """
    por_grupo: dict[str, VolumeDoGrupo] = {}

    def balde(grupo: str) -> VolumeDoGrupo:
        if grupo not in por_grupo:
            alvo = ALVOS.get(grupo, (0, 0))
            por_grupo[grupo] = VolumeDoGrupo(grupo=grupo, alvo_min=alvo[0], alvo_max=alvo[1])
        return por_grupo[grupo]

    indiretas: dict[str, float] = defaultdict(float)

    for serie in series:
        if serie.is_warmup:
            continue

        primario = normalizar(serie.grupo_primario)
        if primario:
            alvo = balde(primario)
            alvo.series_diretas += 1
            alvo.exercicios.add(serie.exercicio)

        for grupo, fator in parse_secundarios(serie.secundarios).items():
            # Um exercício não conta como indireto para o próprio alvo.
            if grupo == primario:
                continue
            indiretas[grupo] += fator

    for grupo, total in indiretas.items():
        balde(grupo).series_indiretas = round(total, 1)

    return sorted(por_grupo.values(), key=lambda v: v.series_efetivas, reverse=True)


# Mapa de secundários sugerido para exercícios comuns, usado ao semear o
# catálogo. O dono pode sobrescrever por exercício; isto é só um ponto de
# partida melhor que vazio.
SECUNDARIOS_SUGERIDOS: dict[str, str] = {
    # A ORDEM IMPORTA: o casamento é por substring e o primeiro que casa
    # vence. Chave específica vem antes da genérica que a contém.
    #
    # "Flexão de punho" casava com "flexao" — que existe para FLEXÃO DE BRAÇO
    # — e o exercício de antebraço somava tríceps e ombro que ele não usa.
    # Inflava o indireto dos dois grupos no plano inteiro, sem erro nenhum.
    # Punho isolado não tem secundário: é por isso que vem primeiro e vazio.
    "punho": "",
    # Mesma armadilha, segunda vítima: "Panturrilha no leg press" casava com
    # "leg press" e ganhava glúteo. Panturrilha é tornozelo; o quadril nem
    # se move. Inflava o glúteo em 1,5 série/semana e o encostava no teto da
    # faixa (14 de 10–14) — a tela dizia "no limite" quando era o meio.
    "panturrilha": "",
    # Puxadas carregam o bíceps e a pegada.
    "puxada": "biceps:0.5;antebraco:0.5",
    "pulldown": "biceps:0.5;antebraco:0.5",
    "remada": "biceps:0.5;antebraco:0.5;ombro:0.3",
    "barra fixa": "biceps:0.5;antebraco:0.5",
    # Pressões carregam o tríceps; a cabeça longa fica subestimulada porque
    # o ombro não estende.
    "supino": "triceps:0.5;ombro:0.5",
    "pressao": "triceps:0.5;ombro:0.5",
    "desenvolvimento": "triceps:0.5",
    "paralela": "triceps:0.5;ombro:0.3",
    "flexao": "triceps:0.5;ombro:0.3",
    # Agachamentos: extensão de quadril parcial, sem flexão de joelho.
    "agachamento": "gluteo:0.5",
    "leg press": "gluteo:0.5",
    "hack": "gluteo:0.5",
    "afundo": "gluteo:0.5",
    "bulgaro": "gluteo:0.5",
    # Dobradiça de quadril.
    "terra": "gluteo:0.5;costas:0.5;antebraco:0.5",
    "stiff": "gluteo:0.5;costas:0.5",
    "rdl": "gluteo:0.5;costas:0.5",
}


def sugerir_secundarios(nome_exercicio: str) -> str:
    """Palpite de secundários a partir do nome, para o cadastro não nascer vazio."""
    nome = normalizar(nome_exercicio)
    for chave, spec in SECUNDARIOS_SUGERIDOS.items():
        if chave in nome:
            return spec
    return ""
