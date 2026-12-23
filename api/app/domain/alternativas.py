"""Substitutos possíveis para cada slot do plano.

POR QUE ISTO EXISTE: o plano é de referência, mas academia não é catálogo.
Falta aparelho, a barra está ocupada, e há exercício que o dono simplesmente
não faz — hip thrust e stiff são os casos declarados. Sem substituto à mão, o
que acontece é pular o slot, e aí o grupo perde a exposição inteira da semana.

REGRA QUE DÁ SENTIDO À LISTA: toda alternativa ataca o MESMO grupo primário
do slot. É isso que mantém a conferência de volume honesta — trocar dentro de
um slot não desloca séries de um grupo para outro. Alternativa de outro grupo
não é substituição, é outro treino, e entra como exercício novo pelo catálogo.

O QUE A LISTA NÃO FAZ: não troca nada sozinha. Ela é a oferta; a escolha é
registrada à parte. Enquanto não houver escolha, o plano mostra o padrão.

Os secundários de cada alternativa saem de `sugerir_secundarios`, igual ao
padrão do slot. Então trocar agachamento búlgaro por cadeira extensora REDUZ
o indireto de glúteo de verdade na tela — a conta acompanha a escolha em vez
de fingir que todo substituto é equivalente.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.plano import DiaPlanejado


@dataclass(frozen=True)
class Alternativa:
    nome: str
    motivo: str  # por que escolher ESTA, não o que ela é


def _a(nome: str, motivo: str = "") -> Alternativa:
    return Alternativa(nome, motivo)


def slug_do_slot(dia: DiaPlanejado, indice: int) -> str:
    """Identificador estável de um slot: dia, grupo e a ordem dentro do grupo.

    Não usa a posição crua no dia de propósito. Inserir um exercício de outro
    grupo no meio do dia deslocaria todos os índices seguintes e invalidaria
    silenciosamente as escolhas já salvas. Pelo grupo, só muda o que mexe
    naquele grupo naquele dia.
    """
    ex = dia.exercicios[indice]
    ordinal = 1 + sum(1 for anterior in dia.exercicios[:indice] if anterior.grupo == ex.grupo)
    return f"d{dia.numero}-{ex.grupo}-{ordinal}"


# Chave: slug do slot. Valor: substitutos, do mais próximo ao mais distante.
ALTERNATIVAS: dict[str, tuple[Alternativa, ...]] = {
    # ---- Dia 1 · Upper A ----
    "d1-peito-1": (
        _a("Supino inclinado na máquina", "Trajetória guiada: dá para falhar sem parceiro."),
        _a("Supino inclinado com barra", "Mais carga absoluta; menos amplitude no fundo."),
        _a("Supino inclinado no Smith", "Compromisso entre os dois quando não há halter pesado."),
    ),
    "d1-peito-2": (
        _a("Crucifixo na máquina (peck deck)", "Mesma tensão constante, sem montar a polia."),
        _a("Crucifixo com halteres no banco inclinado", "Alonga mais; pede carga menor."),
        _a("Cross-over na polia alta", "Pega a porção inferior do peitoral."),
    ),
    "d1-ombro-1": (
        _a("Elevação lateral com halteres", "O básico; o torque só aparece na metade de cima."),
        _a("Elevação lateral na máquina", "Resistência pareja do começo ao fim."),
    ),
    "d1-triceps-1": (
        _a("Tríceps testa com barra W", "Também alonga a cabeça longa, deitado."),
        _a("Extensão overhead com halter", "Unilateral; resolve ombro com mobilidade diferente."),
        _a("Paralelas", "Composto: carrega mais, alonga menos."),
    ),
    "d1-costas-1": (
        _a("Remada cavalinho", "Mesmo apoio do tronco, carga maior."),
        _a("Remada sentada na polia", "Tronco estável sem precisar de banco inclinado."),
        _a("Remada na máquina", "Quando a lombar está acumulando fadiga da semana."),
    ),
    # ---- Dia 2 · Lower A ----
    "d2-quadriceps-1": (
        _a("Agachamento livre", "O melhor para perna se a técnica estiver boa."),
        _a("Agachamento no Smith", "Tronco vertical sem exigir equilíbrio."),
        _a("Leg press inclinado pesado", "Carga alta com lombar fora da conta."),
    ),
    "d2-quadriceps-2": (
        _a("Cadeira extensora", "Isola; amplitude menor mas controlada."),
        _a("Hack squat", "Se o slot anterior virou agachamento livre."),
        _a("Afundo no Smith", "Unilateral, corrige diferença entre as pernas."),
    ),
    "d2-posterior-1": (
        _a(
            "Mesa flexora (deitada)",
            "Troca para baixo: quadril estendido alonga menos os feixes biarticulares.",
        ),
        _a("Flexora em pé unilateral", "Uma perna por vez; útil se a mesa está ocupada."),
    ),
    "d2-gluteo-1": (
        # Só exercícios cujo primário É o glúteo. Leg press e agachamento
        # sumô são quadríceps com glúteo SECUNDÁRIO pela classificação do
        # próprio projeto: entrariam deslocando 3 séries de glúteo direto
        # para o quadríceps, que já é o grupo com mais volume do plano.
        _a("Cadeira abdutora", "Pega o glúteo médio, que o agachamento quase não cobre."),
        _a("Elevação de quadril na máquina", "Mesmo padrão do hip thrust, guiado."),
        _a("Coice na polia (extensão de quadril)", "Unilateral, sem carga na lombar."),
        _a("Ponte de glúteo no solo com carga", "Sem máquina; amplitude menor."),
    ),
    "d2-panturrilha-1": (
        _a("Panturrilha no Smith", "Carga estável, fácil de progredir."),
        _a("Panturrilha na máquina em pé", "Mesma coisa com apoio de ombro."),
        _a("Panturrilha unilateral no step", "Sem equipamento; amplitude máxima."),
    ),
    # ---- Dia 3 · Leve 1 ----
    "d3-panturrilha-1": (
        _a("Panturrilha no Smith", "Carga estável para as parciais do fim."),
        _a("Panturrilha na máquina em pé", "Apoio de ombro facilita a pausa embaixo."),
    ),
    "d3-panturrilha-2": (
        _a("Panturrilha sentada no leg press", "Joelho flexionado com encosto."),
        _a("Panturrilha sentada com anilha no joelho", "Quando a máquina não existe."),
    ),
    "d3-antebraco-1": (
        _a("Flexão de punho com halteres", "Um lado por vez; corrige assimetria de pegada."),
        _a("Rolagem de punho na barra", "Amplitude maior, deixando a barra rolar até os dedos."),
        _a("Pendura na barra fixa", "Pegada isométrica; cansa menos o flexor."),
    ),
    "d3-antebraco-2": (
        _a("Extensão de punho na polia", "Tensão constante com carga muito baixa."),
        _a("Rosca inversa", "Pega extensores junto com o braquiorradial."),
    ),
    "d3-ombro-1": (
        _a("Crucifixo invertido na máquina", "Mesma coisa sem ajustar polia."),
        _a("Crucifixo invertido com halteres inclinado", "Peito apoiado no banco a 30°."),
        _a("Face pull", "Adiciona rotação externa, útil para ombro que trabalha muito."),
    ),
    # ---- Dia 4 · Upper B ----
    "d4-costas-1": (
        _a("Barra fixa", "Mesmo padrão, peso corporal; pede força relativa."),
        _a("Puxada unilateral na polia alta", "Amplitude maior no começo do movimento."),
        _a("Pullover na polia", "Mantém o dorsal sem envolver o bíceps."),
    ),
    "d4-costas-2": (
        _a("Remada curvada com barra", "Mais carga; exige lombar descansada."),
        _a("Remada cavalinho", "Peito apoiado, lombar fora."),
        _a("Remada sentada na polia", "Pegada neutra, fácil de progredir."),
    ),
    "d4-peito-1": (
        _a("Supino reto com halteres", "Amplitude livre; pede estabilização."),
        _a("Supino reto com barra", "Carga absoluta maior."),
        _a("Paralelas com inclinação à frente", "Pega a porção inferior."),
    ),
    "d4-ombro-1": (
        _a("Elevação lateral em cabo", "Torque já no começo do movimento."),
        _a("Elevação lateral com halteres", "Sem fila de máquina."),
    ),
    "d4-biceps-1": (
        _a("Rosca direta com barra W", "Punho mais confortável que a barra reta."),
        _a("Rosca na polia baixa", "Tensão constante na fase final."),
        _a("Rosca concentrada", "Isola; bom quando o cotovelo está sensível."),
    ),
    "d4-triceps-1": (
        _a("Tríceps corda na polia", "Permite abrir no fim e fechar a cabeça lateral."),
        _a("Tríceps francês com halter", "Se o overhead do dia 1 virou outra coisa."),
        _a("Mergulho no banco", "Peso corporal, sem equipamento."),
    ),
    # ---- Dia 5 · Lower B ----
    "d5-posterior-1": (
        _a(
            "Mesa flexora (deitada)",
            "Flexão de joelho sem carga lombar; alonga menos que a sentada.",
        ),
        _a("Levantamento terra romeno com halteres", "Mesma dobradiça, carga mais leve."),
        _a("Extensão lombar 45° (banco romano)", "Posterior e lombar sem barra."),
        _a("Good morning no Smith", "Dobradiça guiada, carga moderada."),
    ),
    "d5-posterior-2": (
        _a("Mesa flexora (deitada)", "Segunda exposição; alonga menos que a sentada."),
        _a("Flexora em pé unilateral", "Uma perna por vez."),
    ),
    "d5-gluteo-1": (
        _a("Cadeira abdutora", "Glúteo médio, que o agachamento não alcança."),
        _a("Elevação de quadril na máquina", "Mesmo padrão do hip thrust, guiado."),
        _a("Coice na polia (extensão de quadril)", "Unilateral; carrega o encurtado."),
        _a("Ponte de glúteo no solo com carga", "Sem máquina; amplitude menor."),
    ),
    "d5-quadriceps-1": (
        _a("Agachamento livre", "Se o dia 2 virou máquina, aqui entra o livre."),
        _a("Afundo no Smith", "Unilateral com estabilidade."),
        _a("Leg press unilateral", "Uma perna por vez, sem equilíbrio."),
    ),
    "d5-quadriceps-2": (
        _a("Leg press leve", "Se a extensora está ocupada."),
        _a("Agachamento no Smith com carga moderada", "Amplitude completa no fim do treino."),
    ),
    "d5-panturrilha-1": (
        _a("Panturrilha em pé", "Joelho estendido; pega mais gastrocnêmio."),
        _a("Panturrilha no Smith", "Carga estável."),
    ),
    # ---- Dia 6 · Leve 2 ----
    "d6-panturrilha-1": (
        _a("Panturrilha sentada no leg press", "Joelho flexionado com encosto."),
        _a("Panturrilha sentada com anilha no joelho", "Sem máquina."),
    ),
    "d6-antebraco-1": (
        _a("Flexão de punho com halteres", "Um lado por vez."),
        _a("Rolagem de punho na barra", "Amplitude até os dedos."),
    ),
    "d6-antebraco-2": (
        # Rosca martelo NÃO entra aqui: o plano a classifica como bíceps
        # (dia 6, "Rosca em cabo ou martelo"). Trocar a rosca inversa por
        # ela moveria 2 séries de antebraço para bíceps na conferência.
        _a("Rosca inversa na polia", "Tensão constante nos extensores."),
        _a("Extensão de punho na polia", "Se a rosca inversa já apareceu no dia 3."),
        _a("Rolagem de punho na barra", "Pega o flexor junto; amplitude até os dedos."),
    ),
    "d6-biceps-1": (
        _a("Rosca direta com barra W", "Carga moderada, punho confortável."),
        _a("Rosca inclinada leve", "Alonga mais; cuidado no dia leve."),
    ),
    "d6-triceps-1": (
        _a("Tríceps corda na polia", "Menos alongamento, adequado ao dia leve."),
        _a("Tríceps francês com halter", "Unilateral."),
    ),
    # ---- Dia 7 · Full-body curto ----
    "d7-costas-1": (
        _a("Puxada alta", "Se a semana teve mais remada."),
        _a("Remada sentada na polia", "Se a semana teve mais puxada."),
        _a("Barra fixa", "Peso corporal, série curta."),
    ),
    "d7-peito-1": (
        _a("Crucifixo na máquina (peck deck)", "Rápido, sem montagem."),
        _a("Supino na máquina", "Pressão guiada com carga moderada."),
    ),
    "d7-quadriceps-1": (
        _a("Leg press com carga moderada", "Terceira exposição sem exigir técnica."),
        _a("Hack squat leve", "Tronco vertical."),
        _a("Cadeira extensora", "Só isolamento se a perna estiver acumulada."),
    ),
    "d7-posterior-1": (
        _a("Mesa flexora (deitada)", "Terceira exposição; alonga menos que a sentada."),
        _a("Levantamento terra romeno leve", "Dobradiça com carga baixa."),
    ),
    "d7-ombro-1": (
        _a("Desenvolvimento com halteres", "Amplitude livre; pede estabilização."),
        _a("Desenvolvimento no Smith", "Guiado, sentado."),
    ),
    "d7-biceps-1": (
        _a("Rosca em cabo", "Tensão constante."),
        _a("Rosca martelo", "Pega o braquiorradial junto."),
    ),
    "d7-triceps-1": (
        _a("Tríceps corda na polia", "Simples de montar no fim do treino."),
        _a("Mergulho no banco", "Peso corporal."),
    ),
}


def alternativas_do_slot(slug: str) -> tuple[Alternativa, ...]:
    """Substitutos oferecidos para um slot. Vazio é resposta válida."""
    return ALTERNATIVAS.get(slug, ())
