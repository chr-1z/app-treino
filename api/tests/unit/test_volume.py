"""Protege a conta de volume semanal por grupo muscular.

O que este grupo protege: que o volume indireto apareça. Numa divisão de 7
dias com composto todo dia, o bíceps e o tríceps recebem muito mais estímulo
do que a planilha mostra, e o erro é invisível — ninguém percebe que o braço
virou o gargalo de recuperação até o progresso parar em tudo.

Também protege a regra mais fácil de quebrar sem querer: aquecimento conta
para volume de carga, mas NÃO para volume de estímulo.
"""

import pytest

from app.domain.volume import (
    ALVOS,
    DOSE_MINIMA,
    NOMES_EXIBIDOS,
    SerieParaVolume,
    calcular_volume,
    nome_exibido,
    normalizar,
    parse_secundarios,
    sugerir_secundarios,
)


def serie(
    exercicio: str = "Supino",
    grupo: str = "peito",
    secundarios: str = "",
    aquecimento: bool = False,
) -> SerieParaVolume:
    return SerieParaVolume(
        exercicio=exercicio,
        grupo_primario=grupo,
        secundarios=secundarios,
        is_warmup=aquecimento,
    )


def grupo_de(resultado: list, nome: str):
    return next(v for v in resultado if v.grupo == nome)


class TestNormalizacao:
    """Nome de grupo é texto livre no cadastro. Sem forma canônica, 'Bíceps'
    e 'biceps' viram dois baldes e nenhum dos dois chega ao alvo."""

    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [
            ("Bíceps", "biceps"),
            ("  TRÍCEPS  ", "triceps"),
            ("Panturrilha", "panturrilha"),
            ("Antebraço", "antebraco"),
            ("Posterior de Coxa", "posterior"),
        ],
    )
    def test_formas_diferentes_caem_no_mesmo_balde(self, entrada, esperado):
        assert normalizar(entrada) == esperado

    @pytest.mark.parametrize(
        ("variante", "canonico"),
        [
            ("Ombros", "ombro"),
            ("Deltoides", "ombro"),
            ("Peitoral", "peito"),
            ("Dorsais", "costas"),
            ("Pernas", "quadriceps"),
            ("Posterior de Coxa", "posterior"),
            ("Glúteos", "gluteo"),
            ("Gêmeos", "panturrilha"),
        ],
    )
    def test_plural_e_sinonimo_caem_no_canonico(self, variante, canonico):
        """O catálogo escreve "Ombros"; os fatores de secundário escrevem
        "ombro". Sem isto viram dois grupos, um com alvo e outro sem, e
        nenhum dos dois chega à faixa — sem erro nenhum na tela."""
        assert normalizar(variante) == canonico

    def test_catalogo_e_fatores_somam_no_mesmo_grupo(self):
        series = [serie("Desenvolvimento", "Ombros", "triceps:0.5")] * 6 + [
            serie("Supino", "peito", "ombro:0.5")
        ] * 4
        resultado = calcular_volume(series)
        ombro = grupo_de(resultado, "ombro")
        assert ombro.series_diretas == 6
        assert ombro.series_indiretas == 2.0
        # E tem alvo, porque caiu no nome canônico.
        assert ombro.alvo_max == 18

    def test_acentos_nao_criam_grupo_fantasma(self):
        series = [serie(grupo="Bíceps"), serie(grupo="biceps"), serie(grupo="BICEPS")]
        resultado = calcular_volume(series)
        assert len(resultado) == 1
        assert resultado[0].series_diretas == 3


class TestParseSecundarios:
    def test_le_o_formato_do_cadastro(self):
        assert parse_secundarios("biceps:0.5;antebraco:0.5") == {
            "biceps": 0.5,
            "antebraco": 0.5,
        }

    def test_aceita_virgula_como_separador_decimal(self):
        # Teclado brasileiro: digitar 0,3 em vez de 0.3 é o caso comum.
        assert parse_secundarios("ombro:0,3") == {"ombro": 0.3}

    @pytest.mark.parametrize(
        "spec", ["", "lixo", "biceps", "biceps:", ":0.5", "biceps:0", "biceps:2"]
    )
    def test_entrada_malformada_nao_derruba_a_tela(self, spec):
        # Um erro de digitação no cadastro não pode quebrar a página inteira
        # de volume — por isso ignora em silêncio em vez de levantar erro.
        assert parse_secundarios(spec) == {}

    def test_fator_fora_da_faixa_e_descartado(self):
        # Fator > 1 significaria que o exercício estimula mais o músculo
        # secundário do que uma série dirigida a ele. É erro, não intenção.
        assert parse_secundarios("biceps:1.5;triceps:0.5") == {"triceps": 0.5}


class TestAquecimento:
    """A distinção que já custou tempo neste projeto: aquecimento conta para
    volume de carga movida e não conta para estímulo."""

    def test_aquecimento_nao_entra_no_volume_direto(self):
        series = [serie(aquecimento=True), serie(aquecimento=True), serie()]
        assert grupo_de(calcular_volume(series), "peito").series_diretas == 1

    def test_aquecimento_tambem_nao_gera_volume_indireto(self):
        series = [serie(secundarios="triceps:0.5", aquecimento=True)]
        assert calcular_volume(series) == []


