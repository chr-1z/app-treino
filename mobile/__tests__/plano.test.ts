/**
 * O que este grupo protege: a tela do plano precisa abrir no dia certo e em
 * um dia que exista.
 *
 * Abrir no dia errado é pior do que parece: na academia, com o treino já
 * começando, rolar seis dias para achar o atual é o caminho mais curto para
 * fechar o app. E um número fora de 1–7 não dá erro — a tela cai no dia 1 em
 * silêncio, que é o mesmo defeito disfarçado.
 */

import { diaSugerido, planoUtilizavel } from '../src/dados/plano';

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

  it('recusa quando "alternativas" é renomeado na API', () => {
    // O cenário exato da armadilha: sem esta guarda o app aceitaria o JSON
    // e só estouraria no aparelho, em `alternativas.length`.
    const quebrado = plano() as Record<string, any>;
    const exercicio = quebrado.dias[0].exercicios[0];
    exercicio.substitutos = exercicio.alternativas;
    delete exercicio.alternativas;
    expect(planoUtilizavel(quebrado)).toBe(false);
  });

  it('recusa quando "motivo" é renomeado, que não estoura e some calado', () => {
    const quebrado = plano() as Record<string, any>;
    const alternativa = quebrado.dias[0].exercicios[0].alternativas[0];
    alternativa.razao = alternativa.motivo;
    delete alternativa.motivo;
    expect(planoUtilizavel(quebrado)).toBe(false);
  });

  it('recusa quando o slug some, que é a âncora da escolha futura', () => {
    const quebrado = plano() as Record<string, any>;
    delete quebrado.dias[0].exercicios[0].slug;
    expect(planoUtilizavel(quebrado)).toBe(false);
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
