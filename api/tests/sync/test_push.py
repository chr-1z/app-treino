# O QUE ESTE GRUPO PROTEGE
# ------------------------
# A subida de dados do celular para o servidor: idempotência (um retry não
# pode duplicar o treino), preservação do id gerado offline, ordem de
# aplicação por causa de chave estrangeira, e o isolamento entre contas.
#
# POR QUE SQLITE EM MEMÓRIA AQUI
# ------------------------------
# Em CI o alvo é Postgres rodando em container, porque é o que o Render usa e
# só lá dá para confiar em TIMESTAMPTZ, no tipo UUID nativo e no comportamento
# real das chaves estrangeiras. Neste ambiente de desenvolvimento não há
# Postgres, então os testes rodam em SQLite em memória: sobe em milissegundos,
# não deixa sujeira entre testes e cobre a lógica do protocolo, que é o que
# estes arquivos existem para proteger. O que SQLite NÃO cobre (fuso das
# colunas, concorrência real, travas) fica para a execução em CI.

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
from freezegun import freeze_time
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
    SetLog,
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


def test_push_repetido_com_mesma_chave_aplica_uma_vez_so(cliente, sessao, dono):
    """O caso mais importante do protocolo inteiro.

    O servidor hiberna: o lote é aplicado, a resposta se perde no timeout, e o
    app reenvia o MESMO lote com a MESMA Idempotency-Key. Se duplicasse, as 3
    séries do treino virariam 6 e o histórico ficaria mentindo para sempre.
    """
    momento = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, momento)
    treino = criar_sessao_treino(sessao, dono, momento)

    corpo = {
        "operations": [
            {
                "table": "set_log",
                "op": "upsert",
                "id": str(uuid.uuid4()),
                "client_updated_at": "2026-12-17T22:05:00+00:00",
                "data": {
                    "session_id": str(treino.id),
                    "exercise_id": str(exercicio.id),
                    "set_number": numero,
                    "weight_kg": "80.00",
                    "reps": 10,
                    "performed_at": "2026-12-17T22:05:00+00:00",
                },
            }
            for numero in (1, 2, 3)
        ]
    }

    chave = cabecalho()

    primeira = cliente.post("/v1/sync/push", json=corpo, headers=chave)
    assert primeira.status_code == 200
    assert primeira.json()["applied"] == 3

    # Mesmo corpo, mesma chave: é o retry depois do timeout.
    segunda = cliente.post("/v1/sync/push", json=corpo, headers=chave)
    assert segunda.status_code == 200

    # A resposta tem que ser a ORIGINAL, não um novo resultado.
    assert segunda.json() == primeira.json()
    assert sessao.query(SetLog).count() == 3


def test_chave_nova_com_mesmo_corpo_nao_duplica_porque_o_id_e_do_cliente(cliente, sessao, dono):
    """Segunda linha de defesa.

    Se o app perder o registro da Idempotency-Key e gerar uma nova, o upsert
    pelo id do cliente ainda impede a duplicata: é o mesmo registro sendo
    reescrito, não um novo.
    """
    momento = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, momento)
    treino = criar_sessao_treino(sessao, dono, momento)
    id_serie = str(uuid.uuid4())

    corpo = {
        "operations": [
            {
                "table": "set_log",
                "op": "upsert",
                "id": id_serie,
                "client_updated_at": "2026-12-17T22:05:00+00:00",
                "data": {
                    "session_id": str(treino.id),
                    "exercise_id": str(exercicio.id),
                    "set_number": 1,
                    "weight_kg": "80.00",
                    "reps": 10,
                    "performed_at": "2026-12-17T22:05:00+00:00",
                },
            }
        ]
    }

    assert cliente.post("/v1/sync/push", json=corpo, headers=cabecalho()).status_code == 200
    assert cliente.post("/v1/sync/push", json=corpo, headers=cabecalho()).status_code == 200
    assert sessao.query(SetLog).count() == 1


def test_registro_criado_offline_mantem_o_id_gerado_no_cliente(cliente, sessao, dono):
    """O id nasce no celular, em modo avião, e não pode mudar na subida.

    Se o servidor trocasse o id, tudo que o app já associou a ele localmente
    (as séries da sessão, o PR daquele exercício) apontaria para o nada.
    """
    momento = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    id_do_celular = str(uuid.uuid4())

    resposta = cliente.post(
        "/v1/sync/push",
        json={
            "operations": [
                {
                    "table": "exercise",
                    "op": "upsert",
                    "id": id_do_celular,
                    "client_updated_at": momento.isoformat(),
                    "data": {"name": "Remada curvada", "muscle_group": "costas"},
                }
            ]
        },
        headers=cabecalho(),
    )
    assert resposta.status_code == 200
    assert resposta.json()["applied"] == 1

    gravado = sessao.get(Exercise, uuid.UUID(id_do_celular))
    assert gravado is not None
    assert str(gravado.id) == id_do_celular
    assert gravado.name == "Remada curvada"
    # user_id vem do token, nunca do corpo.
    assert gravado.user_id == dono.id


