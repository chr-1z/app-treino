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

/**
 * O Render Free devolve 502 enquanto o container está subindo — não demora,
 * falha rápido. Por isso o aviso de "acordando" não pode depender só de
 * demora: tem que reagir a estes códigos também.
 */
const STATUS_SERVIDOR_SUBINDO = [502, 503, 504];

/** Por que a renovação do token falhou. A diferença decide se desloga. */
type RenovacaoFalhou = 'sessao_acabou' | 'rede_falhou';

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
  /** True enquanto o servidor responde 502/503/504: o app está esperando subir. */
  servidorSubindo: boolean;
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
  const [servidorSubindo, setServidorSubindo] = useState(false);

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
    // token não há o que mostrar.
    //
    // O cold start do Render aparece de DUAS formas, e tratar só uma delas
    // deixava a tela mentindo: ou a requisição demora (o timeout cobre), ou
    // o Render devolve 502 na hora enquanto o container sobe. No segundo caso
    // a resposta volta em meio segundo e o usuário via "Falha no login (HTTP
    // 502)", como se fosse culpa dele. Aqui o 502 é tratado pelo que é —
    // servidor subindo — e a tentativa se repete sozinha.
    const TENTATIVAS = 6;
    const ESPERA_MS = 12_000;

    setServidorSubindo(false);
    let ultimoErro: Error | null = null;

    for (let tentativa = 1; tentativa <= TENTATIVAS; tentativa += 1) {
      const controle = new AbortController();
      const timer = setTimeout(() => controle.abort(), 90_000);
      try {
        const resposta = await fetch(`${API_BASE_URL}/v1/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: emailInformado.trim(), password: senha }),
          signal: controle.signal,
        });

        if (STATUS_SERVIDOR_SUBINDO.includes(resposta.status)) {
          setServidorSubindo(true);
          ultimoErro = new Error(
            'O servidor ainda está subindo. Ele hiberna no plano gratuito; tente de novo em um minuto.',
          );
          if (tentativa < TENTATIVAS) {
            await new Promise((r) => setTimeout(r, ESPERA_MS));
            continue;
          }
          throw ultimoErro;
        }

        if (!resposta.ok) {
          // Cada um destes o usuário precisa distinguir: senha errada,
          // "tentou demais" e conta bloqueada pedem ações diferentes.
          if (resposta.status === 401) throw new Error('E-mail ou senha incorretos.');
          if (resposta.status === 429)
            throw new Error('Muitas tentativas. Aguarde um minuto.');
          if (resposta.status === 423)
            throw new Error(
              'Conta bloqueada por 15 minutos após tentativas seguidas de senha errada.',
            );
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
        setServidorSubindo(false);
        return;
      } finally {
        clearTimeout(timer);
      }
    }

    throw ultimoErro ?? new Error('Não foi possível entrar.');
  }, []);

  /**
   * Troca o refresh token por um par novo.
   *
   * O access token dura 15 minutos e a sincronização roda a cada 30: sem isto
   * a SEGUNDA sincronização do dia já ia com token vencido, levava 401, e a
   * fila crescia até o dono sair e entrar de novo. O refresh era guardado no
   * login e nunca lido.
   */
  const renovarToken = useCallback(async (): Promise<RenovacaoFalhou | string> => {
    const refresh = await SecureStore.getItemAsync(CHAVE_REFRESH);
    if (!refresh) return 'sessao_acabou';

    // CUIDADO AO MEXER: este caminho desloga o usuário quando falha, e por
    // isso precisa separar "o refresh foi recusado" de "a rede não ajudou".
    //
    // Sem essa separação, o cold start do Render matava a sessão: a
    // sincronização das 30 min vai com o access token de 15 min vencido,
    // leva 401, pede renovação, o servidor hibernado responde 502 em meio
    // segundo, e o app entendia isso como sessão expirada. O dono abria o
    // app na tela de login sem ter feito nada.
    //
    // Também havia um segundo modo de falha: sem AbortController, um fetch
    // pendurado nunca resolvia e deixava `sincronizando` preso em true para
    // sempre — toda sincronização seguinte caía fora no início, e a fila
    // parava até reiniciar o app.
    const controle = new AbortController();
    const timer = setTimeout(() => controle.abort(), 90_000);
    let resposta: Response;
    try {
      resposta = await fetch(`${API_BASE_URL}/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refresh }),
        signal: controle.signal,
      });
    } catch {
      return 'rede_falhou';
    } finally {
      clearTimeout(timer);
    }

    if (STATUS_SERVIDOR_SUBINDO.includes(resposta.status)) return 'rede_falhou';
    // 401 e 403 são recusa de verdade: o refresh venceu ou foi rotacionado
    // por outro aparelho. Qualquer outro código é problema do servidor, e
    // deslogar por causa dele seria punir o usuário por um 500.
    if (resposta.status === 401 || resposta.status === 403) return 'sessao_acabou';
    if (!resposta.ok) return 'rede_falhou';

    const corpo = (await resposta.json()) as {
      access_token: string;
      refresh_token: string;
    };
    // O servidor ROTACIONA: o refresh apresentado morre. Guardar o novo não
    // é opcional — sem isso a próxima renovação falha.
    await Promise.all([
      SecureStore.setItemAsync(CHAVE_ACCESS, corpo.access_token),
      SecureStore.setItemAsync(CHAVE_REFRESH, corpo.refresh_token),
    ]);
    setToken(corpo.access_token);
    return corpo.access_token;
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
      let resultado = await sincronizar(db, API_BASE_URL, token);

      // 401 aqui quase sempre é só o access token de 15 minutos vencido.
      // Renova e tenta uma vez; se o refresh também falhou, aí sim a sessão
      // acabou de verdade.
      if (resultado.erro?.includes('401')) {
        const novo = await renovarToken();
        if (novo === 'sessao_acabou') {
          // Só aqui a sessão acabou de verdade.
          await sair();
        } else if (novo === 'rede_falhou') {
          // Servidor acordando ou rede ruim: a sessão continua válida e a
          // próxima rodada tenta de novo. Deslogar aqui seria o bug.
          resultado = { ...resultado, erro: 'Servidor indisponível agora; tentaremos de novo.' };
        } else {
          resultado = await sincronizar(db, API_BASE_URL, novo);
        }
      }

      if (resultado.erro) setErroSync(resultado.erro);
      else setUltimoSync(new Date().toISOString());
      setPendentes(await pendingCount(db));
      return resultado;
    } finally {
      setSincronizando(false);
    }
  }, [db, token, sincronizando, renovarToken, sair]);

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
      servidorSubindo,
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
      servidorSubindo,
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
