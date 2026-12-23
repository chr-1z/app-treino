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

/**
 * Identidade do lote: as chaves das entradas, em ordem, condensadas.
 *
 * Qualquer operação a mais ou a menos muda a chave, que é exatamente o que
 * se quer — reenvio do MESMO lote reaproveita a resposta; lote diferente é
 * requisição nova.
 */
export function chaveDoLote(lote: OutboxEntry[]): string {
  const material = lote.map((e) => e.idempotency_key).join('|');
  // djb2: não precisa ser criptográfico, só estável e barato. A chave do
  // primeiro item entra junto para o valor continuar legível no servidor.
  let hash = 5381;
  for (let i = 0; i < material.length; i += 1) {
    hash = ((hash << 5) + hash + material.charCodeAt(i)) >>> 0;
  }
  return `${lote[0]?.idempotency_key ?? 'vazio'}-${lote.length}-${hash.toString(16)}`;
}

async function enviarLote(
  baseUrl: string,
  token: string,
  lote: OutboxEntry[],
): Promise<{ applied: number; rejected: { id: string; reason: string }[] }> {
  // Todas as operações do lote compartilham uma Idempotency-Key, porque é o
  // LOTE que é reenviado em caso de timeout, não cada operação isolada.
  //
  // A chave vem do CONJUNTO de operações, não da primeira entrada. Usar
  // `lote[0].idempotency_key` parecia equivalente e não era: depois de um
  // envio cuja resposta se perdeu, a fila ganha operações novas, o lote
  // seguinte começa na mesma entrada e repete a chave — o servidor reconhece
  // a chave, devolve a resposta antiga sem aplicar nada, e o cliente apaga da
  // fila operações que nunca chegaram. Perda silenciosa de treino.
  const chave = chaveDoLote(lote);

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

    // EXCLUSIVA, e isto não é detalhe: `withTransactionAsync` NÃO impede que
    // outras consultas da mesma conexão entrem no meio da transação aberta —
    // está dito na documentação do próprio expo-sqlite.
    //
    // O pull de um lote grande fica aberto por dezenas de segundos (cold
    // start do Render mais a latência do Neon). Se o dono tocar "Registrar
    // série" nesse intervalo, o INSERT dele cai DENTRO desta transação; e se
    // qualquer `aplicarRegistro` falhar, o ROLLBACK leva junto a série e a
    // entrada de outbox dela.
    //
    // Na tela isso aparece assim: a série surge na lista, porque o estado do
    // React já foi atualizado, e SOME ao voltar para a tela. Sem erro, sem
    // console. E a aba de sincronização nem acusa, porque a linha e a fila
    // somem juntas e o contador de pendências nunca chegou a contá-la.
    await db.withExclusiveTransactionAsync(async (txn) => {
      // A ordem importa: set_log referencia exercise e workout_session.
      for (const tabela of SYNCABLE_TABLES) {
        for (const registro of corpo.changes[tabela] ?? []) {
          await aplicarRegistro(txn, tabela, registro);
          total += 1;
        }
      }
    });

    // O cursor NUNCA retrocede. Com relógios levemente dessincronizados entre
    // o servidor e o aparelho, aceitar um cursor menor reprocessaria o mesmo
    // intervalo indefinidamente.
    const avancou = corpo.next_cursor > cursor;
    if (avancou) {
      cursor = corpo.next_cursor;
      await gravarEstado(db, 'api_cursor', cursor);
    }

    // Sem esta guarda, um `has_more: true` com cursor parado gira o laço para
    // sempre com o app em primeiro plano, gastando bateria e dados.
    temMais = Boolean(corpo.has_more) && avancou;
  }

  return total;
}

/**
 * Colunas que cada tabela local realmente tem, lidas uma vez do próprio banco.
 *
 * O servidor devolve a linha inteira, incluindo `user_id`, que não existe no
 * SQLite do aparelho — lá só há os dados de um usuário, então a coluna seria
 * redundante. Montar o INSERT a partir das chaves do JSON estourava com
 * "table exercise has no column named user_id" e derrubava a transação do
 * lote: nenhuma mudança vinda do servidor jamais chegava ao celular.
 *
 * O cache evita um PRAGMA por registro num pull de centenas de linhas.
 */
const colunasPorTabela = new Map<string, Set<string>>();

async function colunasLocais(db: SQLiteDatabase, tabela: string): Promise<Set<string>> {
  const emCache = colunasPorTabela.get(tabela);
  if (emCache) return emCache;

  const linhas = await db.getAllAsync<{ name: string }>(
    `PRAGMA table_info(${tabela})`,
  );
  const nomes = new Set(linhas.map((l) => l.name));
  colunasPorTabela.set(tabela, nomes);
  return nomes;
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

  const aceitas = await colunasLocais(db, tabela);
  const colunas = Object.keys(registro).filter((c) => aceitas.has(c));
  if (colunas.length === 0) return;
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

        // Só sai da fila o que o servidor confirmou. O que ele REJEITOU
        // (conflito, dono errado, campo desconhecido) fica, com o motivo
        // gravado, e aparece na aba de Sincronização. Apagar tudo às cegas
        // fazia a série rejeitada sumir sem o dono nunca saber.
        const rejeitadas = new Map(
          (resultado.rejected ?? []).map((r) => [r.id, r.reason]),
        );
        const aplicadas = lote.filter((e) => !rejeitadas.has(e.entity_id));
        await ack(db, aplicadas.map((e) => e.id));

        for (const entrada of lote) {
          const motivo = rejeitadas.get(entrada.entity_id);
          if (motivo) await recordFailure(db, entrada.id, motivo);
        }

        enviadas += resultado.applied;

        // Lote inteiro rejeitado: insistir agora repetiria a mesma rejeição
        // para sempre e travaria a fila.
        if (aplicadas.length === 0) {
          return {
            enviadas,
            recebidas: 0,
            erro: `${rejeitadas.size} operação(ões) rejeitada(s) pelo servidor`,
          };
        }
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
