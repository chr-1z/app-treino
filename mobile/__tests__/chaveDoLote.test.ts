/**
 * Protege o caminho de perda silenciosa de treino na sincronização.
 *
 * A chave de idempotência identifica o LOTE enviado. Se ela não mudar quando o
 * lote muda, o servidor reconhece uma requisição antiga, devolve a resposta
 * guardada sem aplicar nada, e o app apaga da fila séries que nunca chegaram.
 * Ninguém percebe: não há erro, não há 4xx, o treino só some.
 */

import { chaveDoLote } from '../src/sync/client';
import type { OutboxEntry } from '../src/sync/outbox';

function entrada(id: number, chave: string): OutboxEntry {
  return {
    id,
    entity_table: 'set_log',
    entity_id: `e${id}`,
    operation: 'upsert',
    payload: '{}',
    idempotency_key: chave,
    created_at: '2026-12-18T10:00:00.000Z',
    attempts: 0,
    last_error: null,
  } as OutboxEntry;
}

describe('chaveDoLote', () => {
  it('repete a chave quando o lote é exatamente o mesmo', () => {
    const lote = [entrada(1, 'a'), entrada(2, 'b')];
    expect(chaveDoLote(lote)).toBe(chaveDoLote([entrada(1, 'a'), entrada(2, 'b')]));
  });

  it('muda a chave quando chega operação nova na fila', () => {
    // É este o caso real: o envio anterior foi aplicado mas a resposta se
    // perdeu, o dono registrou mais séries, e o lote seguinte começa na mesma
    // entrada. Chave igual aqui faria o servidor ignorar as séries novas.
    const antes = [entrada(1, 'a'), entrada(2, 'b')];
    const depois = [entrada(1, 'a'), entrada(2, 'b'), entrada(3, 'c')];
    expect(chaveDoLote(depois)).not.toBe(chaveDoLote(antes));
  });

  it('muda a chave quando uma operação sai do lote', () => {
    expect(chaveDoLote([entrada(1, 'a')])).not.toBe(
      chaveDoLote([entrada(1, 'a'), entrada(2, 'b')]),
    );
  });

  it('não depende só da primeira entrada', () => {
    // O bug anterior era exatamente este: a chave era lote[0].idempotency_key.
    expect(chaveDoLote([entrada(1, 'a'), entrada(2, 'b')])).not.toBe(
      chaveDoLote([entrada(1, 'a'), entrada(2, 'z')]),
    );
  });
});
