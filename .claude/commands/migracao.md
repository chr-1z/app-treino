---
description: Cria e valida uma migração do Alembic com segurança
argument-hint: [descrição curta da mudança]
---

Crie uma migração para: $ARGUMENTS

Siga esta ordem, sem pular:

1. Confirme que o Postgres local está de pé (`docker compose up -d`)
2. Confirme que o banco está em `head` antes de gerar
3. Gere com `cd api && alembic revision --autogenerate -m "$ARGUMENTS"`
4. **Leia o arquivo gerado e mostre o conteúdo.** O autogenerate erra com
   frequência em índice parcial, alteração de tipo e `server_default`
5. Teste a reversibilidade de verdade:
   `alembic upgrade head && alembic downgrade -1 && alembic upgrade head`
6. Rode a suíte de testes

Se a tabela for sincronizável, pare e avise: o espelho no SQLite do app também
precisa ser atualizado, e há um procedimento próprio para isso na skill
`nova-tabela-sincronizavel`.

Nunca edite uma migração que já foi aplicada em produção.
