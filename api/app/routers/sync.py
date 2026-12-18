"""Protocolo de sincronização offline-first.

Regra de ouro deste arquivo: o celular é a fonte da verdade. O servidor é um
espelho durável e o ponto de encontro entre o celular e o painel web. Ele
hiberna depois de 15 minutos parado (plano Free do Render), então timeout e
retry são o comportamento NORMAL, não a exceção — tudo aqui é escrito para
ser repetido sem estragar nada.

São duas rotas:
  GET  /v1/sync/pull  -> o que mudou no servidor desde o cursor do app
  POST /v1/sync/push  -> o que mudou no app desde a última subida
"""

import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.base import Base
from app.models.entities import SYNCABLE_MODELS, IdempotencyRecord
from app.schemas.sync import (
    PullResponse,
    PushRequest,
    PushResponse,
    RejectedOperation,
    SyncOperation,
)

# Autentica e, de quebra, barra qualquer escrita vinda da conta demo.
from app.security import block_demo_writes, get_current_user

router = APIRouter(prefix="/v1/sync", tags=["sync"])

settings = get_settings()

# Campos que o cliente NUNCA pode escrever diretamente. user_id é derivado do
# token (senão um usuário gravaria na conta de outro) e sync_version/updated_at
# são controlados pelo servidor para o cursor continuar confiável.
CAMPOS_PROTEGIDOS = frozenset({"user_id", "sync_version", "created_at", "updated_at"})


# --------------------------------------------------------------------------
# Ajudantes de tempo
# --------------------------------------------------------------------------


def _com_fuso(valor: datetime | None) -> datetime | None:
    """Garante datetime consciente de fuso, em UTC.

    Por que isso existe: em Postgres as colunas são TIMESTAMPTZ e voltam com
    fuso; em SQLite (usado nos testes) a mesma coluna volta ingênua. Comparar
    um datetime com fuso com um sem fuso levanta TypeError em Python, e esse
    erro apareceria só em um dos dois bancos. Então normalizamos tudo para
    UTC logo na entrada e na saída e o resto do arquivo não pensa mais nisso.
    """
    if valor is None:
        return None
    if valor.tzinfo is None:
        return valor.replace(tzinfo=UTC)
    return valor.astimezone(UTC)


def _agora() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------
# Conversão de valores vindos do JSON para os tipos das colunas
# --------------------------------------------------------------------------


def _converter(modelo: type[Base], campo: str, bruto: Any) -> Any:
    """Converte um valor do JSON para o tipo que a coluna espera.

    JSON só tem texto, número, booleano e nulo. O banco espera UUID, datetime
    com fuso e Decimal. Sem essa conversão o SQLAlchemy até aceitaria a string
    em alguns casos, e aí um peso de 102.5 kg viraria texto no banco e
    quebraria a soma do gráfico semanas depois — longe da causa.
    """
    coluna = modelo.__table__.columns.get(campo)
    if coluna is None or bruto is None:
        return bruto

    tipo = coluna.type.__class__.__name__

    if tipo in {"UUID", "Uuid"}:
        return bruto if isinstance(bruto, uuid.UUID) else uuid.UUID(str(bruto))
    if tipo == "DateTime":
        if isinstance(bruto, datetime):
            return _com_fuso(bruto)
        texto = str(bruto).replace("Z", "+00:00")
        return _com_fuso(datetime.fromisoformat(texto))
    if tipo == "Numeric":
        return bruto if isinstance(bruto, Decimal) else Decimal(str(bruto))
    if tipo == "Boolean":
        return bool(bruto)
    if tipo == "Integer":
        return int(bruto)
    return bruto


