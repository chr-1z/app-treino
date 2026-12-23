"""Regera os GIFs de execução nas duas superfícies.

    cd tools/animacoes && pip install cairocffi pillow && python gerar.py

Os arquivos vão para `mobile/assets/exercises/` e `api/app/static/gifs/`.
Mexeu num ângulo em `exercicios.py`? Rode isto e confira o resultado: é o
único jeito de ver se o movimento continua certo.
"""

from __future__ import annotations

import pathlib

from exercicios import PADROES
from figura import gerar

RAIZ = pathlib.Path(__file__).resolve().parents[2]
DESTINOS = [
    RAIZ / "mobile" / "assets" / "exercises",
    RAIZ / "api" / "app" / "static" / "gifs",
]


def main() -> None:
    for destino in DESTINOS:
        destino.mkdir(parents=True, exist_ok=True)
    for nome, (inicio, fim, destaque, equipamento) in PADROES.items():
        primeiro = DESTINOS[0] / f"{nome}.gif"
        gerar(str(primeiro), inicio, fim, destaque, equipamento)
        for outro in DESTINOS[1:]:
            (outro / f"{nome}.gif").write_bytes(primeiro.read_bytes())
    print(f"{len(PADROES)} animações em {len(DESTINOS)} destinos.")


if __name__ == "__main__":
    main()
