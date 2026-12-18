/**
 * Gráficos do app.
 *
 * Feitos com `View`, sem `react-native-svg`: são dois formatos só — coluna e
 * linha — e um módulo nativo a mais significa mais uma peça do prebuild para
 * quebrar num projeto que não tem como ser testado em aparelho pelo CI.
 *
 * Os dois recebem a série JÁ pronta. Agregação é problema do SQL e de
 * `dados/calculos.ts`; aqui só se desenha.
 */

import React, { useState } from 'react';
import { LayoutChangeEvent, StyleSheet, Text, View } from 'react-native';
import { cores, espaco, tipo } from '../tema';
import type { PontoDeGrafico } from '../dados/calculos';

const ALTURA = 132;

/** Rótulo curto do eixo: `2026-12-18` vira `18/12`. */
function diaCurto(dia: string): string {
  const partes = dia.split('-');
  return `${partes[2] ?? ''}/${partes[1] ?? ''}`;
}

/**
 * Colunas — carga por dia.
 *
 * A base NÃO é zero: quando alguém sai de 100 kg para 105 kg, uma escala que
 * começa no zero mostra duas colunas praticamente iguais e esconde o progresso.
 * A escala começa um pouco abaixo do mínimo, e o rótulo do eixo diz onde.
 */
export function GraficoColunas({
  pontos,
  unidade = 'kg',
}: {
  pontos: PontoDeGrafico[];
  unidade?: string;
}) {
  if (pontos.length === 0) {
    return <Text style={tipo.fraco}>Sem dados no período.</Text>;
  }

  const valores = pontos.map((p) => p.valor);
  const maximo = Math.max(...valores);
  const minimo = Math.min(...valores);
  const base = minimo === maximo ? Math.max(0, minimo - 1) : minimo - (maximo - minimo) * 0.25;
  const amplitude = Math.max(maximo - base, 0.001);

  // Mais de 24 colunas num celular viram traços indistinguíveis; os mais
  // recentes é que interessam.
  const visiveis = pontos.slice(-24);

  return (
    <View>
      <View style={[e.area, { height: ALTURA }]}>
        {visiveis.map((ponto, i) => {
          const altura = Math.max(3, ((ponto.valor - base) / amplitude) * (ALTURA - 18));
          const ultimo = i === visiveis.length - 1;
          return (
            <View key={ponto.dia} style={e.colunaSlot}>
              {ultimo ? (
                <Text style={e.valorTopo} numberOfLines={1}>
                  {ponto.valor}
                </Text>
              ) : null}
              <View
                style={[
                  e.coluna,
                  { height: altura },
                  // A última coluna é o estado atual: é o único valor que o
                  // usuário procura de relance.
                  ultimo && { backgroundColor: cores.acento },
                ]}
              />
            </View>
          );
        })}
      </View>
      <View style={e.eixo}>
        <Text style={tipo.fraco}>{diaCurto(visiveis[0]!.dia)}</Text>
        <Text style={tipo.fraco}>
          {minimo === maximo ? `${maximo} ${unidade}` : `${minimo}–${maximo} ${unidade}`}
        </Text>
        <Text style={tipo.fraco}>{diaCurto(visiveis[visiveis.length - 1]!.dia)}</Text>
      </View>
    </View>
  );
}

/**
 * Linha — peso corporal com média móvel.
 *
 * Sem SVG, cada trecho da linha é uma `View` de 2 px girada pelo ângulo entre
 * dois pontos. Funciona porque a quantidade de pontos é pequena (90 no máximo)
 * e porque `transform` é resolvido na thread nativa.
 *
 * A medição crua aparece como ponto solto e a média móvel como linha contínua:
 * a oscilação diária de 1 a 2 kg é real, mas não é informação — a tendência é.
 */
export function GraficoLinha({
  pontos,
  suavizado,
}: {
  pontos: PontoDeGrafico[];
  suavizado: PontoDeGrafico[];
}) {
  const [largura, setLargura] = useState(0);

  if (pontos.length === 0) {
    return <Text style={tipo.fraco}>Sem pesagens no período.</Text>;
  }

  const todos = [...pontos.map((p) => p.valor), ...suavizado.map((p) => p.valor)];
  const maximo = Math.max(...todos);
  const minimo = Math.min(...todos);
  const amplitude = Math.max(maximo - minimo, 0.5);

  const x = (i: number, total: number) =>
    total <= 1 ? largura / 2 : (i / (total - 1)) * largura;
  const y = (valor: number) => ALTURA - ((valor - minimo) / amplitude) * (ALTURA - 12) - 6;

  const aoMedir = (evento: LayoutChangeEvent) =>
    setLargura(evento.nativeEvent.layout.width);

  return (
    <View>
      <View style={[e.area, { height: ALTURA }]} onLayout={aoMedir}>
        {largura > 0 ? (
          <>
            {pontos.map((ponto, i) => (
              <View
                key={`cru-${ponto.dia}`}
                style={[
                  e.ponto,
                  { left: x(i, pontos.length) - 2, top: y(ponto.valor) - 2 },
                ]}
              />
            ))}
            {suavizado.slice(1).map((ponto, i) => {
              const anterior = suavizado[i]!;
              const x1 = x(i, suavizado.length);
              const x2 = x(i + 1, suavizado.length);
              const y1 = y(anterior.valor);
              const y2 = y(ponto.valor);
              const comprimento = Math.hypot(x2 - x1, y2 - y1);
              const angulo = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
              return (
                <View
                  key={`sua-${ponto.dia}`}
                  style={[
                    e.segmento,
                    {
                      width: comprimento,
                      left: x1,
                      top: y1,
                      transform: [{ rotateZ: `${angulo}deg` }],
                    },
                  ]}
                />
              );
            })}
          </>
        ) : null}
      </View>
      <View style={e.eixo}>
        <Text style={tipo.fraco}>{diaCurto(pontos[0]!.dia)}</Text>
        <Text style={tipo.fraco}>
          {minimo.toFixed(1)}–{maximo.toFixed(1)} kg
        </Text>
        <Text style={tipo.fraco}>{diaCurto(pontos[pontos.length - 1]!.dia)}</Text>
      </View>
      <Text style={[tipo.fraco, { marginTop: espaco.sm }]}>
        Linha: média móvel de 7 dias. Pontos: pesagem do dia.
      </Text>
    </View>
  );
}

const e = StyleSheet.create({
  area: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 3,
    // Linha de base fina em vez de eixo desenhado: ancora a leitura sem roubar
    // contraste das colunas.
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
  colunaSlot: { flex: 1, alignItems: 'center', justifyContent: 'flex-end' },
  coluna: { width: '100%', backgroundColor: cores.superficieAlta, borderRadius: 2 },
  valorTopo: {
    ...tipo.fraco,
    color: cores.acento,
    fontVariant: ['tabular-nums'],
    marginBottom: 2,
  },
  ponto: {
    position: 'absolute',
    width: 4,
    height: 4,
    borderRadius: 2,
    backgroundColor: cores.textoFraco,
  },
  segmento: {
    position: 'absolute',
    height: 2,
    backgroundColor: cores.acento,
    borderRadius: 1,
    // Gira a partir da ponta esquerda, que é onde o ponto anterior está.
    transformOrigin: 'left center',
  },
  eixo: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: espaco.sm,
  },
});