def _serializar(instancia: Any) -> dict[str, Any]:
    """Transforma uma linha do banco no dicionário que o app recebe.

    Decimal vira string de propósito: float de ponto flutuante transformaria
    102.5 em 102.49999999999999 na viagem de ida e volta, e o histórico de
    carga do dono ficaria com esses números feios para sempre.
    """
    saida: dict[str, Any] = {}
    for coluna in instancia.__table__.columns:
        valor = getattr(instancia, coluna.name)
        if isinstance(valor, uuid.UUID):
            saida[coluna.name] = str(valor)
        elif isinstance(valor, datetime):
            momento = _com_fuso(valor)
            saida[coluna.name] = momento.isoformat() if momento else None
        elif isinstance(valor, Decimal):
            saida[coluna.name] = str(valor)
        else:
            saida[coluna.name] = valor
    return saida


# --------------------------------------------------------------------------
# PULL
# --------------------------------------------------------------------------


@router.get("/pull", response_model=PullResponse)
def pull(
    db: Annotated[Session, Depends(get_db)],
    usuario: Annotated[Any, Depends(get_current_user)],
    since: Annotated[
        datetime | None,
        Query(description="Cursor da última sincronização (ISO 8601). Vazio = primeira carga."),
    ] = None,
    limit: Annotated[int | None, Query(ge=1, le=2000)] = None,
) -> PullResponse:
    """Devolve o que mudou no servidor desde `since`.

    POR QUE O CURSOR É UM TIMESTAMP E NUNCA UM OFFSET
    -------------------------------------------------
    Com offset (`LIMIT 500 OFFSET 500`) a paginação pressupõe que a ordem das
    linhas fica parada enquanto o app pagina. Ela não fica. Suponha 1000
    registros ordenados por updated_at; o app pega a página 1 (linhas 1-500) e,
    antes de pedir a página 2, o painel web edita a linha 10. Essa linha ganha
    updated_at novo, pula para o FIM da ordenação, e tudo que estava atrás dela
    anda uma posição para trás. A linha que estava na posição 501 passa para a
    500 — e o app, pedindo OFFSET 500, começa na 501 de novo e NUNCA VÊ aquela
    linha. Ela some do celular sem nenhum erro aparecer em lugar nenhum.

    Com cursor de timestamp isso não acontece: pedimos `updated_at > cursor`.
    A linha editada reaparece no fim (vem de novo, o que é inofensivo porque a
    aplicação é upsert idempotente), e nenhuma linha muda de lado em relação
    ao cursor sem que o cursor a alcance. Perder linha é inaceitável;
    reenviar linha é só banda.
    """
    tamanho = limit or settings.sync_page_size
    desde = _com_fuso(since)

    # Primeiro buscamos limit+1 por tabela. O registro excedente não vai na
    # resposta: ele só serve para saber se ainda sobrou coisa (has_more) sem
    # precisar de um COUNT(*) separado, que no Render Free custa caro.
    brutos: dict[str, list[Any]] = {}
    # Para cada tabela que encheu a página, guardamos o updated_at da linha
    # excedente (a de número limit+1). Ela diz se o instante do último item
    # entregue ainda tem continuação do outro lado da borda.
    excedente: dict[str, datetime | None] = {}

    for nome, modelo in SYNCABLE_MODELS.items():
        consulta = select(modelo).where(modelo.user_id == usuario.id)
        if desde is not None:
            consulta = consulta.where(modelo.updated_at > desde)
        # Ordem secundária pelo id: dois registros podem ter o mesmo
        # updated_at ao milissegundo, e sem desempate estável a ordem entre
        # eles muda de consulta para consulta.
        consulta = consulta.order_by(modelo.updated_at.asc(), modelo.id.asc()).limit(tamanho + 1)

        linhas: list[Any] = list(db.execute(consulta).scalars())
        if len(linhas) > tamanho:
            excedente[nome] = _com_fuso(linhas[tamanho].updated_at)
            linhas = linhas[:tamanho]
        brutos[nome] = linhas

    def _maior(linhas: list[Any]) -> datetime | None:
        momentos = [_com_fuso(linha.updated_at) for linha in linhas]
        return max((m for m in momentos if m is not None), default=None)

    if excedente:
        # Aqui mora a parte sutil. São seis tabelas paginadas em paralelo, mas
        # UM cursor só para todas. Se o cursor fosse o maior updated_at global,
        # uma tabela que encheu a página pararia num instante ANTERIOR a esse
        # máximo, e o próximo pull (que pede `> cursor`) pularia justamente o
        # que ficou de fora dela. Então o cursor tem que ser o MENOR entre os
        # finais das tabelas truncadas, e tudo que estiver depois disso é
        # cortado de todas as tabelas — vem no próximo pull.
        finais = [m for nome in excedente if (m := _maior(brutos[nome])) is not None]
        corte = min(finais) if finais else None

        if corte is not None:
            # Empate na borda: se a linha excedente tem exatamente o mesmo
            # updated_at da última entregue, o grupo de empatados está cortado
            # ao meio. Avançar o cursor para esse instante faria as que
            # ficaram de fora sumirem (o próximo pull pede estritamente `>`),
            # então recuamos o corte para antes do grupo e ele volta inteiro
            # na próxima página.
            for nome, momento_extra in excedente.items():
                if momento_extra is not None and momento_extra == corte:
                    anteriores = [
                        m
                        for linha in brutos[nome]
                        if (m := _com_fuso(linha.updated_at)) is not None and m < corte
                    ]
                    # Página inteira formada por um único grupo empatado: não
                    # há para onde recuar sem devolver página vazia e travar o
                    # app, então mantemos o corte. Com limit >= 500 isso
                    # exigiria 500 gravações no mesmo milissegundo.
                    if anteriores:
                        corte = max(anteriores)
                    break

            for nome in brutos:
                brutos[nome] = [
                    linha
                    for linha in brutos[nome]
                    if (_com_fuso(linha.updated_at) or corte) <= corte
                ]

        proximo = corte
        tem_mais = True
    else:
        todos = [m for linhas in brutos.values() if (m := _maior(linhas)) is not None]
        proximo = max(todos, default=None)
        tem_mais = False

    # O cursor NUNCA retrocede: se o lote veio vazio (nada mudou), devolvemos
    # o cursor que o app já tinha, em vez de None. Devolver None faria o app
    # recomeçar do zero no próximo pull e rebaixar o progresso dele.
    if proximo is None or desde is not None and proximo < desde:
        proximo = desde

    # Os excluídos (deleted_at preenchido) vêm nos mesmos arrays, como
    # lápides: é assim que o app descobre que precisa apagar a linha local.
    # Omiti-los faria a exclusão feita na web nunca chegar no celular.
    mudancas = {nome: [_serializar(linha) for linha in linhas] for nome, linhas in brutos.items()}

    return PullResponse(changes=mudancas, next_cursor=proximo, has_more=tem_mais)


