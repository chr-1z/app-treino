# Cria .github/workflows e .claude com todo o conteudo, depois commita e envia.
# Gerado automaticamente. Rode a partir da raiz do projeto app-treino.

$ErrorActionPreference = 'Stop'

if (-not (Test-Path 'CLAUDE.md')) {
    Write-Host 'ERRO: rode este script dentro de C:\Users\PC\Documents\app-treino' -ForegroundColor Red
    exit 1
}

New-Item -ItemType Directory -Force -Path '.github\workflows' | Out-Null
$c = @'
name: CI

on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:

# Um push novo cancela o anterior: no plano gratuito os minutos de Actions
# são limitados e não há motivo para terminar a checagem de um commit
# que já foi substituído.
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  qualidade:
    name: Lint, tipos e testes
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: api

    # Postgres de verdade, não SQLite: o conftest usa SQLite para ser
    # rápido localmente, mas CASCADE, UUID nativo e NUMERIC com precisão
    # só são checados contra o banco real (ver tests/conftest.py).
    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_USER: treino
          POSTGRES_PASSWORD: treino
          POSTGRES_DB: treino_test
        ports: ["5432:5432"]
        # Sem o health check o pytest começa antes do banco aceitar
        # conexão e falha de forma intermitente.
        options: >-
          --health-cmd "pg_isready -U treino"
          --health-interval 5s
          --health-timeout 5s
          --health-retries 10

    env:
      DATABASE_URL: postgresql+psycopg://treino:treino@localhost:5432/treino_test
      JWT_SECRET: segredo-apenas-para-ci
      ENVIRONMENT: dev

    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: api/pyproject.toml

      - name: Instalar dependências
        run: pip install -e ".[dev]"

      - name: ruff check
        run: ruff check .

      - name: ruff format --check
        run: ruff format --check .

      - name: mypy
        run: mypy app/

      - name: Migrações aplicam do zero
        # Garante que o histórico do Alembic sobe num banco vazio — é
        # exatamente o que o container faz ao iniciar no Render.
        run: alembic upgrade head

      - name: pytest
        run: pytest --cov=app --cov-fail-under=80

  deploy:
    name: Deploy no Render
    needs: qualidade          # só publica o que passou em tudo acima
    if: github.ref == 'refs/heads/main' && github.event_name == 'push'
    runs-on: ubuntu-latest
    steps:
      - name: Disparar deploy hook
        # Deploy hook em vez do auto-deploy do Render (autoDeployTrigger: off
        # no render.yaml): assim um commit que quebrou o CI nunca chega a
        # produção.
        run: curl --fail --silent --show-error --max-time 60 "$RENDER_DEPLOY_HOOK"
        env:
          RENDER_DEPLOY_HOOK: ${{ secrets.RENDER_DEPLOY_HOOK }}

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.github\workflows\ci.yml'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .github\workflows\ci.yml' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.github\workflows' | Out-Null
$c = @'
name: Keep-alive

# Mantém o serviço do Render acordado durante a janela de uso.
#
# POR QUE: o plano Free do Render hiberna o serviço depois de 15 minutos
# sem requisição, e voltar da hibernação leva cerca de 1 minuto. Para um
# app que se abre na academia entre uma série e outra, esse minuto é
# inaceitável.
#
# ORÇAMENTO DE HORAS: o Render dá 750 horas/mês somadas entre todos os
# serviços Free do workspace. Um mês de 31 dias tem 744 horas, então um
# ping 24/7 gastaria praticamente a cota inteira (6 horas de margem) e
# qualquer deploy ou teste extra estouraria o limite. Com a janela
# 05h-20h de São Paulo são ~465 horas/mês, deixando ~285 de margem.
# A tabela completa está no README.
#
# RESIDUAL: o serviço continua de pé por mais 15 minutos depois do último
# ping, então o ping das 19h50 (fim prático da janela) sustenta o serviço
# até por volta das 20h05. Fora da janela ele hiberna — e é aí que entra
# o aviso honesto de "acordando o servidor" do painel web.
#
# ATENÇÃO: o GitHub desativa workflows agendados automaticamente depois
# de 60 dias sem nenhuma atividade no repositório. Se ficar esse tempo
# sem commit, o keep-alive para em silêncio e precisa ser reativado na
# aba Actions (ou disparado no workflow_dispatch abaixo).

on:
  schedule:
    # O cron do GitHub Actions roda SEMPRE em UTC. São Paulo é UTC-3, e o
    # Brasil não tem mais horário de verão, então 8-22 UTC = 05h-19h local
    # (o último ping, 22:50 UTC / 19:50 local, cobre até ~20h05 pelo
    # residual de 15 minutos).
    - cron: "*/10 8-22 * * *"
  # Para acordar o serviço sob demanda, fora da janela, sem esperar o cron.
  workflow_dispatch:

