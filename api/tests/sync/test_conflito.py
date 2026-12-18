# O QUE ESTE GRUPO PROTEGE
# ------------------------
# A regra de desempate entre a escrita do celular e a do painel web. Vence o
# updated_at mais recente; EM CASO DE EMPATE, O CELULAR VENCE. É a decisão de
# produto mais importante do protocolo: o celular é onde a série é registrada
# na hora, com o peso que estava de fato na barra. A web quase sempre é um
# ajuste feito depois, de memória — então no empate ela cede.
#
# POR QUE SQLITE EM MEMÓRIA AQUI
# ------------------------------
# Em CI o alvo é Postgres em container, que é o banco de produção e o único
# onde TIMESTAMPTZ, UUID nativo e chave estrangeira valem de verdade. Neste
# ambiente não há Postgres, então os testes rodam em SQLite em memória, que
# sobe instantâneo e isola cada teste. A lógica de conflito é pura comparação
# de datas, então ela é fielmente coberta aqui.

import sys
import types
import uuid
from datetime import UTC, datetime

# app/database.py monta o engine no momento do import. Ele não CONECTA ali
# (SQLAlchemy conecta preguiçosamente), então basta a URL ser válida para o
# import passar — nenhum teste deste arquivo toca nesse engine, todos usam a
# sessão SQLite da fixture abaixo.
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# app/security.py é de outro agente e pode ainda não existir enquanto este
# grupo de testes roda. Em vez de criar o arquivo (que não é nosso), plantamos
# um módulo falso em sys.modules ANTES de importar o router. Quando o arquivo
# de verdade existir, este bloco não faz nada.
if "app.security" not in sys.modules:
    try:
        import app.security  # noqa: F401
    except ModuleNotFoundError:
        _falso = types.ModuleType("app.security")
        _falso.get_current_user = lambda: None  # type: ignore[attr-defined]
        _falso.block_demo_writes = lambda: None  # type: ignore[attr-defined]
        sys.modules["app.security"] = _falso

from app.database import get_db  # noqa: E402
from app.models.base import Base  # noqa: E402
from app.models.entities import (  # noqa: E402
    BodyWeight,
    Exercise,
    UserAccount,
    WorkoutSession,
)
from app.routers import sync as router_sync  # noqa: E402

# As dependências são lidas DO ROUTER, não de app.security, de propósito: o
# que precisa ser substituído no teste é exatamente o objeto que o router usa
# em Depends(). Importar de outro lugar correria o risco de sobrescrever um
# objeto diferente e o override não pegar.
get_current_user = router_sync.get_current_user
block_demo_writes = router_sync.block_demo_writes


@pytest.fixture
def sessao():
    """Banco SQLite em memória, criado do zero a cada teste.

    StaticPool + uma conexão só: sem isso cada checkout do pool abriria um
    banco em memória NOVO e vazio, e o teste não enxergaria o que ele mesmo
    acabou de gravar.
    """
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Sessao = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Sessao() as s:
        yield s
    Base.metadata.drop_all(engine)