# --------------------------------------------------------------------------
# PUSH
# --------------------------------------------------------------------------


def _aplicar_operacao(
    db: Session,
    operacao: SyncOperation,
    usuario: Any,
    origem: str,
    momento: datetime,
) -> str | None:
    """Aplica uma operação. Devolve None se aplicou, ou o motivo da rejeição.

    Nada de commit aqui dentro: quem commita é o push, uma vez só, no fim.
    """
    modelo = SYNCABLE_MODELS[operacao.table]

    try:
        identificador = uuid.UUID(operacao.id)
    except (ValueError, AttributeError, TypeError):
        return f"id inválido: {operacao.id!r} não é um UUID"

    existente = db.get(modelo, identificador)
    cliente_em = _com_fuso(operacao.client_updated_at)

    if existente is not None:
        # Dono errado: nem confirmamos que o registro existe no motivo, para
        # não virar uma forma de descobrir ids de outras contas.
        if existente.user_id != usuario.id:
            return "registro não pertence ao usuário autenticado"

        servidor_em = _com_fuso(existente.updated_at)

        # RESOLUÇÃO DE CONFLITO
        # ---------------------
        # Vence o updated_at mais recente. NO EMPATE, O CELULAR VENCE.
        # Por quê: o empate acontece quando os dois lados gravaram dentro da
        # mesma granularidade de relógio, e nesse caso o celular é a escrita
        # com mais contexto — é nele que a série é registrada na hora, com o
        # peso que estava de fato na barra, enquanto a web costuma ser um
        # ajuste feito depois, de memória. Então a comparação é `<`, e não
        # `<=`: só rejeitamos quando o cliente é ESTRITAMENTE mais antigo.
        if servidor_em is not None and cliente_em is not None and cliente_em < servidor_em:
            return (
                "conflito: o servidor tem uma versão mais recente "
                f"({servidor_em.isoformat()} > {cliente_em.isoformat()})"
            )
        # Empate vindo do painel web perde para o que o celular já gravou:
        # a regra é "no empate ganha o celular", não "no empate ganha quem
        # chegou por último".
        if origem == "web" and servidor_em is not None and cliente_em == servidor_em:
            return "conflito: empate de horário resolvido a favor do celular"

        if operacao.op == "delete":
            # Exclusão lógica. Um DELETE físico sumiria sem deixar lápide e o
            # outro lado nunca saberia que precisa apagar a cópia local.
            existente.deleted_at = momento
        else:
            for campo, bruto in operacao.data.items():
                if campo in CAMPOS_PROTEGIDOS or campo == "id":
                    continue
                if campo not in modelo.__table__.columns:
                    return f"campo desconhecido em {operacao.table}: {campo!r}"
                try:
                    setattr(existente, campo, _converter(modelo, campo, bruto))
                except (ValueError, TypeError, InvalidOperation) as erro:
                    return f"valor inválido em {campo!r}: {erro}"
            # Um upsert ressuscita o registro de propósito: se o app voltou a
            # mandar dados dele, é porque o dono desfez a exclusão no celular.
            existente.deleted_at = None

        existente.sync_version = (existente.sync_version or 0) + 1
        existente.updated_at = momento
        return None

    # Registro novo -----------------------------------------------------
    if operacao.op == "delete":
        # Apagar algo que nunca chegou aqui não é erro: o app pode ter criado
        # e apagado offline, e o push traz as duas operações. Gravamos a
        # lápide para o painel web também saber que aquele id está morto.
        valores: dict[str, Any] = {}
    else:
        valores = {}
        for campo, bruto in operacao.data.items():
            if campo in CAMPOS_PROTEGIDOS or campo == "id":
                continue
            if campo not in modelo.__table__.columns:
                return f"campo desconhecido em {operacao.table}: {campo!r}"
            try:
                valores[campo] = _converter(modelo, campo, bruto)
            except (ValueError, TypeError, InvalidOperation) as erro:
                return f"valor inválido em {campo!r}: {erro}"

    novo = modelo(
        # O id vem do cliente e é preservado exatamente como veio. É isso que
        # faz o registro criado em modo avião continuar sendo o MESMO registro
        # depois da sincronização: as fotos, os PRs e as séries que o app já
        # apontou para esse id continuam apontando para ele.
        id=identificador,
        user_id=usuario.id,
        created_at=momento,
        updated_at=momento,
        sync_version=1,
        deleted_at=momento if operacao.op == "delete" else None,
        **valores,
    )
    db.add(novo)
    # flush (não commit) para a próxima operação do lote já enxergar este
    # registro: um set_log do mesmo lote referencia a sessão criada acima.
    db.flush()
    return None