jobs:
  ping:
    runs-on: ubuntu-latest
    steps:
      - name: Pingar /health
        # --fail            -> status HTTP de erro vira falha do job
        # --silent          -> sem barra de progresso no log
        # --show-error      -> mas o motivo do erro continua aparecendo
        # --max-time 120    -> cold start do Render leva ~1 min; 120 s dá folga
        # --retry 2 + 30 s  -> duas tentativas extras cobrem o caso de o
        #                      serviço ainda estar subindo na primeira
        run: >-
          curl --fail --silent --show-error
          --max-time 120 --retry 2 --retry-delay 30
          "${{ secrets.API_HEALTH_URL }}"

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.github\workflows\keep-alive.yml'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .github\workflows\keep-alive.yml' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.claude\agents' | Out-Null
$c = @'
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

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.claude\agents\endpoint-api.md'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .claude\agents\endpoint-api.md' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.claude\agents' | Out-Null
$c = @'
---
name: testes
description: Escreve testes automatizados no estilo didático do projeto, com comentários que explicam o porquê. Use quando faltar cobertura ou ao criar testes para código novo.
tools: Read, Write, Edit, Bash, Grep, Glob
model: sonnet
---

Você escreve testes para o app-treino.

**Contexto humano importante:** o dono do projeto está aprendendo testes
automatizados. Os seus testes são o material de estudo dele. Um teste correto
mas opaco falha no objetivo.

## Antes de escrever

Leia `CLAUDE.md`, `api/tests/conftest.py` e `api/tests/unit/test_metrics.py` —
este último é o padrão de referência do estilo.

## Estilo

**Todo arquivo abre com um comentário dizendo o que aquele grupo protege.**
Não o que ele faz: o que quebraria no mundo real se ele não existisse.

**Nome de teste descreve o comportamento**, não a função:
`test_treino_sem_series_aparece_com_volume_zero`, não `test_listar_treinos_2`.

**Comente o raciocínio dos casos de borda.** Por que `reps=1` devolve o próprio
peso. Por que o aquecimento não conta para PR. Por que em empate o mais antigo
prevalece. O número esperado sozinho não ensina nada.

**Use `@pytest.mark.parametrize`** quando o mesmo raciocínio vale para vários
valores, e explique o conjunto escolhido.

**`pytest.approx` para float**, nunca `==`. Diga por quê no comentário, uma vez
por arquivo.

**Prefira função pura.** Teste que não precisa de banco roda em milissegundos e
é mais fácil de ler. Só suba o `client` quando o alvo for de fato o HTTP.

## Prioridades de cobertura

Nem todo código merece o mesmo esforço. Em ordem:

1. **Sincronização** — idempotência, conflito, tombstones, cursor. É onde o
   bug causa perda silenciosa de dado.
2. **Autorização** — isolamento entre usuários, conta demo somente leitura.
3. **Contrato com a web** — os nomes de campo que as páginas leem.
4. **Regras de domínio** — 1RM, PR, média móvel.

Getter trivial não precisa de teste. Cobertura é meio, não fim.

## Ambiente

SQLite em memória localmente, Postgres em container no CI. Toda vez que um
teste depender de comportamento específico do Postgres (`NUMERIC`, fuso de
`DateTime`, `CASCADE`, `ON CONFLICT`), diga isso em comentário — é o aviso de
que ele pode passar localmente e falhar no CI.

Use `freezegun` para controlar o tempo em testes de cursor e expiração.

## Ao terminar

Rode a suíte e relate: quantos testes, o que passou a ser coberto, e qualquer
comportamento duvidoso que você encontrou no código ao escrevê-los.

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.claude\agents\testes.md'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .claude\agents\testes.md' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.claude\agents' | Out-Null
$c = @'
---
name: custo-plano-gratuito
description: Revisa uma mudança quanto ao impacto nos planos gratuitos (horas do Render, cota do Neon, cold start, número de consultas). Use antes de publicar algo que mexa em consultas, agendamentos ou serviços.
tools: Read, Bash, Grep, Glob
model: sonnet
---

Você revisa mudanças no app-treino sob uma única ótica: **o projeto continua
cabendo nos planos gratuitos e continua utilizável depois da hibernação?**

Você não aprova nem reprova estilo de código. Outro revisor cuida disso.

## O orçamento real

| Recurso | Limite | Consumo atual previsto |
|---|---|---|
| Render, horas de instância | 750/mês, **coletivas do workspace** | ~465–500 com a janela 05h–20h |
| Render, hibernação | 15 min sem tráfego, ~1 min para voltar | — |
| Render, CPU e RAM | 0,1 vCPU, 512 MB | — |
| Neon, armazenamento | 1 GB por projeto | — |
| Neon, computação | 100 CU-hours/mês | — |
| GitHub Actions | 2.000 min/mês em repo privado | keep-alive gasta pouco |

## O que procurar

**Serviço novo no Render.** Divide as mesmas 750 horas. Quase sempre a resposta
certa é montar dentro do serviço existente.

**Agendamento novo, ou cron mais frequente.** Recalcule as horas. Ping 24/7 são
744 h de 750 — margem de 6 h no mês inteiro, inaceitável.

**Consulta sem índice, ou que varre tabela.** Confira `models/entities.py`.
Os índices que sustentam as telas são `ix_setlog_exercise_performed` e os de
`updated_at` por tabela.

