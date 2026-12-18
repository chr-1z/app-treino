"""Keep-alive interno: o serviço se mantém acordado dentro da janela de uso.

POR QUE EXISTIR, se já há o workflow do GitHub Actions: porque o GitHub
**descarta** execuções agendadas. No dia 18/12/2026 o cron de 10 em 10
minutos rodou UMA vez em vez de ~60, o serviço ficou três horas sem tráfego,
hibernou e travou no cold start — 502 por três horas, sem um log sequer. O
agendador do GitHub é melhor esforço e não dá garantia nenhuma; a
documentação deles diz isso explicitamente.

Este módulo não substitui o workflow: ele cobre o buraco. O GitHub ACORDA o
serviço (de fora, quando ele já hibernou); este laço o MANTÉM de pé enquanto
está no ar. Um não faz o trabalho do outro — um serviço hibernado não tem
como se pingar.

ORÇAMENTO DE HORAS: as 750 h/mês do Render são um total coletivo do
workspace. Manter de pé 24/7 gastaria 744 h e estouraria com qualquer deploy.
A janela de 05h às 19h50 dá ~465 h/mês. A janela aqui é a MESMA do
`.github/workflows/keep-alive.yml` de propósito: dois lugares com janelas
diferentes seria a próxima armadilha a custar uma tarde.
"""

from __future__ import annotations

import asyncio
import logging
import urllib.request
from datetime import UTC, datetime, timedelta, timezone

# "uvicorn.error" e nao __name__: o uvicorn so instala handler nos loggers
# dele. Um logger proprio escreve para lugar nenhum em producao, e foi
# exatamente o que aconteceu — subimos o laco sem nenhuma forma de saber se
# ele estava vivo.
logger = logging.getLogger("uvicorn.error")

# São Paulo, fixo. O Brasil não tem mais horário de verão, e `zoneinfo`
# precisaria do pacote `tzdata` dentro da imagem só para isto.
FUSO_SAO_PAULO = timezone(timedelta(hours=-3))

HORA_INICIO = 5
HORA_FIM = 19
MINUTO_FIM = 50

INTERVALO_SEGUNDOS = 10 * 60
TIMEOUT_SEGUNDOS = 30


def dentro_da_janela(agora: datetime) -> bool:
    """A janela 05h00–19h50 de São Paulo, pelo relógio local do usuário.

    Fora dela o serviço hiberna de propósito: é assim que a cota de horas
    fecha o mês. O limite superior é 19h50 porque o Render mantém o serviço
    de pé por mais 15 minutos depois do último tráfego — o último ping
    sustenta até cerca das 20h05.
    """
    local = agora.astimezone(FUSO_SAO_PAULO)
    if local.hour < HORA_INICIO:
        return False
    if local.hour > HORA_FIM:
        return False
    return not (local.hour == HORA_FIM and local.minute > MINUTO_FIM)


def _pingar(url: str) -> int:
    """GET síncrono, rodado numa thread.

    `urllib` e não `httpx` para não acrescentar dependência de produção por
    causa de uma requisição a cada dez minutos.
    """
    requisicao = urllib.request.Request(url, headers={"User-Agent": "app-treino-keepalive"})
    with urllib.request.urlopen(requisicao, timeout=TIMEOUT_SEGUNDOS) as resposta:  # noqa: S310
        return int(resposta.status)


async def manter_acordado(base_url: str) -> None:
    """Laço que pinga o próprio `/health` enquanto estiver na janela.

    Nunca derruba a aplicação: qualquer erro vira log e a próxima volta
    tenta de novo. Um keep-alive que mata o serviço que deveria manter de pé
    seria pior do que não existir.
    """
    # A marca na query serve para distinguir o auto-ping no log de acesso: o
    # health check interno do Render bate no mesmo caminho a cada 5 segundos,
    # e sem isso nao da para saber qual linha e nossa.
    url = f"{base_url.rstrip('/')}/health?origem=keepalive-interno"
    logger.info("keep-alive interno ligado para %s", url)

    while True:
        try:
            await asyncio.sleep(INTERVALO_SEGUNDOS)
            if not dentro_da_janela(datetime.now(UTC)):
                continue
            status = await asyncio.to_thread(_pingar, url)
            logger.info("keep-alive interno: ping devolveu %s", status)
        except asyncio.CancelledError:
            logger.info("keep-alive interno desligado")
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("keep-alive falhou (segue tentando): %s", exc)