def test_lote_fora_de_ordem_e_aplicado_na_ordem_das_chaves_estrangeiras(cliente, sessao, dono):
    """O app enfileira na ordem em que o dono tocou na tela.

    Resultado: a série pode vir antes da sessão e do exercício que ela
    referencia. O servidor reordena por SYNCABLE_MODELS; sem isso o INSERT da
    série violaria a FK e derrubaria o lote inteiro.
    """
    momento = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    id_exercicio = str(uuid.uuid4())
    id_treino = str(uuid.uuid4())
    id_serie = str(uuid.uuid4())

    resposta = cliente.post(
        "/v1/sync/push",
        json={
            "operations": [
                {
                    "table": "set_log",
                    "op": "upsert",
                    "id": id_serie,
                    "client_updated_at": momento.isoformat(),
                    "data": {
                        "session_id": id_treino,
                        "exercise_id": id_exercicio,
                        "set_number": 1,
                        "weight_kg": "60.00",
                        "reps": 12,
                        "performed_at": momento.isoformat(),
                    },
                },
                {
                    "table": "workout_session",
                    "op": "upsert",
                    "id": id_treino,
                    "client_updated_at": momento.isoformat(),
                    "data": {"started_at": momento.isoformat()},
                },
                {
                    "table": "exercise",
                    "op": "upsert",
                    "id": id_exercicio,
                    "client_updated_at": momento.isoformat(),
                    "data": {"name": "Agachamento"},
                },
            ]
        },
        headers=cabecalho(),
    )

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["applied"] == 3
    assert resposta.json()["rejected"] == []
    assert sessao.get(SetLog, uuid.UUID(id_serie)) is not None


def test_registro_de_outra_conta_vai_para_rejected_sem_abortar_o_lote(cliente, sessao, dono):
    """Uma operação rejeitada não pode derrubar o resto do lote.

    Se derrubasse, o app ficaria em laço: reenviar para sempre um lote que
    nunca passa, sem nunca subir as séries boas que estão dentro dele.
    """
    momento = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
    outro = UserAccount(
        id=uuid.uuid4(),
        email="outro@exemplo.com",
        password_hash="x",
        created_at=momento,
        updated_at=momento,
    )
    sessao.add(outro)
    sessao.commit()

    alheio = Exercise(
        id=uuid.uuid4(),
        user_id=outro.id,
        name="Nao e meu",
        created_at=momento,
        updated_at=momento,
        sync_version=1,
    )
    sessao.add(alheio)
    sessao.commit()

    resposta = cliente.post(
        "/v1/sync/push",
        json={
            "operations": [
                {
                    "table": "exercise",
                    "op": "upsert",
                    "id": str(alheio.id),
                    "client_updated_at": "2026-12-18T10:00:00+00:00",
                    "data": {"name": "Invadido"},
                },
                {
                    "table": "exercise",
                    "op": "upsert",
                    "id": str(uuid.uuid4()),
                    "client_updated_at": "2026-12-18T10:00:00+00:00",
                    "data": {"name": "Meu exercicio novo"},
                },
            ]
        },
        headers=cabecalho(),
    )

    dados = resposta.json()
    assert dados["applied"] == 1
    assert len(dados["rejected"]) == 1
    assert dados["rejected"][0]["id"] == str(alheio.id)
    sessao.refresh(alheio)
    assert alheio.name == "Nao e meu"


def test_tabela_desconhecida_e_barrada_na_borda(cliente):
    """Erro de contrato não entra na transação: 422 e nada aplicado."""
    resposta = cliente.post(
        "/v1/sync/push",
        json={
            "operations": [
                {
                    "table": "tabela_inventada",
                    "op": "upsert",
                    "id": str(uuid.uuid4()),
                    "client_updated_at": "2026-12-18T10:00:00+00:00",
                    "data": {},
                }
            ]
        },
        headers=cabecalho(),
    )
    assert resposta.status_code == 422


def test_idempotency_key_e_obrigatoria(cliente):
    """Sem a chave não há como distinguir retry de lote novo: recusar."""
    assert cliente.post("/v1/sync/push", json={"operations": []}).status_code == 422


def test_chave_de_idempotencia_vencida_nao_e_reaproveitada(cliente, sessao, dono):
    """Passado o TTL, a chave deixa de valer como retry de rede.

    Um push com a mesma chave 2 dias depois é um lote novo de verdade (o app
    pode ter reinstalado e sorteado o mesmo uuid é implausível, mas o TTL
    existe para a tabela não crescer para sempre no banco gratuito).
    """
    chave = cabecalho()
    corpo = {
        "operations": [
            {
                "table": "body_weight",
                "op": "upsert",
                "id": str(uuid.uuid4()),
                "client_updated_at": "2026-12-17T22:00:00+00:00",
                "data": {"weight_kg": "81.50", "measured_at": "2026-12-17T22:00:00+00:00"},
            }
        ]
    }

    with freeze_time("2026-12-17 22:00:00"):
        assert cliente.post("/v1/sync/push", json=corpo, headers=chave).status_code == 200

    # idempotency_ttl_hours padrão é 24h; três dias depois a chave já venceu.
    corpo["operations"][0]["id"] = str(uuid.uuid4())
    with freeze_time("2026-12-20 22:00:00"):
        resposta = cliente.post("/v1/sync/push", json=corpo, headers=chave)

    assert resposta.status_code == 200
    # Reaplicou de verdade, não devolveu a resposta velha.
    assert sessao.query(BodyWeight).count() == 2
