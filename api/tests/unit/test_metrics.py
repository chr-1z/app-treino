"""Testes de app/domain/metrics.py.

LEIA ESTE ARQUIVO PRIMEIRO se você nunca escreveu teste automatizado.

Por que estes são os testes mais fáceis do projeto: as funções de
app/domain/metrics.py são puras — entra número, sai número. Não precisa de
banco, de servidor, de login nem de internet. Um teste aqui é só isto:

    1. preparo uma entrada                (arrange)
    2. chamo a função                     (act)
    3. afirmo qual deveria ser a saída    (assert)

Se o `assert` for falso, o pytest falha e mostra os dois valores lado a lado.

Como rodar:

    pytest tests/unit -v

Duas ferramentas aparecem o tempo todo aqui:

* `@pytest.mark.parametrize` — roda o MESMO teste com várias entradas. Cada
  linha vira um caso independente no relatório, então você vê exatamente qual
  entrada quebrou, em vez de um `for` que para no primeiro erro.
* `pytest.raises` — afirma que a função LEVANTOU o erro esperado. Um teste de
  erro não verifica o que a função devolve; verifica que ela se recusou a
  devolver qualquer coisa.
"""

from datetime import date

import pytest

from app.domain.metrics import (
    estimated_1rm,
    moving_average,
    series_por_periodo,
    volume,
)

# --------------------------------------------------------------------------
# estimated_1rm
# --------------------------------------------------------------------------


@pytest.mark.parametrize("peso", [60.0, 100.0, 142.5])
def test_1rm_com_uma_repeticao_devolve_o_proprio_peso(peso: float) -> None:
    """Uma série de 1 repetição JÁ É o 1RM: não há nada a estimar.

    Este é o caso de borda mais importante do módulo inteiro. A fórmula de
    Epley aplicada cegamente daria peso * (1 + 1/30) = peso * 1.0333, ou seja,
    inflaria em 3,3% justamente o único caso em que o valor é medido de
    verdade. O `==` exato aqui é proposital: não queremos "aproximadamente o
    peso", queremos o peso.
    """
    assert estimated_1rm(peso, 1) == peso


@pytest.mark.parametrize(
    ("peso", "reps", "esperado"),
    [
        # 100 * (1 + 10/30) = 133.33...  — o valor citado na especificação.
        (100, 10, 133.33),
        # 60 * (1 + 5/30) = 70.0 exato. Serve de âncora: se alguém trocar o
        # 30 do denominador por outro número, este caso quebra na hora.
        (60, 5, 70.0),
        (80, 8, 101.33),
        (50, 12, 70.0),
    ],
)
def test_1rm_com_valores_conhecidos(peso: float, reps: int, esperado: float) -> None:
    """Confere a fórmula contra valores calculados à mão.

    `pytest.approx` em vez de `==`: float não guarda 133.333... exatamente, e
    comparar float com `==` é a causa número 1 de teste que falha sem bug
    nenhum. O `abs=0.01` diz "me basta o acerto até o centésimo", que é a
    precisão que o app mostra na tela.
    """
    assert estimated_1rm(peso, reps) == pytest.approx(esperado, abs=0.01)


@pytest.mark.parametrize(
    ("peso", "reps", "motivo"),
    [
        (100, 0, "série sem repetição não é registro válido"),
        (100, -3, "repetição negativa só pode vir de dado corrompido"),
        (0, 5, "peso zero: ou é peso corporal (outro caso) ou é erro de digitação"),
        (-20, 5, "peso negativo não existe"),
        (0, 0, "as duas entradas inválidas ao mesmo tempo"),
    ],
)
def test_1rm_rejeita_entrada_invalida(peso: float, reps: int, motivo: str) -> None:
    """Entrada inválida tem que estourar, não devolver zero.

    Por que isso importa num app pessoal: o dado chega do celular, que grava
    offline. Se a função devolvesse 0 silenciosamente, o 0 entraria no
    histórico, apareceria no gráfico como uma queda brusca, e você passaria a
    tarde procurando bug no gráfico em vez de no registro. Falhar alto e cedo
    é mais barato.

    `match=` confirma que a mensagem fala do campo certo — um ValueError
    genérico não ajudaria ninguém a descobrir qual dos dois campos estava mau.
    """
    campo = "peso" if peso <= 0 else "reps"
    with pytest.raises(ValueError, match=campo):
        estimated_1rm(peso, reps)


