/**
 * Cálculos de treino. Funções puras, sem banco e sem React.
 *
 * Está tudo separado aqui porque é o que de fato quebra: layout errado se vê
 * na hora, média móvel errada passa meses despercebida. É este arquivo que os
 * testes cobrem.
 */

export interface SerieRegistrada {
  id: string;
  exercise_id: string;
  set_number: number;
  weight_kg: number;
  reps: number;
  rpe: number | null;
  /** Repetições que ainda dariam antes da falha. Null nas séries antigas. */
  rir: number | null;
  is_warmup: number;
  performed_at: string;
}

export interface PontoDeGrafico {
  dia: string;
  valor: number;
}

/**
 * 1RM estimado por Epley.
 *
 * Serve para comparar séries de repetições diferentes — 80kg x 5 e 90kg x 2 não
 * se comparam direto. Epley e não Brzycki porque superestima menos em faixa
 * baixa de repetição, que é onde o treino de força vive. Acima de ~12 reps
 * qualquer fórmula vira chute, daí o teto.
 */
export function estimar1RM(pesoKg: number, reps: number): number {
  if (pesoKg <= 0 || reps <= 0) return 0;
  if (reps === 1) return pesoKg;
  const repsUteis = Math.min(reps, 12);
  return Math.round(pesoKg * (1 + repsUteis / 30) * 10) / 10;
}

/**
 * Volume de uma lista de séries (peso x reps).
 *
 * AQUECIMENTO CONTA AQUI. Volume é carga total movida pelo corpo, e o corpo
 * não sabe que a série era de aquecimento. Já para recorde, não conta — são
 * perguntas diferentes, e misturar as duas foi erro cometido antes.
 */
export function volumeTotal(series: SerieRegistrada[]): number {
  return Math.round(series.reduce((soma, s) => soma + s.weight_kg * s.reps, 0));
}

/** Séries que valem para recorde: aquecimento fica de fora. */
export function seriesValidasParaRecorde(series: SerieRegistrada[]): SerieRegistrada[] {
  return series.filter((s) => s.is_warmup === 0 && s.reps > 0 && s.weight_kg > 0);
}

/**
 * Sugestão para a próxima série do mesmo exercício.
 *
 * Repete peso e repetições da última série VÁLIDA e só incrementa o número da
 * série. Na academia, entre uma série e outra, quase nada muda: o padrão certo
 * é "igual à anterior", e qualquer progressão automática seria palpite sobre
 * como a pessoa está se sentindo.
 */
export function proximaSerieSugerida(
  seriesDoExercicio: SerieRegistrada[],
): { set_number: number; weight_kg: number; reps: number } {
  if (seriesDoExercicio.length === 0) {
    return { set_number: 1, weight_kg: 0, reps: 0 };
  }
  const ordenadas = [...seriesDoExercicio].sort((a, b) => a.set_number - b.set_number);
  const ultima = ordenadas[ordenadas.length - 1]!;
  return {
    set_number: ultima.set_number + 1,
    weight_kg: ultima.weight_kg,
    reps: ultima.reps,
  };
}

