"""O que este grupo protege: a animação certa no exercício certo, e as duas
listas — a do servidor e a do app — dizendo a mesma coisa.

O mapa existe em `app/domain/animacoes.py` e em `mobile/src/dados/gifs.ts`.
Divergir é a armadilha nº 1 deste projeto, e aqui ela não daria erro nenhum:
a web mostraria uma animação e o app outra, para o mesmo exercício.
"""

from __future__ import annotations

import pathlib
import re

from app.domain.alternativas import ALTERNATIVAS
from app.domain.animacoes import PADRAO_POR_NOME, padrao_do_nome
from app.domain.plano import DIVISAO_A

RAIZ = pathlib.Path(__file__).resolve().parents[3]
GIFS_WEB = RAIZ / "api" / "app" / "static" / "gifs"
GIFS_APP = RAIZ / "mobile" / "assets" / "exercises"
MAPA_DO_APP = RAIZ / "mobile" / "src" / "dados" / "gifs.ts"


class TestCasamento:
    def test_reconhece_os_compostos_principais(self):
        assert padrao_do_nome("Agachamento livre") == "agachamento"
        assert padrao_do_nome("Supino inclinado com halteres") == "supino"
        assert padrao_do_nome("Stiff com barra hexagonal") == "stiff"
        assert padrao_do_nome("Puxada alta") == "puxada_alta"

    def test_chave_especifica_vence_a_generica_que_a_contem(self):
        # "Panturrilha no leg press" contém "leg press", que também é padrão.
        # É a mesma colisão que já errou duas vezes na conta de volume.
        assert padrao_do_nome("Panturrilha no leg press") == "panturrilha"
        assert padrao_do_nome("Leg press") == "leg_press"
        # Crucifixo e crucifixo invertido são movimentos OPOSTOS.
        assert padrao_do_nome("Crucifixo invertido em cabo") == "crucifixo_invertido"
        assert padrao_do_nome("Crucifixo em cabo (polia média)") == "crucifixo"

    def test_nao_reconhecido_devolve_vazio_em_vez_de_chutar(self):
        assert padrao_do_nome("Exercício inventado") == ""
        assert padrao_do_nome("") == ""


class TestArquivos:
    def test_todo_padrao_citado_tem_arquivo_nas_duas_superficies(self):
        # Padrão sem arquivo não dá erro: a tela fica sem imagem, calada.
        for _, padrao in PADRAO_POR_NOME:
            assert (GIFS_WEB / f"{padrao}.gif").is_file(), padrao
            assert (GIFS_APP / f"{padrao}.gif").is_file(), padrao

    def test_as_duas_pastas_tem_exatamente_os_mesmos_arquivos(self):
        web = {p.name for p in GIFS_WEB.glob("*.gif")}
        app = {p.name for p in GIFS_APP.glob("*.gif")}
        assert web == app

    def test_o_mapa_do_app_registra_todos_os_arquivos(self):
        # O Metro resolve `require` em tempo de compilação: arquivo que não
        # está no mapa simplesmente não entra no bundle.
        texto = MAPA_DO_APP.read_text(encoding="utf-8")
        registrados = set(re.findall(r"'([a-z_]+)': require\(", texto))
        no_disco = {p.stem for p in GIFS_APP.glob("*.gif")}
        assert no_disco - registrados == set()


class TestCobertura:
    def test_o_plano_inteiro_tem_animacao(self):
        # Se um exercício do plano abre sem animação, é justamente onde o
        # dono vai procurar — é a divisão que ele segue.
        sem = [
            ex.exercicio
            for dia in DIVISAO_A
            for ex in dia.exercicios
            if not padrao_do_nome(ex.exercicio)
        ]
        assert sem == [], sem

    def test_a_maioria_das_alternativas_tem_animacao(self):
        todas = [a.nome for alts in ALTERNATIVAS.values() for a in alts]
        com = [n for n in todas if padrao_do_nome(n)]
        # Não exijo 100%: há alternativas sem padrão próprio (pendura na
        # barra, por exemplo), e inventar um casamento para chegar a 100%
        # seria mostrar o movimento errado.
        assert len(com) / len(todas) > 0.85, f"{len(com)}/{len(todas)}"
