"""O que este grupo protege: a oferta de substitutos não pode apontar para o
vazio nem deixar slot sem saída.

Um slug órfão — alternativa cadastrada para um slot que não existe mais — é
invisível: a tela simplesmente não mostra a opção, e ninguém descobre que ela
sumiu. Um slot sem alternativa é pior, porque é justamente onde o dono trava
quando o aparelho está ocupado.
"""

from __future__ import annotations

from app.domain.alternativas import ALTERNATIVAS, alternativas_do_slot, slug_do_slot
from app.domain.plano import DIVISAO_A


def slugs_reais() -> set[str]:
    return {slug_do_slot(dia, indice) for dia in DIVISAO_A for indice in range(len(dia.exercicios))}


class TestCobertura:
    def test_todo_slug_cadastrado_existe_no_plano(self):
        # Renomear um grupo ou reordenar um dia muda o slug. Sem este teste,
        # a alternativa continua no dicionário apontando para nada.
        assert set(ALTERNATIVAS) - slugs_reais() == set()

    def test_todo_slot_do_plano_tem_ao_menos_uma_alternativa(self):
        assert slugs_reais() - set(ALTERNATIVAS) == set()

    def test_slot_desconhecido_devolve_vazio_em_vez_de_estourar(self):
        assert alternativas_do_slot("d99-inventado-1") == ()


class TestSlug:
    def test_ordinal_separa_dois_slots_do_mesmo_grupo_no_mesmo_dia(self):
        # O dia 3 tem duas panturrilhas. Se as duas gerassem o mesmo slug, a
        # escolha de uma sobrescreveria a outra.
        dia3 = next(d for d in DIVISAO_A if d.numero == 3)
        slugs = [slug_do_slot(dia3, i) for i in range(len(dia3.exercicios))]
        assert len(slugs) == len(set(slugs))
        assert "d3-panturrilha-1" in slugs
        assert "d3-panturrilha-2" in slugs

    def test_slug_nao_depende_da_posicao_crua_no_dia(self):
        # Inserir exercício de OUTRO grupo antes não pode deslocar o slug de
        # quem já tinha escolha salva. É por isso que o ordinal conta só os
        # anteriores do mesmo grupo.
        dia5 = next(d for d in DIVISAO_A if d.numero == 5)
        posicoes = {
            slug_do_slot(dia5, i): dia5.exercicios[i].grupo for i in range(len(dia5.exercicios))
        }
        assert posicoes["d5-quadriceps-1"] == "quadriceps"
        assert posicoes["d5-quadriceps-2"] == "quadriceps"


class TestConteudo:
    def test_nenhuma_alternativa_repete_o_exercicio_padrao_do_slot(self):
        # Oferecer como substituto exatamente o que já está ali é ruído na
        # tela e faz o botão de troca parecer quebrado.
        for dia in DIVISAO_A:
            for indice, exercicio in enumerate(dia.exercicios):
                slug = slug_do_slot(dia, indice)
                nomes = {a.nome.casefold() for a in alternativas_do_slot(slug)}
                assert exercicio.exercicio.casefold() not in nomes, slug

    def test_nao_ha_alternativa_duplicada_dentro_de_um_slot(self):
        for slug, alternativas in ALTERNATIVAS.items():
            nomes = [a.nome.casefold() for a in alternativas]
            assert len(nomes) == len(set(nomes)), slug

    def test_toda_alternativa_tem_nome_nao_vazio(self):
        for slug, alternativas in ALTERNATIVAS.items():
            for alternativa in alternativas:
                assert alternativa.nome.strip(), slug
