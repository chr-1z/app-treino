/**
 * Abas do app.
 *
 * Sem ícones de propósito: as quatro áreas (treinos, exercícios, progresso e
 * sincronização) não têm símbolo óbvio, e ícone ambíguo com rótulo embaixo é
 * só ruído ocupando altura. No lugar do ícone, uma barra fina de acento marca
 * a aba ativa — dá para ver de relance, que é o que importa aqui.
 */

import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Redirect, Tabs } from 'expo-router';
import { useSessao } from '../../src/estado/sessao';
import { cores, espaco, tipo } from '../../src/tema';

function ItemAba({ rotulo, ativo, aviso }: { rotulo: string; ativo: boolean; aviso?: number }) {
  return (
    <View style={e.item}>
      <View style={[e.marca, ativo && { backgroundColor: cores.acento }]} />
      <View style={e.linha}>
        <Text style={[e.texto, ativo && { color: cores.texto }]}>{rotulo}</Text>
        {/* Pendência aparece como número discreto, nunca como alerta vermelho:
            estar offline é o estado normal na academia, não um erro. */}
        {aviso && aviso > 0 ? <Text style={e.selo}>{aviso > 99 ? '99+' : aviso}</Text> : null}
      </View>
    </View>
  );
}

export default function AbasLayout() {
  const { token, pendentes } = useSessao();

  if (!token) return <Redirect href="/login" />;

  return (
    <Tabs
      screenOptions={{
        headerStyle: { backgroundColor: cores.fundo },
        headerTintColor: cores.texto,
        headerShadowVisible: false,
        headerTitleStyle: { fontWeight: '700' },
        sceneStyle: { backgroundColor: cores.fundo },
        tabBarStyle: e.barra,
        tabBarShowLabel: false,
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: 'Treinos',
          tabBarIcon: ({ focused }) => <ItemAba rotulo="Treinos" ativo={focused} />,
        }}
      />
      <Tabs.Screen
        name="exercicios"
        options={{
          title: 'Exercícios',
          tabBarIcon: ({ focused }) => <ItemAba rotulo="Exercícios" ativo={focused} />,
        }}
      />
      <Tabs.Screen
        name="progresso"
        options={{
          title: 'Progresso',
          tabBarIcon: ({ focused }) => <ItemAba rotulo="Progresso" ativo={focused} />,
        }}
      />
      <Tabs.Screen
        name="sincronizacao"
        options={{
          title: 'Sincronização',
          tabBarIcon: ({ focused }) => (
            <ItemAba rotulo="Sync" ativo={focused} aviso={pendentes} />
          ),
        }}
      />
    </Tabs>
  );
}

const e = StyleSheet.create({
  barra: {
    backgroundColor: cores.fundo,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: cores.borda,
    height: 64,
    paddingTop: 0,
  },
  item: { alignItems: 'center', width: 86, paddingTop: espaco.sm },
  marca: { width: 22, height: 3, borderRadius: 2, backgroundColor: 'transparent' },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: espaco.sm },
  texto: { ...tipo.rotulo, color: cores.textoFraco },
  selo: {
    ...tipo.fraco,
    fontSize: 11,
    color: cores.acentoTexto,
    backgroundColor: cores.acento,
    borderRadius: 7,
    minWidth: 18,
    textAlign: 'center',
    overflow: 'hidden',
    paddingHorizontal: 4,
    fontVariant: ['tabular-nums'],
  },
});