def test_1rm_aceita_decimal_do_banco() -> None:
    """O banco devolve Numeric como Decimal; o app manda float no JSON.

    A função tem que engolir os dois sem o chamador precisar converter — senão
    o bug só aparece em produção, onde o valor vem do banco.
    """
    from decimal import Decimal

    assert estimated_1rm(Decimal("60.00"), 5) == pytest.approx(70.0)


# --------------------------------------------------------------------------
# volume
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("peso", "reps", "esperado"),
    [
        (60, 10, 600.0),
        (100, 5, 500.0),
        (22.5, 12, 270.0),
    ],
)
def test_volume_multiplica_peso_por_reps(peso: float, reps: int, esperado: float) -> None:
    assert volume(peso, reps) == pytest.approx(esperado)


@pytest.mark.parametrize(("peso", "reps"), [(0, 10), (60, 0), (-1, 1)])
def test_volume_rejeita_entrada_invalida(peso: float, reps: int) -> None:
    """Mesma validação do 1RM, pelo mesmo motivo: as duas leem a mesma série."""
    with pytest.raises(ValueError):
        volume(peso, reps)


# --------------------------------------------------------------------------
# moving_average
# --------------------------------------------------------------------------


def test_media_movel_com_janela_incompleta_no_inicio() -> None:
    """Os primeiros dias não têm 7 dias anteriores — e mesmo assim viram ponto.

    A decisão documentada em `moving_average` é devolver a média do que existe
    (média expansiva). Com três medições e janela de 7, esperamos:

        dia 1 -> média de [80]           = 80.0
        dia 2 -> média de [80, 82]       = 81.0
        dia 3 -> média de [80, 82, 81]   = 81.0

    Repare que nenhum ponto é descartado e nenhum valor é inventado. Se um dia
    alguém mudar a função para só começar no 7º ponto, este teste falha e
    obriga a pessoa a decidir conscientemente, em vez de mudar o gráfico sem
    perceber.
    """
    serie = [
        (date(2026, 1, 1), 80.0),
        (date(2026, 1, 2), 82.0),
        (date(2026, 1, 3), 81.0),
    ]

    resultado = moving_average(serie, janela=7)

    assert [d for d, _ in resultado] == [d for d, _ in serie]  # nenhum dia sumiu
    assert [round(v, 2) for _, v in resultado] == [80.0, 81.0, 81.0]


def test_media_movel_com_um_unico_ponto() -> None:
    """Primeira pesagem da vida: a média é o próprio valor.

    Caso de borda clássico de divisão: com um elemento, soma/quantidade = o
    próprio elemento. O risco real que este teste cobre é a função dividir por
    `janela` (7) em vez de dividir por quantos pontos existem — o que daria
    80/7 = 11.4 kg e um gráfico absurdo no primeiro dia de uso.
    """
    resultado = moving_average([(date(2026, 1, 1), 80.0)], janela=7)

    assert resultado == [(date(2026, 1, 1), 80.0)]


def test_media_movel_com_serie_vazia() -> None:
    """Ainda não me pesei: lista vazia é estado normal, não erro."""
    assert moving_average([], janela=7) == []


def test_media_movel_com_janela_cheia() -> None:
    """Com mais pontos que a janela, só os `janela` últimos entram.

    Oito dias e janela 3: o 8º ponto é a média dos dias 6, 7 e 8 — o dia 1 não
    pesa mais nada. É isso que faz a média móvel "móvel"; sem isso ela seria
    só a média de tudo e nunca reagiria a uma mudança de tendência.
    """
    serie = [(date(2026, 1, d), float(d)) for d in range(1, 9)]  # valores 1..8

    resultado = moving_average(serie, janela=3)

    assert resultado[-1][1] == pytest.approx((6 + 7 + 8) / 3)
    assert resultado[0][1] == pytest.approx(1.0)  # janela incompleta no começo


def test_media_movel_ordena_a_serie_antes_de_calcular() -> None:
    """O sync pode entregar um registro antigo depois de um novo.

    O celular grava offline e sobe tudo junto quando acha internet, sem
    garantia de ordem. Se a função confiasse na ordem de chegada, a média
    sairia errada exatamente nos dias em que houve sincronização atrasada —
    um bug que só aparece de vez em quando, que é o pior tipo.
    """
    bagunçada = [
        (date(2026, 1, 3), 81.0),
        (date(2026, 1, 1), 80.0),
        (date(2026, 1, 2), 82.0),
    ]

    resultado = moving_average(bagunçada, janela=7)

    assert [d for d, _ in resultado] == [
        date(2026, 1, 1),
        date(2026, 1, 2),
        date(2026, 1, 3),
    ]
    assert [round(v, 2) for _, v in resultado] == [80.0, 81.0, 81.0]


