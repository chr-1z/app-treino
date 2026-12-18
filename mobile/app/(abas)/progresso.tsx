/**
 * Progresso: peso corporal, recordes e evolução de carga.
 *
 * As três perguntas que o app precisa responder fora da academia, nesta ordem:
 * como está o peso corporal, quanto eu já levantei, e a carga está subindo.
 *
 * Tudo sai do SQLite local, não de `/v1/stats/*`. O servidor tem os mesmos
 * números, mas pedi-los faria a tela esperar a rede — e o aparelho é a fonte
 * da verdade de qualquer forma.
 */

import React, { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Botao, Cartao, Metrica, Rotulo, Vazio } from '../../src/componentes/Base';
import { GraficoColunas, GraficoLinha } from '../../src/componentes/Graficos';
import { useBanco, useSessao } from '../../src/estado/sessao';
import { useConsulta } from '../../src/estado/useConsulta';
import {
  listarPesagens,
  listarRecordes,
  registrarPesagem,
  seriesDoExercicioDesde,
  type Pesagem,
  type RecordeNaTela,
} from '../../src/dados/repositorio';
import {
  corteEmDias,
  diaLocal,
  estimar1RM,
  maiorCargaPorDia,
  mediaMovel,
  type PontoDeGrafico,
} from '../../src/dados/calculos';
import { ALVO_TOQUE, cores, espaco, raio, tipo } from '../../src/tema';

const PERIODOS = [15, 30, 60, 90] as const;

/** Uma pesagem por dia no gráfico: a última do dia é a que vale. */
function pesagensPorDia(pesagens: Pesagem[]): PontoDeGrafico[] {
  const porDia = new Map<string, number>();
  for (const p of pesagens) porDia.set(diaLocal(p.measured_at), p.weight_kg);
  return [...porDia.entries()]
    .map(([dia, valor]) => ({ dia, valor }))
    .sort((a, b) => a.dia.localeCompare(b.dia));
}

