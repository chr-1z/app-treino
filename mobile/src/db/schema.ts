/**
 * Schema do SQLite local.
 *
 * O SQLite é a FONTE DA VERDADE do app, não um cache. O usuário registra a
 * série na academia, muitas vezes sem sinal, e a tela precisa responder na
 * hora. A sincronização com a API é um processo de fundo que pode falhar
 * sem travar nada.
 *
 * Os campos de sincronização espelham o SyncMixin do backend:
 *   id            UUID gerado AQUI, no cliente, nunca autoincremento
 *   updated_at    base do cursor e da resolução de conflito
 *   deleted_at    exclusão lógica; DELETE físico seria invisível para o servidor
 *   sync_version  detecta escrita concorrente
 */

export const SCHEMA_VERSION = 1;

export const MIGRATIONS: string[] = [
  `
  PRAGMA journal_mode = WAL;
  PRAGMA foreign_keys = ON;

  CREATE TABLE IF NOT EXISTS exercise (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    muscle_group   TEXT NOT NULL DEFAULT '',
    equipment      TEXT NOT NULL DEFAULT '',
    instructions   TEXT NOT NULL DEFAULT '',
    gif_asset      TEXT NOT NULL DEFAULT '',
    video_url      TEXT,
    is_archived    INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    deleted_at     TEXT,
    sync_version   INTEGER NOT NULL DEFAULT 1
  );

  CREATE TABLE IF NOT EXISTS workout_session (
    id             TEXT PRIMARY KEY,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    notes          TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    deleted_at     TEXT,
    sync_version   INTEGER NOT NULL DEFAULT 1
  );

  CREATE TABLE IF NOT EXISTS set_log (
    id             TEXT PRIMARY KEY,
    session_id     TEXT NOT NULL REFERENCES workout_session(id),
    exercise_id    TEXT NOT NULL REFERENCES exercise(id),
    set_number     INTEGER NOT NULL,
    weight_kg      REAL NOT NULL,
    reps           INTEGER NOT NULL,
    rpe            REAL,
    rest_seconds   INTEGER,
    is_warmup      INTEGER NOT NULL DEFAULT 0,
    performed_at   TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    deleted_at     TEXT,
    sync_version   INTEGER NOT NULL DEFAULT 1
  );

  CREATE TABLE IF NOT EXISTS personal_record (
    id             TEXT PRIMARY KEY,
    exercise_id    TEXT NOT NULL REFERENCES exercise(id),
    record_type    TEXT NOT NULL,
    value          REAL NOT NULL,
    reps           INTEGER,
    achieved_at    TEXT NOT NULL,
    set_log_id     TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    deleted_at     TEXT,
    sync_version   INTEGER NOT NULL DEFAULT 1
  );

  CREATE TABLE IF NOT EXISTS body_weight (
    id             TEXT PRIMARY KEY,
    weight_kg      REAL NOT NULL,
    measured_at    TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    deleted_at     TEXT,
    sync_version   INTEGER NOT NULL DEFAULT 1
  );

  CREATE TABLE IF NOT EXISTS health_metric (
    id                 TEXT PRIMARY KEY,
    metric_type        TEXT NOT NULL,
    value              REAL NOT NULL,
    unit               TEXT NOT NULL DEFAULT '',
    recorded_at        TEXT NOT NULL,
    period_end         TEXT,
    health_connect_id  TEXT,
    data_origin        TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    deleted_at         TEXT,
    sync_version       INTEGER NOT NULL DEFAULT 1
  );

  -- Fila de escritas pendentes. Nunca sincroniza: é local por definição.
  CREATE TABLE IF NOT EXISTS outbox (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_table     TEXT NOT NULL,
    entity_id        TEXT NOT NULL,
    operation        TEXT NOT NULL,
    payload          TEXT NOT NULL,
    idempotency_key  TEXT NOT NULL,
    attempts         INTEGER NOT NULL DEFAULT 0,
    last_error       TEXT,
    created_at       TEXT NOT NULL
  );

  -- Estado dos DOIS processos de sincronização, que são independentes:
  --   api_cursor   -> último updated_at recebido da API
  --   hc_token     -> changes token do Health Connect
  --   hc_last_read -> fallback para quando o token do Health Connect expira
  -- Guarda também um cache que não é de sincronização:
  --   plano_referencia -> JSON do plano vindo de /v1/stats/plan, para a
  --                       tela do plano abrir offline. É esta a lista que
  --                       se consulta antes de escolher uma chave nova.
  CREATE TABLE IF NOT EXISTS sync_state (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
  );

  -- Sustenta os gráficos de 15/30/60/90 dias. Sem ele, cada abertura
  -- de gráfico varre a tabela inteira.
  CREATE INDEX IF NOT EXISTS ix_setlog_exercise_performed
    ON set_log (exercise_id, performed_at DESC);
  CREATE INDEX IF NOT EXISTS ix_setlog_session   ON set_log (session_id);
  CREATE INDEX IF NOT EXISTS ix_session_started  ON workout_session (started_at DESC);
  CREATE INDEX IF NOT EXISTS ix_bodyweight_date  ON body_weight (measured_at DESC);
  CREATE INDEX IF NOT EXISTS ix_health_type_date ON health_metric (metric_type, recorded_at DESC);
  CREATE UNIQUE INDEX IF NOT EXISTS ux_health_hc_id
    ON health_metric (health_connect_id) WHERE health_connect_id IS NOT NULL;

  -- Um índice de updated_at por tabela sincronizável: é o que o push consulta.
  CREATE INDEX IF NOT EXISTS ix_exercise_updated   ON exercise (updated_at);
  CREATE INDEX IF NOT EXISTS ix_session_updated    ON workout_session (updated_at);
  CREATE INDEX IF NOT EXISTS ix_setlog_updated     ON set_log (updated_at);
  CREATE INDEX IF NOT EXISTS ix_pr_updated         ON personal_record (updated_at);
  CREATE INDEX IF NOT EXISTS ix_bodyweight_updated ON body_weight (updated_at);
  CREATE INDEX IF NOT EXISTS ix_health_updated     ON health_metric (updated_at);
  `,

  // ---- Migração 2: RIR, amplitude e músculos secundários ----
  //
  // Entrada NOVA no array, nunca edição da anterior: um aparelho que já
  // rodou a migração 1 não a executa de novo, então corrigir lá em cima não
  // chegaria nele.
  //
  // Espelha a migração b1c2d3e4f5a6 do servidor. Os quatro campos precisam
  // existir nos dois lados com o MESMO nome, senão o pull monta um INSERT
  // com coluna que o SQLite não tem e derruba a transação do lote inteiro —
  // o mesmo modo de falha do user_id.
  `
  -- RIR é nullable: as séries já registradas não têm esse dado, e inventar
  -- um valor seria pior que a ausência dele.
  ALTER TABLE set_log ADD COLUMN rir INTEGER;
  ALTER TABLE set_log ADD COLUMN rom_tipo TEXT NOT NULL DEFAULT 'completa';
  ALTER TABLE set_log ADD COLUMN parciais_extra INTEGER NOT NULL DEFAULT 0;
  ALTER TABLE exercise ADD COLUMN secondary_muscles TEXT NOT NULL DEFAULT '';
  `,
];

/** Ordem de aplicação no pull: respeita as chaves estrangeiras. */
export const SYNCABLE_TABLES = [
  'exercise',
  'workout_session',
  'set_log',
  'personal_record',
  'body_weight',
  'health_metric',
] as const;

export type SyncableTable = (typeof SYNCABLE_TABLES)[number];
