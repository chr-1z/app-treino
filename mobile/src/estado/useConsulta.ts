/**
 * Consulta ao banco local com recarga ao voltar para a tela.
 *
 * Toda tela do app lê do SQLite e precisa reler quando o usuário volta de
 * outra — registrou uma série, voltou para a lista, o total mudou. Como é
 * disco local, recarregar na volta é barato e dispensa cache, invalidação e
 * qualquer biblioteca de estado de servidor.
 */

import { useCallback, useState } from 'react';
import { useFocusEffect } from 'expo-router';

export interface Consulta<T> {
  dados: T | null;
  carregando: boolean;
  erro: string | null;
  recarregar: () => void;
}

export function useConsulta<T>(consultar: () => Promise<T>, deps: unknown[] = []): Consulta<T> {
  const [dados, setDados] = useState<T | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);

  const executar = useCallback(() => {
    let ativo = true;
    setErro(null);
    consultar()
      .then((resultado) => {
        if (ativo) setDados(resultado);
      })
      .catch((e: unknown) => {
        if (ativo) setErro(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
    // `consultar` é recriada a cada render pela tela; as dependências reais
    // são as que a tela declara.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useFocusEffect(executar);

  return { dados, carregando, erro, recarregar: executar };
}
