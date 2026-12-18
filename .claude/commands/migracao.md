---
description: Cria e valida uma migraÃ§Ã£o do Alembic com seguranÃ§a
argument-hint: [descriÃ§Ã£o curta da mudanÃ§a]
---

Crie uma migraÃ§Ã£o para: $ARGUMENTS

Siga esta ordem, sem pular:

1. Confirme que o Postgres local estÃ¡ de pÃ© (`docker compose up -d`)
2. Confirme que o banco estÃ¡ em `head` antes de gerar
3. Gere com `cd api && alembic revision --autogenerate -m "$ARGUMENTS"`
4. **Leia o arquivo gerado e mostre o conteÃºdo.** O autogenerate erra com
   frequÃªncia em Ã­ndice parcial, alteraÃ§Ã£o de tipo e `server_default`
5. Teste a reversibilidade de verdade:
   `alembic upgrade head && alembic downgrade -1 && alembic upgrade head`
6. Rode a suÃ­te de testes

Se a tabela for sincronizÃ¡vel, pare e avise: o espelho no SQLite do app tambÃ©m
precisa ser atualizado, e hÃ¡ um procedimento prÃ³prio para isso na skill
`nova-tabela-sincronizavel`.

Nunca edite uma migraÃ§Ã£o que jÃ¡ foi aplicada em produÃ§Ã£o.
