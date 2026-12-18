"""Protege a janela de horário do keep-alive interno.

O que está em jogo não é um bug de tela: é a cota. As 750 horas do Render são
um total coletivo do workspace, e um mês tem 744. Se esta função disser "sim"
fora da janela, o serviço fica de pé 24/7, a cota fecha antes do fim do mês e
a produção cai — sem nenhum erro no caminho.

A janela aqui tem que ser a MESMA do .github/workflows/keep-alive.yml.
"""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.keep_alive import FUSO_SAO_PAULO, dentro_da_janela


def sp(hora: int, minuto: int = 0) -> datetime:
    """Um instante no relógio de São Paulo."""
    return datetime(2026, 12, 18, hora, minuto, tzinfo=FUSO_SAO_PAULO)


@pytest.mark.parametrize(
    "momento",
    [sp(5, 0), sp(12, 0), sp(19, 0), sp(19, 50)],
    ids=["abertura", "meio-dia", "ultima-hora", "ultimo-minuto"],
)
def test_dentro_da_janela(momento: datetime) -> None:
    assert dentro_da_janela(momento) is True


@pytest.mark.parametrize(
    "momento",
    [sp(4, 59), sp(0, 0), sp(19, 51), sp(20, 0), sp(23, 59)],
    ids=["um-minuto-antes", "madrugada", "um-minuto-depois", "vinte-horas", "quase-meia-noite"],
)
def test_fora_da_janela(momento: datetime) -> None:
    assert dentro_da_janela(momento) is False


def test_decide_pelo_relogio_de_sao_paulo_e_nao_pelo_do_servidor() -> None:
    """O Render roda em UTC. 23h UTC é 20h em São Paulo: fora da janela.

    Comparar a hora crua do servidor manteria o serviço de pé a noite toda.
    """
    assert dentro_da_janela(datetime(2026, 12, 18, 23, 0, tzinfo=UTC)) is False
    # E 10h UTC é 07h em São Paulo: dentro.
    assert dentro_da_janela(datetime(2026, 12, 18, 10, 0, tzinfo=UTC)) is True


def test_funciona_com_qualquer_fuso_de_entrada() -> None:
    """Tóquio (UTC+9) às 02h do dia 19 é 14h do dia 18 em São Paulo."""
    toquio = timezone(timedelta(hours=9))
    assert dentro_da_janela(datetime(2026, 12, 19, 2, 0, tzinfo=toquio)) is True
