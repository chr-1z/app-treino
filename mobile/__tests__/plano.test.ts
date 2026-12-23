/**
 * O que este grupo protege: a tela do plano precisa abrir no dia certo e em
 * um dia que exista.
 *
 * Abrir no dia errado é pior do que parece: na academia, com o treino já
 * começando, rolar seis dias para achar o atual é o caminho mais curto para
 * fechar o app. E um número fora de 1–7 não dá erro — a tela cai no dia 1 em
 * silêncio, que é o mesmo defeito disfarçado.
 */

import { diaSugerido } from '../src/dados/plano';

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
