"""Popula a conta de demonstração com ~6 meses de treino verossímil.

Para que serve: a conta demo é somente leitura e existe para alguém abrir o
app e ver os gráficos funcionando. Com banco vazio, todo gráfico aparece em
branco e parece quebrado.

Por que determinístico (random.seed fixo): rodar o seed de novo tem de dar
exatamente os mesmos números, senão um teste de gráfico que passa hoje
quebra amanhã sem ninguém ter mudado nada.

Por que apaga antes de criar: este script roda no deploy. Sem a limpeza,
cada deploy empilharia mais seis meses de treino em cima dos anteriores.
"""

from __future__ import annotations

import math
import random
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.volume import sugerir_secundarios
from app.models import (
    BodyWeight,
    Exercise,
    PersonalRecord,
    RefreshToken,
    SetLog,
    UserAccount,
    WorkoutSession,
)
from app.security import hash_password

EMAIL_DEMO = "demo@apptreino.dev"
SENHA_DEMO = "demo1234"  # pública de propósito: é uma conta somente leitura
DIAS = 180

# (nome, grupo, equipamento, carga inicial em kg, ganho por semana em kg)
# O ganho por semana é diferente por exercício porque agachamento e rosca
# direta não evoluem no mesmo ritmo — um gráfico com a mesma inclinação em
# todos os exercícios denuncia na hora que o dado é falso.
EXERCICIOS = [
    (
        "Agachamento livre",
        "pernas",
        "barra",
        70.0,
        1.2,
        "agachamento.gif",
        "https://www.youtube.com/watch?v=aclHkVaku9U",
    ),
    (
        "Supino reto",
        "peito",
        "barra",
        55.0,
        0.8,
        "supino_reto.gif",
        "https://www.youtube.com/watch?v=rT7DgCr-3pg",
    ),
    (
        "Levantamento terra",
        "costas",
        "barra",
        90.0,
        1.4,
        "terra.gif",
        "https://www.youtube.com/watch?v=op9kVnSso6Q",
    ),
    (
        "Desenvolvimento militar",
        "ombros",
        "barra",
        35.0,
        0.5,
        "desenvolvimento.gif",
        "https://www.youtube.com/watch?v=2yjwXTZQDDI",
    ),
    (
        "Remada curvada",
        "costas",
        "barra",
        50.0,
        0.7,
        "remada_curvada.gif",
        "https://www.youtube.com/watch?v=FWJR5Ve8bnQ",
    ),
    (
        "Rosca direta",
        "biceps",
        "barra w",
        20.0,
        0.3,
        "rosca_direta.gif",
        "https://www.youtube.com/watch?v=kwG2ipFRgfo",
    ),
    (
        "Tríceps na polia",
        "triceps",
        "polia",
        25.0,
        0.4,
        "triceps_polia.gif",
        "https://www.youtube.com/watch?v=2-LAMcpzODU",
    ),
    (
        "Leg press",
        "pernas",
        "máquina",
        120.0,
        2.0,
        "leg_press.gif",
        "https://www.youtube.com/watch?v=IZxyjW7MPJQ",
    ),
]

# Divisão ABC clássica, por dia da semana (0 = segunda).
ROTINA: dict[int, list[str]] = {
    0: ["Agachamento livre", "Leg press"],
    2: ["Supino reto", "Desenvolvimento militar", "Tríceps na polia"],
    4: ["Levantamento terra", "Remada curvada", "Rosca direta"],
}


def _arredonda_carga(kg: float) -> Decimal:
    """Academia tem anilha de 2,5 kg: carga quebrada não existe na prática."""
    return Decimal(str(round(round(kg / 2.5) * 2.5, 2)))


def limpar_demo(db: Session, user: UserAccount) -> None:
    """Apaga de verdade (não é soft delete) os dados da demo.

    Aqui o DELETE físico é correto: ninguém sincroniza a conta demo contra um
    celular, então não há do que avisar o outro lado. A ordem segue as chaves
    estrangeiras — set_log antes de session e exercise.
    """
    db.execute(delete(SetLog).where(SetLog.user_id == user.id))
    db.execute(delete(PersonalRecord).where(PersonalRecord.user_id == user.id))
    db.execute(delete(WorkoutSession).where(WorkoutSession.user_id == user.id))
    db.execute(delete(Exercise).where(Exercise.user_id == user.id))
    db.execute(delete(BodyWeight).where(BodyWeight.user_id == user.id))
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.flush()


