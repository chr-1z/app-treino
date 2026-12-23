/**
 * Protege os cálculos que o usuário não tem como conferir de cabeça: estimativa
 * de 1RM, separação entre volume e recorde, média móvel do peso corporal e a
 * sugestão da próxima série.
 *
 * Se um destes quebrar, o app continua abrindo e mostrando número errado por
 * meses — por isso são eles, e não o layout, que estão cobertos.
 */

import {
  corteEmDias,
  diaLocal,
  duracaoCurta,
  ehRecordeDeCarga,
  estimar1RM,
  maiorCargaPorDia,
  mediaMovel,
  proximaSerieSugerida,
  seriesValidasParaRecorde,
  volumeTotal,
  type SerieRegistrada,
} from '../src/dados/calculos';

function serie(parcial: Partial<SerieRegistrada>): SerieRegistrada {
  return {
    id: 'x',
    exercise_id: 'e1',
    set_number: 1,
    weight_kg: 100,
    reps: 5,
    rpe: null,
    rir: null,
    is_warmup: 0,
    performed_at: '2026-12-01T10:00:00.000Z',
    ...parcial,
  };
}

describe('estimar1RM', () => {
  it('devolve o próprio peso quando a série é de uma repetição', () => {
    expect(estimar1RM(120, 1)).toBe(120);
  });

  it('cresce com a repetição, pela fórmula de Epley', () => {
    expect(estimar1RM(100, 5)).toBeCloseTo(116.7, 1);
    expect(estimar1RM(100, 10)).toBeCloseTo(133.3, 1);
  });

  it('limita a 12 repetições, porque acima disso a fórmula vira chute', () => {
    expect(estimar1RM(100, 20)).toBe(estimar1RM(100, 12));
  });

  it('não inventa número com entrada inválida', () => {
    expect(estimar1RM(0, 5)).toBe(0);
    expect(estimar1RM(100, 0)).toBe(0);
  });
});

describe('volume e recorde são perguntas diferentes', () => {
  const series = [
    serie({ id: 'a', weight_kg: 40, reps: 10, is_warmup: 1 }),
    serie({ id: 'b', weight_kg: 100, reps: 5 }),
  ];

  it('aquecimento entra no volume', () => {
    expect(volumeTotal(series)).toBe(40 * 10 + 100 * 5);
  });

  it('aquecimento fica fora do recorde', () => {
    expect(seriesValidasParaRecorde(series).map((s) => s.id)).toEqual(['b']);
  });

  it('série de aquecimento nunca bate recorde, mesmo com carga alta', () => {
    expect(ehRecordeDeCarga(serie({ weight_kg: 999, is_warmup: 1 }), 100)).toBe(false);
  });

  it('empatar o recorde não é recorde novo', () => {
    expect(ehRecordeDeCarga(serie({ weight_kg: 100 }), 100)).toBe(false);
    expect(ehRecordeDeCarga(serie({ weight_kg: 100.5 }), 100)).toBe(true);
  });

  it('a primeira série válida do exercício já é recorde', () => {
    expect(ehRecordeDeCarga(serie({ weight_kg: 20 }), null)).toBe(true);
  });
});

describe('proximaSerieSugerida', () => {
  it('repete peso e reps da última série e só avança o número', () => {
    const anteriores = [
      serie({ set_number: 1, weight_kg: 80, reps: 8 }),
      serie({ set_number: 2, weight_kg: 85, reps: 6 }),
    ];
    expect(proximaSerieSugerida(anteriores)).toEqual({
      set_number: 3,
      weight_kg: 85,
      reps: 6,
    });
  });

  it('ignora a ordem de chegada e usa o maior número de série', () => {
    const fora_de_ordem = [
      serie({ set_number: 2, weight_kg: 85, reps: 6 }),
      serie({ set_number: 1, weight_kg: 80, reps: 8 }),
    ];
    expect(proximaSerieSugerida(fora_de_ordem).set_number).toBe(3);
  });

  it('começa do zero quando o exercício é novo no treino', () => {
    expect(proximaSerieSugerida([])).toEqual({ set_number: 1, weight_kg: 0, reps: 0 });
  });
});

describe('maiorCargaPorDia', () => {
  it('guarda o teto do dia, não a média, e devolve ordenado', () => {
    const pontos = maiorCargaPorDia([
      serie({ weight_kg: 100, performed_at: '2026-12-02T10:00:00.000Z' }),
      serie({ weight_kg: 60, performed_at: '2026-12-02T11:00:00.000Z' }),
      serie({ weight_kg: 90, performed_at: '2026-12-01T10:00:00.000Z' }),
    ]);
    expect(pontos.map((p) => p.valor)).toEqual([90, 100]);
  });

  it('não deixa aquecimento virar ponto do gráfico', () => {
    const pontos = maiorCargaPorDia([
      serie({ weight_kg: 200, is_warmup: 1, performed_at: '2026-12-02T10:00:00.000Z' }),
      serie({ weight_kg: 100, performed_at: '2026-12-02T11:00:00.000Z' }),
    ]);
    expect(pontos).toEqual([{ dia: diaLocal('2026-12-02T11:00:00.000Z'), valor: 100 }]);
  });
});

describe('mediaMovel', () => {
  it('suaviza a oscilação diária do peso corporal', () => {
    const cru = [
      { dia: '2026-12-01', valor: 80 },
      { dia: '2026-12-02', valor: 82 },
      { dia: '2026-12-03', valor: 80 },
    ];
    expect(mediaMovel(cru, 3).map((p) => p.valor)).toEqual([80, 81, 80.67]);
  });

  it('usa janela parcial no começo, em vez de apagar os primeiros dias', () => {
    const cru = [{ dia: '2026-12-01', valor: 80 }];
    expect(mediaMovel(cru, 7)).toEqual([{ dia: '2026-12-01', valor: 80 }]);
  });
});

describe('corteEmDias', () => {
  it('volta exatamente a janela pedida', () => {
    const agora = new Date('2026-12-18T00:00:00.000Z');
    expect(corteEmDias(30, agora)).toBe('2026-11-18T00:00:00.000Z');
  });
});

describe('duracaoCurta', () => {
  it('mostra minutos abaixo de uma hora e horas acima', () => {
    expect(duracaoCurta('2026-12-01T10:00:00Z', '2026-12-01T10:45:00Z')).toBe('45 min');
    expect(duracaoCurta('2026-12-01T10:00:00Z', '2026-12-01T11:05:00Z')).toBe('1h 05');
  });
});
