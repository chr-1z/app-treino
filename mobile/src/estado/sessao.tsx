/**
 * Sessão do app: banco aberto, token guardado e estado da sincronização.
 *
 * O token vai no SecureStore (Keystore do Android), nunca no SQLite: o banco é
 * copiado em backup do aparelho, o Keystore não.
 *
 * A sincronização mora aqui porque é global — o contador de pendências aparece
 * em mais de uma tela e precisa ser o mesmo número em todas.
 */

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import * as SecureStore from 'expo-secure-store';
import type { SQLiteDatabase } from 'expo-sqlite';
import { abrirBanco } from '../db';
import { pendingCount } from '../sync/outbox';
import { sincronizar, type SyncResult } from '../sync/client';
import { API_BASE_URL } from '../config';

const CHAVE_ACCESS = 'treino.access_token';
const CHAVE_REFRESH = 'treino.refresh_token';
const CHAVE_EMAIL = 'treino.email';

export interface EstadoSessao {
  db: SQLiteDatabase | null;
  carregando: boolean;
  token: string | null;
  email: string | null;
  pendentes: number;
  ultimoSync: string | null;
  sincronizando: boolean;
  erroSync: string | null;
  entrar: (email: string, senha: string) => Promise<void>;
  sair: () => Promise<void>;
  sincronizarAgora: () => Promise<SyncResult | null>;
  atualizarPendentes: () => Promise<void>;
}

const Contexto = createContext<EstadoSessao | null>(null);

export function ProvedorSessao({ children }: { children: React.ReactNode }) {
  const [db, setDb] = useState<SQLiteDatabase | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [token, setToken] = useState<string | null>(null);
  const [email, setEmail] = useState<string | null>(null);
  const [pendentes, setPendentes] = useState(0);
  const [ultimoSync, setUltimoSync] = useState<string | null>(null);
  const [sincronizando, setSincronizando] = useState(false);
  const [erroSync, setErroSync] = useState<string | null>(null);

  // Abre o banco e lê o token guardado. Só isto bloqueia a primeira pintura:
  // é trabalho de disco local, da ordem de milissegundos.
  useEffect(() => {
    let ativo = true;
    (async () => {
      const banco = await abrirBanco();
      const [acesso, emailSalvo] = await Promise.all([
        SecureStore.getItemAsync(CHAVE_ACCESS),
        SecureStore.getItemAsync(CHAVE_EMAIL),
      ]);
      if (!ativo) return;
      setDb(banco);
      setToken(acesso);
      setEmail(emailSalvo);
      setPendentes(await pendingCount(banco));
      setCarregando(false);
    })();
    return () => {
      ativo = false;
    };
  }, []);

  const atualizarPendentes = useCallback(async () => {
    if (!db) return;
    setPendentes(await pendingCount(db));
  }, [db]);

  const entrar = useCallback(async (emailInformado: string, senha: string) => {
    // Único ponto do app em que a interface espera a rede de propósito: sem
    // token não há o que mostrar. O timeout é generoso por causa do cold start.
    const controle = new AbortController();
    const timer = setTimeout(() => controle.abort(), 90_000);
    try {
      const resposta = await fetch(`${API_BASE_URL}/v1/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: emailInformado.trim(), password: senha }),
        signal: controle.signal,
      });

      if (!resposta.ok) {
        // 401 e 429 são os dois que o usuário precisa distinguir: senha errada
        // e "tentou demais". Qualquer outro vira mensagem genérica.
        if (resposta.status === 401) throw new Error('E-mail ou senha incorretos.');
        if (resposta.status === 429) throw new Error('Muitas tentativas. Aguarde um minuto.');
        throw new Error(`Falha no login (HTTP ${resposta.status}).`);
      }

      const corpo = (await resposta.json()) as {
        access_token: string;
        refresh_token: string;
      };
      await Promise.all([
        SecureStore.setItemAsync(CHAVE_ACCESS, corpo.access_token),
        SecureStore.setItemAsync(CHAVE_REFRESH, corpo.refresh_token),
        SecureStore.setItemAsync(CHAVE_EMAIL, emailInformado.trim()),
      ]);
      setToken(corpo.access_token);
      setEmail(emailInformado.trim());
    } finally {
      clearTimeout(timer);
    }
  }, []);

  const sair = useCallback(async () => {
    // O banco local NÃO é apagado: o dado é do usuário e a fila pendente ainda
    // precisa subir no próximo login. Sair é esquecer o token, nada mais.
    await Promise.all([
      SecureStore.deleteItemAsync(CHAVE_ACCESS),
      SecureStore.deleteItemAsync(CHAVE_REFRESH),
    ]);
    setToken(null);
  }, []);

  const sincronizarAgora = useCallback(async () => {
    if (!db || !token || sincronizando) return null;
    setSincronizando(true);
    setErroSync(null);
    try {
      const resultado = await sincronizar(db, API_BASE_URL, token);
      if (resultado.erro) setErroSync(resultado.erro);
      else setUltimoSync(new Date().toISOString());
      setPendentes(await pendingCount(db));
      return resultado;
    } finally {
      setSincronizando(false);
    }
  }, [db, token, sincronizando]);

  // Sincroniza ao abrir e a cada 30 min. Nunca na ação do usuário: a tela já
  // respondeu antes de qualquer coisa chegar perto da rede.
  useEffect(() => {
    if (!db || !token) return;
    void sincronizarAgora();
    const intervalo = setInterval(() => void sincronizarAgora(), 30 * 60_000);
    return () => clearInterval(intervalo);
    // sincronizarAgora muda a cada render de `sincronizando`; incluí-la aqui
    // reiniciaria o intervalo toda vez.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [db, token]);

  const valor = useMemo<EstadoSessao>(
    () => ({
      db,
      carregando,
      token,
      email,
      pendentes,
      ultimoSync,
      sincronizando,
      erroSync,
      entrar,
      sair,
      sincronizarAgora,
      atualizarPendentes,
    }),
    [
      db,
      carregando,
      token,
      email,
      pendentes,
      ultimoSync,
      sincronizando,
      erroSync,
      entrar,
      sair,
      sincronizarAgora,
      atualizarPendentes,
    ],
  );

  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

export function useSessao(): EstadoSessao {
  const valor = useContext(Contexto);
  if (!valor) throw new Error('useSessao fora do ProvedorSessao');
  return valor;
}

/** Banco já aberto. Telas dentro do app só montam depois do carregamento. */
export function useBanco(): SQLiteDatabase {
  const { db } = useSessao();
  if (!db) throw new Error('banco ainda não aberto');
  return db;
}