def _cursor_do_servidor(db: Session, usuario: Any) -> datetime | None:
    """Maior updated_at do usuário em todas as tabelas sincronizáveis.

    É monotônico por construção (updated_at só cresce), então serve como
    cursor que o app pode guardar sem medo de retroceder.
    """
    maiores: list[datetime] = []
    for modelo in SYNCABLE_MODELS.values():
        valor = db.execute(
            select(func.max(modelo.updated_at)).where(modelo.user_id == usuario.id)
        ).scalar()
        momento = _com_fuso(valor)
        if momento is not None:
            maiores.append(momento)
    return max(maiores, default=None)


@router.post("/push", response_model=PushResponse, dependencies=[Depends(block_demo_writes)])
def push(
    corpo: PushRequest,
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            description="UUID gerado pelo app para este lote. Obrigatório.",
        ),
    ],
    db: Annotated[Session, Depends(get_db)],
    usuario: Annotated[Any, Depends(get_current_user)],
) -> PushResponse:
    """Aplica um lote de alterações vindas do app.

    O lote inteiro vai em UMA transação: ou tudo é aplicado, ou nada. Meio
    lote aplicado seria o pior resultado possível — o app acharia que subiu
    tudo e o histórico ficaria com buracos que ninguém percebe na hora.

    Operações individualmente rejeitadas (conflito, dono errado, campo
    inválido) NÃO abortam a transação: elas voltam em `rejected` para o app
    resolver. Abortar o lote por causa de uma série conflitante deixaria o
    app em laço infinito, reenviando para sempre um lote que nunca passa.
    """
    try:
        chave = uuid.UUID(idempotency_key)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key precisa ser um UUID",
        ) from None

    agora = _agora()
    limite_ttl = agora - timedelta(hours=settings.idempotency_ttl_hours)

    # IDEMPOTÊNCIA
    # ------------
    # Este é o coração da convivência com a hibernação do Render. O caminho
    # ruim é: o app manda o lote, o servidor aplica e commita, e a resposta
    # se perde porque a conexão caiu. O app, sem resposta, repete o lote. Sem
    # este registro, as 12 séries do treino viravam 24.
    ja_processado = db.get(IdempotencyRecord, chave)
    if ja_processado is not None:
        pertence = ja_processado.user_id == usuario.id
        criado_em = _com_fuso(ja_processado.created_at)
        dentro_do_ttl = criado_em is not None and criado_em >= limite_ttl
        if pertence and dentro_do_ttl:
            # Devolve a resposta ORIGINAL, byte por byte, sem reaplicar nada.
            # O app precisa ver o mesmo `applied` e as mesmas rejeições de
            # antes, senão a tela de diagnóstico mudaria sozinha no retry.
            return PushResponse.model_validate(json.loads(ja_processado.response_body))
        if pertence:
            # Passou do TTL: a chave é velha demais para ser um retry de rede.
            # Limpamos para a chave poder ser reaproveitada e seguimos adiante.
            db.delete(ja_processado)
            db.flush()
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key já usada por outra conta",
            )

    aplicadas = 0
    rejeitadas: list[RejectedOperation] = []

    # As operações são aplicadas na ordem de SYNCABLE_MODELS, não na ordem em
    # que vieram no JSON. Motivo: chave estrangeira. Um set_log aponta para
    # workout_session e exercise; se o app mandar o set_log antes da sessão
    # (o que acontece, porque ele enfileira na ordem em que o dono tocou na
    # tela), inserir nessa ordem violaria a FK e derrubaria o lote inteiro.
    ordem = {nome: posicao for posicao, nome in enumerate(SYNCABLE_MODELS)}
    operacoes = sorted(enumerate(corpo.operations), key=lambda par: (ordem[par[1].table], par[0]))

    try:
        for _, operacao in operacoes:
            motivo = _aplicar_operacao(db, operacao, usuario, corpo.origin, agora)
            if motivo is None:
                aplicadas += 1
            else:
                rejeitadas.append(
                    RejectedOperation(id=operacao.id, table=operacao.table, reason=motivo)
                )

        db.flush()
        resposta = PushResponse(
            applied=aplicadas,
            rejected=rejeitadas,
            server_cursor=_cursor_do_servidor(db, usuario),
        )

        # O registro de idempotência é gravado DENTRO da mesma transação das
        # escritas. Se fosse em outra, existiria uma janela em que o lote foi
        # aplicado mas a chave não ficou registrada — e o retry duplicaria
        # tudo, que é exatamente o que este mecanismo existe para impedir.
        db.add(
            IdempotencyRecord(
                key=chave,
                user_id=usuario.id,
                response_body=resposta.model_dump_json(),
                created_at=agora,
            )
        )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as erro:  # noqa: BLE001 - erro inesperado desfaz o lote inteiro
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"lote não aplicado: {erro}",
        ) from erro

    return resposta