@pytest.fixture
def dono(sessao):
    usuario = UserAccount(
        id=uuid.uuid4(),
        email="dono@exemplo.com",
        password_hash="x",
        role="user",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    sessao.add(usuario)
    sessao.commit()
    return usuario


@pytest.fixture
def cliente(sessao, dono):
    """App mínimo com só o router de sync montado.

    Não importamos app.main de propósito: ele monta arquivos estáticos e
    outros routers que pertencem a outros agentes. O que este grupo precisa
    testar é o protocolo, não o empacotamento do serviço.
    """
    api = FastAPI()
    api.include_router(router_sync.router)
    api.dependency_overrides[get_db] = lambda: sessao
    api.dependency_overrides[get_current_user] = lambda: dono
    api.dependency_overrides[block_demo_writes] = lambda: None
    with TestClient(api) as c:
        # Aquecimento. O FastAPI 0.168 monta os campos de validação da rota na
        # PRIMEIRA requisição. Se essa primeira requisição acontecesse dentro
        # de um freeze_time, o freezegun já teria trocado datetime.datetime
        # pela classe falsa dele e o Pydantic não reconheceria mais a anotação
        # `datetime | None` do parâmetro `since`. Fazendo uma chamada boba aqui,
        # com o relógio de verdade, os campos nascem corretos e os testes
        # podem congelar o tempo à vontade depois.
        c.get("/v1/sync/pull")
        yield c


def criar_exercicio(sessao, dono, momento, nome="Supino reto"):
    ex = Exercise(
        id=uuid.uuid4(),
        user_id=dono.id,
        name=nome,
        created_at=momento,
        updated_at=momento,
        sync_version=1,
    )
    sessao.add(ex)
    sessao.commit()
    return ex


def criar_sessao_treino(sessao, dono, momento):
    ws = WorkoutSession(
        id=uuid.uuid4(),
        user_id=dono.id,
        started_at=momento,
        created_at=momento,
        updated_at=momento,
        sync_version=1,
    )
    sessao.add(ws)
    sessao.commit()
    return ws


def criar_peso(sessao, dono, momento, kg="80.0"):
    bw = BodyWeight(
        id=uuid.uuid4(),
        user_id=dono.id,
        weight_kg=kg,
        measured_at=momento,
        created_at=momento,
        updated_at=momento,
        sync_version=1,
    )
    sessao.add(bw)
    sessao.commit()
    return bw


def cabecalho():
    return {"Idempotency-Key": str(uuid.uuid4())}


def _upsert(id_registro, nome, quando, origem="app"):
    """Monta um push de uma alteração só, declarando a origem."""
    return {
        "origin": origem,
        "operations": [
            {
                "table": "exercise",
                "op": "upsert",
                "id": str(id_registro),
                "client_updated_at": quando.isoformat(),
                "data": {"name": nome},
            }
        ],
    }


def test_edicao_concorrente_web_e_app_no_mesmo_registro_o_celular_vence(cliente, sessao, dono):
    """O caso central: mesmo registro, MESMO updated_at, origens diferentes.

    Cenário real: o dono ajusta a carga no painel web e, no mesmo segundo, o
    celular sincroniza a carga que ele digitou na academia. Os dois relógios
    marcam o mesmo instante. O servidor fica com a versão do celular.
    """
    empate = datetime(2026, 12, 17, 22, 30, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, empate, nome="Supino 80kg (web)")
    # Garante que o updated_at do servidor é exatamente o instante do empate.
    exercicio.updated_at = empate
    sessao.commit()

    # Push do celular com client_updated_at IGUAL ao do servidor.
    resposta = cliente.post(
        "/v1/sync/push",
        json=_upsert(exercicio.id, "Supino 82.5kg (app)", empate, origem="app"),
        headers=cabecalho(),
    )

    assert resposta.status_code == 200
    assert resposta.json()["applied"] == 1
    assert resposta.json()["rejected"] == []

    sessao.refresh(exercicio)
    assert exercicio.name == "Supino 82.5kg (app)", "no empate quem vence é o celular"


def test_empate_vindo_do_painel_web_perde_para_o_que_o_celular_ja_gravou(cliente, sessao, dono):
    """A mesma regra vista do outro lado.

    Se o empate fosse resolvido por "quem chegou por último", bastaria a web
    sincronizar depois para ganhar. A regra é "no empate ganha o celular",
    então um push declarado como `origin: web` empatado é rejeitado.
    """
    empate = datetime(2026, 12, 17, 22, 30, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, empate, nome="Gravado pelo celular")
    exercicio.updated_at = empate
    sessao.commit()

    resposta = cliente.post(
        "/v1/sync/push",
        json=_upsert(exercicio.id, "Ajustado na web", empate, origem="web"),
        headers=cabecalho(),
    )

    dados = resposta.json()
    assert dados["applied"] == 0
    assert len(dados["rejected"]) == 1
    assert "empate" in dados["rejected"][0]["reason"]

    sessao.refresh(exercicio)
    assert exercicio.name == "Gravado pelo celular"


def test_push_sem_sinalizacao_de_origem_e_tratado_como_app(cliente, sessao, dono):
    """Versão antiga do app não manda `origin`.

    O padrão precisa ser "app": um push vem do celular, e tratá-lo como web
    faria o app antigo perder todos os empates em silêncio.
    """
    empate = datetime(2026, 12, 17, 22, 30, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, empate, nome="Antes")
    exercicio.updated_at = empate
    sessao.commit()

    corpo = _upsert(exercicio.id, "Depois", empate)
    corpo.pop("origin")  # como um app antigo enviaria

    resposta = cliente.post("/v1/sync/push", json=corpo, headers=cabecalho())
    assert resposta.json()["applied"] == 1
    sessao.refresh(exercicio)
    assert exercicio.name == "Depois"


def test_versao_mais_recente_do_cliente_vence(cliente, sessao, dono):
    """Sem empate, a regra é simples: ganha o updated_at maior."""
    antes = datetime(2026, 12, 17, 20, 0, tzinfo=UTC)
    depois = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, antes, nome="Versao do servidor")
    exercicio.updated_at = antes
    sessao.commit()

    resposta = cliente.post(
        "/v1/sync/push",
        json=_upsert(exercicio.id, "Versao do celular", depois),
        headers=cabecalho(),
    )
    assert resposta.json()["applied"] == 1
    sessao.refresh(exercicio)
    assert exercicio.name == "Versao do celular"


