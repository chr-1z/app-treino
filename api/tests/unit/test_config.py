"""O que este grupo protege: colar a string de conexão do Neon como ela vem
não pode derrubar o servidor no primeiro deploy."""

import pytest

from app.config import Settings


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("postgresql://u:s@h/db?sslmode=require", "postgresql+psycopg://u:s@h/db?sslmode=require"),
        ("postgres://u:s@h/db", "postgresql+psycopg://u:s@h/db"),
        ("postgresql+psycopg://u:s@h/db", "postgresql+psycopg://u:s@h/db"),
        ("sqlite://", "sqlite://"),
    ],
)
def test_prefixo_do_driver_e_corrigido(entrada: str, esperado: str) -> None:
    assert Settings(database_url=entrada).database_url == esperado