def test_media_movel_rejeita_janela_invalida() -> None:
    """Janela 0 levaria a divisão por zero; janela negativa não tem sentido."""
    with pytest.raises(ValueError, match="janela"):
        moving_average([(date(2026, 1, 1), 80.0)], janela=0)


# --------------------------------------------------------------------------
# series_por_periodo
# --------------------------------------------------------------------------


def test_series_por_periodo_corta_fora_da_janela() -> None:
    """Dado mais velho que a janela não entra no gráfico de 15 dias.

    `hoje` é passado como parâmetro — por isso este teste não precisa de
    freezegun nem de mock de relógio. Função pura é testável porque não tem
    relógio escondido lá dentro.
    """
    hoje = date(2026, 3, 31)
    medicoes = [
        (date(2026, 3, 1), 100.0),  # 30 dias atrás: fora da janela de 15
        (date(2026, 3, 20), 110.0),  # dentro
        (date(2026, 3, 31), 120.0),  # hoje: dentro, a janela inclui hoje
    ]

    resultado = series_por_periodo(medicoes, days=15, hoje=hoje)

    assert resultado == [(date(2026, 3, 20), 110.0), (date(2026, 3, 31), 120.0)]


def test_series_por_periodo_inclui_exatamente_o_primeiro_dia_da_janela() -> None:
    """Erro de 1 (off-by-one): 15 dias são hoje + os 14 anteriores.

    Testar a borda exata é o que impede o gráfico de "15 dias" de mostrar 16
    pontos. O dia 17/03 é o 15º dia contando de trás para frente a partir de
    31/03; o 16/03 é o 16º e tem que ficar de fora.
    """
    hoje = date(2026, 3, 31)
    medicoes = [(date(2026, 3, 16), 1.0), (date(2026, 3, 17), 2.0)]

    resultado = series_por_periodo(medicoes, days=15, hoje=hoje)

    assert resultado == [(date(2026, 3, 17), 2.0)]


@pytest.mark.parametrize(
    ("agregacao", "esperado"),
    [
        # Quatro séries do mesmo dia: 80, 85, 82 e 83 kg.
        ("max", 85.0),  # melhor série do dia — é assim que se lê força
        ("sum", 330.0),  # total do dia — é assim que se lê volume
        ("mean", 82.5),  # média do dia — peso corporal, frequência cardíaca
        ("last", 83.0),  # última do dia — passos e sono, onde a nova corrige
    ],
)
def test_series_por_periodo_colapsa_o_dia_conforme_a_agregacao(
    agregacao: str, esperado: float
) -> None:
    """Vários registros no mesmo dia viram um ponto só.

    O gráfico tem um ponto por dia, mas um treino tem 4 séries de supino. Qual
    das quatro vira "o ponto do dia" depende da métrica — e é por isso que a
    agregação é parâmetro em vez de estar fixa no código.
    """
    hoje = date(2026, 3, 31)
    dia = date(2026, 3, 30)
    medicoes = [(dia, 80.0), (dia, 85.0), (dia, 82.0), (dia, 83.0)]

    resultado = series_por_periodo(medicoes, days=15, hoje=hoje, agregacao=agregacao)

    assert resultado == [(dia, esperado)]


@pytest.mark.parametrize("days", [1, 7, 45, 100, 365, 0, -30])
def test_series_por_periodo_rejeita_janela_nao_permitida(days: int) -> None:
    """Só 15/30/60/90 são aceitos.

    Duas razões: a tela só tem esses quatro botões, e um `days=100000` varreria
    o histórico inteiro num servidor Free de 0,1 vCPU. O router transforma este
    ValueError em HTTP 422 com a lista dos valores válidos na mensagem.
    """
    with pytest.raises(ValueError, match="days"):
        series_por_periodo([], days=days, hoje=date(2026, 3, 31))


def test_series_por_periodo_com_historico_vazio() -> None:
    """Exercício nunca treinado na janela: gráfico vazio, sem explodir."""
    assert series_por_periodo([], days=30, hoje=date(2026, 3, 31)) == []
