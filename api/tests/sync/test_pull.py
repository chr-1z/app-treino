# O QUE ESTE GRUPO PROTEGE
# ------------------------
# A descida de dados do servidor para o celular: paginação por cursor de
# timestamp (nenhuma linha pode sumir), propagação de exclusão lógica por
# lápide, e a garantia de que o cursor nunca anda para trás.
#
# POR QUE SQLITE EM MEMÓRIA AQUI
# ------------------------------
# Em CI o alvo é Postgres em container, porque é o banco que roda em produção
# e é só nele que TIMESTAMPTZ, UUID nativo e chave estrangeira se comportam
# como de verdade. Neste ambiente não existe Postgres, então usamos SQLite em
# memória: sobe instantâneo, isola cada teste e cobre a lógica do protocolo,
# que é o que importa aqui. Fuso de coluna e concorrência real ficam para CI.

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


def test_primeira_carga_traz_tudo_e_devolve_o_maior_updated_at(cliente, sessao, dono):
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    criar_exercicio(sessao, dono, base)
    criar_peso(sessao, dono, base.replace(hour=9))

    dados = cliente.get("/v1/sync/pull").json()

    # Todas as chaves vêm sempre, mesmo vazias: o app não precisa testar
    # a existência de cada tabela antes de iterar.
    assert set(dados["changes"]) == {
        "exercise",
        "workout_session",
        "set_log",
        "personal_record",
        "body_weight",
        "health_metric",
    }
    assert len(dados["changes"]["exercise"]) == 1
    assert len(dados["changes"]["body_weight"]) == 1
    assert dados["has_more"] is False
    # O cursor é o maior updated_at do lote (09:00), não a hora atual.
    assert datetime.fromisoformat(dados["next_cursor"]) == base.replace(hour=9)


def test_pull_so_enxerga_os_registros_do_usuario_autenticado(cliente, sessao, dono):
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    outro = UserAccount(
        id=uuid.uuid4(),
        email="outro@exemplo.com",
        password_hash="x",
        created_at=base,
        updated_at=base,
    )
    sessao.add(outro)
    sessao.commit()
    sessao.add(
        Exercise(
            id=uuid.uuid4(),
            user_id=outro.id,
            name="Do outro",
            created_at=base,
            updated_at=base,
            sync_version=1,
        )
    )
    criar_exercicio(sessao, dono, base, nome="Meu")
    sessao.commit()

    dados = cliente.get("/v1/sync/pull").json()
    nomes = [linha["name"] for linha in dados["changes"]["exercise"]]
    assert nomes == ["Meu"]


def test_exclusao_logica_vem_como_lapide_e_nao_ressuscita_no_pull_seguinte(cliente, sessao, dono):
    """A exclusão precisa VIAJAR, e viajar uma vez só.

    Se o registro excluído fosse omitido do pull, o celular nunca saberia que
    o dono apagou aquele exercício no painel web — a linha ficaria lá para
    sempre. Por isso ele vem no mesmo array, com deleted_at preenchido.
    E depois de passar, não pode voltar: se o próximo pull o trouxesse de
    novo sem a lápide, ele ressuscitaria no celular.
    """
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    exercicio = criar_exercicio(sessao, dono, base)

    # O app já sincronizou até aqui.
    primeiro = cliente.get("/v1/sync/pull").json()
    assert primeiro["changes"]["exercise"][0]["deleted_at"] is None
    cursor = primeiro["next_cursor"]

    # Agora o dono apaga pelo painel web (exclusão lógica).
    momento_exclusao = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    exercicio.deleted_at = momento_exclusao
    exercicio.updated_at = momento_exclusao
    exercicio.sync_version += 1
    sessao.commit()

    segundo = cliente.get("/v1/sync/pull", params={"since": cursor}).json()
    lapides = segundo["changes"]["exercise"]
    assert len(lapides) == 1
    assert lapides[0]["id"] == str(exercicio.id)
    assert datetime.fromisoformat(lapides[0]["deleted_at"]) == momento_exclusao

    # Terceiro pull, nada mudou desde o segundo: o excluído NÃO volta.
    terceiro = cliente.get("/v1/sync/pull", params={"since": segundo["next_cursor"]}).json()
    assert terceiro["changes"]["exercise"] == []
    assert terceiro["has_more"] is False


