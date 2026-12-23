/**
 * Treino em andamento: registrar série.
 *
 * É a tela mais usada do app e a única pensada para mão suada, celular na
 * vertical, 40 segundos de descanso. Daí as três decisões que explicam o
 * layout:
 *
 * 1. Peso e repetições têm botão de ajuste grande e campo editável. Digitar
 *    "82,5" no meio da série é inviável; ajustar de 2,5 em 2,5 kg não é.
 * 2. Depois de registrar, o formulário NÃO limpa: mantém exercício, peso e
 *    repetições e só avança o número da série. A próxima série é quase sempre
 *    igual à anterior.
 * 3. Nada espera a rede. A série aparece na lista antes de qualquer tentativa
 *    de envio.
 */

import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Botao, Cartao, Metrica, Rotulo, Vazio } from '../../src/componentes/Base';
import { useBanco, useSessao } from '../../src/estado/sessao';
import { useConsulta } from '../../src/estado/useConsulta';
import {
  apagarSerie,

  encerrarTreino,
  listarExercicios,
  recordeDeCarga,
  registrarSerie,
  seriesDoTreino,
  type Exercicio,
} from '../../src/dados/repositorio';
import {
  duracaoCurta,
  ehRecordeDeCarga,
  estimar1RM,
  proximaSerieSugerida,
  volumeTotal,
  type SerieRegistrada,
} from '../../src/dados/calculos';
import { ALVO_TOQUE, cores, espaco, raio, tipo } from '../../src/tema';

/** Incremento padrão de anilha: 2,5 kg é o menor par de anilhas de academia. */
const PASSO_PESO = 2.5;

function Ajuste({
  rotulo,
  valor,
  passo,
  minimo,
  casas,
  onChange,
}: {
  rotulo: string;
  valor: number;
  passo: number;
  minimo: number;
  casas: number;
  onChange: (novo: number) => void;
}) {
  // Texto separado do número para o campo não "brigar" com quem está digitando:
  // enquanto houver foco, o texto manda; ao sair, o número manda.
  const [texto, setTexto] = useState<string | null>(null);

  const mostrar = texto ?? (casas === 0 ? String(valor) : String(valor).replace('.', ','));

  function aplicar(bruto: string) {
    const numero = Number(bruto.replace(',', '.'));
    if (Number.isFinite(numero) && numero >= minimo) onChange(numero);
    setTexto(null);
  }

  return (
    <View style={{ flex: 1 }}>
      <Rotulo>{rotulo}</Rotulo>
      <View style={e.ajuste}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Diminuir ${rotulo}`}
          onPress={() => onChange(Math.max(minimo, Math.round((valor - passo) * 100) / 100))}
          style={({ pressed }) => [e.ajusteBotao, pressed && { opacity: 0.6 }]}
        >
          <Text style={e.ajusteSinal}>−</Text>
        </Pressable>

        <TextInput
          style={e.ajusteCampo}
          value={mostrar}
          onChangeText={setTexto}
          onBlur={() => aplicar(mostrar)}
          onSubmitEditing={() => aplicar(mostrar)}
          keyboardType="decimal-pad"
          selectTextOnFocus
          accessibilityLabel={rotulo}
        />

        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Aumentar ${rotulo}`}
          onPress={() => onChange(Math.round((valor + passo) * 100) / 100)}
          style={({ pressed }) => [e.ajusteBotao, pressed && { opacity: 0.6 }]}
        >
          <Text style={e.ajusteSinal}>+</Text>
        </Pressable>
      </View>
    </View>
  );
}

