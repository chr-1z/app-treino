"""Testes das páginas do painel web.

O que este grupo protege: que as páginas HTML sobem e que os detalhes
pensados para o plano gratuito continuam lá. O Render Free hiberna após
15 minutos e leva cerca de um minuto para voltar; a página precisa avisar
o usuário disso e disparar o /health assim que carrega. São dois pontos
fáceis de perder numa refatoração de template, e nenhum deles aparece
como erro — a página só fica parecendo travada.
"""

import uuid
from typing import Any

import pytest

PAGINAS = ["/", "/login", "/treinos", "/exercicios", "/evolucao", "/peso", "/volume", "/plano"]


@pytest.mark.parametrize("caminho", PAGINAS)
def test_pagina_responde_html(client: Any, caminho: str) -> None:
    r = client.get(caminho)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")


def test_health_responde_sem_tocar_no_banco(client: Any) -> None:
    """É o endpoint que o keep-alive do GitHub Actions chama a cada 10
    minutos e que o app usa para acordar o servidor antes de sincronizar.
    Se ele passar a consultar o banco, o tempo de resposta depois da
    hibernação cresce justamente quando mais importa."""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_pagina_aquece_o_servidor_ao_carregar(client: Any) -> None:
    """O /health é disparado pelo navegador assim que a página abre, para
    o servidor já estar de pé quando o usuário terminar de digitar a senha."""
    html = client.get("/login").text
    assert "/health" in html


def test_aviso_de_cold_start_esta_na_pagina(client: Any) -> None:
    """Um spinner mudo durante um minuto parece travamento. O aviso
    explícito é a diferença entre 'está lento' e 'está quebrado'."""
    html = client.get("/login").text.lower()
    assert "acordando o servidor" in html


def test_css_e_servido(client: Any) -> None:
    r = client.get("/static/app.css")
    assert r.status_code == 200


def test_prefixo_v1_esta_centralizado(client: Any) -> None:
    """Todo endpoint JSON vive sob /v1, e o prefixo é acrescentado num
    lugar só, no helper api() do base.html. Foi a divergência entre a web
    e a API que motivou este teste: as páginas chamavam caminhos sem o
    prefixo e recebiam 404 em silêncio."""
    html = client.get("/").text
    assert '"/v1" + caminho' in html


def test_pagina_de_um_treino_abre(client: Any) -> None:
    """A página é só o esqueleto; quem decide se o treino é do usuário é a API."""
    r = client.get(f"/treinos/{uuid.uuid4()}")
    assert r.status_code == 200
    assert "form-serie" in r.text


def test_pagina_de_treino_com_id_invalido_e_recusada(client: Any) -> None:
    assert client.get("/treinos/nao-e-uuid").status_code == 422


def test_texto_do_usuario_e_escapado_antes_do_innerhtml(client: Any) -> None:
    """Nome de exercício é texto livre. Sem escapar, vira execução de código
    na página que guarda o token de acesso."""
    assert "esc: (v)" in client.get("/exercicios").text


# Os dois testes abaixo existem por causa da armadilha registrada no CLAUDE.md:
# nome de exercício é texto livre, e qualquer dado da API inserido no innerHTML
# precisa passar por Treino.esc(). A página guarda o token de acesso na mesma
# aba, então interpolação crua aqui é XSS com token ao lado.


# Algumas páginas usam o atalho `const esc = T.esc`; o que importa é que o
# dado da API passe por esc(), não como a função foi apelidada.
@pytest.mark.parametrize(
    "caminho", ["/", "/evolucao", "/peso", "/volume", "/exercicios", "/treinos", "/plano"]
)
def test_pagina_escapa_o_que_vem_da_api(client: Any, caminho: str) -> None:
    html = client.get(caminho).text
    assert "esc(" in html


def test_nome_de_exercicio_nunca_vai_cru_para_o_innerhtml(client: Any) -> None:
    """Nome de exercício é texto livre desde que existe escrita pela web.

    Estas quatro interpolações já foram cruas e seriam XSS na aba que guarda
    o token de acesso. O teste trava cada uma pelo trecho exato.
    """
    assert "esc(p.exercicio)" in client.get("/").text
    assert "esc(e.nome)" in client.get("/evolucao").text
    assert "esc(e.nome)" in client.get("/exercicios").text
    assert "esc(s.exercicio)" in client.get("/treinos/" + str(uuid.uuid4())).text


def test_pagina_de_peso_tem_formulario_e_grafico(client: Any) -> None:
    html = client.get("/peso").text
    # O formulário antes do gráfico: quem abre esta página acabou de se pesar.
    assert html.index("form-peso") < html.index("grafico")
    assert "/body-weight" in html


def test_pagina_tem_atalho_para_o_conteudo(client: Any) -> None:
    """Com cinco itens no menu, sem o atalho quem navega por teclado tabula
    o menu inteiro em toda página."""
    html = client.get("/").text
    assert 'href="#conteudo"' in html
    assert 'id="conteudo"' in html


def test_resumo_usa_os_nomes_de_campo_que_a_api_devolve(client: Any) -> None:
    """A página mostrava "Exercício: ()" porque lia `valor` e `data`, que a
    API nunca devolveu — ela devolve `value` e `achieved_at`.

    É a mesma divergência web/API já registrada no CLAUDE.md. O contrato está
    travado do lado da API em test_catalog_e_stats.py; este teste trava o
    outro lado, que é onde o erro aparecia sem dar erro nenhum.
    """
    html = client.get("/").text
    assert "p.value" in html
    assert "p.achieved_at" in html
    assert "p.valor" not in html


def test_aviso_de_warmup_pode_ser_escondido(client: Any) -> None:
    """`.aviso-acordando { display: flex }` vence o `display: none` que o
    navegador aplica a [hidden].

    Sem a regra explícita, o aviso de "acordando o servidor" ficava visível
    em toda página, para sempre, e o indicador nunca funcionou — nenhum erro,
    só um banner permanente.
    """
    css = client.get("/static/app.css").text
    assert ".aviso-acordando[hidden]" in css
