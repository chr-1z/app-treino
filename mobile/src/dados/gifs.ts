/**
 * GIFs de execução dos exercícios.
 *
 * Ficam no bundle, em `assets/exercises/`, e NUNCA vêm da rede: o app é usado
 * na academia, onde o sinal é ruim, e um GIF que não carrega no momento em que
 * a pessoa não lembra o movimento é pior do que GIF nenhum.
 *
 * POR QUE UM MAPA ESCRITO À MÃO: o Metro resolve `require()` em tempo de
 * compilação. Não existe `require(variável)` — montar o caminho a partir do
 * nome do exercício simplesmente não compila. Então cada arquivo novo entra
 * aqui também, nesta lista, e o campo `gif_asset` do exercício guarda a chave.
 *
 * DIREITOS AUTORAIS: só entram arquivos próprios ou de licença livre
 * verificada. A pasta começa vazia de propósito; a falta de GIF é tratada como
 * estado normal, não como erro.
 */

import type { ImageSourcePropType } from 'react-native';

/**
 * Chave → arquivo no bundle.
 *
 * A chave é um slug estável (`supino-reto`), não o nome exibido: renomear o
 * exercício na tela não pode quebrar a imagem.
 */
export const GIFS: Record<string, ImageSourcePropType> = {
  // Exemplo de como registrar, mantido comentado enquanto a pasta está vazia:
  // 'supino-reto': require('../../assets/exercises/supino-reto.gif'),
};

export function gifDoExercicio(chave: string): ImageSourcePropType | null {
  if (!chave) return null;
  return GIFS[chave] ?? null;
}

/** Slug sugerido a partir do nome, para preencher `gif_asset` no cadastro. */
export function sugerirChaveGif(nome: string): string {
  return nome
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}
