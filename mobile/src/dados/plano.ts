/**
 * O plano de referência e os substitutos de cada slot.
 *
 * POR QUE VEM DA API E NÃO DO CÓDIGO DO APP: o plano e a conferência de
 * volume são calculados em Python, e a conferência precisa bater com a da
 * web. Reescrever a mesma tabela em TypeScript criaria duas fontes que
 * divergem na primeira alteração — é exatamente o erro que já custou tempo
 * neste projeto com os nomes de rota e de campo.
 *
 * POR QUE MESMO ASSIM FUNCIONA OFFLINE: a resposta é guardada em
 * `sync_state`. A tela abre com o que está em disco, sem esperar a rede, e
 * troca pelo conteúdo novo se a busca der certo. Na academia o normal é não
 * ter sinal, e o Render ainda pode estar hibernando.
 */

import type { SQLiteDatabase } from 'expo-sqlite';
import { API_BASE_URL } from '../config';

export interface Alternativa {
  nome: string;
  motivo: string;
}

export interface ExercicioPlano {
  slug: string;
  grupo: string;
  exercicio: string;
  series: number;
  rep_min: number;
  rep_max: number;
  observacao: string;
  alternativas: Alternativa[];
}

export interface DiaPlano {
  numero: number;
  nome: string;
  tipo: string;
  total_series: number;
  exercicios: ExercicioPlano[];
}

export interface GrupoConferencia {
  grupo: string;
  series_diretas: number;
  series_indiretas: number;
  series_efetivas: number;
  alvo_min: number | null;
  alvo_max: number | null;
  situacao: string;
}

export interface Plano {
  dias: DiaPlano[];
  total_series: number;
  conferencia: GrupoConferencia[];
}

const CHAVE_CACHE = 'plano_referencia';

// Os mesmos números do cliente de sincronização, e pelo mesmo motivo: o
// Render Free leva cerca de 1 min para sair da hibernação. Um limite de 8 s
// desistia antes de o servidor sequer responder, e a tela dizia "conecte-se
// uma vez" para quem estava conectado.
const TIMEOUT_ACORDAR_MS = 90_000;
const TIMEOUT_NORMAL_MS = 30_000;

async function comTimeout(url: string, ms: number): Promise<Response> {
  const controle = new AbortController();
  const timer = setTimeout(() => controle.abort(), ms);
  try {
    return await fetch(url, { signal: controle.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** Plano guardado em disco, ou null na primeira execução. */
export async function planoEmCache(db: SQLiteDatabase): Promise<Plano | null> {
  const linha = await db.getFirstAsync<{ value: string }>(
    `SELECT value FROM sync_state WHERE key = ?`,
    CHAVE_CACHE,
  );
  if (!linha?.value) return null;
  try {
    const guardado: unknown = JSON.parse(linha.value);
    // Cache gravado por uma versão anterior do app pode ter outra forma.
    return planoUtilizavel(guardado) ? guardado : null;
  } catch {
    // Cache corrompido não pode derrubar a tela: vale o mesmo que não ter
    // cache nenhum.
    return null;
  }
}

async function guardar(db: SQLiteDatabase, plano: Plano): Promise<void> {
  await db.runAsync(
    `INSERT INTO sync_state (key, value, updated_at) VALUES (?, ?, ?)
     ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at`,
    CHAVE_CACHE,
    JSON.stringify(plano),
    new Date().toISOString(),
  );
}

/**
 * Busca o plano na API e atualiza o cache. Devolve null se a rede falhar —
 * quem chama já tem o cache e não deve tratar isso como erro de tela.
 */
export async function buscarPlano(db: SQLiteDatabase): Promise<Plano | null> {
  try {
    const resposta = await comTimeout(`${API_BASE_URL}/v1/stats/plan`, TIMEOUT_NORMAL_MS);

    // O container subindo responde 502/503/504 em meio segundo — não é
    // "fora do ar", é "ainda acordando". Tratar só o timeout fazia a tela
    // declarar falha antes de o servidor ter chance de responder, que é o
    // mesmo erro que a tela de login já pagou uma vez.
    if (resposta.status === 502 || resposta.status === 503 || resposta.status === 504) {
      await comTimeout(`${API_BASE_URL}/health`, TIMEOUT_ACORDAR_MS).catch(() => null);
      const segunda = await comTimeout(`${API_BASE_URL}/v1/stats/plan`, TIMEOUT_NORMAL_MS);
      return await guardarSeValido(db, segunda);
    }

    return await guardarSeValido(db, resposta);
  } catch {
    return null;
  }
}

/**
 * O JSON tem os campos que a tela usa?
 *
 * `as Plano` é um CAST: não valida nada. Se a API renomear `alternativas`,
 * o `tsc` fica quieto, o `jest` fica quieto, e o app estoura no aparelho em
 * `exercicio.alternativas.length`. Se renomear `motivo`, nem estoura — o
 * motivo some das 101 alternativas em silêncio. Essa divergência entre
 * camadas, sem erro nenhum, é a armadilha nº 1 deste projeto, e o lado da
 * API já tem teste travando o contrato. Este é o par do lado do app.
 */
export function planoUtilizavel(plano: unknown): plano is Plano {
  const p = plano as Plano | null;
  if (!p?.dias?.length) return false;
  const exercicio = p.dias[0]?.exercicios?.[0];
  if (!exercicio) return false;
  if (typeof exercicio.slug !== 'string' || !exercicio.slug) return false;
  if (typeof exercicio.exercicio !== 'string') return false;
  if (!Array.isArray(exercicio.alternativas)) return false;
  // `alternativas` pode ser legitimamente vazio num slot, então só o
  // primeiro item encontrado em qualquer slot é verificável.
  const alternativa = p.dias
    .flatMap((d) => d.exercicios ?? [])
    .flatMap((e) => e.alternativas ?? [])[0];
  if (alternativa && typeof alternativa.nome !== 'string') return false;
  if (alternativa && typeof alternativa.motivo !== 'string') return false;
  return true;
}

async function guardarSeValido(db: SQLiteDatabase, resposta: Response): Promise<Plano | null> {
  if (!resposta.ok) return null;
  const plano: unknown = await resposta.json();
  // Resposta que a tela não consegue usar não substitui um cache bom: ficar
  // com o plano de ontem é melhor que ficar com uma tela quebrada.
  if (!planoUtilizavel(plano)) return null;
  await guardar(db, plano);
  return plano;
}

/**
 * Dia sugerido pela data, para a tela abrir já no lugar certo.
 *
 * Ciclo fixo de 7 dias ancorado no dia da semana: segunda é o dia 1. Não
 * tenta deduzir do histórico de treinos de propósito — treino pulado faria a
 * âncora escorregar, e uma tela que abre num dia diferente a cada vez é pior
 * que uma tela previsível que às vezes erra.
 */
export function diaSugerido(data: Date = new Date()): number {
  const diaDaSemana = data.getDay(); // 0 = domingo
  return diaDaSemana === 0 ? 7 : diaDaSemana;
}
