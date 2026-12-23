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
  sessoesDoExercicio,
  ultimaCarga,
  variacaoDeCarga,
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
  const gif = exercicio ? gifDoExercicio(exercicio.gif_asset, exercicio.name) : null;

  const melhorCarga = validas.reduce((m, s) => Math.max(m, s.weight_kg), 0);
  const melhor1RM = validas.reduce((m, s) => Math.max(m, estimar1RM(s.weight_kg, s.reps)), 0);

  // "Com quanto eu estou agora" é outra pergunta que "qual foi meu recorde".
  // Depois de uma semana ruim ou de uma deload as duas divergem, e é a
  // atual que decide o que vai na barra hoje.
  const sessoes = sessoesDoExercicio(series);
  const atual = ultimaCarga(series);
  const variacao = variacaoDeCarga(sessoes);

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
          <Metrica rotulo="Carga atual" valor={atual ? atual.cargaKg : '—'} unidade="kg" destaque />
          <Metrica rotulo="Recorde" valor={melhorCarga || '—'} unidade="kg" />
          <Metrica rotulo="1RM estimado" valor={melhor1RM || '—'} unidade="kg" />
        </View>
        {atual ? (
          <Text style={[tipo.fraco, { marginTop: espaco.md }]}>
            {atual.cargaKg} kg × {atual.reps} em {dataCurta(atual.dia)}
            {variacao === null
              ? ''
              : ` · ${variacao >= 0 ? '+' : ''}${variacao.toFixed(1)}% em ${
                  Math.min(4, sessoes.length - 1)
                } sessões`}
          </Text>
        ) : null}
      </Cartao>

      <View style={e.secao}>
        <Rotulo>Carga por dia · 90 dias</Rotulo>
        <View style={{ marginTop: espaco.md }}>
          <GraficoColunas pontos={maiorCargaPorDia(series)} />
        </View>
      </View>

      <View style={e.secao}>
        <Rotulo>Histórico</Rotulo>
        {sessoes.length === 0 ? (
          <Text style={[tipo.fraco, { marginTop: espaco.md }]}>
            Nenhuma série registrada nos últimos 90 dias. O gráfico e os números acima
            aparecem a partir do primeiro treino com este exercício.
          </Text>
        ) : (
          <View style={{ marginTop: espaco.sm }}>
            {sessoes.slice(0, 12).map((sessao) => (
              <View key={sessao.dia} style={e.linhaSessao}>
                <Text style={[tipo.corpo, { flex: 1 }]}>{dataCurta(sessao.dia)}</Text>
                <Text style={e.sessaoCarga}>
                  {sessao.cargaKg} kg × {sessao.reps}
                </Text>
                <Text style={e.sessaoSeries}>
                  {sessao.series} {sessao.series === 1 ? 'série' : 'séries'}
                </Text>
              </View>
            ))}
            {sessoes.length > 12 ? (
              <Text style={[tipo.fraco, { marginTop: espaco.md }]}>
                Mostrando as 12 sessões mais recentes de {sessoes.length}.
              </Text>
            ) : null}
          </View>
        )}
      </View>
    </ScrollView>
  );
}

/** "2026-12-10" vira "10 dez". O ano só aparece quando não é o corrente. */
function dataCurta(dia: string): string {
  const [ano, mes, diaDoMes] = dia.split('-').map(Number);
  if (!ano || !mes || !diaDoMes) return dia;
  // Meio-dia evita que o fuso jogue a data para o dia anterior.
  const data = new Date(ano, mes - 1, diaDoMes, 12);
  const base: Intl.DateTimeFormatOptions = { day: '2-digit', month: 'short' };
  if (ano !== new Date().getFullYear()) base.year = 'numeric';
  return data.toLocaleDateString('pt-BR', base).replace('.', '');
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
  linhaSessao: {
    flexDirection: 'row',
    alignItems: 'baseline',
    paddingVertical: espaco.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
  sessaoCarga: { ...tipo.corpo, fontVariant: ['tabular-nums'] },
  sessaoSeries: {
    ...tipo.fraco,
    width: 72,
    textAlign: 'right',
    fontVariant: ['tabular-nums'],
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
