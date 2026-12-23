"""Padrão de movimento de um exercício, para a animação de execução.

Mesmo mapa que o app usa em `mobile/src/dados/gifs.ts`. Vive nos dois lados
porque o app precisa dele offline e a web precisa dele no servidor; o teste
`tests/unit/test_animacoes.py` existe para as duas listas não divergirem em
silêncio, que é a armadilha nº 1 deste projeto.

A chave é o PADRÃO, não o exercício: supino reto, inclinado e na máquina são
o mesmo desenho. 18 arquivos cobrem o catálogo inteiro.
"""

from __future__ import annotations

from app.domain.volume import normalizar

# A ORDEM IMPORTA: casamento por substring, primeiro que casa vence. Chave
# específica antes da genérica que a contém. Já custou dois bugs de conta
# neste projeto; aqui o erro seria a animação errada no exercício errado.
PADRAO_POR_NOME: tuple[tuple[str, str], ...] = (
    ("panturrilha", "panturrilha"),
    ("punho", "flexao_punho"),
    ("hip thrust", "hip_thrust"),
    ("elevacao de quadril", "hip_thrust"),
    ("ponte de gluteo", "hip_thrust"),
    ("leg press", "leg_press"),
    ("extensora", "cadeira_extensora"),
    ("flexora", "mesa_flexora"),
    ("stiff", "stiff"),
    ("terra romeno", "stiff"),
    ("good morning", "stiff"),
    ("extensao lombar", "stiff"),
    ("crucifixo invertido", "crucifixo_invertido"),
    ("face pull", "crucifixo_invertido"),
    ("crucifixo", "crucifixo"),
    ("cross-over", "crucifixo"),
    ("peck deck", "crucifixo"),
    ("elevacao lateral", "elevacao_lateral"),
    ("pushdown", "triceps_pushdown"),
    ("triceps corda", "triceps_pushdown"),
    ("triceps na polia", "triceps_pushdown"),
    ("overhead", "triceps_overhead"),
    ("triceps testa", "triceps_overhead"),
    ("triceps frances", "triceps_overhead"),
    ("mergulho", "triceps_pushdown"),
    # Genérica, por isso tardia: "extensão lombar" e "extensão overhead"
    # já casaram acima e não chegam aqui.
    ("extensao em cabo", "triceps_pushdown"),
    ("extensao na polia", "triceps_pushdown"),
    ("paralelas", "triceps_pushdown"),
    ("puxada", "puxada_alta"),
    ("barra fixa", "puxada_alta"),
    ("pullover", "puxada_alta"),
    ("remada", "remada"),
    ("rosca", "rosca"),
    ("desenvolvimento", "desenvolvimento"),
    ("pressao de ombro", "desenvolvimento"),
    ("supino", "supino"),
    ("pressao reta", "supino"),
    ("pressao em maquina", "supino"),
    ("agachamento", "agachamento"),
    ("hack squat", "agachamento"),
    ("afundo", "agachamento"),
    ("bulgaro", "agachamento"),
    ("abdutora", "hip_thrust"),
    ("coice", "hip_thrust"),
)


def padrao_do_nome(nome: str) -> str:
    """Padrão de movimento, ou "" quando não reconhece.

    Vazio é resposta, não erro: mostrar a animação errada seria pior que não
    mostrar nenhuma, porque ela ensina o movimento errado com cara de certo.
    """
    limpo = normalizar(nome)
    for chave, padrao in PADRAO_POR_NOME:
        if chave in limpo:
            return padrao
    return ""
