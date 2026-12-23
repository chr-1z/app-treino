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
 * DIREITOS AUTORAIS: os arquivos aqui são ORIGINAIS, desenhados para este
 * projeto — um boneco articulado em vista lateral, gerado por código em
 * `tools/animacoes/`. GIF de demonstração que circula na internet é material
 * protegido e não entra. A falta de GIF continua sendo estado normal.
 *
 * O QUE ELES SÃO: um esquema do padrão de movimento — que articulação dobra,
 * em que ordem, até onde. NÃO substituem ver a execução; para isso existe o
 * botão de vídeo na tela do exercício.
 */

import type { ImageSourcePropType } from 'react-native';

/**
 * Chave → arquivo no bundle.
 *
 * A chave é o PADRÃO DE MOVIMENTO (`supino`, `agachamento`), não o exercício:
 * renomear o exercício na tela não pode quebrar a imagem, e supino reto e
 * inclinado não precisam de dois arquivos iguais.
 */
export const GIFS: Record<string, ImageSourcePropType> = {
  'agachamento': require('../../assets/exercises/agachamento.gif'),
  'cadeira_extensora': require('../../assets/exercises/cadeira_extensora.gif'),
  'crucifixo': require('../../assets/exercises/crucifixo.gif'),
  'crucifixo_invertido': require('../../assets/exercises/crucifixo_invertido.gif'),
  'desenvolvimento': require('../../assets/exercises/desenvolvimento.gif'),
  'elevacao_lateral': require('../../assets/exercises/elevacao_lateral.gif'),
  'flexao_punho': require('../../assets/exercises/flexao_punho.gif'),
  'hip_thrust': require('../../assets/exercises/hip_thrust.gif'),
  'leg_press': require('../../assets/exercises/leg_press.gif'),
  'mesa_flexora': require('../../assets/exercises/mesa_flexora.gif'),
  'panturrilha': require('../../assets/exercises/panturrilha.gif'),
  'puxada_alta': require('../../assets/exercises/puxada_alta.gif'),
  'remada': require('../../assets/exercises/remada.gif'),
  'rosca': require('../../assets/exercises/rosca.gif'),
  'stiff': require('../../assets/exercises/stiff.gif'),
  'supino': require('../../assets/exercises/supino.gif'),
  'triceps_overhead': require('../../assets/exercises/triceps_overhead.gif'),
  'triceps_pushdown': require('../../assets/exercises/triceps_pushdown.gif'),
};

/**
 * Nome do exercício → padrão de movimento.
 *
 * A chave NÃO é por exercício: supino reto, inclinado e na máquina são o
 * mesmo desenho — o que muda entre eles é a carga e o ângulo do banco, não
 * o que as articulações fazem. 18 arquivos cobrem o catálogo inteiro.
 *
 * A ORDEM IMPORTA: o casamento é por substring e o primeiro que casa vence.
 * Chave específica vem antes da genérica que a contém. Esta regra já custou
 * dois bugs de conta neste projeto ("flexão de punho" casando com "flexão"
 * de braço, "panturrilha no leg press" casando com "leg press"), e aqui o
 * erro seria mais visível: a animação errada no exercício errado.
 */
const PADRAO_POR_NOME: Array<[string, string]> = [
  // Específicos primeiro.
  ['panturrilha', 'panturrilha'],
  ['punho', 'flexao_punho'],
  ['hip thrust', 'hip_thrust'],
  ['elevacao de quadril', 'hip_thrust'],
  ['ponte de gluteo', 'hip_thrust'],
  ['leg press', 'leg_press'],
  ['extensora', 'cadeira_extensora'],
  ['flexora', 'mesa_flexora'],
  ['stiff', 'stiff'],
  ['terra romeno', 'stiff'],
  ['good morning', 'stiff'],
  ['extensao lombar', 'stiff'],
  ['crucifixo invertido', 'crucifixo_invertido'],
  ['face pull', 'crucifixo_invertido'],
  ['crucifixo', 'crucifixo'],
  ['cross-over', 'crucifixo'],
  ['peck deck', 'crucifixo'],
  ['elevacao lateral', 'elevacao_lateral'],
  ['pushdown', 'triceps_pushdown'],
  ['triceps corda', 'triceps_pushdown'],
  ['triceps na polia', 'triceps_pushdown'],
  ['overhead', 'triceps_overhead'],
  ['triceps testa', 'triceps_overhead'],
  ['triceps frances', 'triceps_overhead'],
  ['mergulho', 'triceps_pushdown'],
  // Genéricas, por isso tardias: "extensão lombar" e "extensão overhead"
  // já casaram acima e não chegam aqui.
  ['extensao em cabo', 'triceps_pushdown'],
  ['extensao na polia', 'triceps_pushdown'],
  ['paralelas', 'triceps_pushdown'],
  ['puxada', 'puxada_alta'],
  ['barra fixa', 'puxada_alta'],
  ['pullover', 'puxada_alta'],
  ['remada', 'remada'],
  ['rosca', 'rosca'],
  ['desenvolvimento', 'desenvolvimento'],
  ['pressao de ombro', 'desenvolvimento'],
  ['supino', 'supino'],
  ['pressao reta', 'supino'],
  ['pressao em maquina', 'supino'],
  ['agachamento', 'agachamento'],
  ['hack squat', 'agachamento'],
  ['afundo', 'agachamento'],
  ['bulgaro', 'agachamento'],
  ['abdutora', 'hip_thrust'],
  ['coice', 'hip_thrust'],
];

/** Normaliza igual ao servidor: sem acento, minúsculo. */
function normalizar(texto: string): string {
  return texto
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

/**
 * Padrão de movimento para um exercício sem `gif_asset` preenchido.
 *
 * Existe para o catálogo que já está no aparelho ganhar animação sem
 * precisar de migração nem de edição manual exercício por exercício.
 * Devolve null quando não reconhece — e isso é resposta, não erro: mostrar
 * a animação errada seria pior que não mostrar nenhuma.
 */
export function padraoDoNome(nome: string): string | null {
  const limpo = normalizar(nome);
  for (const [chave, padrao] of PADRAO_POR_NOME) {
    if (limpo.includes(chave)) return padrao;
  }
  return null;
}

export function gifDoExercicio(chave: string, nome = ''): ImageSourcePropType | null {
  // `gif_asset` tem prioridade: é a escolha explícita de quem cadastrou.
  // O palpite pelo nome é a rede de segurança para o catálogo existente.
  const direto = chave ? GIFS[chave] : undefined;
  if (direto) return direto;
  const padrao = nome ? padraoDoNome(nome) : null;
  return padrao ? (GIFS[padrao] ?? null) : null;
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
