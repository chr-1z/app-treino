/**
 * Cliente de sincronização com a API.
 *
 * Duas regras que valem para todo este arquivo:
 *
 * 1. NADA aqui bloqueia a interface. A tela já gravou no SQLite e seguiu.
 * 2. O servidor hiberna após 15 minutos sem tráfego e leva cerca de um minuto
 *    para voltar. Por isso o primeiro passo é acordar o serviço com um timeout
 *    generoso, e por isso todo push carrega uma Idempotency-Key: o caso de
 *    falha mais comum não é o pedido não chegar, é a RESPOSTA se perder depois
 *    de o pedido ter sido aplicado. Sem a chave, o retry duplicaria as séries.
 */

import type { SQLiteDatabase } from 'expo-sqlite';
import { SYNCABLE_TABLES } from '../db/schema';
import { ack, nextBatch, recordFailure, type OutboxEntry } from './outbox';

const TIMEOUT_ACORDAR_MS = 90_000;
const TIMEOUT_NORMAL_MS = 30_000;

export interface SyncResult {
  enviadas: number;
  recebidas: number;
  erro?: string;
}

async function comTimeout(url: string, init: RequestInit, ms: number): Promise<Response> {
  const controle = new AbortController();
  const timer = setTimeout(() => controle.abort(), ms);
  try {
    return await fetch(url, { ...init, signal: controle.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** Acorda o serviço. Falhar aqui não é erro fatal: o push seguinte tenta de novo. */
async function acordarServidor(baseUrl: string): Promise<void> {
  try {
    await comTimeout(`${baseUrl}/health`, { method: 'GET' }, TIMEOUT_ACORDAR_MS);
  } catch {
    // Silencioso de propósito. O keep-alive do GitHub Actions normalmente já
    // manteve o serviço de pé; isto é apenas uma garantia a mais.
  }
}

async function lerEstado(db: SQLiteDatabase, chave: string): Promise<string | null> {
  const linha = await db.getFirstAsync<{ value: string }>(
    `SELECT value FROM sync_state WHERE key = ?`,
    chave,
  );
  return linha?.value ?? null;
}

async function gravarEstado(db: SQLiteDatabase, chave: string, valor: string): Promise<void> {
  await db.runAsync(
    `INSERT INTO sync_state (key, value, updated_at) VALUES (?, ?, ?)
     ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at`,
    chave,
    valor,
    new Date().toISOString(),
  );
}

async function enviarLote(
  baseUrl: string,
  token: string,
  lote: OutboxEntry[],
): Promise<{ applied: number; rejected: { id: string; reason: string }[] }> {
  // Todas as operações do lote compartilham a mesma Idempotency-Key, porque é
  // o LOTE que é reenviado em caso de timeout, não cada operação isolada.
  // `enviarLote` só é chamada com lote não vazio; a checagem existe para o
  // compilador em modo estrito, não por dúvida sobre o fluxo.
  const chave = lote[0]?.idempotency_key;
  if (!chave) throw new Error('lote vazio chegou ao envio');

  const resposta = await comTimeout(
    `${baseUrl}/v1/sync/push`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
        'Idempotency-Key': chave,
      },
      body: JSON.stringify({
        operations: lote.map((e) => ({
          table: e.entity_table,
          op: e.operation,
          id: e.entity_id,
          data: JSON.parse(e.payload),
          client_updated_at: JSON.parse(e.payload).updated_at ?? e.created_at,
        })),
      }),
    },
    TIMEOUT_NORMAL_MS,
  );

  if (!resposta.ok) throw new Error(`push falhou: HTTP ${resposta.status}`);
  return resposta.json();
}

async function puxarMudancas(
  db: SQLiteDatabase,
  baseUrl: string,
  token: string,
): Promise<number> {
  let cursor = (await lerEstado(db, 'api_cursor')) ?? '1970-01-01T00:00:00Z';
  let total = 0;
  let temMais = true;

  while (temMais) {
    const url = `${baseUrl}/v1/sync/pull?since=${encodeURIComponent(cursor)}&limit=500`;
    const resposta = await comTimeout(
      url,
      { headers: { Authorization: `Bearer ${token}` } },
      TIMEOUT_NORMAL_MS,
    );
    if (!resposta.ok) throw new Error(`pull falhou: HTTP ${resposta.status}`);

    const corpo = await resposta.json();

    await db.withTransactionAsync(async () => {
      // A ordem importa: set_log referencia exercise e workout_session.
      for (const tabela of SYNCABLE_TABLES) {
        for (const registro of corpo.changes[tabela] ?? []) {
          await aplicarRegistro(db, tabela, registro);
          total += 1;
        }
      }
    });

    // O cursor NUNCA retrocede. Com relógios levemente dessincronizados entre
    // o servidor e o aparelho, aceitar um cursor menor reprocessaria o mesmo
    // intervalo indefinidamente.
    if (corpo.next_cursor > cursor) {
      cursor = corpo.next_cursor;
      await gravarEstado(db, 'api_cursor', cursor);
    }
    temMais = Boolean(corpo.has_more);
  }

  return total;
}

/**
 * Aplica um registro vindo do servidor.
 *
 * Em EMPATE de updated_at o celular vence: é onde o treino é registrado na
 * hora, com mais contexto. Por isso a comparação é estritamente MAIOR.
 */
async function aplicarRegistro(
  db: SQLiteDatabase,
  tabela: string,
  registro: Record<string, unknown>,
): Promise<void> {
  const local = await db.getFirstAsync<{ updated_at: string }>(
    `SELECT updated_at FROM ${tabela} WHERE id = ?`,
    registro.id as string,
  );

  if (local && !(String(registro.updated_at) > local.updated_at)) return;

  const colunas = Object.keys(registro);
  const marcadores = colunas.map(() => '?').join(',');
  const atribuicoes = colunas.map((c) => `${c} = excluded.${c}`).join(', ');

  await db.runAsync(
    `INSERT INTO ${tabela} (${colunas.join(',')}) VALUES (${marcadores})
     ON CONFLICT(id) DO UPDATE SET ${atribuicoes}`,
    ...colunas.map((c) => registro[c] as never),
  );
}

/** Ciclo completo. Chamado ao abrir o app, ao fechar um treino e a cada 30 min. */
export async function sincronizar(
  db: SQLiteDatabase,
  baseUrl: string,
  token: string,
): Promise<SyncResult> {
  let enviadas = 0;

  try {
    await acordarServidor(baseUrl);

    for (;;) {
      const lote = await nextBatch(db);
      if (lote.length === 0) break;

      try {
        const resultado = await enviarLote(baseUrl, token, lote);
        await ack(db, lote.map((e) => e.id));
        enviadas += resultado.applied;
      } catch (e) {
        // Backoff fica a cargo de quem agenda a sincronização. Aqui apenas
        // registramos e paramos: insistir agora só gastaria bateria.
        for (const entrada of lote) {
          await recordFailure(db, entrada.id, String(e));
        }
        return { enviadas, recebidas: 0, erro: String(e) };
      }
    }

    const recebidas = await puxarMudancas(db, baseUrl, token);
    return { enviadas, recebidas };
  } catch (e) {
    return { enviadas, recebidas: 0, erro: String(e) };
  }
}
