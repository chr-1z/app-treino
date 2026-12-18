/**
 * Leitura do Samsung Health através do Health Connect.
 *
 * POR QUE NÃO O SDK DA SAMSUNG: a parceria do Samsung Health SDK não é aberta,
 * é concedida caso a caso mediante solicitação. O Health Connect é API pública
 * do Android, e o Samsung Health sincroniza com ele nos dois sentidos desde a
 * versão 6.22.5 do aplicativo. Os dados do Galaxy Watch chegam ao Health
 * Connect através do celular pareado.
 *
 * NÃO EXISTE TEMPO REAL, e isso é limitação da plataforma:
 *   - o app só lê em primeiro plano, salvo permissão extra de segundo plano;
 *   - tarefas periódicas em segundo plano têm período mínimo de 15 minutos;
 *   - não há push: o app pergunta, o Health Connect responde.
 * O resultado é "quase tempo real": instantâneo ao abrir o app, mais uma
 * varredura a cada 15 a 30 minutos. Para passos, sono e FC do dia, isso é
 * indistinguível de tempo real.
 */

import * as Crypto from 'expo-crypto';
import {
  getChanges,
  getGrantedPermissions,
  getSdkStatus,
  initialize,
  readRecords,
  requestPermission,
  SdkAvailabilityStatus,
} from 'react-native-health-connect';
import type { SQLiteDatabase } from 'expo-sqlite';

/**
 * Permissões pedidas na primeira abertura.
 *
 * A de segundo plano NÃO está aqui de propósito: ela é pedida depois, quando o
 * app já provou utilidade. Pedir tudo de uma vez aumenta muito a chance de
 * recusa, e o usuário pode revogar o acesso a qualquer momento.
 */
const PERMISSOES_INICIAIS = [
  { accessType: 'read', recordType: 'Steps' },
  { accessType: 'read', recordType: 'HeartRate' },
  { accessType: 'read', recordType: 'SleepSession' },
  { accessType: 'read', recordType: 'ActiveCaloriesBurned' },
] as const;

const TIPOS = ['Steps', 'HeartRate', 'SleepSession', 'ActiveCaloriesBurned'] as const;
type TipoRegistro = (typeof TIPOS)[number];

const MAPA_METRICA: Record<TipoRegistro, { metric_type: string; unit: string }> = {
  Steps: { metric_type: 'steps', unit: 'passos' },
  HeartRate: { metric_type: 'heart_rate', unit: 'bpm' },
  SleepSession: { metric_type: 'sleep_minutes', unit: 'min' },
  ActiveCaloriesBurned: { metric_type: 'active_calories', unit: 'kcal' },
};

export async function disponivel(): Promise<boolean> {
  const status = await getSdkStatus();
  return status === SdkAvailabilityStatus.SDK_AVAILABLE;
}

export async function pedirPermissoes(): Promise<boolean> {
  if (!(await initialize())) return false;
  const concedidas = await requestPermission([...PERMISSOES_INICIAIS]);
  return concedidas.length > 0;
}

