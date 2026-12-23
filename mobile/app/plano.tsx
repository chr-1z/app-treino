/**
 * O plano de referência, dia a dia, com os substitutos de cada exercício.
 *
 * A PERGUNTA QUE ESTA TELA RESPONDE, na academia, com o celular na mão:
 * "o aparelho está ocupado / eu não faço esse exercício — o que entra no
 * lugar sem desmontar o treino?".
 *
 * Por isso ela abre no dia de hoje e não numa lista dos sete dias: no meio do
 * treino, rolar seis dias para achar o atual é o caminho mais curto para
 * fechar o app.
 *
 * Os substitutos ficam escondidos atrás de um toque. São 101 no total; todos
 * abertos enterrariam o plano, que é o que a tela veio mostrar.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Botao, Rotulo, Vazio } from '../src/componentes/Base';
import { useBanco } from '../src/estado/sessao';
import {
  buscarPlano,
  diaSugerido,
  planoEmCache,
  type ExercicioPlano,
  type Plano,
} from '../src/dados/plano';
import { ALVO_TOQUE, cores, espaco, raio, tipo } from '../src/tema';

function Substitutos({ exercicio }: { exercicio: ExercicioPlano }) {
  const [aberto, setAberto] = useState(false);
  const total = exercicio.alternativas.length;

  if (total === 0) return null;

  return (
    <View style={e.subsCaixa}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: aberto }}
        accessibilityLabel={`${total} ${total === 1 ? 'substituto' : 'substitutos'} para ${exercicio.exercicio}`}
        accessibilityHint="Mostra exercícios que trabalham o mesmo grupo"
        onPress={() => setAberto((v) => !v)}
        style={({ pressed }) => [e.subsBotao, pressed && { opacity: 0.6 }]}
      >
        <Text style={e.subsSeta}>{aberto ? '▾' : '▸'}</Text>
        <Text style={tipo.fraco}>
          {total} {total === 1 ? 'substituto' : 'substitutos'}
        </Text>
      </Pressable>

      {aberto ? (
        <View style={e.subsLista}>
          {exercicio.alternativas.map((alternativa) => (
            <View key={alternativa.nome} style={e.subsItem}>
              <Text style={tipo.corpo}>{alternativa.nome}</Text>
              {alternativa.motivo ? (
                <Text style={[tipo.fraco, { marginTop: 2 }]}>{alternativa.motivo}</Text>
              ) : null}
            </View>
          ))}
          {/* Dito na tela, e não só combinado: sem isto o botão parece
              quebrado, porque tocar num substituto não muda nada ainda. */}
          <Text style={e.subsAviso}>
            Lista de consulta. O plano continua com o exercício de cima.
          </Text>
        </View>
      ) : null}
    </View>
  );
}

