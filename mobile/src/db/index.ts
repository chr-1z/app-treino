/**
 * Abertura do banco local e aplicação das migrações.
 *
 * As migrações são uma lista imutável: cada posição do array é uma versão.
 * Nunca edite uma migração já publicada — acrescente outra. Um aparelho que
 * já rodou a versão 1 nunca vai rodá-la de novo, então uma correção feita
 * no lugar simplesmente não chega nele.
 */

import * as SQLite from 'expo-sqlite';
import { MIGRATIONS } from './schema';

const NOME_BANCO = 'treino.db';

export async function abrirBanco(): Promise<SQLite.SQLiteDatabase> {
  const db = await SQLite.openDatabaseAsync(NOME_BANCO);
  await aplicarMigracoes(db);
  return db;
}

async function aplicarMigracoes(db: SQLite.SQLiteDatabase): Promise<void> {
  const linha = await db.getFirstAsync<{ user_version: number }>('PRAGMA user_version');
  const versaoAtual = linha?.user_version ?? 0;

  if (versaoAtual >= MIGRATIONS.length) return;

  for (let i = versaoAtual; i < MIGRATIONS.length; i += 1) {
    const passo = MIGRATIONS[i];
    // O laço é limitado por MIGRATIONS.length, então `passo` sempre existe; a
    // checagem está aqui só para o compilador em modo estrito.
    if (passo) await db.execAsync(passo);
  }

  // PRAGMA não aceita parâmetro vinculado, daí a interpolação. O valor vem de
  // MIGRATIONS.length, nunca de entrada externa.
  await db.execAsync(`PRAGMA user_version = ${MIGRATIONS.length}`);
}

/** UUID v4 gerado no cliente. Todo registro novo nasce com um. */
export { randomUUID } from 'expo-crypto';
