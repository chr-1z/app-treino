"""Cálculos de métricas de treino.

Todas as funções deste módulo são PURAS: recebem valores, devolvem valores,
e não tocam em banco, rede, relógio ou arquivo. Essa é uma escolha de
arquitetura, não um detalhe:

* dá para testar sem subir Postgres nenhum (veja tests/unit/test_metrics.py);
* a mesma regra pode rodar no servidor e, amanhã, ser reescrita igual no app
  Android sem arrastar dependência junto;
* quando um número sai errado no gráfico, o erro está aqui ou está na
  consulta — nunca nos dois ao mesmo tempo.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

# Conjunto de janelas que a interface oferece nos gráficos (15/30/60/90 dias).
# Fica aqui, junto da regra, e é importado pelo router para validar o query
# param `days`. Assim existe uma única fonte da verdade.
PERIODOS_PERMITIDOS: tuple[int, ...] = (15, 30, 60, 90)

# Tipos de métrica do Health Connect que o app traz do relógio.
TIPOS_DE_METRICA: tuple[str, ...] = (
    "steps",
    "heart_rate",
    "sleep_minutes",
    "active_calories",
)


def _para_float(valor: Decimal | float | int) -> float:
    """Normaliza o peso para float.

    O banco devolve Numeric como Decimal, mas o app manda float no JSON.
    Converter num ponto só evita o erro clássico de somar Decimal com float
    e receber TypeError em produção, numa rota que passou nos testes porque
    o teste usava float.
    """
    return float(valor)


def estimated_1rm(peso: Decimal | float, reps: int) -> float:
    """Estima o 1RM (carga máxima para uma única repetição) pela fórmula de Epley.

        1RM = peso * (1 + reps / 30)

    Por que estimar: ninguém testa 1RM real toda semana — é desgastante e
    arriscado. O 1RM estimado permite comparar um treino de 8 repetições com
    outro de 12 numa escala única, que é o que o gráfico de evolução mostra.

    Casos de borda:

    * reps == 1 devolve exatamente o peso levantado. Repare que a fórmula já
      faz isso sozinha? NÃO faz: 100 * (1 + 1/30) = 103.33. Uma série de 1
      repetição JÁ É o 1RM medido, não há nada a estimar, então o valor é
      devolvido direto, sem passar pela fórmula. Se isso não fosse tratado, o
      app inflaria em 3,3% todo PR verdadeiro.
    * reps == 0 é erro, e não "zero quilos": série sem repetição não existe
      como registro válido; é dado sujo chegando do app.
    * peso <= 0 é erro pelo mesmo motivo. Exercício de peso corporal, se um
      dia entrar, precisará de tratamento próprio (peso do corpo como carga),
      não de aceitar zero aqui calado.
    """
    peso_f = _para_float(peso)
    if peso_f <= 0:
        raise ValueError(f"peso deve ser maior que zero (recebido: {peso_f})")
    if reps <= 0:
        raise ValueError(f"reps deve ser maior que zero (recebido: {reps})")

    if reps == 1:
        return peso_f

    return peso_f * (1 + reps / 30)


def volume(peso: Decimal | float, reps: int) -> float:
    """Volume de uma série: peso x repetições, em quilos levantados.

    É a métrica mais honesta de "quanto trabalho foi feito". Uma série de
    60 kg x 10 (600 kg) representa mais trabalho que 100 kg x 5 (500 kg),
    mesmo com o 1RM estimado sendo parecido.

    Valida igual ao 1RM, de propósito: as duas métricas vêm da mesma série,
    então o que é dado inválido para uma é dado inválido para a outra.
    """
    peso_f = _para_float(peso)
    if peso_f <= 0:
        raise ValueError(f"peso deve ser maior que zero (recebido: {peso_f})")
    if reps <= 0:
        raise ValueError(f"reps deve ser maior que zero (recebido: {reps})")

    return peso_f * reps


def moving_average(valores: list[tuple[date, float]], janela: int = 7) -> list[tuple[date, float]]:
    """Média móvel simples sobre uma série ordenada no tempo.

    Para que serve aqui: a pesagem é feita à noite e oscila 1 a 2 kg de um dia
    para o outro só por água, sal e horário da última refeição. O gráfico do
    peso cru sobe e desce de um jeito que não corresponde a ganho nem a perda
    de massa — ele engana. A média de 7 dias cobre a semana inteira e mostra a
    tendência, que é a informação que interessa.

    Janela incompleta no início da série: as primeiras medições não têm 7 dias
    anteriores. Há três saídas possíveis:

      a) não devolver ponto nenhum nos 6 primeiros dias — gráfico começa vazio;
      b) repetir o valor cru — mistura duas escalas na mesma linha;
      c) devolver a média do que existe (média expansiva).

    Escolhemos (c). Quem acabou de instalar o app e se pesou 3 vezes quer ver
    3 pontos, não um gráfico em branco; e a média de 3 dias, ainda que mais
    ruidosa, é uma tendência de verdade, não um valor inventado. O efeito
    colateral conhecido é que o começo da linha é mais "nervoso" que o resto.

    A série é ordenada por data aqui dentro: a função não confia na ordem de
    chegada, porque o sync pode subir registros antigos depois dos novos.
    """
    if janela < 1:
        raise ValueError(f"janela deve ser maior ou igual a 1 (recebida: {janela})")
    if not valores:
        # Lista vazia devolve lista vazia, sem exceção: "ainda não me pesei"
        # é um estado normal do app, não um erro.
        return []

    ordenados = sorted(valores, key=lambda par: par[0])

    resultado: list[tuple[date, float]] = []
    for i, (dia, _) in enumerate(ordenados):
        # Fatia que termina no ponto atual e vai até `janela` pontos para trás.
        # max(0, ...) é o que implementa a janela incompleta: nos primeiros
        # pontos a fatia simplesmente é menor.
        inicio = max(0, i - janela + 1)
        fatia = [v for _, v in ordenados[inicio : i + 1]]
        resultado.append((dia, sum(fatia) / len(fatia)))

    return resultado


def series_por_periodo(
    medicoes: list[tuple[date, float]],
    days: int,
    hoje: date,
    agregacao: str = "max",
) -> list[tuple[date, float]]:
    """Reduz medições a um ponto por dia dentro da janela de `days` dias.

    O gráfico de 15/30/60/90 dias precisa de um ponto por dia, mas o histórico
    tem várias séries no mesmo dia (4 séries de supino, por exemplo). Esta
    função resolve os dois problemas de uma vez: corta o que está fora da
    janela e colapsa o dia num valor só.

    `hoje` é parâmetro em vez de `date.today()` lá dentro justamente para a
    função continuar pura — teste com data fixa, sem congelar o relógio.

    Agregação:
      * "max"  — melhor série do dia. É o padrão para carga/1RM: a evolução de
                 força se lê pelo melhor do dia, não pela média que inclui as
                 séries já cansadas.
      * "sum"  — total do dia. Para volume, que é cumulativo por natureza.
      * "mean" — média do dia. Para peso corporal e frequência cardíaca, onde
                 duas medições do mesmo dia são a mesma grandeza repetida.
      * "last" — última do dia. Para passos e sono, em que o valor que chega
                 depois corrige o anterior.
    """
    if days not in PERIODOS_PERMITIDOS:
        raise ValueError(f"days deve ser um de {list(PERIODOS_PERMITIDOS)} (recebido: {days})")

    # A janela é inclusiva nas duas pontas: 15 dias são hoje mais os 14
    # anteriores, e não 15 anteriores mais hoje (16 pontos).
    limite = hoje - timedelta(days=days - 1)

    por_dia: dict[date, list[float]] = {}
    for dia, valor in medicoes:
        if limite <= dia <= hoje:
            por_dia.setdefault(dia, []).append(valor)

    # A anotacao e necessaria: misturar builtins sobrecarregados (max, sum)
    # com lambdas impede o mypy de inferir um tipo chamavel comum.
    agregadores: dict[str, Callable[[list[float]], float]] = {
        "max": lambda vs: max(vs),
        "sum": lambda vs: float(sum(vs)),
        "mean": lambda vs: sum(vs) / len(vs),
        "last": lambda vs: vs[-1],
    }
    if agregacao not in agregadores:
        raise ValueError(f"agregacao deve ser um de {sorted(agregadores)} (recebida: {agregacao})")
    agregar = agregadores[agregacao]

    return [(dia, float(agregar(por_dia[dia]))) for dia in sorted(por_dia)]
