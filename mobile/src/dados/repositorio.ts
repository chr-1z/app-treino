/**
 * Acesso ao SQLite local.
 *
 * Única porta de escrita do app. Toda função que grava segue o mesmo contrato,
 * sem exceção: grava a linha E enfileira no outbox DENTRO da mesma transação.
 * Separar os dois passos abre uma janela em que o dado existe no aparelho e
 * nunca chega ao servidor — e essa perda é silenciosa, ninguém descobre.
 *
 * Nenhuma função daqui toca a rede. A tela chama, grava, responde.
 */

import type { SQLiteDatabase } from 'expo-sqlite';
import * as Crypto from 'expo-crypto';
import { enqueue } from '../sync/outbox';
import type { SerieRegistrada } from './calculos';

export interface Exercicio {
  id: string;
  name: string;
  muscle_group: string;
  /** "biceps:0.5;antebraco:0.5" — alimenta o volume efetivo por grupo. */
  secondary_muscles: string;
  equipment: string;
  instructions: string;
  gif_asset: string;
  video_url: string | null;
  is_archived: number;
}

export interface Treino {
  id: string;
  started_at: string;
  finished_at: string | null;
  notes: string;
}

export interface TreinoResumido extends Treino {
  total_series: number;
  volume_kg: number;
}

export interface Pesagem {
  id: string;
  weight_kg: number;
  measured_at: string;
}

function agora(): string {
  return new Date().toISOString();
}

/** Campos de sincronização comuns a todo registro novo. */
function camposNovos(): { created_at: string; updated_at: string; sync_version: number } {
  const t = agora();
  return { created_at: t, updated_at: t, sync_version: 1 };
}

// ---------------------------------------------------------------- exercícios

export async function listarExercicios(db: SQLiteDatabase): Promise<Exercicio[]> {
  return db.getAllAsync<Exercicio>(
    `SELECT id, name, muscle_group, equipment, instructions, gif_asset,
            video_url, is_archived, secondary_muscles
       FROM exercise
      WHERE deleted_at IS NULL AND is_archived = 0
      ORDER BY muscle_group, name`,
  );
}

export async function buscarExercicio(
  db: SQLiteDatabase,
  id: string,
): Promise<Exercicio | null> {
  return db.getFirstAsync<Exercicio>(
    `SELECT id, name, muscle_group, equipment, instructions, gif_asset,
            video_url, is_archived, secondary_muscles
       FROM exercise WHERE id = ? AND deleted_at IS NULL`,
    id,
  );
}

export async function criarExercicio(
  db: SQLiteDatabase,
  dados: Pick<Exercicio, 'name' | 'muscle_group' | 'equipment'> &
    Partial<Pick<Exercicio, 'instructions' | 'gif_asset' | 'video_url' | 'secondary_muscles'>>,
): Promise<string> {
  const id = Crypto.randomUUID();
  const base = camposNovos();
  const linha = {
    id,
    name: dados.name.trim(),
    muscle_group: dados.muscle_group.trim(),
    equipment: dados.equipment.trim(),
    instructions: dados.instructions ?? '',
    gif_asset: dados.gif_asset ?? '',
    video_url: dados.video_url ?? null,
    is_archived: 0,
    secondary_muscles: dados.secondary_muscles ?? '',
    ...base,
  };

  await db.withExclusiveTransactionAsync(async (txn) => {
    await txn.runAsync(
      `INSERT INTO exercise (id, name, muscle_group, equipment, instructions,
                             gif_asset, video_url, is_archived, secondary_muscles,
                             created_at, updated_at, sync_version)
       VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)`,
      linha.id,
      linha.name,
      linha.muscle_group,
      linha.equipment,
      linha.instructions,
      linha.gif_asset,
      linha.video_url,
      linha.secondary_muscles,
      linha.created_at,
      linha.updated_at,
      linha.sync_version,
    );
    await enqueue(txn, 'exercise', id, 'upsert', linha);
  });

  return id;
}

// -------------------------------------------------------------------- treino