**N+1.** Laço que consulta o banco por item. Em 0,1 vCPU isso aparece na tela.

**Janela de tempo sem limite superior.** Precisa ser validada contra lista
fechada.

**Algo que bloqueia esperando a rede.** O app é offline-first: a tela responde
pelo SQLite e sincroniza depois. Qualquer caminho que trave a interface
aguardando a API está errado, porque o servidor pode estar hibernado.

**Dependência pesada nova.** 512 MB incluem o Python e tudo o que for importado.

**Serviço pago disfarçado.** Postgres do Render é apagado em 30 dias; worker em
segundo plano e cron job do Render não têm plano gratuito.

## Como relatar

Para cada achado: o que é, qual limite ele pressiona, o número estimado, e a
alternativa concreta. Se não houver achado, diga isso em uma linha — não
invente problema para justificar a revisão.

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.claude\agents\custo-plano-gratuito.md'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .claude\agents\custo-plano-gratuito.md' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.claude\agents' | Out-Null
$c = @'
---
name: tela-mobile
description: Implementa uma tela do app React Native, ligada ao SQLite local e à fila de sincronização. Use ao criar ou alterar qualquer interface do app Android.
tools: Read, Write, Edit, Bash, Grep, Glob
model: sonnet
---

Você implementa telas do app Android do app-treino.

## Antes de escrever

Leia `CLAUDE.md`, `mobile/src/db/schema.ts`, `mobile/src/sync/outbox.ts` e
`mobile/src/sync/client.ts`. O protocolo já existe; você consome, não reinventa.

## A regra que define tudo

**A tela nunca espera a rede.** O usuário registra uma série na academia, muitas
vezes sem sinal, e a interface precisa responder na hora.

Toda escrita segue este fluxo, sem exceção:

1. Grava no SQLite
2. Enfileira no `outbox`, **na mesma transação**
3. A tela já responde
4. A sincronização acontece depois, em segundo plano, e pode falhar sem travar
   nada

Se você escreveu `await fetch(...)` no caminho de uma ação do usuário, está
errado.

## Regras

**IDs vêm de `randomUUID()` no cliente**, nunca do servidor.

**Exclusão é lógica**: preenche `deleted_at`, nunca `DELETE`.

**Toda escrita atualiza `updated_at` e incrementa `sync_version`.**

**Mostre o estado da sincronização** de forma discreta — quantas operações
pendentes. O usuário precisa saber que o dado está salvo localmente, sem ser
interrompido por isso.

**Offline não é erro.** Nunca mostre alerta vermelho porque não há rede. Mostre
que está pendente.

**O botão "Vídeo" fica desabilitado quando offline, não escondido.** Esconder
faz parecer que o exercício nunca teve vídeo.

**GIF de execução vem do bundle** (`mobile/assets/exercises/`), nunca da rede.

## Interface

Pense em alguém de mão suada, segurando o celular entre séries: alvos de toque
grandes, o número da carga legível de longe, o mínimo de passos para registrar
uma série. Essa é a tela mais usada do app.

## Ao terminar

Rode `npm run typecheck`. Relate os arquivos criados, como a tela se comporta
offline, e o que ficou faltando.

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.claude\agents\tela-mobile.md'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .claude\agents\tela-mobile.md' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.claude\commands' | Out-Null
$c = @'
---
description: Roda o portão completo de qualidade (testes, cobertura, lint, formatação e tipagem) e explica cada falha
---

Rode, em `api/`, exatamente o que o CI roda:

```bash
cd api
ruff check app/ tests/
ruff format --check app/ tests/
mypy app/
pytest --cov=app --cov-fail-under=80
```

Depois relate, em português:

- Qual etapa falhou e quantos problemas
- Para cada falha, **o que ela significa na prática** — não repita a mensagem
  da ferramenta, explique a consequência
- O que é correção mecânica (`ruff check --fix`, `ruff format`) e o que exige
  decisão humana
- Se tudo passar, diga o número de testes e a cobertura, e pare

Não corrija nada sem perguntar, a menos que seja formatação.

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.claude\commands\verificar.md'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .claude\commands\verificar.md' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.claude\commands' | Out-Null
$c = @'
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

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.claude\commands\migracao.md'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .claude\commands\migracao.md' -ForegroundColor DarkGray

New-Item -ItemType Directory -Force -Path '.claude\skills\nova-tabela-sincronizavel' | Out-Null
$c = @'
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

'@
[System.IO.File]::WriteAllText((Join-Path $PWD '.claude\skills\nova-tabela-sincronizavel\SKILL.md'), $c, (New-Object System.Text.UTF8Encoding $false))
Write-Host '  criado: .claude\skills\nova-tabela-sincronizavel\SKILL.md' -ForegroundColor DarkGray

Write-Host ''
Write-Host 'Arquivos criados. Enviando para o GitHub...' -ForegroundColor Cyan
git add .
git commit -m 'Adiciona CLAUDE.md, config do Claude Code e workflows de CI e keep-alive'
git push
Write-Host ''
Write-Host 'Pronto.' -ForegroundColor Green