/** `YYYY-MM-DD` do instante, em hora local — o dia do treino é o dia de quem treinou. */
export function diaLocal(iso: string): string {
  const d = new Date(iso);
  const mes = String(d.getMonth() + 1).padStart(2, '0');
  const dia = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${mes}-${dia}`;
}

/**
 * Maior carga por dia, para o gráfico de evolução.
 *
 * Um dia pode ter várias séries; o gráfico mostra o teto do dia, que é o que
 * responde "estou ficando mais forte?". Média do dia diluiria o resultado com
 * as séries de volume feitas depois da pesada.
 */
export function maiorCargaPorDia(series: SerieRegistrada[]): PontoDeGrafico[] {
  const porDia = new Map<string, number>();
  for (const s of seriesValidasParaRecorde(series)) {
    const dia = diaLocal(s.performed_at);
    porDia.set(dia, Math.max(porDia.get(dia) ?? 0, s.weight_kg));
  }
  return [...porDia.entries()]
    .map(([dia, valor]) => ({ dia, valor }))
    .sort((a, b) => a.dia.localeCompare(b.dia));
}

/**
 * Média móvel de N dias sobre pontos já ordenados por dia.
 *
 * Peso corporal oscila 1 a 2 kg por hidratação e horário da pesagem; o número
 * cru engana. A janela anda por POSIÇÃO e não por data porque pesagem é diária
 * mas falha: exigir os 7 dias corridos apagaria metade do gráfico.
 */
export function mediaMovel(pontos: PontoDeGrafico[], janela = 7): PontoDeGrafico[] {
  if (janela <= 1) return pontos;
  return pontos.map((ponto, i) => {
    const inicio = Math.max(0, i - janela + 1);
    const fatia = pontos.slice(inicio, i + 1);
    const soma = fatia.reduce((acc, p) => acc + p.valor, 0);
    return { dia: ponto.dia, valor: Math.round((soma / fatia.length) * 100) / 100 };
  });
}

/** Data de corte dos gráficos de 15/30/60/90 dias, em ISO. */
export function corteEmDias(dias: number, agora = new Date()): string {
  return new Date(agora.getTime() - dias * 86_400_000).toISOString();
}

/**
 * A série bateu recorde de carga?
 *
 * Estritamente maior: empatar o próprio recorde não é recorde novo, e tratar
 * empate como recorde encheria a tela de PR falso em treino de manutenção.
 */
export function ehRecordeDeCarga(
  serie: SerieRegistrada,
  recordeAtualKg: number | null,
): boolean {
  if (serie.is_warmup === 1) return false;
  return serie.weight_kg > (recordeAtualKg ?? 0);
}

/** Rótulo curto de duração, para o cabeçalho do treino em andamento. */
export function duracaoCurta(inicioIso: string, fimIso: string | null): string {
  const fim = fimIso ? new Date(fimIso) : new Date();
  const minutos = Math.max(0, Math.floor((fim.getTime() - new Date(inicioIso).getTime()) / 60_000));
  if (minutos < 60) return `${minutos} min`;
  return `${Math.floor(minutos / 60)}h ${String(minutos % 60).padStart(2, '0')}`;
}

/** Uma sessão de treino resumida para a tela do exercício. */
export interface SessaoDoExercicio {
  dia: string;
  /** Maior carga do dia, entre as séries que valem para recorde. */
  cargaKg: number;
  /** Repetições da série que teve a maior carga. */
  reps: number;
  /** Quantas séries valendo foram feitas naquele dia. */
  series: number;
}

/**
 * A carga mais recente deste exercício.
 *
 * É a resposta para "com quanto eu estou agora", que é outra pergunta que
 * "qual foi meu recorde". Depois de uma semana ruim ou de uma deload, as
 * duas divergem — e é a carga atual que decide o que colocar na barra hoje.
 *
 * Usa só séries que valem para recorde: aquecimento é carga baixa de
 * propósito e responderia a pergunta errada.
 */
export function ultimaCarga(series: SerieRegistrada[]): SessaoDoExercicio | null {
  const sessoes = sessoesDoExercicio(series);
  return sessoes[0] ?? null;
}

/**
 * Histórico por dia, do mais recente para o mais antigo.
 *
 * Agrupa por dia e não por série porque a pergunta na academia é "quanto eu
 * puxei da última vez", não "qual foi a terceira série de 14 dias atrás".
 */
export function sessoesDoExercicio(series: SerieRegistrada[]): SessaoDoExercicio[] {
  const porDia = new Map<string, SessaoDoExercicio>();

  for (const serie of seriesValidasParaRecorde(series)) {
    const dia = diaLocal(serie.performed_at);
    const atual = porDia.get(dia);
    if (!atual) {
      porDia.set(dia, { dia, cargaKg: serie.weight_kg, reps: serie.reps, series: 1 });
      continue;
    }
    atual.series += 1;
    // Empate de carga fica com a de MAIS repetições: mesma barra com mais
    // reps é trabalho maior, e é o número que importa para decidir se sobe.
    if (
      serie.weight_kg > atual.cargaKg ||
      (serie.weight_kg === atual.cargaKg && serie.reps > atual.reps)
    ) {
      atual.cargaKg = serie.weight_kg;
      atual.reps = serie.reps;
    }
  }

  return [...porDia.values()].sort((a, b) => b.dia.localeCompare(a.dia));
}

/**
 * Variação percentual entre a carga atual e a de N sessões atrás.
 *
 * Null quando não há histórico suficiente — e isso é resposta, não erro:
 * inventar 0% faria parecer estagnação onde só falta dado.
 */
export function variacaoDeCarga(
  sessoes: SessaoDoExercicio[],
  sessoesAtras = 4,
): number | null {
  const atual = sessoes[0];
  const antiga = sessoes[Math.min(sessoesAtras, sessoes.length - 1)];
  if (!atual || !antiga || antiga === atual) return null;
  if (antiga.cargaKg <= 0) return null;
  return ((atual.cargaKg - antiga.cargaKg) / antiga.cargaKg) * 100;
}
