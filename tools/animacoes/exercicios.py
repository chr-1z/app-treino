"""Padrões de movimento, um por arquivo de animação.

Cada entrada é um par de posturas — início e fim da repetição — mais as
partes que acendem na cor de destaque. O destaque marca o que TRABALHA, não
o que se move: na panturrilha o corpo inteiro sobe, mas quem trabalha é o
tornozelo.

Um padrão serve a vários exercícios do catálogo. Supino reto, inclinado e
na máquina compartilham o mesmo desenho: o que muda entre eles é a carga e
o ângulo do banco, não o movimento das articulações.
"""

from __future__ import annotations

import math

import cairocffi as cairo

from figura import ACENTO, EQUIP, Postura, aterrar, esqueleto

# ------------------------------------------------------------------ equipamento


def _barra(ctx, centro, raio=26):
    x, y = centro
    ctx.set_source_rgb(*EQUIP)
    ctx.set_line_width(5)
    ctx.move_to(x - 34, y)
    ctx.line_to(x + 34, y)
    ctx.stroke()
    for lado in (-1, 1):
        ctx.arc(x + lado * 30, y, 9, 0, 2 * math.pi)
        ctx.fill()


def barra_nas_maos(ctx, j):
    _barra(ctx, j["punho"])


def halter_na_mao(ctx, j):
    x, y = j["punho"]
    ctx.set_source_rgb(*EQUIP)
    ctx.set_line_width(5)
    ctx.move_to(x, y - 11)
    ctx.line_to(x, y + 11)
    ctx.stroke()


def cabo_de_cima(ctx, j):
    """Polia alta: o cabo sai do topo do quadro até a mão."""
    x, y = j["punho"]
    ctx.set_source_rgb(*EQUIP)
    ctx.set_line_width(2)
    ctx.move_to(x, 16)
    ctx.line_to(x, y)
    ctx.stroke()
    ctx.set_line_width(5)
    ctx.move_to(x - 22, y)
    ctx.line_to(x + 22, y)
    ctx.stroke()


def cabo_de_baixo(ctx, j):
    from figura import CHAO

    x, y = j["punho"]
    ctx.set_source_rgb(*EQUIP)
    ctx.set_line_width(2)
    ctx.move_to(x, CHAO - 4)
    ctx.line_to(x, y)
    ctx.stroke()


def banco(ctx, j):
    """Banco horizontal sob o tronco, para os exercícios deitados."""
    qx, qy = j["quadril"]
    ox, oy = j["ombro"]
    ctx.set_source_rgb(*EQUIP)
    ctx.set_line_width(7)
    ctx.move_to(min(qx, ox) - 24, (qy + oy) / 2 + 12)
    ctx.line_to(max(qx, ox) + 24, (qy + oy) / 2 + 12)
    ctx.stroke()


def banco_e_barra(ctx, j):
    banco(ctx, j)
    _barra(ctx, j["punho"])


def plataforma(ctx, j):
    """Encosto do leg press: uma placa onde os pés empurram."""
    x, y = j["dedos"]
    ctx.set_source_rgb(*EQUIP)
    ctx.set_line_width(7)
    ctx.move_to(x - 6, y - 30)
    ctx.line_to(x + 6, y + 26)
    ctx.stroke()


# --------------------------------------------------------------------- padrões
# Cada valor: (postura inicial, postura final, partes em destaque, equipamento)

