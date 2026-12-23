/**
 * O que este grupo protege: as respostas que a tela do exercício dá na
 * academia, com o celular na mão, entre uma série e outra.
 *
 * "Com quanto eu estou agora" é outra pergunta que "qual foi meu recorde", e
 * confundir as duas faz colocar na barra o peso de um dia bom que não se
 * repete há um mês. Aquecimento não pode entrar em nenhuma das duas.
 */

import {
  sessoesDoExercicio,
  ultimaCarga,
  variacaoDeCarga,
  type SerieRegistrada,
} from '../src/dados/calculos';

let contador = 0;
function serie(
  dia: string,
  weight_kg: number,
  reps: number,
  is_warmup = 0,
): SerieRegistrada {
  contador += 1;
  return {
    id: `s${contador}`,
    exercise_id: 'ex1',
    set_number: contador,
    weight_kg,
    reps,
    rpe: null,
    rir: null,
    is_warmup,
    // Meio-dia local evita que o fuso jogue a série para o dia anterior.
    performed_at: `${dia}T12:00:00.000Z`,
  };
}

describe('sessoesDoExercicio', () => {
  it('agrupa por dia e devolve do mais recente para o mais antigo', () => {
    const s = sessoesDoExercicio([
      serie('2026-12-01', 80, 8),
      serie('2026-12-10', 85, 8),
      serie('2026-12-05', 82.5, 8),
    ]);
    expect(s.map((x) => x.dia)).toEqual(['2026-12-10', '2026-12-05', '2026-12-01']);
  });

  it('fica com a maior carga do dia e as reps DAQUELA série', () => {
    // Se as reps viessem de outra série, a linha diria "85 kg × 12" quando
    // as 12 foram feitas com 70 — um número que não existiu.
    const [hoje] = sessoesDoExercicio([
      serie('2026-12-10', 70, 12),
      serie('2026-12-10', 85, 6),
      serie('2026-12-10', 80, 8),
    ]);
    expect(hoje?.cargaKg).toBe(85);
    expect(hoje?.reps).toBe(6);
    expect(hoje?.series).toBe(3);
  });

  it('em empate de carga fica com a de MAIS repetições', () => {
    // Mesma barra com mais reps é trabalho maior, e é o que decide se sobe.
    const [hoje] = sessoesDoExercicio([
      serie('2026-12-10', 80, 8),
      serie('2026-12-10', 80, 11),
    ]);
    expect(hoje?.reps).toBe(11);
  });

  it('ignora aquecimento, que é carga baixa de propósito', () => {
    const [hoje] = sessoesDoExercicio([
      serie('2026-12-10', 40, 15, 1),
      serie('2026-12-10', 80, 8),
    ]);
    expect(hoje?.cargaKg).toBe(80);
    expect(hoje?.series).toBe(1);
  });

  it('um dia só de aquecimento não vira sessão', () => {
    expect(sessoesDoExercicio([serie('2026-12-10', 40, 15, 1)])).toEqual([]);
  });

  it('lista vazia devolve lista vazia, sem estourar', () => {
    expect(sessoesDoExercicio([])).toEqual([]);
  });
});

describe('ultimaCarga', () => {
  it('devolve a sessão mais recente, não a de maior carga', () => {
    // A diferença aparece depois de uma deload: o recorde é de novembro, mas
    // o que vai na barra hoje é o de dezembro.
    const u = ultimaCarga([serie('2026-11-10', 100, 5), serie('2026-12-10', 80, 8)]);
    expect(u?.cargaKg).toBe(80);
    expect(u?.dia).toBe('2026-12-10');
  });

  it('devolve null sem histórico, em vez de zero', () => {
    // Zero apareceria na tela como "0 kg", que é diferente de "ainda não há".
    expect(ultimaCarga([])).toBeNull();
  });
});

describe('variacaoDeCarga', () => {
  it('compara a atual com a de N sessões atrás', () => {
    const sessoes = sessoesDoExercicio([
      serie('2026-12-01', 80, 8),
      serie('2026-12-05', 82.5, 8),
      serie('2026-12-10', 88, 8),
    ]);
    expect(variacaoDeCarga(sessoes, 2)).toBeCloseTo(10, 5);
  });

  it('devolve null quando só existe uma sessão', () => {
    const sessoes = sessoesDoExercicio([serie('2026-12-10', 80, 8)]);
    expect(variacaoDeCarga(sessoes)).toBeNull();
  });

  it('devolve null com histórico vazio', () => {
    expect(variacaoDeCarga([])).toBeNull();
  });

  it('usa a sessão mais antiga quando o histórico é menor que a janela', () => {
    const sessoes = sessoesDoExercicio([
      serie('2026-12-01', 80, 8),
      serie('2026-12-10', 100, 8),
    ]);
    expect(variacaoDeCarga(sessoes, 10)).toBeCloseTo(25, 5);
  });

  it('não divide por zero quando a carga antiga foi 0', () => {
    const sessoes = sessoesDoExercicio([serie('2026-12-01', 0, 20), serie('2026-12-10', 20, 10)]);
    expect(variacaoDeCarga(sessoes, 1)).toBeNull();
  });
});