def test_versao_mais_antiga_do_cliente_e_rejeitada(cliente, sessao, dono):
    """Push atrasado não pode sobrescrever edição mais nova.

    Acontece de verdade: o celular ficou dias sem rede, o dono corrigiu o
    mesmo exercício pela web nesse meio tempo, e o push antigo chega depois.
    Aplicá-lo apagaria a correção — então ele volta em `rejected` para o app
    reconciliar no próximo pull.
    """
    antigo = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    recente = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, recente, nome="Corrigido na web")
    exercicio.updated_at = recente
    sessao.commit()

    resposta = cliente.post(
        "/v1/sync/push",
        json=_upsert(exercicio.id, "Push atrasado do celular", antigo),
        headers=cabecalho(),
    )

    dados = resposta.json()
    assert dados["applied"] == 0
    assert "conflito" in dados["rejected"][0]["reason"]
    sessao.refresh(exercicio)
    assert exercicio.name == "Corrigido na web"


def test_delete_atrasado_nao_apaga_registro_editado_depois(cliente, sessao, dono):
    """A exclusão também passa pela resolução de conflito.

    Se o `delete` que ficou preso no celular fosse aplicado cegamente, ele
    apagaria uma edição feita depois na web. O conflito vence o delete.
    """
    antigo = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    recente = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, recente, nome="Ainda uso")
    exercicio.updated_at = recente
    sessao.commit()

    resposta = cliente.post(
        "/v1/sync/push",
        json={
            "origin": "app",
            "operations": [
                {
                    "table": "exercise",
                    "op": "delete",
                    "id": str(exercicio.id),
                    "client_updated_at": antigo.isoformat(),
                    "data": {},
                }
            ],
        },
        headers=cabecalho(),
    )

    assert resposta.json()["applied"] == 0
    sessao.refresh(exercicio)
    assert exercicio.deleted_at is None


def test_upsert_mais_novo_ressuscita_registro_excluido(cliente, sessao, dono):
    """Desfazer a exclusão no celular tem que valer.

    O dono apagou o exercício, se arrependeu e recriou com o mesmo id no app.
    O upsert mais recente limpa a lápide; o contrário deixaria o registro
    morto para sempre, sem o dono entender por que ele não volta.
    """
    exclusao = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, exclusao, nome="Rosca direta")
    exercicio.deleted_at = exclusao
    # Um segundo depois da criação: a coluna updated_at tem onupdate=utcnow, e
    # reatribuir o MESMO valor não conta como alteração — o SQLAlchemy deixaria
    # o onupdate carimbar a hora real e o registro ficaria "mais novo" que o
    # push, invertendo o cenário que este teste quer montar.
    exercicio.updated_at = exclusao.replace(second=1)
    sessao.commit()

    resposta = cliente.post(
        "/v1/sync/push",
        json=_upsert(exercicio.id, "Rosca direta", datetime(2026, 12, 17, 22, 0, tzinfo=UTC)),
        headers=cabecalho(),
    )
    assert resposta.json()["applied"] == 1
    sessao.refresh(exercicio)
    assert exercicio.deleted_at is None


def test_conflito_nao_impede_as_demais_operacoes_do_lote(cliente, sessao, dono):
    """Uma série conflitante não pode travar o treino inteiro."""
    antigo = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    recente = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    conflitante = criar_exercicio(sessao, dono, recente, nome="Intocado")
    conflitante.updated_at = recente
    sessao.commit()
    id_novo = str(uuid.uuid4())

    resposta = cliente.post(
        "/v1/sync/push",
        json={
            "origin": "app",
            "operations": [
                {
                    "table": "exercise",
                    "op": "upsert",
                    "id": str(conflitante.id),
                    "client_updated_at": antigo.isoformat(),
                    "data": {"name": "Tentativa atrasada"},
                },
                {
                    "table": "exercise",
                    "op": "upsert",
                    "id": id_novo,
                    "client_updated_at": recente.isoformat(),
                    "data": {"name": "Exercicio novo"},
                },
            ],
        },
        headers=cabecalho(),
    )

    dados = resposta.json()
    assert dados["applied"] == 1
    assert len(dados["rejected"]) == 1
    assert sessao.get(Exercise, uuid.UUID(id_novo)) is not None
    sessao.refresh(conflitante)
    assert conflitante.name == "Intocado"