export async function listarTreinos(
  db: SQLiteDatabase,
  limite = 50,
): Promise<TreinoResumido[]> {
  // Agregado no SQL, não em JavaScript: trazer todas as séries para contar no
  // app é a consulta N+1 que aparece na tela quando o histórico cresce.
  return db.getAllAsync<TreinoResumido>(
    `SELECT s.id, s.started_at, s.finished_at, s.notes,
            COUNT(l.id)                                   AS total_series,
            COALESCE(SUM(l.weight_kg * l.reps), 0)        AS volume_kg
       FROM workout_session s
       LEFT JOIN set_log l
              ON l.session_id = s.id AND l.deleted_at IS NULL
      WHERE s.deleted_at IS NULL
      GROUP BY s.id
      ORDER BY s.started_at DESC
      LIMIT ?`,
    limite,
  );
}

export async function treinoEmAndamento(db: SQLiteDatabase): Promise<Treino | null> {
  return db.getFirstAsync<Treino>(
    `SELECT id, started_at, finished_at, notes
       FROM workout_session
      WHERE deleted_at IS NULL AND finished_at IS NULL
      ORDER BY started_at DESC LIMIT 1`,
  );
}

export async function iniciarTreino(db: SQLiteDatabase): Promise<string> {
  const id = Crypto.randomUUID();
  const base = camposNovos();
  const linha = { id, started_at: base.created_at, finished_at: null, notes: '', ...base };

  await db.withExclusiveTransactionAsync(async (txn) => {
    await txn.runAsync(
      `INSERT INTO workout_session (id, started_at, notes, created_at, updated_at, sync_version)
       VALUES (?, ?, '', ?, ?, ?)`,
      id,
      linha.started_at,
      linha.created_at,
      linha.updated_at,
      linha.sync_version,
    );
    await enqueue(txn, 'workout_session', id, 'upsert', linha);
  });

  return id;
}

export async function encerrarTreino(
  db: SQLiteDatabase,
  id: string,
  notas = '',
): Promise<void> {
  const t = agora();
  await db.withExclusiveTransactionAsync(async (txn) => {
    await txn.runAsync(
      `UPDATE workout_session
          SET finished_at = ?, notes = ?, updated_at = ?, sync_version = sync_version + 1
        WHERE id = ?`,
      t,
      notas,
      t,
      id,
    );
    const linha = await txn.getFirstAsync<Record<string, unknown>>(
      `SELECT * FROM workout_session WHERE id = ?`,
      id,
    );
    if (linha) await enqueue(txn, 'workout_session', id, 'upsert', linha);
  });
}

// -------------------------------------------------------------------- séries

export async function seriesDoTreino(
  db: SQLiteDatabase,
  sessionId: string,
): Promise<SerieRegistrada[]> {
  return db.getAllAsync<SerieRegistrada>(
    `SELECT id, exercise_id, set_number, weight_kg, reps, rpe, rir,
            is_warmup, performed_at
       FROM set_log
      WHERE session_id = ? AND deleted_at IS NULL
      ORDER BY performed_at ASC`,
    sessionId,
  );
}

