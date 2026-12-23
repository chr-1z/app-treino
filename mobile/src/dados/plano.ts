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
const TIMEOUT_MS = 8000;

/** Plano guardado em disco, ou null na primeira execução. */
export async function planoEmCache(db: SQLiteDatabase): Promise<Plano | null> {
  const linha = await db.getFirstAsync<{ value: string }>(
    `SELECT value FROM sync_state WHERE key = ?`,
    CHAVE_CACHE,
  );
  if (!linha?.value) return null;
  try {
    return JSON.parse(linha.value) as Plano;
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
  const controlador = new AbortController();
  const timer = setTimeout(() => controlador.abort(), TIMEOUT_MS);
  try {
    const resposta = await fetch(`${API_BASE_URL}/v1/stats/plan`, {
      signal: controlador.signal,
    });
    if (!resposta.ok) return null;
    const plano = (await resposta.json()) as Plano;
    // Resposta sem dias é resposta inútil; não vale sobrescrever o cache bom.
    if (!plano?.dias?.length) return null;
    await guardar(db, plano);
    return plano;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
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