def seed_demo(db: Session) -> UserAccount:
    rnd = random.Random(20251217)
    agora = datetime.now(UTC).replace(hour=19, minute=0, second=0, microsecond=0)
    inicio = agora - timedelta(days=DIAS)

    user = db.scalar(select(UserAccount).where(UserAccount.email == EMAIL_DEMO))
    if user is None:
        user = UserAccount(id=uuid.uuid4(), email=EMAIL_DEMO)
        db.add(user)
    user.password_hash = hash_password(SENHA_DEMO)
    user.role = "demo"
    user.display_name = "Visitante (demo)"
    user.failed_attempts = 0
    user.locked_until = None
    user.deleted_at = None
    db.flush()

    limpar_demo(db, user)

    exercicios: dict[str, Exercise] = {}
    for nome, grupo, equip, _base, _ganho, gif, video in EXERCICIOS:
        ex = Exercise(
            id=uuid.uuid4(),
            user_id=user.id,
            name=nome,
            muscle_group=grupo,
            equipment=equip,
            instructions=f"Execução de {nome.lower()}: controle a descida e evite travar a lombar.",
            gif_asset=gif,
            video_url=video,
            # Secundários vêm do nome. Sem isto a tela de volume mostraria
            # bíceps e tríceps zerados na demo, que é exatamente o erro que
            # ela existe para evidenciar.
            secondary_muscles=sugerir_secundarios(nome),
        )
        db.add(ex)
        exercicios[nome] = ex
    db.flush()

    cargas = {nome: base for nome, _g, _e, base, _p, _gif, _v in EXERCICIOS}
    ganhos = {nome: ganho for nome, _g, _e, _b, ganho, _gif, _v in EXERCICIOS}
    # Melhor carga já feita, por exercício: é assim que o PR é detectado no
    # momento em que acontece, sem varrer o histórico depois.
    melhor: dict[str, float] = {}

    for dia in range(DIAS + 1):
        data = inicio + timedelta(days=dia)
        nomes = ROTINA.get(data.weekday())
        if not nomes:
            continue
        # Uma falta a cada ~7 treinos. Série perfeita de 180 dias não engana
        # ninguém e ainda esconde bugs de "semana sem treino" nos gráficos.
        if rnd.random() < 0.14:
            continue

        sessao = WorkoutSession(
            id=uuid.uuid4(),
            user_id=user.id,
            started_at=data,
            finished_at=data + timedelta(minutes=rnd.randint(50, 80)),
            notes=rnd.choice(["", "", "", "boa disposição", "dormi mal, carga leve"]),
        )
        db.add(sessao)
        db.flush()

        for nome in nomes:
            ex = exercicios[nome]
            # Progressão suave: tendência linear por semana mais um ruído de
            # ±2,5 kg, que é a variação normal entre um dia e outro.
            semanas = dia / 7
            alvo = cargas[nome] + ganhos[nome] * semanas + rnd.uniform(-2.5, 2.5)
            carga = _arredonda_carga(max(alvo, cargas[nome] * 0.8))

            for serie in range(1, rnd.randint(3, 4) + 1):
                reps = rnd.randint(6, 12) if serie == 1 else rnd.randint(5, 10)
                db.add(
                    SetLog(
                        id=uuid.uuid4(),
                        session_id=sessao.id,
                        exercise_id=ex.id,
                        user_id=user.id,
                        set_number=serie,
                        weight_kg=carga,
                        reps=reps,
                        rpe=Decimal(str(round(rnd.uniform(6.5, 9.5), 1))),
                        rest_seconds=rnd.choice([60, 90, 120]),
                        is_warmup=False,
                        performed_at=data + timedelta(minutes=8 * serie),
                    )
                )

            if float(carga) > melhor.get(nome, 0.0):
                melhor[nome] = float(carga)
                db.add(
                    PersonalRecord(
                        id=uuid.uuid4(),
                        user_id=user.id,
                        exercise_id=ex.id,
                        record_type="max_weight",
                        value=carga,
                        reps=reps,
                        achieved_at=data,
                    )
                )

    # Peso corporal: pesagem quase diária, à noite. A oscilação de curto
    # prazo (água, sal, intestino) é maior que a tendência de longo prazo —
    # por isso a senoide por cima da reta, senão o gráfico vira uma linha
    # reta que não existe na vida real.
    peso_inicial = 88.0
    for dia in range(DIAS + 1):
        if rnd.random() < 0.12:  # dias em que esqueceu de se pesar
            continue
        data = inicio + timedelta(days=dia)
        tendencia = peso_inicial - (dia / DIAS) * 5.5
        oscilacao = math.sin(dia / 3.2) * 0.45 + rnd.uniform(-0.5, 0.5)
        db.add(
            BodyWeight(
                id=uuid.uuid4(),
                user_id=user.id,
                weight_kg=Decimal(str(round(tendencia + oscilacao, 2))),
                measured_at=data.replace(hour=21, minute=30),
            )
        )

    db.commit()
    return user
