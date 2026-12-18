# 0002 — Sincronização offline-first

Status: aceito · Data: 2026-12-17

## Contexto

O registro das séries acontece na academia, onde a internet é ruim ou
inexistente. Anotar uma série não pode depender de rede nem esperar resposta
do servidor — ainda mais com um servidor que hiberna e leva ~1 minuto para
acordar. Os mesmos dados precisam ser editáveis no celular e na web, e existe
uma só conta de usuário.

Alternativas descartadas: escrever direto na API (inutilizável sem rede) e
usar um backend de sincronização pronto, tipo Firebase (custo e dependência
desnecessários para um usuário).

## Decisão

O app Android grava **primeiro no banco local** e enfileira a mudança. A
sincronização é um processo separado, por fila, contra `/sync`.

Mecanismos que sustentam isso:

- **UUID gerado no cliente** como chave primária (`SyncMixin.id`): registros
  nascem offline, sem poder consultar o servidor; autoincremento seria inviável.
- **`updated_at` como cursor**: cada lado pede apenas o que mudou depois do
  último cursor conhecido, com paginação (`SYNC_PAGE_SIZE`).
- **Exclusão lógica** (`deleted_at`): um DELETE físico seria invisível para o
  outro lado, que nunca saberia que o registro sumiu.
- **`sync_version`** incrementado a cada escrita, para detectar escrita
  concorrente entre celular e web.
- **`Idempotency-Key`** em cada lote, com a resposta guardada em
  `idempotency_record`. Com o servidor hibernando, o retry é rotina: o lote é
  aplicado e a resposta se perde no timeout. Sem esse registro, o retry
  duplicaria todas as séries.
- Conflito resolvido por **última escrita vence**, comparando `updated_at`.
  Com um usuário só, conflito real é raro — a complexidade de merge por campo
  não se paga.

## Consequências

- A academia funciona sem rede; a sincronização é invisível.
- Cada tabela sincronizável carrega quatro colunas de controle e nenhuma
  exclusão é física — o banco cresce um pouco mais.
- "Última escrita vence" pode perder uma edição simultânea nos dois
  dispositivos. Aceito conscientemente para este uso.
- Os testes de sincronização precisam cobrir reenvio de lote, exclusão
  propagada e cursor com empate de `updated_at`.