export default function PlanoTela() {
  const db = useBanco();
  const [plano, setPlano] = useState<Plano | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [dia, setDia] = useState(() => diaSugerido());
  const vivo = useRef(true);

  const carregar = useCallback(async () => {
    setCarregando(true);
    // Disco primeiro: a tela precisa aparecer sem depender da rede.
    const cache = await planoEmCache(db);
    if (cache && vivo.current) {
      setPlano(cache);
      setCarregando(false);
    }
    const novo = await buscarPlano(db);
    if (!vivo.current) return;
    if (novo) setPlano(novo);
    setCarregando(false);
  }, [db]);

  useEffect(() => {
    vivo.current = true;
    void carregar();
    // Acordar o Render pode levar ~90 s. Se a tela for fechada antes, o
    // `setState` de uma tela desmontada vaza aviso e, pior, segura a
    // referência da tela inteira.
    return () => {
      vivo.current = false;
    };
  }, [carregar]);

  if (carregando && !plano) {
    return (
      <View style={e.centro}>
        <ActivityIndicator color={cores.acento} />
        <Text style={[tipo.fraco, { marginTop: espaco.md }]}>Buscando o plano…</Text>
      </View>
    );
  }

  if (!plano) {
    return (
      <View style={e.tela}>
        <Vazio
          titulo="O plano ainda não foi baixado."
          detalhe="Ele vem do servidor na primeira vez e depois fica guardado no aparelho. O servidor hiberna quando fica parado e pode levar cerca de 1 minuto para acordar — se a primeira tentativa falhar, a segunda costuma funcionar."
        />
        <View style={{ paddingHorizontal: espaco.lg }}>
          <Botao
            titulo="Tentar de novo"
            variante="secundario"
            carregando={carregando}
            onPress={() => void carregar()}
            dica="Busca o plano no servidor outra vez"
          />
        </View>
      </View>
    );
  }

  // O `?? dias[0]` esconde de propósito o caso de a API mudar a numeração
  // dos dias: a tela abriria sempre no primeiro, sem erro e sem console, e
  // o "abrir no dia de hoje" — a razão de ser desta tela — pararia em
  // silêncio. Tela branca seria pior; o teste da API trava a numeração.
  const atual = plano.dias.find((d) => d.numero === dia) ?? plano.dias[0];
  if (!atual) return null;

  return (
    <View style={e.tela}>
      {/* Seletor de dia: sete alvos de toque numa faixa rolável. Horizontal
          porque sete botões empilhados tomariam metade da tela. */}
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={e.faixaDias}
      >
        {plano.dias.map((d) => {
          const ativo = d.numero === atual.numero;
          return (
            <Pressable
              key={d.numero}
              accessibilityRole="tab"
              accessibilityState={{ selected: ativo }}
              accessibilityLabel={`Dia ${d.numero}, ${d.nome}`}
              onPress={() => setDia(d.numero)}
              style={({ pressed }) => [
                e.chipDia,
                ativo && e.chipDiaAtivo,
                pressed && { opacity: 0.7 },
              ]}
            >
              <Text style={[e.chipTexto, ativo && { color: cores.acentoTexto }]}>{d.numero}</Text>
            </Pressable>
          );
        })}
      </ScrollView>

      <ScrollView contentContainerStyle={e.conteudo}>
        <Rotulo>
          {atual.tipo} · {atual.total_series} séries
        </Rotulo>
        <Text style={[tipo.titulo, { marginTop: espaco.xs }]}>{atual.nome}</Text>

        <View style={{ marginTop: espaco.xl }}>
          {atual.exercicios.map((exercicio) => (
            <View key={exercicio.slug} style={e.item}>
              <View style={e.itemTopo}>
                <Text style={[tipo.corpo, { flex: 1, paddingRight: espaco.md }]}>
                  {exercicio.exercicio}
                </Text>
                <Text style={e.prescricao}>
                  {exercicio.series}×{exercicio.rep_min}–{exercicio.rep_max}
                </Text>
              </View>
              <Text style={[tipo.fraco, { marginTop: 2 }]}>{exercicio.grupo}</Text>
              {exercicio.observacao ? (
                <Text style={[tipo.fraco, { marginTop: espaco.sm }]}>{exercicio.observacao}</Text>
              ) : null}
              <Substitutos exercicio={exercicio} />
            </View>
          ))}
        </View>
      </ScrollView>
    </View>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  centro: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: cores.fundo,
  },
  conteudo: { padding: espaco.lg, paddingBottom: espaco.xxl },
  faixaDias: {
    paddingHorizontal: espaco.lg,
    paddingVertical: espaco.md,
    gap: espaco.sm,
  },
  chipDia: {
    width: ALVO_TOQUE,
    height: ALVO_TOQUE,
    borderRadius: raio.md,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: cores.superficie,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: cores.borda,
  },
  chipDiaAtivo: { backgroundColor: cores.acento, borderColor: cores.acento },
  chipTexto: { ...tipo.corpo, fontWeight: '700', color: cores.textoFraco },
  item: {
    paddingVertical: espaco.lg,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
  itemTopo: { flexDirection: 'row', alignItems: 'flex-start' },
  prescricao: { ...tipo.corpo, color: cores.textoFraco, fontVariant: ['tabular-nums'] },
  subsCaixa: { marginTop: espaco.sm },
  subsBotao: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: espaco.sm,
    minHeight: ALVO_TOQUE,
  },
  subsSeta: { ...tipo.fraco, width: 12 },
  subsLista: {
    marginLeft: espaco.xs,
    paddingLeft: espaco.md,
    borderLeftWidth: 2,
    borderLeftColor: cores.borda,
  },
  subsItem: { paddingVertical: espaco.sm },
  subsAviso: { ...tipo.fraco, color: cores.aquecimento, paddingVertical: espaco.sm },
});