def test_pull_paginado_com_registro_alterado_no_meio_nao_perde_nenhuma_linha(cliente, sessao, dono):
    """O teste que justifica o cursor de timestamp em vez de offset.

    Dez pesagens. O app pagina de 4 em 4. Entre a primeira e a segunda página,
    o painel web edita uma linha que JÁ tinha sido entregue — ela ganha
    updated_at novo e, numa paginação por OFFSET, empurraria as seguintes uma
    posição para trás, fazendo uma delas nunca aparecer. Com cursor isso não
    acontece: ao final, as dez linhas distintas chegaram.
    """
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    pesagens = []
    for indice in range(10):
        momento = base.replace(day=1 + indice)
        pesagens.append(criar_peso(sessao, dono, momento, kg=f"{80 + indice}.00"))

    vistos: set[str] = set()
    cursor = None
    alterou = False

    for _ in range(10):  # teto de segurança para não girar para sempre
        parametros = {"limit": 4}
        if cursor:
            parametros["since"] = cursor
        pagina = cliente.get("/v1/sync/pull", params=parametros).json()

        for linha in pagina["changes"]["body_weight"]:
            vistos.add(linha["id"])

        cursor = pagina["next_cursor"]

        # A edição acontece exatamente no meio da paginação, que é o momento
        # em que o offset quebraria.
        if not alterou:
            alterou = True
            alvo = pesagens[1]
            alvo.weight_kg = "99.00"
            alvo.updated_at = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
            alvo.sync_version += 1
            sessao.commit()

        if not pagina["has_more"]:
            break

    assert len(vistos) == 10, "alguma pesagem sumiu entre as páginas"


def test_has_more_sinaliza_que_ainda_sobrou_coisa(cliente, sessao, dono):
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    for indice in range(5):
        criar_peso(sessao, dono, base.replace(day=1 + indice))

    pagina = cliente.get("/v1/sync/pull", params={"limit": 2}).json()
    assert pagina["has_more"] is True
    assert len(pagina["changes"]["body_weight"]) == 2


def test_o_cursor_nunca_retrocede(cliente, sessao, dono):
    """Cursor que anda para trás é dado reprocessado ou perdido.

    Dois casos cobertos: (1) pull sem nada novo devolve o mesmo cursor, nunca
    nulo — devolver nulo faria o app recomeçar do zero; (2) a sequência de
    cursores ao longo de vários pulls é monotonicamente crescente.
    """
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    criar_peso(sessao, dono, base)

    cursores = []
    cursor = None
    for dia in range(2, 6):
        parametros = {} if cursor is None else {"since": cursor}
        pagina = cliente.get("/v1/sync/pull", params=parametros).json()
        cursor = pagina["next_cursor"]
        cursores.append(datetime.fromisoformat(cursor))

        # Pull vazio no meio do caminho: nada mudou desde o anterior.
        vazio = cliente.get("/v1/sync/pull", params={"since": cursor}).json()
        assert vazio["next_cursor"] is not None, "cursor não pode virar nulo"
        assert datetime.fromisoformat(vazio["next_cursor"]) == datetime.fromisoformat(cursor)

        criar_peso(sessao, dono, base.replace(day=dia))

    assert cursores == sorted(cursores)
    assert len(set(cursores)) == len(cursores)


def test_limite_invalido_e_recusado(cliente):
    """Limite sem teto estouraria os 512 MB do Render Free."""
    assert cliente.get("/v1/sync/pull", params={"limit": 0}).status_code == 422
    assert cliente.get("/v1/sync/pull", params={"limit": 999999}).status_code == 422
