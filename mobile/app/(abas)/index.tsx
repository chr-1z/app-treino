/**
 * Lista de treinos e o botão de começar.
 *
 * É a primeira tela depois do login, então ela responde duas perguntas na
 * ordem: "tenho treino aberto agora?" e "o que eu fiz ultimamente?". O treino
 * em andamento vem primeiro e com o acento, porque é a única coisa aqui que
 * exige ação.
 */

import React, { useState } from 'react';
import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Botao, Rotulo, Vazio } from '../../src/componentes/Base';
import { useBanco, useSessao } from '../../src/estado/sessao';
import { useConsulta } from '../../src/estado/useConsulta';
import {
  iniciarTreino,
  listarTreinos,
  treinoEmAndamento,
  type TreinoResumido,
} from '../../src/dados/repositorio';
import { duracaoCurta } from '../../src/dados/calculos';
import { diaSugerido } from '../../src/dados/plano';
import { cores, espaco, raio, tipo } from '../../src/tema';

function dataLonga(iso: string): string {
  return new Date(iso).toLocaleDateString('pt-BR', {
    day: '2-digit',
    month: 'short',
    weekday: 'short',
  });
}

export default function Treinos() {
  const db = useBanco();
  const router = useRouter();
  const { atualizarPendentes } = useSessao();
  const [criando, setCriando] = useState(false);

  const lista = useConsulta<{ treinos: TreinoResumido[]; aberto: Awaited<ReturnType<typeof treinoEmAndamento>> }>(
    async () => ({
      treinos: await listarTreinos(db),
      aberto: await treinoEmAndamento(db),
    }),
    [db],
  );

  async function comecar() {
    setCriando(true);
    try {
      // Grava local e enfileira; nada de rede no caminho do toque.
      const id = await iniciarTreino(db);
      await atualizarPendentes();
      router.push(`/treino/${id}`);
    } finally {
      setCriando(false);
    }
  }

  const aberto = lista.dados?.aberto ?? null;
  const treinos = lista.dados?.treinos ?? [];

  return (
    <View style={e.tela}>
      <FlatList
        data={treinos}
        keyExtractor={(t) => t.id}
        contentContainerStyle={e.conteudo}
        ListHeaderComponent={
          <View style={{ marginBottom: espaco.lg }}>
            {aberto ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Continuar treino em andamento"
                onPress={() => router.push(`/treino/${aberto.id}`)}
                style={({ pressed }) => [e.emAndamento, pressed && { opacity: 0.8 }]}
              >
                <Rotulo>Em andamento</Rotulo>
                <Text style={[tipo.titulo, { marginTop: espaco.xs }]}>
                  {duracaoCurta(aberto.started_at, null)} de treino
                </Text>
                <Text style={[tipo.fraco, { marginTop: espaco.xs }]}>
                  Toque para registrar séries
                </Text>
              </Pressable>
            ) : (
              <Botao
                titulo="Começar treino"
                onPress={() => void comecar()}
                carregando={criando}
                dica="Cria o treino no aparelho na hora; a sincronização vem depois"
              />
            )}

            {/* Caminho para o plano a partir da tela que abre primeiro. Não
                virou aba: uma quinta aba passaria da largura da tela, e o
                plano é consulta, não o lugar onde se registra treino. */}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Ver o plano do dia ${diaSugerido()}`}
              accessibilityHint="Exercícios do dia e substitutos para cada um"
              onPress={() => router.push('/plano')}
              style={({ pressed }) => [e.atalhoPlano, pressed && { opacity: 0.7 }]}
            >
              <View style={{ flex: 1 }}>
                <Text style={tipo.corpo}>Plano de hoje</Text>
                <Text style={[tipo.fraco, { marginTop: 2 }]}>
                  Dia {diaSugerido()} de 7 · substitutos por exercício
                </Text>
              </View>
              <Text style={e.seta}>›</Text>
            </Pressable>
          </View>
        }
        ListEmptyComponent={
          lista.carregando ? null : (
            <Vazio
              titulo="Nenhum treino registrado ainda."
              detalhe="Comece um treino e registre a primeira série. Tudo é salvo no aparelho, mesmo sem internet."
            />
          )
        }
        renderItem={({ item }) => (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Treino de ${dataLonga(item.started_at)}, ${item.total_series} séries`}
            onPress={() => router.push(`/treino/${item.id}`)}
            style={({ pressed }) => [e.item, pressed && { opacity: 0.7 }]}
          >
            <View style={{ flex: 1 }}>
              <Text style={tipo.corpo}>{dataLonga(item.started_at)}</Text>
              <Text style={[tipo.fraco, { marginTop: 2 }]}>
                {item.total_series} {item.total_series === 1 ? 'série' : 'séries'} ·{' '}
                {duracaoCurta(item.started_at, item.finished_at)}
                {item.finished_at ? '' : ' · aberto'}
              </Text>
            </View>
            <Text style={e.volume}>{item.volume_kg.toLocaleString('pt-BR')} kg</Text>
          </Pressable>
        )}
      />
    </View>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: espaco.lg, paddingBottom: espaco.xxl },
  emAndamento: {
    backgroundColor: cores.superficie,
    borderRadius: raio.md,
    padding: espaco.lg,
    // Faixa de acento na lateral em vez de fundo colorido inteiro: destaca sem
    // competir com o número do volume na lista abaixo.
    borderLeftWidth: 3,
    borderLeftColor: cores.acento,
  },
  item: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: espaco.lg,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
  volume: { ...tipo.corpo, color: cores.textoFraco, fontVariant: ['tabular-nums'] },
  atalhoPlano: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: espaco.md,
    paddingVertical: espaco.md,
    paddingHorizontal: espaco.lg,
    backgroundColor: cores.superficie,
    borderRadius: raio.md,
  },
  seta: { ...tipo.titulo, color: cores.textoFraco },
});
