/**
 * Porta de entrada: manda para o login ou para as abas.
 *
 * Existe só para o redirecionamento ficar num lugar único. Cada tela decidir
 * por conta própria é como se cria a tela que pisca duas vezes ao abrir.
 */

import React from 'react';
import { Redirect } from 'expo-router';
import { useSessao } from '../src/estado/sessao';

export default function Entrada() {
  const { token } = useSessao();
  return <Redirect href={token ? '/(abas)' : '/login'} />;
}
