"""Testes de app/domain/records.detectar_prs.

Leia tests/unit/test_metrics.py antes deste: lá estão explicadas as
ferramentas básicas (parametrize, approx, raises).

A novidade aqui é a classe `SerieFake` logo abaixo. `detectar_prs` recebe
"séries de treino", que em produção são objetos SetLog do SQLAlchemy — mas a
função só usa quatro atributos deles. Então o teste inventa um objeto com
esses quatro atributos e pronto: nenhum banco é necessário.

Isso tem nome: a função depende de uma *forma* (quatro atributos), não de uma
*classe*. É o que permite testar regra de negócio em milissegundos. Se
`detectar_prs` recebesse a sessão do banco e fizesse a consulta por conta
própria, cada teste destes exigiria um Postgres de pé.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.domain.records import detectar_prs

# --------------------------------------------------------------------------
# Apoio
# --------------------------------------------------------------------------


@dataclass
class SerieFake:
    """Dublê de SetLog com só o que `detectar_prs` lê."""

    weight_kg: Decimal
    reps: int
    performed_at: datetime
    is_warmup: bool = False
    id: UUID = field(default_factory=uuid4)


def serie(peso: float, reps: int, dia: int, *, warmup: bool = False) -> SerieFake:
    """Atalho para escrever os casos de teste de forma legível.

    `dia` é só o dia de março de 2026 — datas fixas, nada de `datetime.now()`
    dentro de teste. Teste que depende da hora em que roda falha sozinho num
    dia qualquer e destrói a confiança na suíte inteira.
    """
    return SerieFake(
        weight_kg=Decimal(str(peso)),
        reps=reps,
        performed_at=datetime(2026, 3, dia, 19, 0, tzinfo=UTC),
        is_warmup=warmup,
    )


def por_tipo(prs: list) -> dict:
    return {pr.record_type: pr for pr in prs}


# --------------------------------------------------------------------------
# Caso básico
# --------------------------------------------------------------------------


def test_detecta_os_quatro_tipos_de_recorde() -> None:
    """Com histórico, sai exatamente um recorde de cada tipo.

    O interessante é que os quatro recordes podem estar em séries DIFERENTES:
      * 110 x 3  -> maior peso
      * 80 x 15  -> mais repetições e maior volume (1200 kg)
      * 100 x 8  -> maior 1RM estimado (126.7, contra 121.0 e 120.0)
    Era justamente por isso que o app precisa dos quatro: nenhum deles sozinho
    responde "estou evoluindo?".
    """
    series = [serie(110, 3, 1), serie(80, 15, 2), serie(100, 8, 3)]

    prs = por_tipo(detectar_prs(series))

    assert set(prs) == {"max_weight", "max_reps", "estimated_1rm", "max_volume"}
    assert prs["max_weight"].value == pytest.approx(110.0)
    assert prs["max_reps"].value == pytest.approx(15.0)
    assert prs["estimated_1rm"].value == pytest.approx(126.67, abs=0.01)
    assert prs["max_volume"].value == pytest.approx(1200.0)


def test_historico_vazio_nao_gera_recorde() -> None:
    """Exercício recém-cadastrado: lista vazia, sem erro e sem PR falso."""
    assert detectar_prs([]) == []


# --------------------------------------------------------------------------
# Aquecimento
# --------------------------------------------------------------------------


def test_aquecimento_nao_conta_para_pr() -> None:
    """Série de aquecimento é descartada antes de qualquer cálculo.

    O cenário é real e acontece em todo treino: a pessoa aquece com a barra
    vazia (20 kg) fazendo 25 repetições, depois trabalha com 100 kg x 5.

    Sem o filtro, `max_reps` ficaria travado em 25 para sempre — um recorde
    que não representa esforço nenhum. O usuário olharia a tela de recordes e
    veria "25 repetições" sem nunca ter feito uma série dura de 25.

    Repare no `max_volume`: 20 x 25 = 500 e 100 x 5 = 500. Mesmo empatados, o
    aquecimento não pode nem concorrer.
    """
    series = [
        serie(20, 25, 1, warmup=True),  # aquecimento: alto em reps e volume
        serie(100, 5, 1),  # série de trabalho
    ]

    prs = por_tipo(detectar_prs(series))

    assert prs["max_reps"].value == pytest.approx(5.0)
    assert prs["max_weight"].value == pytest.approx(100.0)
    assert prs["max_volume"].value == pytest.approx(500.0)
    # Confirma que o 500 do aquecimento não entrou disfarçado:
    assert prs["max_volume"].reps == 5


def test_treino_so_de_aquecimento_nao_gera_recorde() -> None:
    """Dia em que a pessoa aqueceu e desistiu: nada vira PR.

    Caso de borda que parece bobo mas quebra código ingênuo: depois de
    filtrar, a lista fica vazia, e um `max()` sobre lista vazia levanta
    ValueError. A função tem que devolver [] em paz.
    """
    assert detectar_prs([serie(20, 20, 1, warmup=True)]) == []


# --------------------------------------------------------------------------
# Empate
# --------------------------------------------------------------------------


def test_empate_de_pr_prevalece_o_mais_antigo() -> None:
    """Repetir a mesma marca NÃO move a data do recorde.

    DECISÃO DE PRODUTO, não detalhe técnico: 100 kg x 5 em 1º de março e o
    mesmo 100 kg x 5 em 20 de março. O recorde é do dia 1º — foi ali que a
    marca foi atingida pela primeira vez. Março 20 apenas igualou.

    Se fosse o contrário, a data do PR andaria para frente toda semana em que
    o treino fosse repetido, e a tela diria "novo recorde!" num dia em que
    nada melhorou. A conquista pertence à data em que aconteceu.

    Tecnicamente a regra depende de duas coisas ao mesmo tempo: a lista ser
    percorrida em ordem cronológica e a troca do campeão usar `>` estrito, e
    não `>=`. Este teste quebra se qualquer uma das duas mudar.
    """
    series = [serie(100, 5, 1), serie(100, 5, 20)]

    prs = por_tipo(detectar_prs(series))

    for tipo in ("max_weight", "max_reps", "estimated_1rm", "max_volume"):
        assert prs[tipo].achieved_at.day == 1, f"{tipo} deveria ser do dia 1"


def test_empate_prevalece_o_mais_antigo_mesmo_fora_de_ordem() -> None:
    """A mesma regra, com a lista chegando desordenada do sync.

    O celular grava offline e sobe quando acha internet, então a série de 20 de
    março pode chegar ANTES da de 1º de março. Se a função não ordenasse por
    conta própria, o empate ficaria com quem chegou primeiro na lista — e o
    recorde mudaria de data dependendo da sorte da sincronização.
    """
    series = [serie(100, 5, 20), serie(100, 5, 1)]

    prs = por_tipo(detectar_prs(series))

    assert prs["max_weight"].achieved_at.day == 1


def test_marca_superada_assume_a_data_nova() -> None:
    """O contraponto do teste anterior: melhorar de verdade move a data.

    Dois testes de empate sem este seriam perigosos — uma função que nunca
    atualiza o recorde passaria nos dois. Este aqui prova que `>` ainda
    funciona como troca.
    """
    series = [serie(100, 5, 1), serie(105, 5, 20)]

    prs = por_tipo(detectar_prs(series))

    assert prs["max_weight"].value == pytest.approx(105.0)
    assert prs["max_weight"].achieved_at.day == 20


# --------------------------------------------------------------------------
# Interação com a borda do 1RM
# --------------------------------------------------------------------------


def test_serie_unica_de_uma_repeticao_vira_1rm_igual_ao_peso() -> None:
    """Liga a borda de `estimated_1rm` ao recorde.

    120 x 1 tem 1RM = 120 (é medido, não estimado), enquanto 100 x 8 tem 1RM
    estimado de 126.7. Ou seja: o recorde de 1RM é da série de 100 kg, mesmo
    ela sendo mais leve. Isso é correto e é o objetivo da métrica — comparar
    faixas de repetição diferentes na mesma escala.

    Se a borda de reps=1 não existisse, o 120 x 1 marcaria 124.0 e o resultado
    continuaria o mesmo neste caso; o teste existe para fixar o 120 exato.
    """
    series = [serie(120, 1, 1), serie(100, 8, 2)]

    prs = por_tipo(detectar_prs(series))

    assert prs["max_weight"].value == pytest.approx(120.0)
    assert prs["estimated_1rm"].value == pytest.approx(126.67, abs=0.01)

    so_single = por_tipo(detectar_prs([serie(120, 1, 1)]))
    assert so_single["estimated_1rm"].value == 120.0


# --------------------------------------------------------------------------
# Dado sujo
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("peso", "reps"),
    [(0, 10), (-5, 10), (100, 0), (100, -2)],
)
def test_serie_invalida_e_ignorada_sem_derrubar_a_tela(peso: float, reps: int) -> None:
    """Registro corrompido some da conta, mas não quebra a resposta.

    Aqui a escolha é diferente da de `estimated_1rm`, que levanta ValueError —
    e a diferença é proposital. Na função de cálculo, entrada inválida é bug
    do chamador e tem que aparecer. Já `detectar_prs` lê o histórico inteiro:
    um único registro ruim vindo do sync não pode deixar a tela de recordes
    inteira fora do ar. Ignora aquele registro e entrega o resto.
    """
    series = [serie(peso, reps, 1), serie(90, 6, 2)]

    prs = por_tipo(detectar_prs(series))

    assert prs["max_weight"].value == pytest.approx(90.0)
    assert prs["max_weight"].achieved_at.day == 2


def test_resposta_vem_sempre_na_mesma_ordem() -> None:
    """A ordem dos recordes na resposta não pode variar entre chamadas.

    A função monta o resultado a partir de um dicionário; devolver na ordem
    fixa de TIPOS_DE_RECORDE evita que a tela reordene os cartões sozinha
    entre dois carregamentos.
    """
    prs = detectar_prs([serie(100, 5, 1)])

    assert [pr.record_type for pr in prs] == [
        "max_weight",
        "max_reps",
        "estimated_1rm",
        "max_volume",
    ]
