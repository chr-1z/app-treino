/**
 * O que este grupo protege: a animação certa no exercício certo.
 *
 * O mapa casa por substring, e a ordem decide quem vence. Este projeto já
 * pagou dois bugs exatamente assim na conta de volume ("flexão de punho"
 * pegando a chave de flexão de braço; "panturrilha no leg press" pegando a
 * de leg press). Aqui o erro seria mais visível e mais enganoso: o boneco
 * mostrando um movimento que não é o do exercício aberto na tela.
 */

import { GIFS, gifDoExercicio, padraoDoNome } from '../src/dados/gifs';

describe('padraoDoNome', () => {
  it('casa os compostos principais', () => {
    expect(padraoDoNome('Agachamento livre')).toBe('agachamento');
    expect(padraoDoNome('Supino inclinado com halteres')).toBe('supino');
    expect(padraoDoNome('Puxada alta')).toBe('puxada_alta');
    expect(padraoDoNome('Remada com halter unilateral')).toBe('remada');
    expect(padraoDoNome('Stiff com barra hexagonal')).toBe('stiff');
  });

  it('não confunde chave específica com a genérica que a contém', () => {
    // "Panturrilha no leg press" contém "leg press", e leg press é um
    // padrão. A panturrilha tem que vencer, porque é ela o exercício.
    expect(padraoDoNome('Panturrilha no leg press')).toBe('panturrilha');
    expect(padraoDoNome('Leg press')).toBe('leg_press');

    // "Crucifixo invertido" contém "crucifixo", e são movimentos opostos:
    // um abre à frente deitado, o outro abre para trás com o tronco à frente.
    expect(padraoDoNome('Crucifixo invertido em cabo')).toBe('crucifixo_invertido');
    expect(padraoDoNome('Crucifixo em cabo (polia média)')).toBe('crucifixo');
  });

  it('ignora acento, igual ao servidor', () => {
    expect(padraoDoNome('Agachamento búlgaro')).toBe('agachamento');
    expect(padraoDoNome('Tríceps francês com halter')).toBe('triceps_overhead');
    expect(padraoDoNome('Pressão de ombro em máquina')).toBe('desenvolvimento');
  });

  it('devolve null quando não reconhece, em vez de chutar', () => {
    // Animação errada é pior que animação nenhuma: ela ensina o movimento
    // errado e parece autoridade.
    expect(padraoDoNome('Exercício que eu inventei')).toBeNull();
    expect(padraoDoNome('')).toBeNull();
  });

  it('todo padrão citado no mapa tem arquivo correspondente', () => {
    // Padrão sem arquivo não dá erro: a tela só não mostra nada, calada.
    const nomes = [
      'Agachamento livre', 'Leg press', 'Cadeira extensora', 'Mesa flexora (deitada)',
      'Stiff com barra hexagonal', 'Hip thrust', 'Panturrilha em pé',
      'Supino reto com barra', 'Crucifixo na máquina (peck deck)',
      'Desenvolvimento com halteres', 'Elevação lateral com halteres',
      'Pushdown em cabo', 'Extensão overhead em cabo', 'Puxada alta',
      'Remada curvada com barra', 'Rosca direta com barra W',
      'Crucifixo invertido em cabo', 'Flexão de punho com barra',
    ];
    for (const nome of nomes) {
      const padrao = padraoDoNome(nome);
      expect(padrao).not.toBeNull();
      expect(GIFS[padrao!]).toBeDefined();
    }
  });
});

describe('gifDoExercicio', () => {
  it('a chave explícita vence o palpite pelo nome', () => {
    // Quem cadastrou escolheu de propósito; o palpite é rede de segurança.
    expect(gifDoExercicio('rosca', 'Agachamento livre')).toBe(GIFS.rosca);
  });

  it('cai no palpite quando a chave está vazia', () => {
    expect(gifDoExercicio('', 'Agachamento livre')).toBe(GIFS.agachamento);
  });

  it('devolve null quando não há chave nem nome reconhecível', () => {
    expect(gifDoExercicio('', '')).toBeNull();
    expect(gifDoExercicio('inexistente', 'nada disso')).toBeNull();
  });
});
