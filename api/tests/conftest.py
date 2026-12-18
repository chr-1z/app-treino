"""Fixtures compartilhadas por todos os testes.

POR QUE SQLITE AQUI E POSTGRES NO CI
------------------------------------
O alvo real do projeto é Postgres (Neon). Mas rodar Postgres a cada
execução local é lento e nem sempre há um disponível no ambiente, então
os testes locais usam SQLite em memória: sobem em milissegundos e dão
isolamento perfeito (cada teste ganha um banco novo).

O preço disso é que SQLite não valida o que só o Postgres valida:
`ON DELETE CASCADE`, tipos nativos (UUID, NUMERIC com precisão real),
`ON CONFLICT` e índices parciais. Por isso o workflow de CI sobe um
Postgres de verdade em container (veja .github/workflows/ci.yml) e aponta
DATABASE_URL para ele — é lá que esses comportamentos são conferidos.
Regra prática: teste de regra de negócio pode ficar no SQLite; teste de
constraint ou de SQL específico de dialeto precisa rodar no CI.

Os models usam `postgresql.UUID`. No SQLAlchemy 2.x esse tipo deriva do
`Uuid` genérico e já sabe se traduzir em dialetos sem UUID nativo, mas
não dependemos disso: o `@compiles` abaixo fixa a tradução para CHAR(36)
no SQLite, de modo que uma mudança de versão do SQLAlchemy não quebre a
suíte inteira de uma vez.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.engine import Engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, UserAccount


@compiles(PgUUID, "sqlite")
def _compila_uuid_no_sqlite(type_: Any, compiler: Any, **kw: Any) -> str:
    """DDL de UUID no SQLite. Só afeta o CREATE TABLE; a conversão
    valor <-> texto continua a cargo do próprio tipo do SQLAlchemy."""
    return "CHAR(36)"


@pytest.fixture
def engine() -> Iterator[Engine]:
    """SQLite em memória com conexão única.

    StaticPool + `:memory:` é obrigatório: sem isso cada conexão nova do
    pool abriria um banco vazio diferente e as tabelas criadas aqui
    simplesmente não existiriam para a sessão do teste.
    """
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(eng)
    try:
        yield eng
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    """Sessão SQLAlchemy ligada ao banco do teste."""
    fabrica = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    sessao = fabrica()
    try:
        yield sessao
    finally:
        sessao.close()


@pytest.fixture
def usuario(db_session: Session) -> UserAccount:
    """Usuário comum já gravado.

    O hash é um valor fixo de fachada: gerar Argon2id de verdade custa
    centenas de milissegundos por teste (ver config.py) e nenhum teste que
    apenas precisa de um dono para os registros se importa com isso. Testes
    de login devem criar o próprio usuário com o hash real.
    """
    u = UserAccount(
        email="teste@exemplo.com",
        password_hash="$argon2id$fixture-sem-verificacao",
        role="user",
        display_name="Teste",
        sync_version=1,
    )
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture
def client(db_session: Session) -> Iterator[Any]:
    """TestClient do FastAPI com o banco do teste no lugar do real.

    A importação do `app` acontece dentro da fixture, não no topo do
    arquivo: assim quem só usa `db_session` não paga o custo de subir a
    aplicação inteira, e um erro de import em algum router não derruba a
    coleta de todos os testes.
    """
    from fastapi.testclient import TestClient

    from app.database import get_db
    from app.main import app

    def _get_db_de_teste() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = _get_db_de_teste
    try:
        with TestClient(app) as c:
            yield c
    finally:
        # Limpa só a chave que esta fixture pôs: outros testes podem ter
        # sobrescrito dependências próprias (get_current_user, por exemplo).
        app.dependency_overrides.pop(get_db, None)
