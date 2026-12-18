"""Ponto de entrada. Um único serviço serve a API JSON e as páginas web.

As 750 horas gratuitas do Render são um total coletivo entre todos os
serviços Free do workspace. Dois serviços separados dividiriam a mesma
cota, então a web mora aqui dentro.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.routers import auth, catalog, escrita, stats, sync, web
from app.security import ProblemException

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    from app.bootstrap import garantir_contas
    from app.database import SessionLocal
    from app.keep_alive import manter_acordado

    if settings.bootstrap_contas:
        db = SessionLocal()
        try:
            garantir_contas(db, settings)
        finally:
            db.close()

    # Keep-alive interno. Só no Render (é ele que injeta RENDER_EXTERNAL_URL),
    # para o laço nunca subir em teste nem em dev local. O workflow do GitHub
    # continua existindo: ele ACORDA o serviço hibernado, coisa que um serviço
    # hibernado não pode fazer por si.
    tarefa: asyncio.Task[None] | None = None
    if settings.keep_alive_interno and settings.render_external_url:
        tarefa = asyncio.create_task(manter_acordado(settings.render_external_url))

    try:
        yield
    finally:
        if tarefa is not None:
            tarefa.cancel()
            # Esperar o cancelamento confirma que a thread do ping não fica
            # pendurada segurando o desligamento.
            with suppress(asyncio.CancelledError):
                await tarefa


app = FastAPI(
    title="App Treino",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.environment == "dev" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.exception_handler(ProblemException)
def tratar_problem(request: Request, exc: ProblemException) -> JSONResponse:
    """Converte ProblemException em application/problem+json, em qualquer rota.

    O router de autenticação já fazia isso por conta própria, com um
    route_class. Registrar o tratador aqui vale para o projeto inteiro: sem
    ele, uma escrita bloqueada da conta demo em /v1/sync virava 500 em vez
    do 403 explicativo. Foi exatamente isso que o teste de ponta a ponta
    pegou na integração.
    """
    return JSONResponse(
        status_code=exc.status,
        content={
            "type": exc.tipo,
            "title": exc.title,
            "status": exc.status,
            "detail": exc.detail,
        },
        headers=exc.headers,
        media_type="application/problem+json",
    )


app.include_router(auth.router)
app.include_router(sync.router)
app.include_router(stats.router)
app.include_router(catalog.router)
app.include_router(escrita.router)
app.include_router(web.router)


@app.get("/health", tags=["infra"])
def health() -> JSONResponse:
    """Acorda o serviço sem tocar no banco.

    Chamado pelo keep-alive do GitHub Actions a cada 10 minutos dentro da
    janela de uso, pelo UptimeRobot para alerta de queda, e pelo app antes
    de sincronizar. Não consulta o banco de propósito: o objetivo é que
    responda o mais rápido possível depois de sair da hibernação.
    """
    return JSONResponse({"status": "ok"})