class TestVolumeIndireto:
    """O ponto inteiro deste módulo."""

    def test_puxada_credita_o_biceps_sem_ser_exercicio_de_biceps(self):
        series = [serie("Puxada", "costas", "biceps:0.5;antebraco:0.5") for _ in range(4)]
        resultado = calcular_volume(series)

        assert grupo_de(resultado, "costas").series_diretas == 4
        assert grupo_de(resultado, "biceps").series_diretas == 0
        assert grupo_de(resultado, "biceps").series_indiretas == 2.0
        assert grupo_de(resultado, "biceps").series_efetivas == 2.0

    def test_o_caso_que_motiva_o_modulo(self):
        """12 séries diretas de bíceps viram ~20 efetivas sem ninguém ver."""
        diretas = [serie("Rosca", "biceps") for _ in range(12)]
        puxadas = [serie("Puxada", "costas", "biceps:0.5") for _ in range(16)]

        biceps = grupo_de(calcular_volume(diretas + puxadas), "biceps")
        assert biceps.series_diretas == 12
        assert biceps.series_indiretas == 8.0
        assert biceps.series_efetivas == 20.0
        # 20 efetivas é o topo da faixa: ainda dentro, mas sem folga nenhuma.
        # Uma puxada a mais na semana e o braço passa do que a recuperação
        # sustenta em déficit — que é exatamente o aviso que a tela precisa
        # dar antes de o progresso parar em tudo ao mesmo tempo.
        assert biceps.situacao == "dentro_do_alvo"
        assert biceps.series_efetivas == biceps.alvo_max

    def test_exercicio_nao_conta_como_indireto_para_o_proprio_alvo(self):
        # Cadastro com "peito:0.5" num exercício de peito é redundante e
        # inflaria o grupo pela metade de cada série.
        series = [serie("Supino", "peito", "peito:0.5;triceps:0.5")]
        resultado = calcular_volume(series)
        assert grupo_de(resultado, "peito").series_diretas == 1
        assert grupo_de(resultado, "peito").series_indiretas == 0.0


class TestSituacao:
    def test_abaixo_da_dose_minima(self):
        series = [serie(grupo="panturrilha") for _ in range(DOSE_MINIMA - 1)]
        assert grupo_de(calcular_volume(series), "panturrilha").situacao == (
            "abaixo_da_dose_minima"
        )

    def test_alvo_de_braco_esta_na_base_efetiva(self):
        """O relatório dá o alvo de braço em "8–12 diretas + 4–8 indiretas".

        Se a tabela guardasse só as diretas, qualquer programa com puxada
        marcaria o bíceps como estourado — falso alarme em todo treino.
        """
        series = [serie("Rosca", "biceps") for _ in range(10)]
        biceps = grupo_de(calcular_volume(series), "biceps")
        assert (biceps.alvo_min, biceps.alvo_max) == (12, 20)

    def test_dentro_do_alvo(self):
        series = [serie(grupo="peito") for _ in range(14)]
        assert grupo_de(calcular_volume(series), "peito").situacao == "dentro_do_alvo"

    def test_acima_do_teto_sem_evidencia(self):
        series = [serie(grupo="peito") for _ in range(31)]
        assert grupo_de(calcular_volume(series), "peito").situacao == "acima_do_teto"

    def test_grupo_sem_alvo_cadastrado_nao_e_julgado(self):
        # "core" não está na tabela de alvos; não deve aparecer como fora da
        # faixa só porque a faixa não existe.
        series = [serie(grupo="core") for _ in range(8)]
        assert grupo_de(calcular_volume(series), "core").situacao == "dentro_do_alvo"


class TestSugestao:
    @pytest.mark.parametrize(
        ("nome", "esperado_contem"),
        [
            ("Puxada alta", "biceps"),
            ("Supino inclinado com halteres", "triceps"),
            ("Agachamento livre", "gluteo"),
            ("Levantamento terra", "costas"),
        ],
    )
    def test_sugere_a_partir_do_nome(self, nome, esperado_contem):
        assert esperado_contem in sugerir_secundarios(nome)

    def test_exercicio_desconhecido_nasce_vazio_em_vez_de_errado(self):
        assert sugerir_secundarios("Exercício inventado") == ""

    def test_punho_nao_herda_secundario_de_flexao_de_braco(self):
        # "Flexão de punho" é antebraço isolado, mas casava com a chave
        # "flexao", que existe para flexão de BRAÇO. O resultado era tríceps
        # e ombro ganhando indireto de um exercício que não os usa — em todo
        # dia leve da semana, sem erro nenhum na tela.
        #
        # Protege a regra de ordenação do mapa: chave específica antes da
        # genérica que a contém.
        assert sugerir_secundarios("Flexão de punho com barra") == ""
        assert sugerir_secundarios("Extensão de punho") == ""
        assert "triceps" in sugerir_secundarios("Flexão de braço")


class TestNomeExibido:
    def test_grupo_canonico_volta_acentuado_para_a_tela(self):
        # A chave é sem acento porque `normalizar` tira acento de propósito.
        # Sem este mapa a chave vazava para a tela e o painel em português
        # mostrava "Triceps", "Gluteo" e "Antebraco".
        assert nome_exibido("triceps") == "Tríceps"
        assert nome_exibido("gluteo") == "Glúteo"
        assert nome_exibido("antebraco") == "Antebraço"

    def test_todo_grupo_com_alvo_tem_rotulo_proprio(self):
        # Alvo cadastrado significa que o grupo aparece na conferência; sem
        # rótulo ele apareceria sem acento, e só ele.
        for grupo in ALVOS:
            assert grupo in NOMES_EXIBIDOS, grupo

    def test_grupo_desconhecido_nao_estoura(self):
        assert nome_exibido("core") == "Core"
