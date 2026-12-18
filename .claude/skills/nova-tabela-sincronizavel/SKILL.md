---
name: nova-tabela-sincronizavel
description: Procedimento completo para adicionar uma tabela nova que sincroniza entre o app e a API. Use ao criar qualquer entidade que precise existir nos dois lados — esquecer um dos passos causa perda silenciosa de dados.
---

# Adicionar uma tabela sincronizável

Sete passos, em quatro arquivos distintos mais a migração. Pular qualquer um
deles produz falha **silenciosa**: o dado some, ou ressuscita depois de
apagado, ou nunca chega ao outro lado — sem erro em lugar nenhum.

Por isso este procedimento existe como checklist e não como memória.

## 1. Model no servidor

Em `api/app/models/entities.py`, herde de `SyncMixin` e `Base`:

```python
class MinhaTabela(SyncMixin, Base):
    __tablename__ = "minha_tabela"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # ... campos próprios
```

`SyncMixin` traz `id`, `created_at`, `updated_at`, `deleted_at` e
`sync_version`. **Não redeclare nenhum deles.**

`user_id` é obrigatório mesmo com um único usuário: a conta demo depende desse
isolamento.

## 2. Registrar no dicionário de sincronização

Ainda em `entities.py`, no fim:

```python
SYNCABLE_MODELS: dict[str, type] = {
    ...,
    "minha_tabela": MinhaTabela,
}
```

**A ordem importa.** O dicionário é percorrido nessa sequência ao aplicar um
lote, e uma tabela que referencia outra precisa vir depois dela, senão a chave
estrangeira falha.

Sem este passo a tabela simplesmente não sincroniza, e nada acusa isso.

## 3. Índice de `updated_at`

```python
__table_args__ = (Index("ix_minha_tabela_user_updated", "user_id", "updated_at"),)
```

É o índice que o `pull` usa. Sem ele a sincronização varre a tabela inteira a
cada chamada — e o Neon cobra computação por CU-hour.

## 4. Migração

```bash
cd api && alembic revision --autogenerate -m "adiciona minha_tabela"
```

**Leia o arquivo gerado antes de aplicar.** O autogenerate erra com frequência
em índice parcial e em alteração de tipo.

Depois teste a reversibilidade de verdade:

```bash
alembic upgrade head && alembic downgrade -1 && alembic upgrade head
```

## 5. Espelhar no SQLite

Em `mobile/src/db/schema.ts`, acrescente **uma nova entrada ao final do array
`MIGRATIONS`** — nunca edite uma migração já publicada. Um aparelho que já
rodou a versão anterior não roda de novo, então a correção não chega nele.

Os tipos mudam: `TEXT` para timestamps ISO-8601, `INTEGER` para booleano,
`REAL` para decimal.

Acrescente também a tabela em `SYNCABLE_TABLES`, na **mesma ordem** do
`SYNCABLE_MODELS` do servidor.

## 6. Schema Pydantic

Em `api/app/schemas/sync.py`, se a tabela tiver validação própria. A validação
de nome de tabela já é feita contra `SYNCABLE_MODELS`, então o passo 2 cobre o
básico.

## 7. Testes

Em `api/tests/sync/`, cubra no mínimo:

- Registro criado offline preserva o `id` gerado no cliente
- Exclusão lógica propaga no `pull` e **não ressuscita** no `pull` seguinte
- Conflito: em empate de `updated_at`, o celular vence
- O registro de outro usuário é rejeitado

## Antes de considerar pronto

```bash
cd api && pytest && ruff check app/ tests/ && mypy app/
cd ../mobile && npm run typecheck
```

## Erros comuns

**Esquecer o passo 2.** O mais frequente. Tudo parece funcionar: a tabela
existe, a API responde, o app grava. Só que o dado nunca atravessa.

**Ordem diferente entre servidor e app.** Causa violação de chave estrangeira
só quando o lote tem as duas tabelas — ou seja, de forma intermitente.

**Editar uma migração antiga do SQLite** em vez de acrescentar outra.

**Usar `DELETE` em vez de `deleted_at`.** O outro lado nunca fica sabendo.
