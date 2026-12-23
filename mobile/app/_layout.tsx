/**
 * Raiz do app: abre o banco, decide entre login e abas.
 *
 * O redirecionamento mora aqui e em nenhum outro lugar. Espalhar "se não tem
 * token, vá para o login" por cada tela é como se cria a tela que pisca duas
 * vezes ao abrir.
 */

import React from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { ProvedorSessao, useSessao } from '../src/estado/sessao';
import { cores, espaco, tipo } from '../src/tema';

function Rotas() {
  const { carregando } = useSessao();

  if (carregando) {
    return (
      <View style={e.centro}>
        <ActivityIndicator color={cores.acento} />
        <Text style={[tipo.fraco, { marginTop: espaco.md }]}>Abrindo o banco local…</Text>
      </View>
    );
  }

  return (
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: cores.fundo },
        headerTintColor: cores.texto,
        headerTitleStyle: { fontWeight: '700' },
        headerShadowVisible: false,
        contentStyle: { backgroundColor: cores.fundo },
        animation: 'fade',
      }}
    >
      <Stack.Screen name="index" options={{ headerShown: false }} />
      <Stack.Screen name="login" options={{ headerShown: false }} />
      <Stack.Screen name="(abas)" options={{ headerShown: false }} />
      <Stack.Screen name="plano" options={{ title: 'Plano' }} />
      <Stack.Screen name="treino/[id]" options={{ title: 'Treino' }} />
      <Stack.Screen name="exercicio/[id]" options={{ title: 'Exercício' }} />
    </Stack>
  );
}

export default function Layout() {
  return (
    <ProvedorSessao>
      <StatusBar style="light" />
      <Rotas />
    </ProvedorSessao>
  );
}

const e = StyleSheet.create({
  centro: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: cores.fundo,
  },
});