export async function registrarSerie(
  db: SQLiteDatabase,
  dados: {
    session_id: string;
    exercise_id: string;
    set_number: number;
    weight_kg: number;
    reps: number;
    rpe: number | null;
    /** Repetições que ainda dariam antes da falha. */
    rir: number | null;
    is_warmup: boolean;
  },
): Promise<string> {
  const id = Crypto.randomUUID();
  const base = camposNovos();
  const linha = {
    id,
    session_id: dados.session_id,
    exercise_id: dados.exercise_id,
    set_number: dados.set_number,
    weight_kg: dados.weight_kg,
    reps: dados.reps,
    rpe: dados.rpe,
    rir: dados.rir,
    rom_tipo: 'completa',
    parciais_extra: 0,
    rest_seconds: null,
    is_warmup: dados.is_warmup ? 1 : 0,
    performed_at: base.created_at,
    ...base,
  };

  await db.withExclusiveTransactionAsync(async (txn) => {
    await txn.runAsync(
      `INSERT INTO set_log (id, session_id, exercise_id, set_number, weight_kg, reps,
                            rpe, rir, is_warmup, performed_at,
                            created_at, updated_at, sync_version)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      linha.id,
      linha.session_id,
      linha.exercise_id,
      linha.set_number,
      linha.weight_kg,
      linha.reps,
      linha.rpe,
      linha.rir,
      linha.is_warmup,
      linha.performed_at,
      linha.created_at,
      linha.updated_at,
      linha.sync_version,
    );
    await enqueue(txn, 'set_log', id, 'upsert', linha);
  });

  return id;
}

/** Exclusão lógica: DELETE físico seria invisível para o outro lado do sync. */
export async function apagarSerie(db: SQLiteDatabase, id: string): Promise<void> {
  const t = agora();
  await db.withExclusiveTransactionAsync(async (txn) => {
    await txn.runAsync(
      `UPDATE set_log
          SET deleted_at = ?, updated_at = ?, sync_version = sync_version + 1
        WHERE id = ?`,
      t,
      t,
      id,
    );
    await enqueue(txn, 'set_log', id, 'delete', { id, deleted_at: t, updated_at: t });
  });
}

// ------------------------------------------------------------------ recordes

export interface RecordeNaTela {
  exercise_id: string;
  exercicio: string;
  peso_maximo: number;
  reps: number;
  achieved_at: string;
}

export async function listarRecordes(db: SQLiteDatabase): Promise<RecordeNaTela[]> {
  // Deriva do próprio set_log em vez de ler personal_record: o PR é recalculado
  // pelo servidor e pode chegar atrasado, enquanto a série está no aparelho
  // desde o segundo em que foi registrada.
  return db.getAllAsync<RecordeNaTela>(
    `SELECT l.exercise_id,
            e.name                AS exercicio,
            MAX(l.weight_kg)      AS peso_maximo,
            MAX(l.reps)           AS reps,
            MAX(l.performed_at)   AS achieved_at
       FROM set_log l
       JOIN exercise e ON e.id = l.exercise_id
      WHERE l.deleted_at IS NULL AND l.is_warmup = 0
      GROUP BY l.exercise_id, e.name
      ORDER BY e.name`,
  );
}

export async function recordeDeCarga(
  db: SQLiteDatabase,
  exerciseId: string,
): Promise<number | null> {
  const linha = await db.getFirstAsync<{ maximo: number | null }>(
    `SELECT MAX(weight_kg) AS maximo
       FROM set_log
      WHERE exercise_id = ? AND deleted_at IS NULL AND is_warmup = 0`,
    exerciseId,
  );
  return linha?.maximo ?? null;
}

export async function seriesDoExercicioDesde(
  db: SQLiteDatabase,
  exerciseId: string,
  desdeIso: string,
): Promise<SerieRegistrada[]> {
  // Usa ix_setlog_exercise_performed; sem o corte por data isto varreria a
  // tabela inteira a cada abertura do gráfico.
  return db.getAllAsync<SerieRegistrada>(
    // `rir` entra aqui porque o tipo SerieRegistrada o declara. Faltando na
    // seleção, toda linha vinha com rir indefinido e NADA acusava: o tipo
    // dizia que o campo existia, o tsc confiava no tipo, e quem lesse
    // `s.rir` receberia undefined em vez de null.
    `SELECT id, exercise_id, set_number, weight_kg, reps, rpe, rir,
            is_warmup, performed_at
       FROM set_log
      WHERE exercise_id = ? AND performed_at >= ? AND deleted_at IS NULL
      ORDER BY performed_at ASC`,
    exerciseId,
    desdeIso,
  );
}

// -------------------------------------------------------------- peso corporal

export async function listarPesagens(
  db: SQLiteDatabase,
  desdeIso: string,
): Promise<Pesagem[]> {
  return db.getAllAsync<Pesagem>(
    `SELECT id, weight_kg, measured_at
       FROM body_weight
      WHERE measured_at >= ? AND deleted_at IS NULL
      ORDER BY measured_at ASC`,
    desdeIso,
  );
}

export async function registrarPesagem(
  db: SQLiteDatabase,
  pesoKg: number,
): Promise<string> {
  const id = Crypto.randomUUID();
  const base = camposNovos();
  const linha = { id, weight_kg: pesoKg, measured_at: base.created_at, ...base };

  await db.withExclusiveTransactionAsync(async (txn) => {
    await txn.runAsync(
      `INSERT INTO body_weight (id, weight_kg, measured_at, created_at, updated_at, sync_version)
       VALUES (?, ?, ?, ?, ?, ?)`,
      id,
      pesoKg,
      linha.measured_at,
      linha.created_at,
      linha.updated_at,
      linha.sync_version,
    );
    await enqueue(txn, 'body_weight', id, 'upsert', linha);
  });

  return id;
}
