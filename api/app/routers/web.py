"""Rotas que entregam o painel web.

Por que as páginas moram dentro da mesma aplicação da API:
as 750 horas gratuitas do Render são um total coletivo do workspace, não
uma cota por serviço. Um segundo serviço só para o front consumiria a
mesma bolsa de horas e derrubaria os dois no fim do mês. Então aqui o
FastAPI devolve HTML (Jinja2) e o HTMX faz as interações, sem build de JS.

Autenticação: estas rotas devolvem apenas o "casco" da página. Quem busca
os dados é o HTMX/JS do navegador, mandando o access token nas chamadas
da API JSON (/sync, /stats...), que são protegidas por get_current_user.
Proteger também o HTML seria redundante e atrapalharia o pré-aquecimento
descrito abaixo: a página precisa carregar ANTES do login para conseguir
acordar o servidor enquanto o usuário digita.
"""

import uuid

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter(tags=["web"])

# Caminho relativo à raiz do projeto (api/), igual ao mount de /static
# feito no main.py. O Dockerfile usa /app como WORKDIR justamente para
# que esse caminho relativo continue valendo em produção.
templates = Jinja2Templates(directory="app/templates")


def _render(request: Request, template: str, titulo: str) -> HTMLResponse:
    """Atalho: toda página precisa de request (exigência do Jinja2Templates)
    e do título usado no <title> e no cabeçalho."""
    return templates.TemplateResponse(request, template, {"titulo": titulo})


@router.get("/", response_class=HTMLResponse)
def pagina_inicial(request: Request) -> HTMLResponse:
    """Raiz do site. Se não houver token no navegador, o base.html redireciona
    para /login — a decisão é do cliente porque é ele que guarda o token."""
    return _render(request, "dashboard.html", "Resumo")


@router.get("/login", response_class=HTMLResponse)
def pagina_login(request: Request) -> HTMLResponse:
    """A única página que o usuário alcança com o servidor hibernando.

    É aqui que o pré-aquecimento importa mais: o GET /health dispara no
    onload e o servidor acorda enquanto o usuário ainda digita e-mail e
    senha. Veja o comentário do base.html.
    """
    return _render(request, "login.html", "Entrar")


@router.get("/treinos", response_class=HTMLResponse)
def pagina_treinos(request: Request) -> HTMLResponse:
    return _render(request, "treinos.html", "Treinos")


@router.get("/treinos/{workout_id}", response_class=HTMLResponse)
def pagina_treino(request: Request, workout_id: uuid.UUID) -> HTMLResponse:
    """Um treino e suas séries. O id só é validado como UUID aqui; se o treino
    existe e é do usuário quem decide é a API, quando a página o busca."""
    return _render(request, "treino.html", "Treino")


@router.get("/exercicios", response_class=HTMLResponse)
def pagina_exercicios(request: Request) -> HTMLResponse:
    return _render(request, "exercicios.html", "Exercícios")


@router.get("/plano", response_class=HTMLResponse)
def pagina_plano(request: Request) -> HTMLResponse:
    """A divisão de 7 dias de referência, com a conferência de volume."""
    return _render(request, "plano.html", "Plano")


@router.get("/volume", response_class=HTMLResponse)
def pagina_volume(request: Request) -> HTMLResponse:
    """Séries por grupo muscular na semana, direto e indireto.

    Existe para tornar visível o modo de falha específico de treinar todo
    dia: o braço acumula volume vindo das puxadas e das pressões, e sem esta
    conta o excesso só aparece quando o progresso para em tudo de uma vez.
    """
    return _render(request, "volume.html", "Volume")


@router.get("/peso", response_class=HTMLResponse)
def pagina_peso(request: Request) -> HTMLResponse:
    """Registro e histórico de peso corporal.

    A leitura agregada já existia em /v1/stats/body-weight; faltava a página
    e a escrita. O formulário vem antes do gráfico porque quem abre esta
    página quase sempre acabou de se pesar.
    """
    return _render(request, "peso.html", "Peso")


@router.get("/evolucao", response_class=HTMLResponse)
def pagina_evolucao(request: Request) -> HTMLResponse:
    """Gráficos de 15/30/60/90 dias. Os pontos vêm de /stats via fetch."""
    return _render(request, "evolucao.html", "Evolução")
