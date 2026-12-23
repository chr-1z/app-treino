"""Protege a coerência interna da divisão de referência.

O que este grupo protege: que o plano publicado não se contradiga. Um plano
que recomenda uma faixa de volume e entrega outra é pior que nenhum plano —
ele dá a impressão de ter sido conferido.

Foi exatamente essa conferência que, no levantamento original, mostrou o
ombro estourando o alvo. Aqui ela vira teste, para continuar valendo depois
de qualquer edição no plano.
"""

from typing import Any

from app.domain.plano import DIVISAO_A, volume_efetivo_planejado


def test_plano_nao_se_contradiz(client: Any) -> None:
    """Todo grupo com alvo cadastrado tem que cair dentro dele."""
    fora = [
        f"{g.grupo}: {g.series_efetivas} efetivas, alvo {g.alvo_min}-{g.alvo_max}"
        for g in volume_efetivo_planejado()
        if g.alvo_max and g.situacao != "dentro_do_alvo"
    ]
    assert not fora, "O plano entrega volume fora da faixa que ele mesmo recomenda: " + "; ".join(
        fora
    )


def test_sao_sete_dias_sem_buraco(client: Any) -> None:
    assert [d.numero for d in DIVISAO_A] == [1, 2, 3, 4, 5, 6, 7]


def test_nenhum_grupo_declarado_fica_de_fora(client: Any) -> None:
    """Antebraço e panturrilha são os dois primeiros a sumir de um programa.

    O relatório é explícito sobre não os colocar no fim das sessões grandes,
    porque é ali que são cortados. Este teste trava a presença deles.
    """
    grupos = {g.grupo for g in volume_efetivo_planejado()}
    esperados = {
        "peito",
        "costas",
        "ombro",
        "biceps",
        "triceps",
        "quadriceps",
        "posterior",
        "gluteo",
        "panturrilha",
        "antebraco",
    }
    assert esperados <= grupos


def test_dia_leve_nao_e_mais_pesado_que_dia_pesado(client: Any) -> None:
    """Dia leve que acumula mais séries que o pesado não é dia leve.

    É o modo de falha específico de quem treina 7 dias: encher a sessão
    porque o dia existe.
    """
    leves = [d.total_series for d in DIVISAO_A if d.tipo == "leve"]
    pesados = [d.total_series for d in DIVISAO_A if d.tipo == "pesado"]
    assert max(leves) <= max(pesados)


def test_endpoint_devolve_o_plano_com_a_conferencia(client: Any) -> None:
    # Sem autenticação de propósito: é conteúdo de referência.
    r = client.get("/v1/stats/plan")
    assert r.status_code == 200

    corpo = r.json()
    assert len(corpo["dias"]) == 7
    assert corpo["total_series"] == sum(d.total_series for d in DIVISAO_A)
    assert corpo["conferencia"], "a conferência não pode vir vazia"


def test_pagina_do_plano_consome_os_campos_que_a_api_devolve(client: Any) -> None:
    """Mesma trava das outras páginas: nome de campo errado não dá erro."""
    html = client.get("/plano").text
    for campo in ("d.exercicios", "g.series_efetivas", "g.alvo_min", "e.rep_min"):
        assert campo in html


def test_endpoint_traz_slug_e_alternativas_em_todo_exercicio(client: Any) -> None:
    """Trava o contrato da troca.

    A tela monta o botão de substituição a partir de `slug` e
    `alternativas`. Campo renomeado aqui não dá 404 nem erro no console:
    o botão simplesmente some, e o recurso desaparece sem aviso. Já
    aconteceu neste projeto com `valor`/`value` nos recordes.
    """
    corpo = client.get("/v1/stats/plan").json()

    slugs = []
    for dia in corpo["dias"]:
        for exercicio in dia["exercicios"]:
            assert exercicio["slug"], dia["numero"]
            assert exercicio["alternativas"], exercicio["slug"]
            for alternativa in exercicio["alternativas"]:
                assert alternativa["nome"]
                assert "motivo" in alternativa
            slugs.append(exercicio["slug"])

    assert len(slugs) == len(set(slugs)), "slug repetido faria uma escolha sobrescrever a outra"


def test_pagina_mostra_resumo_e_esconde_o_selo_de_dentro_do_alvo(client: Any) -> None:
    """Coluna cujo valor é sempre o mesmo não é informação.

    Dez "DENTRO DO ALVO" em verde treinam o olho a pular aquela coluna — e
    aí o aviso some justamente no dia em que um grupo sai da faixa. A página
    resume em uma linha e marca só a exceção.
    """
    html = client.get("/plano").text
    assert "resumo-conf" in html
    assert 'g.situacao === "dentro_do_alvo" ? ""' in html


def test_grupo_vem_com_rotulo_acentuado_nas_tabelas_dos_dias(client: Any) -> None:
    """Trava o rótulo onde ele FALTAVA, não onde já estava.

    A conferência do volume já mostrava "Tríceps" e "Glúteo", mas as tabelas
    dos sete dias, no mesmo scroll, mostravam "Triceps" e "Gluteo" — a chave
    canônica sem acento vazando para a tela a centímetros da versão certa.
    `nome_exibido` existia e tinha sido aplicado só na metade da página.
    """
    corpo = client.get("/v1/stats/plan").json()

    rotulos = {e["grupo_rotulo"] for dia in corpo["dias"] for e in dia["exercicios"]}
    assert "Tríceps" in rotulos
    assert "Glúteo" in rotulos
    assert "Antebraço" in rotulos
    # A chave canônica continua existindo: é por ela que web e app casam o
    # grupo com o alvo, e trocá-la quebraria a conferência.
    chaves = {e["grupo"] for dia in corpo["dias"] for e in dia["exercicios"]}
    assert "triceps" in chaves

    # Todo grupo da conferência também tem rótulo próprio.
    for grupo in corpo["conferencia"]:
        assert grupo["grupo_rotulo"], grupo["grupo"]


def test_pagina_cai_para_a_chave_se_a_api_nao_mandar_rotulo(client: Any) -> None:
    """Guarda contra a repetição do incidente de hoje.

    Campo novo obrigatório é o que quebrou a tela do plano no app: o cliente
    novo falando com a API antiga. Na web, `grupo_rotulo` ausente viraria
    string vazia e a conferência ficaria com dez linhas sem nome de músculo,
    sem erro nenhum. A queda para `grupo` mantém o comportamento antigo.
    """
    html = client.get("/plano").text
    assert "g.grupo_rotulo || g.grupo" in html
    assert "e.grupo_rotulo || e.grupo" in html
