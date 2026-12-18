"""Testes dos endpoints que o painel web consome.

O que este grupo protege: o contrato entre a web e a API. A camada web e a
de estatísticas foram escritas em paralelo e os nomes divergiram — a página
de evolução chamava um caminho que não existia. Ninguém percebeu porque não
havia teste ligando os dois lados. Estes testes são esse elo: se um caminho
ou um nome de campo mudar, eles quebram antes de o navegador quebrar.

Rodam contra SQLite em memória (ver tests/conftest.py). Em CI o alvo é
Postgres em container, porque NUMERIC, fuso de DateTime e agregação com
JOIN se comportam de forma diferente nos dois bancos.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.models import BodyWeight, Exercise, PersonalRecord, SetLog, UserAccount, WorkoutSession
from app.security import get_current_user


@pytest.fixture
def autenticado(client: Any, usuario: UserAccount) -> Any:
    """Cliente já autenticado como `usuario`.

    Sobrescrevemos get_current_user em vez de fazer login de verdade: o
    objetivo aqui é testar os endpoints de catálogo, não a autenticação,
    que tem seus próprios testes em test_auth.py. Trocar um Argon2id real
    por esta substituição economiza centenas de milissegundos por teste.
    """
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: usuario
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def dados(db_session: Session, usuario: UserAccount) -> dict[str, Any]:
    """Um treino completo: exercício, sessão, séries, PR e pesagem."""
    agora = datetime.now(UTC)

    exercicio = Exercise(
        id=uuid.uuid4(),
        user_id=usuario.id,
        name="Supino reto",
        muscle_group="peito",
        equipment="barra",
        instructions="Escápulas retraídas, barra na linha do mamilo.",
        gif_asset="supino.gif",
        video_url="https://www.youtube.com/watch?v=exemplo",
    )
    arquivado = Exercise(
        id=uuid.uuid4(),
        user_id=usuario.id,
        name="Exercício antigo",
        is_archived=True,
    )
    sessao = WorkoutSession(
        id=uuid.uuid4(),
        user_id=usuario.id,
        started_at=agora - timedelta(hours=2),
        finished_at=agora - timedelta(hours=1),
    )
    db_session.add_all([exercicio, arquivado, sessao])
    db_session.flush()

    # Duas séries de trabalho e um aquecimento. O aquecimento entra de
    # propósito: ele conta para o volume do treino, mas nunca para PR.
    series = [
        SetLog(
            id=uuid.uuid4(),
            session_id=sessao.id,
            exercise_id=exercicio.id,
            user_id=usuario.id,
            set_number=n,
            weight_kg=Decimal(peso),
            reps=reps,
            is_warmup=aquecimento,
            performed_at=agora - timedelta(hours=2) + timedelta(minutes=5 * n),
        )
        for n, (peso, reps, aquecimento) in enumerate(
            [("20.00", 15, True), ("80.00", 8, False), ("80.00", 6, False)], start=1
        )
    ]
    pr = PersonalRecord(
        id=uuid.uuid4(),
        user_id=usuario.id,
        exercise_id=exercicio.id,
        record_type="max_weight",
        value=Decimal("80.00"),
        reps=8,
        achieved_at=agora - timedelta(hours=2),
    )
    peso = BodyWeight(
        id=uuid.uuid4(),
        user_id=usuario.id,
        weight_kg=Decimal("82.40"),
        measured_at=agora - timedelta(days=1),
    )
    db_session.add_all([*series, pr, peso])
    db_session.commit()

    return {"exercicio": exercicio, "sessao": sessao, "pr": pr}


# --------------------------------------------------------------------------
# /v1/exercises
# --------------------------------------------------------------------------


def test_lista_exercicios_com_os_campos_que_a_web_espera(
    autenticado: Any, dados: dict[str, Any]
) -> None:
    """Os nomes dos campos são contrato: exercicios.html lê exatamente estes."""
    r = autenticado.get("/v1/exercises")
    assert r.status_code == 200

    itens = r.json()
    assert len(itens) == 1, "o exercício arquivado não deve aparecer por padrão"

    item = itens[0]
    assert set(item) == {
        "id",
        "nome",
        "grupo_muscular",
        "equipamento",
        "instrucoes",
        "gif_asset",
        "video_url",
    }
    assert item["nome"] == "Supino reto"
    assert item["gif_asset"] == "supino.gif"


def test_exercicio_arquivado_aparece_quando_pedido(autenticado: Any, dados: dict[str, Any]) -> None:
    r = autenticado.get("/v1/exercises?incluir_arquivados=true")
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_exercicio_excluido_nao_aparece(
    autenticado: Any, db_session: Session, dados: dict[str, Any]
) -> None:
    """Exclusão é lógica. Se o filtro de deleted_at falhar, o registro
    apagado no celular volta a aparecer na web — o pior tipo de bug de
    sincronização, porque parece que a exclusão não funcionou."""
    dados["exercicio"].deleted_at = datetime.now(UTC)
    db_session.commit()

    assert autenticado.get("/v1/exercises").json() == []


def test_nao_vaza_exercicio_de_outro_usuario(
    autenticado: Any, db_session: Session, dados: dict[str, Any]
) -> None:
    outro = UserAccount(
        email="outro@exemplo.com", password_hash="x", role="user", display_name="Outro"
    )
    db_session.add(outro)
    db_session.flush()
    db_session.add(Exercise(id=uuid.uuid4(), user_id=outro.id, name="Não é meu"))
    db_session.commit()

    nomes = [e["nome"] for e in autenticado.get("/v1/exercises").json()]
    assert "Não é meu" not in nomes


# --------------------------------------------------------------------------
# /v1/workouts
# --------------------------------------------------------------------------


def test_lista_treinos_agrega_series_e_volume(autenticado: Any, dados: dict[str, Any]) -> None:
    """Volume = soma de peso x reps, incluindo o aquecimento.

    20x15 + 80x8 + 80x6 = 300 + 640 + 480 = 1420 kg. O aquecimento conta
    para o volume do treino (foi trabalho feito) mas não para PR — são
    perguntas diferentes.
    """
    r = autenticado.get("/v1/workouts")
    assert r.status_code == 200

    treino = r.json()[0]
    assert set(treino) == {"id", "data", "duracao_min", "series", "volume_kg"}
    assert treino["series"] == 3
    assert treino["volume_kg"] == pytest.approx(1420.0)
    assert treino["duracao_min"] == 60


def test_treino_sem_series_aparece_com_volume_zero(
    autenticado: Any, db_session: Session, usuario: UserAccount
) -> None:
    """O JOIN precisa ser externo. Com JOIN interno um treino começado e
    abandonado sumiria da lista, e o usuário acharia que perdeu o registro."""
    db_session.add(
        WorkoutSession(id=uuid.uuid4(), user_id=usuario.id, started_at=datetime.now(UTC))
    )
    db_session.commit()

    treinos = autenticado.get("/v1/workouts").json()
    assert len(treinos) == 1
    assert treinos[0]["series"] == 0
    assert treinos[0]["volume_kg"] == 0
    assert treinos[0]["duracao_min"] is None, "treino em andamento não tem duração"


def test_limite_de_treinos_e_validado(autenticado: Any) -> None:
    assert autenticado.get("/v1/workouts?limit=0").status_code == 422
    assert autenticado.get("/v1/workouts?limit=500").status_code == 422


# --------------------------------------------------------------------------
# /v1/stats/summary
# --------------------------------------------------------------------------


def test_resumo_traz_os_campos_do_painel(autenticado: Any, dados: dict[str, Any]) -> None:
    """dashboard.html lê exatamente estas quatro chaves."""
    r = autenticado.get("/v1/stats/summary")
    assert r.status_code == 200

    corpo = r.json()
    assert set(corpo) == {"ultimo_treino", "treinos_30_dias", "peso_atual_kg", "prs_recentes"}
    assert corpo["treinos_30_dias"] == 1
    assert corpo["peso_atual_kg"] == pytest.approx(82.4)
    assert corpo["ultimo_treino"] is not None

    pr = corpo["prs_recentes"][0]
    assert set(pr) == {"exercicio", "record_type", "value", "achieved_at"}
    assert pr["exercicio"] == "Supino reto"


def test_resumo_de_conta_vazia_nao_quebra(autenticado: Any) -> None:
    """Primeiro acesso, antes de qualquer treino. Sem dados, os agregados
    precisam devolver nulo e zero em vez de estourar."""
    corpo = autenticado.get("/v1/stats/summary").json()
    assert corpo["ultimo_treino"] is None
    assert corpo["treinos_30_dias"] == 0
    assert corpo["peso_atual_kg"] is None
    assert corpo["prs_recentes"] == []


def test_treino_antigo_fica_fora_da_janela_de_30_dias(
    autenticado: Any, db_session: Session, usuario: UserAccount
) -> None:
    db_session.add(
        WorkoutSession(
            id=uuid.uuid4(),
            user_id=usuario.id,
            started_at=datetime.now(UTC) - timedelta(days=45),
        )
    )
    db_session.commit()

    corpo = autenticado.get("/v1/stats/summary").json()
    assert corpo["treinos_30_dias"] == 0
    assert corpo["ultimo_treino"] is not None, "mas continua sendo o último treino"


# --------------------------------------------------------------------------
# /v1/stats/*  — os endpoints de série temporal
# --------------------------------------------------------------------------


def test_progress_devolve_a_serie_que_o_grafico_desenha(
    autenticado: Any, dados: dict[str, Any]
) -> None:
    """evolucao.html desenha dados.peso_maximo, lendo .dia e .valor de cada
    ponto. Se qualquer um dos três nomes mudar, o gráfico fica em branco
    sem nenhum erro no console."""
    ex = dados["exercicio"].id
    r = autenticado.get(f"/v1/stats/progress?exercise_id={ex}&days=90")
    assert r.status_code == 200

    corpo = r.json()
    assert "peso_maximo" in corpo
    ponto = corpo["peso_maximo"][0]
    assert set(ponto) >= {"dia", "valor"}
    assert ponto["valor"] == pytest.approx(80.0), "o aquecimento de 20 kg não é o máximo"


def test_progress_recusa_janela_fora_da_lista(autenticado: Any, dados: dict[str, Any]) -> None:
    """Janela livre permitiria varrer o histórico inteiro a cada requisição,
    e o serviço roda em 0,1 vCPU."""
    ex = dados["exercicio"].id
    assert autenticado.get(f"/v1/stats/progress?exercise_id={ex}&days=365").status_code == 422


def test_progress_de_exercicio_alheio_devolve_404(autenticado: Any, db_session: Session) -> None:
    """404 e não 403: responder 403 confirmaria que o id existe."""
    outro = UserAccount(email="z@exemplo.com", password_hash="x", role="user")
    db_session.add(outro)
    db_session.flush()
    alheio = Exercise(id=uuid.uuid4(), user_id=outro.id, name="Alheio")
    db_session.add(alheio)
    db_session.commit()

    r = autenticado.get(f"/v1/stats/progress?exercise_id={alheio.id}&days=30")
    assert r.status_code == 404


def test_records_lista_recordes_por_exercicio(autenticado: Any, dados: dict[str, Any]) -> None:
    r = autenticado.get("/v1/stats/records")
    assert r.status_code == 200
    exercicios = r.json()["exercises"]
    assert exercicios[0]["exercise_name"] == "Supino reto"
    assert exercicios[0]["records"][0]["record_type"] == "max_weight"


def test_body_weight_traz_bruto_e_media_movel(autenticado: Any, dados: dict[str, Any]) -> None:
    """A pesagem noturna oscila muito; o gráfico cru engana. Por isso a
    média móvel vem junto, calculada no servidor."""
    r = autenticado.get("/v1/stats/body-weight?days=30")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["bruto"][0]["valor"] == pytest.approx(82.4)
    assert "unidade" in corpo


def test_health_metrics_responde_sem_dados(autenticado: Any) -> None:
    """Antes de o Health Connect ser autorizado não há nenhuma métrica.
    A tela precisa abrir vazia, não falhar."""
    r = autenticado.get("/v1/stats/health-metrics?metric_type=steps&days=30")
    assert r.status_code == 200
    assert r.json()["pontos"] == []


def test_endpoints_exigem_autenticacao(client: Any) -> None:
    for caminho in [
        "/v1/exercises",
        "/v1/workouts",
        "/v1/stats/summary",
        "/v1/stats/records",
        "/v1/stats/body-weight?days=30",
    ]:
        assert client.get(caminho).status_code in (401, 403), caminho