export default function Progresso() {
  const db = useBanco();
  const { atualizarPendentes } = useSessao();

  const [dias, setDias] = useState<(typeof PERIODOS)[number]>(30);
  const [exercicioId, setExercicioId] = useState<string | null>(null);
  const [pesoTexto, setPesoTexto] = useState('');
  const [salvandoPeso, setSalvandoPeso] = useState(false);

  const consulta = useConsulta<{ recordes: RecordeNaTela[]; pesagens: Pesagem[] }>(
    async () => ({
      recordes: await listarRecordes(db),
      pesagens: await listarPesagens(db, corteEmDias(dias)),
    }),
    [db, dias],
  );

  const recordes = consulta.dados?.recordes ?? [];
  const pesagens = consulta.dados?.pesagens ?? [];
  const escolhido = exercicioId ?? recordes[0]?.exercise_id ?? null;

  const evolucao = useConsulta<PontoDeGrafico[]>(
    async () =>
      escolhido ? maiorCargaPorDia(await seriesDoExercicioDesde(db, escolhido, corteEmDias(dias))) : [],
    [db, escolhido, dias],
  );

  const pontosPeso = pesagensPorDia(pesagens);
  const suavizado = mediaMovel(pontosPeso, 7);
  const ultimaMedia = suavizado[suavizado.length - 1]?.valor ?? null;
  const primeiraMedia = suavizado[0]?.valor ?? null;
  const variacao =
    ultimaMedia !== null && primeiraMedia !== null
      ? Math.round((ultimaMedia - primeiraMedia) * 10) / 10
      : null;

  async function salvarPeso() {
    const valor = Number(pesoTexto.replace(',', '.'));
    if (!Number.isFinite(valor) || valor <= 0) return;
    setSalvandoPeso(true);
    try {
      await registrarPesagem(db, valor);
      await atualizarPendentes();
      setPesoTexto('');
      consulta.recarregar();
    } finally {
      setSalvandoPeso(false);
    }
  }

  return (
    <ScrollView
      style={e.tela}
      contentContainerStyle={e.conteudo}
      keyboardShouldPersistTaps="handled"
    >
      {/* Seletor de período governa as três seções: um controle só, em cima,
          em vez de um por gráfico. */}
      <View style={e.periodos}>
        {PERIODOS.map((n) => (
          <Pressable
            key={n}
            accessibilityRole="button"
            accessibilityState={{ selected: dias === n }}
            accessibilityLabel={`Últimos ${n} dias`}
            onPress={() => setDias(n)}
            style={({ pressed }) => [
              e.periodo,
              dias === n && { backgroundColor: cores.superficieAlta, borderColor: cores.acento },
              pressed && { opacity: 0.7 },
            ]}
          >
            <Text style={[tipo.rotulo, dias === n && { color: cores.texto }]}>{n}d</Text>
          </Pressable>
        ))}
      </View>

      <Cartao style={{ marginTop: espaco.lg }}>
        <Rotulo>Peso corporal</Rotulo>
        <View style={{ flexDirection: 'row', marginTop: espaco.md }}>
          <Metrica
            rotulo="Média 7 dias"
            valor={ultimaMedia !== null ? ultimaMedia.toFixed(1) : '—'}
            unidade="kg"
            destaque
          />
          <Metrica
            rotulo={`Variação ${dias}d`}
            valor={variacao !== null ? `${variacao > 0 ? '+' : ''}${variacao.toFixed(1)}` : '—'}
            unidade="kg"
          />
          <Metrica rotulo="Pesagens" valor={pontosPeso.length} />
        </View>

        <View style={{ marginTop: espaco.lg }}>
          <GraficoLinha pontos={pontosPeso} suavizado={suavizado} />
        </View>

        <View style={e.linhaPeso}>
          <TextInput
            style={e.campoPeso}
            value={pesoTexto}
            onChangeText={setPesoTexto}
            keyboardType="decimal-pad"
            placeholder="82,4"
            placeholderTextColor={cores.textoFraco}
            accessibilityLabel="Peso em quilos"
            onSubmitEditing={() => void salvarPeso()}
          />
          <View style={{ flex: 1 }}>
            <Botao
              titulo="Registrar peso"
              onPress={() => void salvarPeso()}
              carregando={salvandoPeso}
              desabilitado={pesoTexto.trim().length === 0}
              dica="Salva a pesagem de hoje no aparelho"
            />
          </View>
        </View>
      </Cartao>

      <View style={e.secao}>
        <Rotulo>Evolução de carga</Rotulo>
        {recordes.length === 0 ? (
          <Vazio
            titulo="Nada para comparar ainda."
            detalhe="Registre séries em pelo menos um exercício para ver a evolução."
          />
        ) : (
          <>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={e.chips}
            >
              {recordes.map((r) => (
                <Pressable
                  key={r.exercise_id}
                  accessibilityRole="button"
                  accessibilityState={{ selected: r.exercise_id === escolhido }}
                  onPress={() => setExercicioId(r.exercise_id)}
                  style={({ pressed }) => [
                    e.chip,
                    r.exercise_id === escolhido && {
                      borderColor: cores.acento,
                      backgroundColor: cores.superficieAlta,
                    },
                    pressed && { opacity: 0.7 },
                  ]}
                >
                  <Text style={tipo.corpo}>{r.exercicio}</Text>
                </Pressable>
              ))}
            </ScrollView>
            <Cartao style={{ marginTop: espaco.md }}>
              <GraficoColunas pontos={evolucao.dados ?? []} />
            </Cartao>
          </>
        )}
      </View>

      <View style={e.secao}>
        <Rotulo>Recordes</Rotulo>
        {recordes.length === 0 ? (
          <Text style={[tipo.fraco, { marginTop: espaco.sm }]}>
            Nenhum recorde ainda. Aquecimento não conta.
          </Text>
        ) : (
          recordes.map((r) => (
            <View key={r.exercise_id} style={e.recorde}>
              <View style={{ flex: 1 }}>
                <Text style={tipo.corpo}>{r.exercicio}</Text>
                <Text style={[tipo.fraco, { marginTop: 2 }]}>
                  {new Date(r.achieved_at).toLocaleDateString('pt-BR')} · 1RM estimado ~
                  {estimar1RM(r.peso_maximo, r.reps)} kg
                </Text>
              </View>
              <Text style={e.recordeValor}>{r.peso_maximo} kg</Text>
            </View>
          ))
        )}
      </View>
    </ScrollView>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: espaco.lg, paddingBottom: espaco.xxl * 2 },
  secao: { marginTop: espaco.xl },
  periodos: { flexDirection: 'row', gap: espaco.sm },
  periodo: {
    flex: 1,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: raio.sm,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
  },
  linhaPeso: { flexDirection: 'row', gap: espaco.md, marginTop: espaco.lg },
  campoPeso: {
    width: 110,
    minHeight: ALVO_TOQUE,
    borderRadius: raio.md,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficieAlta,
    color: cores.texto,
    textAlign: 'center',
    fontSize: 20,
    fontVariant: ['tabular-nums'],
  },
  chips: { gap: espaco.sm, paddingVertical: espaco.sm },
  chip: {
    paddingHorizontal: espaco.lg,
    height: 40,
    justifyContent: 'center',
    borderRadius: raio.sm,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
  },
  recorde: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: espaco.lg,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
  recordeValor: {
    ...tipo.numero,
    color: cores.recorde,
    fontVariant: ['tabular-nums'],
  },
});
