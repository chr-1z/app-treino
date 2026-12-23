/**
 * O que este grupo protege: a tela do plano precisa abrir no dia certo e em
 * um dia que exista.
 *
 * Abrir no dia errado é pior do que parece: na academia, com o treino já
 * começando, rolar seis dias para achar o atual é o caminho mais curto para
 * fechar o app. E um número fora de 1–7 não dá erro — a tela cai no dia 1 em
 * silêncio, que é o mesmo defeito disfarçado.
 */

import { diaSugerido, normalizarPlano, planoUtilizavel } from '../src/dados/plano';

describe('diaSugerido', () => {
  // 2026-12-21 é uma segunda-feira. A âncora do ciclo é o dia da semana:
  // segunda = dia 1, domingo = dia 7.
  const segunda = new Date(2026, 11, 21);

  it('ancora a segunda-feira no dia 1', () => {
    expect(diaSugerido(segunda)).toBe(1);
  });

  it('manda o domingo para o dia 7, e não para o dia 0', () => {
    // getDay() devolve 0 no domingo. Sem o ajuste, a tela procuraria um dia
    // 0 que não existe no plano e cairia no primeiro da lista.
    const domingo = new Date(2026, 11, 27);
    expect(domingo.getDay()).toBe(0);
    expect(diaSugerido(domingo)).toBe(7);
  });

  it('percorre os sete dias sem repetir nem pular', () => {
    const semana = Array.from({ length: 7 }, (_, i) => {
      const d = new Date(segunda);
      d.setDate(segunda.getDate() + i);
      return diaSugerido(d);
    });
    expect(semana).toEqual([1, 2, 3, 4, 5, 6, 7]);
  });

  it('nunca sai da faixa de 1 a 7', () => {
    const base = new Date(2026, 0, 1);
    for (let i = 0; i < 400; i += 1) {
      const d = new Date(base);
      d.setDate(base.getDate() + i);
      const dia = diaSugerido(d);
      expect(dia).toBeGreaterThanOrEqual(1);
      expect(dia).toBeLessThanOrEqual(7);
    }
  });
});

describe('planoUtilizavel', () => {
  // Molde mínimo com os campos que a tela realmente lê.
  const plano = () => ({
    dias: [
      {
        numero: 1,
        nome: 'Upper A',
        tipo: 'pesado',
        total_series: 4,
        exercicios: [
          {
            slug: 'd1-peito-1',
            grupo: 'peito',
            exercicio: 'Supino inclinado com halteres',
            series: 4,
            rep_min: 6,
            rep_max: 10,
            observacao: '',
            alternativas: [{ nome: 'Supino na máquina', motivo: 'Guiado.' }],
          },
        ],
      },
    ],
    total_series: 4,
    conferencia: [],
  });

  it('aceita a resposta que a API devolve hoje', () => {
    expect(planoUtilizavel(plano())).toBe(true);
  });

  it('ACEITA a resposta de uma API mais antiga, sem slug nem alternativas', () => {
    // Isto custou uma tela quebrada em uso real: o app na branch nova falava
    // com a API em produção, que ainda não tinha os dois campos. A guarda
    // recusava a resposta inteira e a tela dizia "o plano não foi baixado"
    // com tudo funcionando dos dois lados.
    //
    // App e API publicam separado. Campo que falta tem que virar recurso
    // ausente, nunca tela vazia.
    const antiga = plano() as Record<string, any>;
    const exercicio = antiga.dias[0].exercicios[0];
    delete exercicio.slug;
    delete exercicio.alternativas;
    expect(planoUtilizavel(antiga)).toBe(true);
  });

  it('recusa resposta vazia, nula ou sem exercícios', () => {
    expect(planoUtilizavel(null)).toBe(false);
    expect(planoUtilizavel({})).toBe(false);
    expect(planoUtilizavel({ dias: [] })).toBe(false);
    expect(planoUtilizavel({ dias: [{ numero: 1, exercicios: [] }] })).toBe(false);
  });

  it('aceita um slot sem nenhuma alternativa, que é estado válido', () => {
    const sem = plano() as Record<string, any>;
    sem.dias[0].exercicios[0].alternativas = [];
    expect(planoUtilizavel(sem)).toBe(true);
  });
});

describe('normalizarPlano', () => {
  const respostaAntiga = () => ({
    dias: [
      {
        numero: 2,
        nome: 'Lower A',
        tipo: 'pesado',
        total_series: 7,
        exercicios: [
          { grupo: 'quadriceps', exercicio: 'Hack squat', series: 4, rep_min: 5, rep_max: 8, observacao: '' },
          { grupo: 'quadriceps', exercicio: 'Leg press', series: 3, rep_min: 10, rep_max: 14, observacao: '' },
          { grupo: 'gluteo', exercicio: 'Hip thrust', series: 2, rep_min: 10, rep_max: 15, observacao: '' },
        ],
      },
    ],
    total_series: 9,
    conferencia: [],
  });

  it('inventa um slug quando a API não manda, derivado como no servidor', () => {
    // `slug` é a chave do React na lista. Sem ele a lista renderiza com
    // `key={undefined}` e o React reaproveita linha errada ao reordenar.
    const n = normalizarPlano(respostaAntiga() as any);
    const slugs = n.dias[0]!.exercicios.map((e) => e.slug);
    expect(slugs).toEqual(['d2-quadriceps-1', 'd2-quadriceps-2', 'd2-gluteo-1']);
  });

  it('nunca repete slug dentro de um dia', () => {
    const n = normalizarPlano(respostaAntiga() as any);
    const slugs = n.dias[0]!.exercicios.map((e) => e.slug);
    expect(new Set(slugs).size).toBe(slugs.length);
  });

  it('preenche alternativas com lista vazia, para o bloco só não aparecer', () => {
    const n = normalizarPlano(respostaAntiga() as any);
    for (const e of n.dias[0]!.exercicios) {
      expect(Array.isArray(e.alternativas)).toBe(true);
      expect(e.alternativas).toHaveLength(0);
    }
  });

  it('preserva o slug que a API mandou, em vez de sobrescrever', () => {
    const nova = respostaAntiga() as any;
    nova.dias[0].exercicios[0].slug = 'd2-quadriceps-1';
    nova.dias[0].exercicios[0].alternativas = [{ nome: 'Agachamento livre', motivo: 'Melhor.' }];
    const n = normalizarPlano(nova);
    expect(n.dias[0]!.exercicios[0]!.slug).toBe('d2-quadriceps-1');
    expect(n.dias[0]!.exercicios[0]!.alternativas[0]!.nome).toBe('Agachamento livre');
  });

  it('descarta alternativa sem nome e completa motivo ausente', () => {
    const nova = respostaAntiga() as any;
    nova.dias[0].exercicios[0].alternativas = [
      { nome: 'Agachamento livre' },
      { motivo: 'sem nome, inútil na tela' },
    ];
    const n = normalizarPlano(nova);
    const alts = n.dias[0]!.exercicios[0]!.alternativas;
    expect(alts).toHaveLength(1);
    expect(alts[0]!.motivo).toBe('');
  });
});