PADROES: dict[str, tuple] = {
    # ---- joelho e quadril ----
    "agachamento": (
        aterrar(Postura(tronco=88, quadril=-90, joelho=0, ombro=-170, cotovelo=-30)),
        # Paralelo: coxa na horizontal (quadril ~0) e flexão de joelho de
        # ~100°, dentro da faixa de 90–120° que a literatura usa para
        # agachamento completo. Tronco a 55°, dentro dos 45–90° descritos.
        aterrar(Postura(tronco=55, quadril=-2, joelho=-100, tornozelo=20,
                        ombro=-140, cotovelo=-30)),
        ("coxa", "canela"),
        None,
    ),
    "leg_press": (
        # Recostado a ~40°, pernas empurrando para cima e à frente. A coxa
        # aponta para CIMA (ângulo positivo): é isso que separa o leg press
        # de um agachamento visto de lado.
        Postura(tronco=-140, quadril=42, joelho=-8, tornozelo=-70,
                ombro=150, cotovelo=40, dy=24),
        Postura(tronco=-140, quadril=74, joelho=-96, tornozelo=-70,
                ombro=150, cotovelo=40, dy=24),
        ("coxa", "canela"),
        plataforma,
    ),
    "cadeira_extensora": (
        # Sentado: coxa fixa à frente, só o joelho estende.
        Postura(tronco=86, quadril=-2, joelho=-92, tornozelo=10, ombro=-170, dy=-10),
        Postura(tronco=86, quadril=-2, joelho=-8, tornozelo=6, ombro=-170, dy=-10),
        ("canela",),
        None,
    ),
    "mesa_flexora": (
        # Deitado de bruços: só o joelho dobra.
        Postura(tronco=4, quadril=4, joelho=-6, ombro=-160, cotovelo=-30, dy=20),
        Postura(tronco=4, quadril=4, joelho=-108, ombro=-160, cotovelo=-30, dy=20),
        ("canela",),
        banco,
    ),
    "stiff": (
        # Dobradiça de quadril: joelho quase travado, tronco desce.
        # O joelho fica em ~15° de flexão do começo ao fim: é isso, e não a
        # profundidade, que separa a dobradiça de quadril do agachamento.
        # Quem se move é o quadril, até ~80° de flexão, com o tronco
        # chegando perto da horizontal.
        aterrar(Postura(tronco=88, quadril=-90, joelho=-15, ombro=-182, cotovelo=-4)),
        aterrar(Postura(tronco=14, quadril=-96, joelho=-15, ombro=-192, cotovelo=-4)),
        ("tronco", "coxa"),
        barra_nas_maos,
    ),
    "hip_thrust": (
        # Ombros apoiados no banco, pés no chão, quadril sobe e desce. O
        # joelho fica parado; quem se move é o quadril.
        Postura(tronco=168, quadril=-34, joelho=-112, tornozelo=42,
                ombro=-150, cotovelo=-30, dy=26),
        Postura(tronco=186, quadril=2, joelho=-150, tornozelo=42,
                ombro=-168, cotovelo=-30, dy=-10),
        ("tronco", "coxa"),
        banco,
    ),
    "panturrilha": (
        aterrar(Postura(tronco=90, quadril=-90, joelho=-2, tornozelo=-16,
                        ombro=-180, cotovelo=-4)),
        aterrar(Postura(tronco=90, quadril=-90, joelho=-2, tornozelo=34,
                        ombro=-180, cotovelo=-4)),
        ("pe", "canela"),
        None,
    ),
    # ---- empurrar ----
    "supino": (
        # Deitado de costas: braço estendido para cima, desce ao peito.
        Postura(tronco=-2, quadril=-2, joelho=-96, tornozelo=14, ombro=94,
                cotovelo=-4, dy=26),
        Postura(tronco=-2, quadril=-2, joelho=-96, tornozelo=14, ombro=52,
                cotovelo=-96, dy=26),
        ("braco", "antebraco"),
        banco_e_barra,
    ),
    "crucifixo": (
        # Mesma posição do supino, mas o cotovelo fica quase fixo e o braço
        # abre pelo ombro: é o que separa um do outro.
        Postura(tronco=-2, quadril=-2, joelho=-96, tornozelo=14, ombro=92,
                cotovelo=-22, dy=26),
        Postura(tronco=-2, quadril=-2, joelho=-96, tornozelo=14, ombro=10,
                cotovelo=-26, dy=26),
        ("braco",),
        banco,
    ),
    "desenvolvimento": (
        aterrar(Postura(tronco=90, quadril=-90, ombro=-128, cotovelo=-110)),
        aterrar(Postura(tronco=90, quadril=-90, ombro=-8, cotovelo=-6)),
        ("braco", "antebraco"),
        barra_nas_maos,
    ),
    "elevacao_lateral": (
        # Vista lateral: o braço sobe pouco à frente; o cotovelo mal muda.
        aterrar(Postura(tronco=90, quadril=-90, ombro=-176, cotovelo=-12)),
        # Para na horizontal: o deltoide governa a abdução de 15° a 90°, e
        # acima disso quem trabalha é a rotação da escápula. Subir mais na
        # animação ensinaria o movimento errado.
        aterrar(Postura(tronco=90, quadril=-90, ombro=-90, cotovelo=-14)),
        ("braco",),
        halter_na_mao,
    ),
    "triceps_pushdown": (
        aterrar(Postura(tronco=86, quadril=-90, ombro=-170, cotovelo=96)),
        aterrar(Postura(tronco=86, quadril=-90, ombro=-172, cotovelo=6)),
        ("antebraco",),
        cabo_de_cima,
    ),
    "triceps_overhead": (
        aterrar(Postura(tronco=88, quadril=-90, ombro=-14, cotovelo=-130)),
        aterrar(Postura(tronco=88, quadril=-90, ombro=-10, cotovelo=-8)),
        ("antebraco",),
        halter_na_mao,
    ),
    # ---- puxar ----
    "puxada_alta": (
        # Sentado: braços acima, descem até a linha do ombro.
        Postura(tronco=84, quadril=-4, joelho=-92, tornozelo=8, ombro=-14,
                cotovelo=-6, dy=-10),
        Postura(tronco=78, quadril=-4, joelho=-92, tornozelo=8, ombro=-104,
                cotovelo=-82, dy=-10),
        ("tronco", "braco"),
        cabo_de_cima,
    ),
    "remada": (
        # Tronco inclinado, cotovelo puxa para trás.
        aterrar(Postura(tronco=36, quadril=-96, joelho=-16, ombro=-124, cotovelo=8)),
        aterrar(Postura(tronco=36, quadril=-96, joelho=-16, ombro=-176, cotovelo=96)),
        ("tronco", "braco", "antebraco"),
        barra_nas_maos,
    ),
    "rosca": (
        aterrar(Postura(tronco=90, quadril=-90, ombro=-178, cotovelo=6)),
        aterrar(Postura(tronco=90, quadril=-90, ombro=-170, cotovelo=126)),
        ("antebraco",),
        barra_nas_maos,
    ),
    "crucifixo_invertido": (
        # Tronco à frente, braços abrem para trás pelo ombro.
        aterrar(Postura(tronco=28, quadril=-96, joelho=-14, ombro=-118, cotovelo=-22)),
        aterrar(Postura(tronco=28, quadril=-96, joelho=-14, ombro=-186, cotovelo=-24)),
        ("braco",),
        halter_na_mao,
    ),
    "flexao_punho": (
        # Antebraço apoiado, só o punho fecha. Movimento curto de propósito.
        Postura(tronco=86, quadril=-2, joelho=-92, tornozelo=8, ombro=-150,
                cotovelo=58, dy=-10),
        Postura(tronco=86, quadril=-2, joelho=-92, tornozelo=8, ombro=-150,
                cotovelo=86, dy=-10),
        ("antebraco",),
        halter_na_mao,
    ),
}
