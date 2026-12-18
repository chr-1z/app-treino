"""Detecção e recálculo de recordes pessoais (PRs).

`detectar_prs` é pura: recebe as séries e devolve os recordes. Ela não sabe o
que é SQLAlchemy — aceita qualquer objeto que tenha os atributos
`weight_kg`, `reps`, `is_warmup` e `performed_at` (e, opcionalmente, `id`).
Isso é de propósito: nos testes dá para usar uma dataclass de três linhas em
vez de montar um banco inteiro.

`recalcular_prs` é a única parte que fala com o banco, e ela apenas aplica o
resultado da função pura. Toda a regra de negócio mora na função testável.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol, runtime_checkable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.metrics import estimated_1rm, volume
from app.models.entities import PersonalRecord, SetLog

# Os quatro tipos de recorde que o app mostra. A ordem é a de exibição.
TIPOS_DE_RECORDE: tuple[str, ...] = (
    "max_weight",
    "max_reps",
    "estimated_1rm",
    "max_volume",
)


@runtime_checkable
class SerieLike(Protocol):
    """O mínimo que `detectar_prs` precisa de uma série.

    SetLog do SQLAlchemy satisfaz isto, e qualquer dataclass de teste também.
    """

    # Propriedades em vez de atributos: um membro mutavel de Protocol e
    # invariante, entao `Decimal` (o tipo real de SetLog.weight_kg) nao
    # satisfaria `Decimal | float`. Somente-leitura e covariante, e
    # detectar_prs so le estes campos.
    @property
    def weight_kg(self) -> Decimal | float: ...

    @property
    def reps(self) -> int: ...

    @property
    def is_warmup(self) -> bool: ...

    @property
    def performed_at(self) -> datetime: ...


@dataclass(frozen=True)
class PRDetectado:
    """Um recorde encontrado na série histórica.

    `reps` acompanha o valor porque "120 kg" sozinho não diz nada: 120 kg x 1
    e 120 kg x 8 são conquistas muito diferentes. E `achieved_at` é o que
    permite a tela mostrar "seu recorde desde 14/03".
    """

    record_type: str
    value: float
    reps: int
    achieved_at: datetime
    set_log_id: uuid.UUID | None = None


# Como cada tipo de recorde extrai seu número de uma série.
_EXTRATORES = {
    "max_weight": lambda s: float(s.weight_kg),
    "max_reps": lambda s: float(s.reps),
    "estimated_1rm": lambda s: estimated_1rm(s.weight_kg, s.reps),
    "max_volume": lambda s: volume(s.weight_kg, s.reps),
}


def detectar_prs(series_do_exercicio: Sequence[SerieLike]) -> list[PRDetectado]:
    """Devolve o melhor registro de cada tipo de recorde, um por tipo.

    Regra 1 — aquecimento não conta. Séries com `is_warmup=True` são
    descartadas antes de qualquer cálculo. Motivo: aquecimento é feito com
    carga leve e MUITAS repetições (barra vazia x 20, por exemplo). Sem este
    filtro, o recorde de `max_reps` seria eternamente um aquecimento, e o
    gráfico de volume mostraria "progresso" sempre que o aquecimento fosse
    mais longo. O recorde tem que refletir esforço de trabalho, não
    preparação.

    Regra 2 — em caso de empate, prevalece a série MAIS ANTIGA. Se o usuário
    levantou 100 kg x 5 em março e repetiu exatamente 100 kg x 5 em junho, o
    recorde é de março: foi ali que a marca foi atingida pela primeira vez;
    junho apenas igualou. Isso também evita que a data do PR "ande" sozinha
    toda vez que o treino é repetido, o que faria a tela de recordes parecer
    progresso onde houve estabilidade.
    Na prática a regra é implementada por duas coisas juntas: percorrer a
    lista em ordem cronológica e trocar o campeão só com `>` estrito (nunca
    com `>=`).

    Séries com dados inválidos (peso ou reps <= 0) são ignoradas em silêncio:
    um registro sujo vindo do sync não deve derrubar a tela de recordes.
    """
    validas = [s for s in series_do_exercicio if not s.is_warmup]

    # Ordenação explícita: o sync pode entregar registros antigos depois dos
    # novos, e a regra do empate depende inteiramente da ordem cronológica.
    validas.sort(key=lambda s: s.performed_at)

    melhores: dict[str, PRDetectado] = {}

    for serie in validas:
        if float(serie.weight_kg) <= 0 or serie.reps <= 0:
            continue

        for tipo in TIPOS_DE_RECORDE:
            valor = _EXTRATORES[tipo](serie)
            atual = melhores.get(tipo)
            # `>` estrito: empate mantém o que já estava, que é o mais antigo.
            if atual is None or valor > atual.value:
                melhores[tipo] = PRDetectado(
                    record_type=tipo,
                    value=valor,
                    reps=serie.reps,
                    achieved_at=serie.performed_at,
                    set_log_id=getattr(serie, "id", None),
                )

    # Devolve na ordem de TIPOS_DE_RECORDE, não na ordem do dicionário, para a
    # resposta da API ser estável entre chamadas.
    return [melhores[t] for t in TIPOS_DE_RECORDE if t in melhores]


def recalcular_prs(
    db: Session,
    user_id: uuid.UUID,
    exercise_id: uuid.UUID,
) -> list[PersonalRecord]:
    """Reconstrói os PersonalRecord de um exercício a partir dos SetLog.

    Por que recalcular do zero em vez de ir ajustando: o usuário pode editar
    ou apagar uma série antiga (corrigir um peso digitado errado, por
    exemplo). Se o recorde tivesse sido só "atualizado no momento em que
    aconteceu", ele ficaria apontando para um dado que não existe mais. Varrer
    o histórico do exercício é barato (o índice ix_setlog_exercise_performed
    cobre exatamente esta consulta) e sempre dá o resultado certo.

    Chame esta função depois de aplicar um lote de sync ou uma edição de série.
    Ela faz flush, mas NÃO faz commit: quem controla a transação é quem chamou.
    """
    series = list(
        db.scalars(
            select(SetLog)
            .where(
                SetLog.user_id == user_id,
                SetLog.exercise_id == exercise_id,
                SetLog.deleted_at.is_(None),
            )
            .order_by(SetLog.performed_at)
        )
    )

    detectados = detectar_prs(series)

    existentes = {
        pr.record_type: pr
        for pr in db.scalars(
            select(PersonalRecord).where(
                PersonalRecord.user_id == user_id,
                PersonalRecord.exercise_id == exercise_id,
            )
        )
    }

    resultado: list[PersonalRecord] = []
    for pr in detectados:
        linha = existentes.pop(pr.record_type, None)
        if linha is None:
            linha = PersonalRecord(
                user_id=user_id,
                exercise_id=exercise_id,
                record_type=pr.record_type,
            )
            db.add(linha)
        # Numeric(8,2) no banco: arredondar aqui evita que o valor lido de
        # volta difira do que foi comparado em memória.
        linha.value = Decimal(f"{pr.value:.2f}")
        linha.reps = pr.reps
        linha.achieved_at = pr.achieved_at
        linha.set_log_id = pr.set_log_id
        linha.deleted_at = None
        linha.sync_version = (linha.sync_version or 0) + 1
        resultado.append(linha)

    # Sobrou recorde de um tipo que não existe mais (todas as séries daquele
    # exercício foram apagadas, por exemplo): exclusão lógica, nunca física,
    # senão o celular nunca ficaria sabendo que o recorde sumiu.
    from app.models.base import utcnow

    for orfao in existentes.values():
        if orfao.deleted_at is None:
            orfao.deleted_at = utcnow()
            orfao.sync_version = (orfao.sync_version or 0) + 1

    db.flush()
    return resultado