/** Pedida separadamente, mais tarde, pelos motivos explicados acima. */
export async function pedirPermissaoSegundoPlano(): Promise<boolean> {
  const concedidas = await requestPermission([
    { accessType: 'read', recordType: 'READ_HEALTH_DATA_IN_BACKGROUND' } as never,
  ]);
  return concedidas.length > 0;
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

/**
 * Primeira execução: lê o histórico por intervalo de tempo e guarda o token
 * inicial. A partir daí a leitura passa a ser incremental.
 */
async function cargaInicial(db: SQLiteDatabase, diasAtras = 90): Promise<number> {
  const fim = new Date();
  const inicio = new Date(fim.getTime() - diasAtras * 86_400_000);
  let total = 0;

  for (const tipo of TIPOS) {
    const { records } = await readRecords(tipo, {
      timeRangeFilter: {
        operator: 'between',
        startTime: inicio.toISOString(),
        endTime: fim.toISOString(),
      },
    });
    for (const registro of records) {
      await gravarMetrica(db, tipo, registro);
      total += 1;
    }
  }

  await gravarEstado(db, 'hc_last_read', fim.toISOString());
  return total;
}

/**
 * Leitura incremental por changes token.
 *
 * O token expira. Quando isso acontece, não há como saber o que mudou, e a
 * única saída correta é reler tudo a partir de hc_last_read — por isso esse
 * fallback é guardado desde a carga inicial.
 */
export async function sincronizarSaude(db: SQLiteDatabase): Promise<number> {
  if (!(await disponivel())) return 0;
  await initialize();

  const concedidas = await getGrantedPermissions();
  if (concedidas.length === 0) return 0;

  let token = await lerEstado(db, 'hc_token');
  if (!token) {
    const total = await cargaInicial(db);
    return total;
  }

  let total = 0;
  try {
    for (;;) {
      const resposta = await getChanges({ changesToken: token });

      // O token expirado NÃO vem como exceção: vem como `changesTokenExpired`
      // na resposta, com a lista de mudanças vazia. Tratar isso só no `catch`
      // fazia o app aceitar silenciosamente um ciclo sem nenhuma mudança e
      // seguir gravando o mesmo token morto — nenhuma métrica nova entraria,
      // e nada apareceria como erro.
      if (resposta.changesTokenExpired) {
        throw new Error('changes token expirado');
      }

      for (const mudanca of resposta.upsertionChanges) {
        await gravarMetrica(
          db,
          mudanca.record.recordType as TipoRegistro,
          mudanca.record as unknown as Record<string, unknown>,
        );
        total += 1;
      }

      for (const exclusao of resposta.deletionChanges) {
        // Exclusão feita no Samsung Health. É por isso que o health_connect_id
        // precisa ser persistido: sem ele não há como saber a qual linha esta
        // exclusão se refere.
        await db.runAsync(
          `UPDATE health_metric
              SET deleted_at = ?, updated_at = ?, sync_version = sync_version + 1
            WHERE health_connect_id = ?`,
          new Date().toISOString(),
          new Date().toISOString(),
          exclusao.recordId,
        );
        total += 1;
      }

      token = resposta.nextChangesToken;
      await gravarEstado(db, 'hc_token', token);
      if (!resposta.hasMore) break;
    }
  } catch {
    // Token expirado ou inválido: relê a partir da última leitura conhecida.
    await db.runAsync(`DELETE FROM sync_state WHERE key = 'hc_token'`);
    total += await cargaInicial(db, 7);
  }

  await gravarEstado(db, 'hc_last_read', new Date().toISOString());
  return total;
}

async function gravarMetrica(
  db: SQLiteDatabase,
  tipo: TipoRegistro,
  registro: Record<string, unknown>,
): Promise<void> {
  const mapa = MAPA_METRICA[tipo];
  if (!mapa) return;

  const agora = new Date().toISOString();
  const hcId = String(registro.metadata ? (registro.metadata as never)['id'] : '');
  const origem = registro.metadata
    ? String((registro.metadata as never)['dataOrigin'] ?? '')
    : null;

  await db.runAsync(
    `INSERT INTO health_metric
       (id, metric_type, value, unit, recorded_at, period_end,
        health_connect_id, data_origin, created_at, updated_at, sync_version)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
     ON CONFLICT(health_connect_id) DO UPDATE SET
       value = excluded.value,
       recorded_at = excluded.recorded_at,
       period_end = excluded.period_end,
       deleted_at = NULL,
       updated_at = excluded.updated_at,
       sync_version = health_metric.sync_version + 1`,
    Crypto.randomUUID(),
    mapa.metric_type,
    Number(registro.count ?? registro.energy ?? registro.beatsPerMinute ?? 0),
    mapa.unit,
    String(registro.startTime ?? registro.time ?? agora),
    registro.endTime ? String(registro.endTime) : null,
    hcId || null,
    origem,
    agora,
    agora,
  );
}
