/**
 * Tokens visuais do app.
 *
 * POR QUE UM TEMA ESCURO FIXO: a tela é usada na academia, entre séries, com
 * o celular na mão suada e muitas vezes contra luz forte de teto. Fundo escuro
 * com um único acento de alto contraste cansa menos e deixa o número da carga
 * legível de relance. Não há alternância claro/escuro de propósito: seria mais
 * uma superfície para manter, sem ganho real para um usuário só.
 *
 * O acento é UM só. Paleta de várias cores "temáticas" vira ruído quando o que
 * importa na tela é sempre a mesma coisa: o peso e as repetições.
 */

import { StyleSheet } from 'react-native';

export const cores = {
  // Preto levemente quente: preto puro (#000) cria halo nas telas OLED do S24.
  fundo: '#0E0F0D',
  superficie: '#171916',
  superficieAlta: '#212420',
  // Hairline. Separar por linha fina em vez de sombra: sombra em RN Android
  // custa elevation, e elevation demais achata o contraste.
  borda: '#2A2E28',
  texto: '#F2F1EC',
  textoFraco: '#9A9D94',
  acento: '#D7F24A',
  acentoTexto: '#0E0F0D',
  // Recorde e aquecimento são as duas únicas exceções ao acento único: são
  // categorias de dado, não decoração.
  recorde: '#FF8A5B',
  aquecimento: '#6E7268',
  erro: '#E05B4F',
} as const;

export const espaco = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
} as const;

export const raio = {
  sm: 6,
  md: 10,
  lg: 14,
} as const;

/**
 * `tabularNums` em tudo que é número: sem isso a largura do dígito muda e a
 * coluna de carga "dança" a cada série registrada.
 *
 * Passa por `StyleSheet.create` e não por objeto literal porque `as const`
 * deixaria `fontVariant` como tupla somente-leitura, que o tipo do RN recusa.
 */
export const tipo = StyleSheet.create({
  numeroGrande: {
    fontSize: 44,
    fontWeight: '700',
    color: cores.texto,
    fontVariant: ['tabular-nums'],
  },
  numero: {
    fontSize: 22,
    fontWeight: '600',
    color: cores.texto,
    fontVariant: ['tabular-nums'],
  },
  titulo: { fontSize: 20, fontWeight: '700', color: cores.texto },
  corpo: { fontSize: 15, color: cores.texto },
  fraco: { fontSize: 13, color: cores.textoFraco },
  // Maiúsculas com espaçamento para rótulo curto: dá hierarquia sem precisar
  // de mais um tamanho de fonte.
  rotulo: {
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.1,
    textTransform: 'uppercase',
    color: cores.textoFraco,
  },
});

/** Alvo mínimo de toque. 48dp é o mínimo do Material; aqui é piso, não teto. */
export const ALVO_TOQUE = 52;
