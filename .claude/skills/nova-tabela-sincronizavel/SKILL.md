---
name: nova-tabela-sincronizavel
description: Procedimento completo para adicionar uma tabela nova que sincroniza entre o app e a API. Use ao criar qualquer entidade que precise existir nos dois lados â€” esquecer um dos passos causa perda silenciosa de dados.
---

# Adicionar uma tabela sincronizÃ¡vel

Sete passos, em quatro arquivos distintos mais a migraÃ§Ã£o. Pular qualquer um
deles produz falha **silenciosa**: o dado some, ou ressuscita depois de
apagado, ou nunca chega ao outro lado â€” sem erro em lugar nenhum.

Por isso este procedimento existe como checklist e nÃ£o como memÃ³ria.

## 1. Model no servidor

Em `api/app/models/entities.py`, herde de `SyncMixin` e `Base`:

```python
class MinhaTabela(SyncMixin, Base):
    __tablename__ = "minha_tabela"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # ... campos prÃ³prios
```

`SyncMixin` traz `id`, `created_at`, `updated_at`, `deleted_at` e
`sync_version`. **NÃ£o redeclare nenhum deles.**

`user_id` Ã© obrigatÃ³rio mesmo com um Ãºnico usuÃ¡rio: a conta demo depende desse
isolamento.

## 2. Registrar no dicionÃ¡rio de sincronizaÃ§Ã£o

Ainda em `entities.py`, no fim:

```python
SYNCABLE_MODELS: dict[str, type] = {
    ...,
    "minha_tabela": MinhaTabela,
}
```

**A ordem importa.** O dicionÃ¡rio Ã© percorrido nessa sequÃªncia ao aplicar um
lote, e uma tabela que referencia outra precisa vir depois dela, senÃ£o a chave
estrangeira falha.

Sem este passo a tabela simplesmente nÃ£o sincroniza, e nada acusa isso.

## 3. Ãndice de `updated_at`

```python
__table_args__ = (Index("ix_minha_tabela_user_updated", "user_id", "updated_at"),)
```

Ã‰ o Ã­ndice que o `pull` usa. Sem ele a sincronizaÃ§Ã£o varre a tabela inteira a
cada chamada â€” e o Neon cobra computaÃ§Ã£o por CU-hour.

## 4. MigraÃ§Ã£o

```bash
cd api && alembic revision --autogenerate -m "adiciona minha_tabela"
```

**Leia o arquivo gerado antes de aplicar.** O autogenerate erra com frequÃªncia
em Ã­ndice parcial e em alteraÃ§Ã£o de tipo.

Depois teste a reversibilidade de verdade:

```bash
alembic upgrade head && alembic downgrade -1 && alembic upgrade head
```

## 5. Espelhar no SQLite

Em `mobile/src/db/schema.ts`, acrescente **uma nova entrada ao final do array
`MIGRATIONS`** â€” nunca edite uma migraÃ§Ã£o jÃ¡ publicada. Um aparelho que jÃ¡
rodou a versÃ£o anterior nÃ£o roda de novo, entÃ£o a correÃ§Ã£o nÃ£o chega nele.

Os tipos mudam: `TEXT` para timestamps ISO-8601, `INTEGER` para booleano,
`REAL` para decimal.

Acrescente tambÃ©m a tabela em `SYNCABLE_TABLES`, na **mesma ordem** do
`SYNCABLE_MODELS` do servidor.

## 6. Schema Pydantic

Em `api/app/schemas/sync.py`, se a tabela tiver validaÃ§Ã£o prÃ³pria. A validaÃ§Ã£o
de nome de tabela jÃ¡ Ã© feita contra `SYNCABLE_MODELS`, entÃ£o o passo 2 cobre o
bÃ¡sico.

## 7. Testes

Em `api/tests/sync/`, cubra no mÃ­nimo:

- Registro criado offline preserva o `id` gerado no cliente
- ExclusÃ£o lÃ³gica propaga no `pull` e **nÃ£o ressuscita** no `pull` seguinte
- Conflito: em empate de `updated_at`, o celular vence
- O registro de outro usuÃ¡rio Ã© rejeitado

## Antes de considerar pronto

```bash
cd api && pytest && ruff check app/ tests/ && mypy app/
cd ../mobile && npm run typecheck
```

## Erros comuns

**Esquecer o passo 2.** O mais frequente. Tudo parece funcionar: a tabela
existe, a API responde, o app grava. SÃ³ que o dado nunca atravessa.

**Ordem diferente entre servidor e app.** Causa violaÃ§Ã£o de chave estrangeira
sÃ³ quando o lote tem as duas tabelas â€” ou seja, de forma intermitente.

**Editar uma migraÃ§Ã£o antiga do SQLite** em vez de acrescentar outra.

**Usar `DELETE` em vez de `deleted_at`.** O outro lado nunca fica sabendo.
