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

  // `foreign_keys` é pragma DE CONEXÃO: não persiste no arquivo, ao
  // contrário de `journal_mode = WAL`. Ele estava só dentro da migração 0,
  // e `aplicarMigracoes` retorna cedo em toda abertura depois da primeira —
  // ou seja, as chaves estrangeiras valiam na primeiríssima execução do app
  // e nunca mais.
  //
  // O efeito é invisível no aparelho e aparece do outro lado: um `set_log`
  // órfão entra calado aqui, sobe para o Postgres, que TEM a restrição de
  // verdade, e vira uma entrada travada na fila. Pior para diagnosticar
  // porque instalação nova se comporta diferente de instalação antiga.
  await db.execAsync('PRAGMA foreign_keys = ON;');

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
