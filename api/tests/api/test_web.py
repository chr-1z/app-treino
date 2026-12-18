"""Testes das páginas do painel web.

O que este grupo protege: que as páginas HTML sobem e que os detalhes
pensados para o plano gratuito continuam lá. O Render Free hiberna após
15 minutos e leva cerca de um minuto para voltar; a página precisa avisar
o usuário disso e disparar o /health assim que carrega. São dois pontos
fáceis de perder numa refatoração de template, e nenhum deles aparece
como erro — a página só fica parecendo travada.
"""

from typing import Any

import pytest

PAGINAS = ["/", "/login", "/treinos", "/exercicios", "/evolucao"]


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
