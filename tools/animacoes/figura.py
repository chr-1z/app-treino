"""Gerador de animações de execução de exercício.

POR QUE ISTO EXISTE: os GIFs de demonstração que circulam na internet são
material protegido. O mecanismo do app está pronto dos dois lados, mas sem
arquivo nenhum a tela de execução fica vazia desde sempre. Um esquema
desenhado aqui é original, pesa poucos KB e responde à pergunta que importa
no aparelho: QUAL É O MOVIMENTO — que articulação dobra, em que ordem, até
onde.

O que ele não é: não substitui ver um vídeo de execução. É um lembrete de
padrão, não uma aula de técnica.

COMO FUNCIONA: um boneco articulado em vista lateral, com cinemática direta
a partir do quadril. Cada exercício é um par de posturas (início e fim) e a
animação interpola entre as duas com suavização, indo e voltando.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import cairocffi as cairo

# Cores do tema do app (src/tema.ts).
FUNDO = (0x0E / 255, 0x0F / 255, 0x0D / 255)
CORPO = (0x8A / 255, 0x8F / 255, 0x88 / 255)
ACENTO = (0xD7 / 255, 0xF2 / 255, 0x4A / 255)
EQUIP = (0x3A / 255, 0x3E / 255, 0x38 / 255)

LARGURA = ALTURA = 320


@dataclass(frozen=True)
class Postura:
    """Ângulos em graus. 0° aponta para a direita; sentido anti-horário.

    `tronco` é absoluto (em relação ao chão). Os demais são relativos ao
    segmento anterior, que é como articulação funciona de verdade: dobrar o
    cotovelo não depende de onde o ombro está apontando.
    """

    tronco: float = 90.0
    quadril: float = -90.0  # coxa, absoluto
    joelho: float = 0.0  # relativo à coxa
    tornozelo: float = 0.0  # relativo à canela
    ombro: float = -180.0  # braço, relativo ao tronco (-180 = pendendo)
    cotovelo: float = 0.0  # relativo ao braço
    # Deslocamento do quadril, em pixels, para agachar/deitar sem o boneco
    # sair do quadro.
    dx: float = 0.0
    dy: float = 0.0


# Comprimento dos segmentos, em pixels.
TORSO, PESCOCO, CABECA = 70, 14, 15
BRACO, ANTEBRACO = 44, 40
COXA, CANELA, PE = 50, 50, 20


def _ponta(x: float, y: float, graus: float, comprimento: float) -> tuple[float, float]:
    r = math.radians(graus)
    # y cresce para baixo no cairo, por isso o sinal invertido.
    return x + comprimento * math.cos(r), y - comprimento * math.sin(r)


def esqueleto(p: Postura) -> dict[str, tuple[float, float]]:
    """Posição de cada junta, a partir do quadril."""
    quadril = (LARGURA / 2 + p.dx, ALTURA * 0.58 + p.dy)

    ombro = _ponta(*quadril, p.tronco, TORSO)
    pescoco = _ponta(*ombro, p.tronco, PESCOCO)

    ang_braco = p.tronco + p.ombro
    cotovelo = _ponta(*ombro, ang_braco, BRACO)
    punho = _ponta(*cotovelo, ang_braco + p.cotovelo, ANTEBRACO)

    joelho = _ponta(*quadril, p.quadril, COXA)
    ang_canela = p.quadril + p.joelho
    tornozelo = _ponta(*joelho, ang_canela, CANELA)
    dedos = _ponta(*tornozelo, ang_canela + p.tornozelo + 90, PE)

    return {
        "quadril": quadril,
        "ombro": ombro,
        "pescoco": pescoco,
        "cotovelo": cotovelo,
        "punho": punho,
        "joelho": joelho,
        "tornozelo": tornozelo,
        "dedos": dedos,
    }


CHAO = ALTURA * 0.58 + COXA + CANELA + 10


def aterrar(p: Postura) -> Postura:
    """Desce ou sobe o quadril até o tornozelo encostar no chão.

    Sem isto, toda postura agachada precisaria de um `dy` calculado à mão, e
    errar por poucos pixels faz o boneco flutuar ou afundar no chão — o que
    some com a referência de altura e estraga a leitura do movimento.
    """
    j = esqueleto(p)
    return replace(p, dy=p.dy + (CHAO - j["tornozelo"][1]))


def _linha(ctx, a, b, largura: float, cor) -> None:
    ctx.set_source_rgb(*cor)
    ctx.set_line_width(largura)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(*a)
    ctx.line_to(*b)
    ctx.stroke()


def desenhar(ctx, p: Postura, destaque: tuple[str, ...], equipamento) -> None:
    j = esqueleto(p)

    ctx.set_source_rgb(*FUNDO)
    ctx.paint()

    # Chão: referência de altura, senão o movimento parece flutuar.
    ctx.set_source_rgb(*EQUIP)
    ctx.set_line_width(2)
    ctx.move_to(24, CHAO)
    ctx.line_to(LARGURA - 24, CHAO)
    ctx.stroke()

    if equipamento:
        equipamento(ctx, j)

    def cor(nome: str):
        return ACENTO if nome in destaque else CORPO

    _linha(ctx, j["quadril"], j["joelho"], 9, cor("coxa"))
    _linha(ctx, j["joelho"], j["tornozelo"], 8, cor("canela"))
    _linha(ctx, j["tornozelo"], j["dedos"], 6, cor("pe"))
    _linha(ctx, j["quadril"], j["ombro"], 12, cor("tronco"))
    _linha(ctx, j["ombro"], j["cotovelo"], 8, cor("braco"))
    _linha(ctx, j["cotovelo"], j["punho"], 7, cor("antebraco"))

    cx, cy = _ponta(*j["pescoco"], p.tronco, CABECA * 0.4)
    ctx.set_source_rgb(*cor("cabeca"))
    ctx.arc(cx, cy, CABECA, 0, 2 * math.pi)
    ctx.fill()


def _suave(t: float) -> float:
    """Aceleração e frenagem nas pontas: movimento linear parece robô."""
    return t * t * (3 - 2 * t)


def interpolar(a: Postura, b: Postura, t: float) -> Postura:
    t = _suave(t)
    campos = {}
    for campo in a.__dataclass_fields__:
        va = getattr(a, campo)
        vb = getattr(b, campo)
        campos[campo] = va + (vb - va) * t
    return replace(a, **campos)


def gerar(caminho: str, inicio: Postura, fim: Postura, destaque, equipamento=None,
          quadros: int = 14, ms: int = 70) -> None:
    """Grava o GIF indo e voltando, em laço."""
    from PIL import Image

    imagens = []
    # Ida e volta: o movimento de musculação tem fase concêntrica e
    # excêntrica, e mostrar só a ida faz o boneco "teletransportar".
    ts = [i / (quadros - 1) for i in range(quadros)]
    for t in ts + ts[-2:0:-1]:
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, LARGURA, ALTURA)
        ctx = cairo.Context(surf)
        desenhar(ctx, interpolar(inicio, fim, t), destaque, equipamento)
        dados = bytes(surf.get_data())
        img = Image.frombuffer("RGBA", (LARGURA, ALTURA), dados, "raw", "BGRA", 0, 1)
        imagens.append(img.convert("RGB").quantize(colors=32))

    imagens[0].save(
        caminho,
        save_all=True,
        append_images=imagens[1:],
        duration=ms,
        loop=0,
        disposal=2,
    )