export default function TelaTreino() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const db = useBanco();
  const router = useRouter();
  const { atualizarPendentes } = useSessao();

  const [exercicioId, setExercicioId] = useState<string | null>(null);
  const [peso, setPeso] = useState(20);
  const [reps, setReps] = useState(8);
  const [rpe, setRpe] = useState<number | null>(null);
  const [rir, setRir] = useState<number | null>(null);
  const [aquecimento, setAquecimento] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [recordeNovo, setRecordeNovo] = useState(false);
  const [seletorAberto, setSeletorAberto] = useState(false);

  const consulta = useConsulta<{
    series: SerieRegistrada[];
    exercicios: Exercicio[];
    aberto: boolean;
    fim: string | null;
    inicio: string;
  }>(async () => {
    const [series, exercicios] = await Promise.all([
      seriesDoTreino(db, id),
      listarExercicios(db),
    ]);
    const treino = await db.getFirstAsync<{ started_at: string; finished_at: string | null }>(
      `SELECT started_at, finished_at FROM workout_session WHERE id = ?`,
      id,
    );
    return {
      series,
      exercicios,
      aberto: treino?.finished_at == null,
      // O fim era lido e DESCARTADO: guardava-se só o booleano. A tela então
      // passava AGORA como fim de um treino já encerrado, e um treino de três
      // dias atrás mostrava "72h 00" — enquanto a lista, que usa o
      // `finished_at` de verdade, mostrava "58 min" para o mesmo treino.
      fim: treino?.finished_at ?? null,
      inicio: treino?.started_at ?? new Date().toISOString(),
    };
  }, [db, id]);

  const series = useMemo(() => consulta.dados?.series ?? [], [consulta.dados]);
  const exercicios = consulta.dados?.exercicios ?? [];
  const aberto = consulta.dados?.aberto ?? false;

  // Exercícios já usados neste treino aparecem primeiro: é para onde a mão vai.
  const usados = useMemo(() => {
    const ids = [...new Set(series.map((s) => s.exercise_id))];
    return ids
      .map((eid) => exercicios.find((x) => x.id === eid))
      .filter((x): x is Exercicio => Boolean(x));
  }, [series, exercicios]);

  const atual = exercicioId ?? usados[usados.length - 1]?.id ?? exercicios[0]?.id ?? null;
  const exercicioAtual = exercicios.find((x) => x.id === atual) ?? null;

  const seriesDoAtual = useMemo(
    () => series.filter((s) => s.exercise_id === atual),
    [series, atual],
  );
  const sugestao = useMemo(() => proximaSerieSugerida(seriesDoAtual), [seriesDoAtual]);

  // Semeia peso e repetições a partir da última série DAQUELE exercício.
  //
  // Antes, `sugestao` era calculada e só o `set_number` era aproveitado:
  // peso e reps ficavam nos 20 kg × 8 do estado inicial. Dentro de uma mesma
  // montagem da tela isso não aparecia, porque o formulário não limpa. Mas
  // sair do treino e voltar pela lista remonta a tela, e ela reabria em
  // 20 kg × 8 com o botão dizendo "Registrar série 4". Entre séries, com o
  // celular na mão, toca-se sem ler — e grava 20 kg no agachamento.
  //
  // Semeia só na TROCA de exercício, nunca a cada série: sobrescrever o que
  // o dono acabou de digitar seria pior que o defeito original.
  const semeadoPara = useRef<string | null>(null);
  useEffect(() => {
    if (!atual || semeadoPara.current === atual) return;
    semeadoPara.current = atual;
    // Exercício sem histórico na sessão devolve 0; aí o padrão da tela vale
    // mais que um campo zerado, que não dá para registrar.
    if (sugestao.weight_kg > 0) setPeso(sugestao.weight_kg);
    if (sugestao.reps > 0) setReps(sugestao.reps);
  }, [atual, sugestao.weight_kg, sugestao.reps]);

  async function registrar() {
    if (!atual) return;
    setSalvando(true);
    setRecordeNovo(false);
    try {
      const recordeAntes = await recordeDeCarga(db, atual);
      await registrarSerie(db, {
        session_id: id,
        exercise_id: atual,
        set_number: sugestao.set_number,
        weight_kg: peso,
        reps,
        rpe,
        rir,
        is_warmup: aquecimento,
      });
      // O PR é confirmado pelo servidor depois; aqui a comparação é local para
      // a tela poder reagir na hora, offline.
      setRecordeNovo(
        ehRecordeDeCarga(
          {
            id: '',
            exercise_id: atual,
            set_number: sugestao.set_number,
            weight_kg: peso,
            reps,
            rpe,
            rir,
            is_warmup: aquecimento ? 1 : 0,
            performed_at: new Date().toISOString(),
          },
          recordeAntes,
        ),
      );
      await atualizarPendentes();
      consulta.recarregar();
    } finally {
      setSalvando(false);
    }
  }

  async function encerrar() {
    await encerrarTreino(db, id);
    await atualizarPendentes();
    router.back();
  }

  const volume = volumeTotal(series);

  return (
    <ScrollView style={e.tela} contentContainerStyle={e.conteudo} keyboardShouldPersistTaps="handled">
      <Cartao>
        <View style={{ flexDirection: 'row' }}>
          <Metrica rotulo="Duração" valor={duracaoCurta(consulta.dados?.inicio ?? new Date().toISOString(), consulta.dados?.fim ?? null)} />
          <Metrica rotulo="Séries" valor={series.length} />
          <Metrica rotulo="Volume" valor={volume.toLocaleString('pt-BR')} unidade="kg" />
        </View>
      </Cartao>

      {exercicios.length === 0 ? (
        <Vazio
          titulo="Nenhum exercício cadastrado."
          detalhe="Cadastre um exercício na aba Exercícios para registrar séries."
        />
      ) : (
        <>
          <View style={e.secao}>
            <Rotulo>Exercício</Rotulo>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Exercício atual: ${exercicioAtual?.name ?? 'nenhum'}. Toque para trocar.`}
              onPress={() => setSeletorAberto((v) => !v)}
              style={({ pressed }) => [e.seletor, pressed && { opacity: 0.7 }]}
            >
              <Text style={tipo.titulo} numberOfLines={1}>
                {exercicioAtual?.name ?? 'Escolher'}
              </Text>
              <Text style={tipo.fraco}>{seletorAberto ? 'fechar' : 'trocar'}</Text>
            </Pressable>

            {seletorAberto ? (
              <View style={e.listaSeletor}>
                {[...usados, ...exercicios.filter((x) => !usados.some((u) => u.id === x.id))].map(
                  (x) => (
                    <Pressable
                      key={x.id}
                      accessibilityRole="button"
                      onPress={() => {
                        setExercicioId(x.id);
                        setSeletorAberto(false);
                      }}
                      style={({ pressed }) => [
                        e.opcao,
                        x.id === atual && { borderColor: cores.acento },
                        pressed && { opacity: 0.7 },
                      ]}
                    >
                      <Text style={tipo.corpo}>{x.name}</Text>
                      <Text style={tipo.fraco}>{x.muscle_group}</Text>
                    </Pressable>
                  ),
                )}
              </View>
            ) : null}
          </View>

          <View style={[e.secao, { flexDirection: 'row', gap: espaco.md }]}>
            <Ajuste rotulo="Peso (kg)" valor={peso} passo={PASSO_PESO} minimo={0} casas={1} onChange={setPeso} />
            <Ajuste rotulo="Reps" valor={reps} passo={1} minimo={0} casas={0} onChange={setReps} />
          </View>

          <View style={e.secao}>
            {/* RIR antes do RPE de propósito: é a pergunta que a pessoa
                consegue responder logo depois da série ("quantas ainda
                dariam?"), enquanto RPE exige converter numa escala. E é a
                proximidade da falha que governa o estímulo. */}
            <Rotulo>Repetições na reserva</Rotulo>
            <View style={e.rpeLinha}>
              {[0, 1, 2, 3, 4].map((n) => (
                <Pressable
                  key={`rir-${n}`}
                  accessibilityRole="button"
                  accessibilityState={{ selected: rir === n }}
                  accessibilityLabel={
                    n === 0 ? 'Falha, nenhuma repetição na reserva' : `${n} na reserva`
                  }
                  onPress={() => setRir(rir === n ? null : n)}
                  style={({ pressed }) => [
                    e.rpe,
                    rir === n && { backgroundColor: cores.acento, borderColor: cores.acento },
                    pressed && { opacity: 0.7 },
                  ]}
                >
                  <Text
                    style={[
                      tipo.corpo,
                      rir === n && { color: cores.acentoTexto, fontWeight: '700' },
                    ]}
                  >
                    {n === 0 ? 'falha' : n}
                  </Text>
                </Pressable>
              ))}
            </View>
            <Text style={[tipo.fraco, { marginTop: espaco.xs }]}>
              Quantas repetições ainda dariam. Fica guardado por série.
            </Text>
          </View>

          <View style={e.secao}>
            <Rotulo>RPE (opcional)</Rotulo>
            <View style={e.rpeLinha}>
              {[6, 7, 8, 9, 10].map((n) => (
                <Pressable
                  key={n}
                  accessibilityRole="button"
                  accessibilityState={{ selected: rpe === n }}
                  accessibilityLabel={`RPE ${n}`}
                  onPress={() => setRpe(rpe === n ? null : n)}
                  style={({ pressed }) => [
                    e.rpe,
                    rpe === n && { backgroundColor: cores.acento, borderColor: cores.acento },
                    pressed && { opacity: 0.7 },
                  ]}
                >
                  <Text style={[tipo.corpo, rpe === n && { color: cores.acentoTexto, fontWeight: '700' }]}>
                    {n}
                  </Text>
                </Pressable>
              ))}
            </View>
          </View>

          <Pressable
            accessibilityRole="switch"
            accessibilityState={{ checked: aquecimento }}
            accessibilityHint="Aquecimento conta no volume do treino, mas nunca bate recorde"
            onPress={() => setAquecimento((v) => !v)}
            style={({ pressed }) => [e.aquecimento, pressed && { opacity: 0.7 }]}
          >
            <View style={[e.caixa, aquecimento && { backgroundColor: cores.aquecimento, borderColor: cores.aquecimento }]} />
            <View style={{ flex: 1 }}>
              <Text style={tipo.corpo}>Série de aquecimento</Text>
              <Text style={tipo.fraco}>Conta no volume, não conta para recorde.</Text>
            </View>
          </Pressable>

          <View style={e.secao}>
            <Botao
              titulo={aberto ? `Registrar série ${sugestao.set_number}` : 'Treino encerrado'}
              onPress={() => void registrar()}
              carregando={salvando}
              desabilitado={!aberto || !atual || reps <= 0}
              dica="Salva no aparelho na hora; o envio ao servidor acontece depois"
            />
          </View>

          {recordeNovo ? (
            <View accessibilityLiveRegion="polite" style={e.recorde}>
              <Text style={[tipo.corpo, { color: cores.recorde, fontWeight: '700' }]}>
                Recorde de carga neste exercício.
              </Text>
            </View>
          ) : null}
        </>
      )}

      <View style={e.secao}>
        <Rotulo>
          {exercicioAtual ? `Séries de ${exercicioAtual.name}` : 'Séries'}
        </Rotulo>
        {seriesDoAtual.length === 0 ? (
          <Text style={[tipo.fraco, { marginTop: espaco.sm }]}>
            Nenhuma série deste exercício ainda.
          </Text>
        ) : (
          [...seriesDoAtual].reverse().map((s) => (
            <View key={s.id} style={e.serie}>
              <Text style={e.serieNumero}>{s.set_number}</Text>
              <Text style={[tipo.numero, { flex: 1 }]}>
                {s.weight_kg} <Text style={tipo.fraco}>kg ×</Text> {s.reps}
              </Text>
              {s.is_warmup === 1 ? <Text style={e.etiqueta}>aquec.</Text> : null}
              {s.rir !== null ? (
                <Text style={tipo.fraco}>{s.rir === 0 ? 'falha' : `RIR ${s.rir}`}</Text>
              ) : null}
              {s.rpe ? <Text style={tipo.fraco}>RPE {s.rpe}</Text> : null}
              <Text style={[tipo.fraco, { marginLeft: espaco.sm }]}>
                ~{estimar1RM(s.weight_kg, s.reps)}
              </Text>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Apagar série ${s.set_number}`}
                onPress={async () => {
                  await apagarSerie(db, s.id);
                  await atualizarPendentes();
                  consulta.recarregar();
                }}
                style={({ pressed }) => [e.apagar, pressed && { opacity: 0.6 }]}
              >
                <Text style={{ color: cores.textoFraco, fontSize: 18 }}>×</Text>
              </Pressable>
            </View>
          ))
        )}
      </View>

      {aberto ? (
        <View style={[e.secao, { marginTop: espaco.xl }]}>
          <Botao
            titulo="Encerrar treino"
            variante="secundario"
            onPress={() => void encerrar()}
            dica="Fecha o treino e volta para a lista"
          />
        </View>
      ) : null}
    </ScrollView>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: espaco.lg, paddingBottom: espaco.xxl * 2 },
  secao: { marginTop: espaco.xl },
  seletor: {
    marginTop: espaco.sm,
    minHeight: ALVO_TOQUE,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: espaco.lg,
    backgroundColor: cores.superficie,
    borderRadius: raio.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: cores.borda,
    gap: espaco.md,
  },
  listaSeletor: { marginTop: espaco.sm, gap: espaco.sm },
  opcao: {
    minHeight: ALVO_TOQUE,
    justifyContent: 'center',
    paddingHorizontal: espaco.lg,
    borderRadius: raio.sm,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
  },
  ajuste: {
    marginTop: espaco.sm,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: cores.superficie,
    borderRadius: raio.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: cores.borda,
  },
  // 56 dp de lado: o dedo acerta sem olhar, que é o ponto.
  ajusteBotao: { width: 56, height: 56, alignItems: 'center', justifyContent: 'center' },
  ajusteSinal: { fontSize: 26, color: cores.texto, lineHeight: 28 },
  ajusteCampo: {
    flex: 1,
    textAlign: 'center',
    ...tipo.numeroGrande,
    fontSize: 30,
    paddingVertical: espaco.sm,
  },
  rpeLinha: { flexDirection: 'row', gap: espaco.sm, marginTop: espaco.sm },
  rpe: {
    flex: 1,
    height: ALVO_TOQUE,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: raio.sm,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
  },
  aquecimento: {
    marginTop: espaco.lg,
    flexDirection: 'row',
    alignItems: 'center',
    gap: espaco.md,
    minHeight: ALVO_TOQUE,
  },
  caixa: {
    width: 24,
    height: 24,
    borderRadius: raio.sm,
    borderWidth: 2,
    borderColor: cores.borda,
  },
  recorde: {
    marginTop: espaco.lg,
    padding: espaco.md,
    borderRadius: raio.sm,
    borderLeftWidth: 3,
    borderLeftColor: cores.recorde,
    backgroundColor: cores.superficie,
  },
  serie: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: espaco.sm,
    paddingVertical: espaco.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
  serieNumero: {
    ...tipo.rotulo,
    width: 20,
    color: cores.textoFraco,
    fontVariant: ['tabular-nums'],
  },
  etiqueta: {
    ...tipo.fraco,
    color: cores.aquecimento,
    borderWidth: 1,
    borderColor: cores.aquecimento,
    borderRadius: 4,
    paddingHorizontal: 4,
    overflow: 'hidden',
  },
  apagar: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
});
