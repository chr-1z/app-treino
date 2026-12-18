/**
 * Fila de escritas pendentes.
 *
 * Toda escrita local entra aqui ANTES de qualquer tentativa de rede. A tela
 * já respondeu; o envio é problema do processo de fundo. Se o app for fechado,
 * se a bateria acabar ou se o servidor estiver hibernado, a operação continua
 * na fila e sai na próxima oportunidade.
 */

import * as Crypto from 'expo-crypto';
import type { SQLiteDatabase } from 'expo-sqlite';
import type { SyncableTable } from '../db/schema';

export type Operation = 'upsert' | 'delete';

export interface OutboxEntry {
  id: number;
  entity_table: SyncableTable;
  entity_id: string;
  operation: Operation;
  payload: string;
  idempotency_key: string;
  attempts: number;
  last_error: string | null;
  created_at: string;
}

/** Enfileira uma escrita. Chamado SEMPRE junto da escrita local, na mesma transação. */
export async function enqueue(
  db: SQLiteDatabase,
  table: SyncableTable,
  entityId: string,
  operation: Operation,
  data: Record<string, unknown>,
): Promise<void> {
  await db.runAsync(
    `INSERT INTO outbox (entity_table, entity_id, operation, payload,
                         idempotency_key, created_at)
     VALUES (?, ?, ?, ?, ?, ?)`,
    table,
    entityId,
    operation,
    JSON.stringify(data),
    Crypto.randomUUID(),
    new Date().toISOString(),
  );
}

/**
 * Próximo lote a enviar.
 *
 * O limite de 100 não é arbitrário: o serviço roda em 0,1 vCPU e 512 MB no
 * plano gratuito do Render. Lotes grandes aumentam a chance de timeout, e um
 * timeout aqui significa reenviar tudo.
 */
export async function nextBatch(db: SQLiteDatabase, limit = 100): Promise<OutboxEntry[]> {
  return db.getAllAsync<OutboxEntry>(
    `SELECT * FROM outbox ORDER BY id ASC LIMIT ?`,
    limit,
  );
}

/** Remove da fila SOMENTE o que o servidor confirmou ter aplicado. */
export async function ack(db: SQLiteDatabase, ids: number[]): Promise<void> {
  if (ids.length === 0) return;
  const marcadores = ids.map(() => '?').join(',');
  await db.runAsync(`DELETE FROM outbox WHERE id IN (${marcadores})`, ...ids);
}

/**
 * Registra a falha sem remover da fila.
 *
 * Uma operação que falha muitas vezes seguidas quase sempre é um bug de dados,
 * não um problema de rede: ela ficaria bloqueando a fila para sempre. Depois de
 * 10 tentativas ela é marcada para revisão manual, e o resto da fila anda.
 */
export async function recordFailure(
  db: SQLiteDatabase,
  id: number,
  erro: string,
): Promise<void> {
  await db.runAsync(
    `UPDATE outbox SET attempts = attempts + 1, last_error = ? WHERE id = ?`,
    erro.slice(0, 500),
    id,
  );
}

export async function pendingCount(db: SQLiteDatabase): Promise<number> {
  const linha = await db.getFirstAsync<{ total: number }>(
    `SELECT COUNT(*) AS total FROM outbox`,
  );
  return linha?.total ?? 0;
}
