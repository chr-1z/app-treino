/**
 * Detalhe do exercício: execução, histórico e vídeo.
 *
 * O GIF vem do bundle e funciona sem rede. O botão "Vídeo" abre o YouTube e,
 * por isso, depende de internet — ele fica DESABILITADO quando está offline,
 * nunca escondido: sumir faria parecer que aquele exercício nunca teve vídeo.
 */

import React, { useEffect, useState } from 'react';
import { Image, Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import * as Network from 'expo-network';
import { Botao, Cartao, Metrica, Rotulo } from '../../src/componentes/Base';
import { GraficoColunas } from '../../src/componentes/Graficos';
import { useBanco } from '../../src/estado/sessao';
import { useConsulta } from '../../src/estado/useConsulta';
import {
  buscarExercicio,
  seriesDoExercicioDesde,
  type Exercicio,
} from '../../src/dados/repositorio';
import {
  corteEmDias,
  estimar1RM,
  maiorCargaPorDia,
  seriesValidasParaRecorde,
  type SerieRegistrada,
} from '../../src/dados/calculos';
import { gifDoExercicio } from '../../src/dados/gifs';
import { cores, espaco, raio, tipo } from '../../src/tema';

export default function DetalheExercicio() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const db = useBanco();
  const [online, setOnline] = useState<boolean | null>(null);

  // Consulta uma vez ao abrir. Não fica observando a rede: ficar ouvindo
  // mudança de conectividade nesta tela gastaria bateria para habilitar um
  // botão que o usuário pode simplesmente tocar de novo.
  useEffect(() => {
    let ativo = true;
    void Network.getNetworkStateAsync()
      .then((estado) => {
        if (ativo) setOnline(Boolean(estado.isInternetReachable ?? estado.isConnected));
      })
      .catch(() => {
        if (ativo) setOnline(false);
      });
    return () => {
      ativo = false;
    };
  }, []);

  const consulta = useConsulta<{ exercicio: Exercicio | null; series: SerieRegistrada[] }>(
    async () => ({
      exercicio: await buscarExercicio(db, id),
      series: await seriesDoExercicioDesde(db, id, corteEmDias(90)),
    }),
    [db, id],
  );

  const exercicio = consulta.dados?.exercicio ?? null;
  const series = consulta.dados?.series ?? [];
  const validas = seriesValidasParaRecorde(series);
  const gif = exercicio ? gifDoExercicio(exercicio.gif_asset) : null;

  const melhorCarga = validas.reduce((m, s) => Math.max(m, s.weight_kg), 0);
  const melhor1RM = validas.reduce((m, s) => Math.max(m, estimar1RM(s.weight_kg, s.reps)), 0);

  if (!exercicio) {
    return (
      <View style={e.tela}>
        <Text style={[tipo.fraco, { padding: espaco.lg }]}>
          {consulta.carregando ? 'Carregando…' : 'Exercício não encontrado.'}
        </Text>
      </View>
    );
  }

  return (
    <ScrollView style={e.tela} contentContainerStyle={e.conteudo}>
      <Text style={tipo.titulo}>{exercicio.name}</Text>
      <Text style={[tipo.fraco, { marginTop: espaco.xs }]}>
        {[exercicio.muscle_group, exercicio.equipment].filter(Boolean).join(' · ') || '—'}
      </Text>

      <View style={e.secao}>
        <Rotulo>Execução</Rotulo>
        {gif ? (
          <Image
            source={gif}
            style={e.gif}
            resizeMode="contain"
            accessibilityLabel={`Animação da execução de ${exercicio.name}`}
          />
        ) : (
          <View style={e.semGif}>
            <Text style={tipo.fraco}>
              Sem animação para este exercício. Os GIFs ficam embutidos no app, em
              assets/exercises/.
            </Text>
          </View>
        )}
        {exercicio.instructions ? (
          <Text style={[tipo.corpo, { marginTop: espaco.md }]}>{exercicio.instructions}</Text>
        ) : null}
      </View>

      <View style={e.secao}>
        <Botao
          titulo={online === false ? 'Vídeo (precisa de internet)' : 'Vídeo'}
          variante="secundario"
          desabilitado={!exercicio.video_url || online === false}
          onPress={() => {
            if (exercicio.video_url) void Linking.openURL(exercicio.video_url);
          }}
          dica={
            exercicio.video_url
              ? 'Abre o vídeo no navegador ou no YouTube'
              : 'Este exercício ainda não tem vídeo cadastrado'
          }
        />
        {!exercicio.video_url ? (
          <Text style={[tipo.fraco, { marginTop: espaco.sm }]}>
            Nenhum vídeo cadastrado para este exercício.
          </Text>
        ) : null}
      </View>

      <Cartao style={{ marginTop: espaco.xl }}>
        <View style={{ flexDirection: 'row' }}>
          <Metrica rotulo="Maior carga" valor={melhorCarga || '—'} unidade="kg" destaque />
          <Metrica rotulo="1RM estimado" valor={melhor1RM || '—'} unidade="kg" />
          <Metrica rotulo="Séries (90d)" valor={validas.length} />
        </View>
      </Cartao>

      <View style={e.secao}>
        <Rotulo>Carga por dia · 90 dias</Rotulo>
        <View style={{ marginTop: espaco.md }}>
          <GraficoColunas pontos={maiorCargaPorDia(series)} />
        </View>
      </View>
    </ScrollView>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: espaco.lg, paddingBottom: espaco.xxl * 2 },
  secao: { marginTop: espaco.xl },
  gif: {
    marginTop: espaco.sm,
    width: '100%',
    height: 220,
    borderRadius: raio.md,
    backgroundColor: cores.superficie,
  },
  semGif: {
    marginTop: espaco.sm,
    padding: espaco.lg,
    borderRadius: raio.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
  },
});
