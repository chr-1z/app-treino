/**
 * Peças visuais reusadas em todas as telas.
 *
 * Tudo aqui é `View` e `Text` puros, sem biblioteca de UI e sem `react-native-svg`.
 * O motivo é prático: cada módulo nativo a mais é mais um prebuild para dar
 * errado, e o app precisa de exatamente três formas — retângulo, linha fina e
 * texto. Não compensa.
 */

import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { ALVO_TOQUE, cores, espaco, raio, tipo } from '../tema';

export function Rotulo({ children }: { children: React.ReactNode }) {
  return <Text style={tipo.rotulo}>{children}</Text>;
}

export function Cartao({
  children,
  style,
}: {
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  return <View style={[e.cartao, style]}>{children}</View>;
}

export function Botao({
  titulo,
  onPress,
  variante = 'primario',
  carregando = false,
  desabilitado = false,
  dica,
}: {
  titulo: string;
  onPress: () => void;
  variante?: 'primario' | 'secundario' | 'perigo';
  carregando?: boolean;
  desabilitado?: boolean;
  /** Vira o `accessibilityHint`: explica o efeito, não repete o rótulo. */
  dica?: string;
}) {
  const inativo = desabilitado || carregando;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: inativo, busy: carregando }}
      accessibilityHint={dica}
      disabled={inativo}
      onPress={onPress}
      style={({ pressed }) => [
        e.botao,
        variante === 'primario' && e.botaoPrimario,
        variante === 'secundario' && e.botaoSecundario,
        variante === 'perigo' && e.botaoPerigo,
        pressed && e.botaoPressionado,
        inativo && e.botaoInativo,
      ]}
    >
      {carregando ? (
        <ActivityIndicator color={variante === 'primario' ? cores.acentoTexto : cores.texto} />
      ) : (
        <Text
          style={[
            e.botaoTexto,
            variante === 'primario' ? { color: cores.acentoTexto } : { color: cores.texto },
          ]}
        >
          {titulo}
        </Text>
      )}
    </Pressable>
  );
}

/**
 * Estado vazio.
 *
 * Toda lista do app tem um. Lista vazia sem explicação parece app quebrado, e
 * o primeiro dia de uso é inteiro feito de listas vazias.
 */
export function Vazio({ titulo, detalhe }: { titulo: string; detalhe?: string }) {
  return (
    <View style={e.vazio}>
      <Text style={[tipo.corpo, { textAlign: 'center' }]}>{titulo}</Text>
      {detalhe ? (
        <Text style={[tipo.fraco, { textAlign: 'center', marginTop: espaco.sm }]}>{detalhe}</Text>
      ) : null}
    </View>
  );
}

/** Número com rótulo em cima. Base de todo painel do app. */
export function Metrica({
  rotulo,
  valor,
  unidade,
  destaque = false,
}: {
  rotulo: string;
  valor: string | number;
  unidade?: string;
  destaque?: boolean;
}) {
  return (
    <View style={{ flex: 1 }}>
      <Rotulo>{rotulo}</Rotulo>
      <View style={e.linhaValor}>
        <Text style={[tipo.numero, destaque && { color: cores.acento }]}>{valor}</Text>
        {unidade ? <Text style={[tipo.fraco, { marginLeft: 3 }]}>{unidade}</Text> : null}
      </View>
    </View>
  );
}

const e = StyleSheet.create({
  cartao: {
    backgroundColor: cores.superficie,
    borderRadius: raio.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: cores.borda,
    padding: espaco.lg,
  },
  botao: {
    minHeight: ALVO_TOQUE,
    borderRadius: raio.md,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: espaco.lg,
  },
  botaoPrimario: { backgroundColor: cores.acento },
  botaoSecundario: {
    backgroundColor: 'transparent',
    borderWidth: 1,
    borderColor: cores.borda,
  },
  botaoPerigo: { backgroundColor: 'transparent', borderWidth: 1, borderColor: cores.erro },
  // Opacidade em vez de mudar a cor: o toque precisa de resposta imediata e
  // 60 fps, e trocar backgroundColor força recomposição.
  botaoPressionado: { opacity: 0.7 },
  botaoInativo: { opacity: 0.4 },
  botaoTexto: { fontSize: 16, fontWeight: '700' },
  vazio: { paddingVertical: espaco.xxl, paddingHorizontal: espaco.lg },
  linhaValor: { flexDirection: 'row', alignItems: 'baseline', marginTop: 2 },
});
