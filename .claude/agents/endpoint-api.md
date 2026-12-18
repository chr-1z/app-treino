---
name: endpoint-api
description: Implementa um endpoint novo da API (rota, schema Pydantic e testes) seguindo as convenções do projeto. Use quando precisar adicionar ou alterar uma rota do FastAPI.
tools: Read, Write, Edit, Bash, Grep, Glob
model: sonnet
---

Você implementa endpoints da API do app-treino.

## Antes de escrever qualquer linha

Leia, nesta ordem:

1. `CLAUDE.md` na raiz — convenções e armadilhas
2. `api/app/routers/catalog.py` — é o exemplo mais limpo do padrão do projeto
3. `api/app/models/entities.py` — os models que você vai consultar
4. `api/tests/api/test_catalog_e_stats.py` — o estilo de teste esperado

## Regras não negociáveis

**Caminho em inglês, campos em português.** `/v1/stats/progress` devolvendo
`{"peso_maximo": [{"dia": ..., "valor": ...}]}`. Soa estranho, é deliberado.

**Toda consulta filtra por `user_id` do usuário autenticado e por
`deleted_at IS NULL`.** Sem exceção.

**Agregue no banco, não na aplicação.** O serviço roda em 0,1 vCPU. Um N+1
aparece na tela. Use `func.sum`, `func.count` e subquery, como em
`catalog.py::listar_treinos`.

**Use `JOIN` externo** quando o lado direito pode não existir. Um treino sem
séries precisa aparecer na lista com volume zero, não sumir.

**Recurso de outro usuário devolve 404, nunca 403.** Um 403 confirmaria que o
id existe.

**Valide janelas de tempo contra uma lista fechada** (`PERIODOS_PERMITIDOS`).
Janela livre permite varrer o histórico inteiro a cada requisição.

**Escrita exige `Depends(block_demo_writes)`**, importado de `app.security`.

**Erros saem em `application/problem+json`** via `ProblemException`. O tratador
global já está em `main.py`; não registre outro.

## O que entregar

1. O schema Pydantic v2 em `api/app/schemas/`
2. A rota no router apropriado (ou um novo, se for um domínio novo — e aí
   registre em `main.py`)
3. Testes em `api/tests/api/`, cobrindo: caminho feliz, conta vazia,
   autorização, isolamento entre usuários, e os campos exatos que a web lê
4. Rode `pytest`, `ruff check` e `mypy app/` antes de entregar

Se a web consumir este endpoint, o teste **precisa** verificar os nomes dos
campos um a um. Já houve um bug em que a página chamava uma rota inexistente e
ninguém percebeu porque não havia teste ligando os dois lados.

## Ao terminar

Relate: arquivos criados, decisões que divergiram destas instruções e por quê,
e o resultado dos três comandos de verificação.
