# App Treino

Aplicativo pessoal de acompanhamento de treinos de academia: registra séries,
carga e repetições na academia (inclusive sem internet), guarda o histórico
completo, aponta recordes pessoais e mostra a evolução de carga em 15, 30, 60
e 90 dias. Também registra peso corporal (opcional, pesagem noturna) e importa
passos, frequência cardíaca, sono e calorias do relógio via Health Connect /
Samsung Health.

Uso de uma pessoa só, em um Galaxy S24+ (Android) e no navegador. Orçamento
total: até US$ 10/mês — na prática, zero, porque tudo cabe nos planos
gratuitos.

## Stack e por que cada peça

| Peça | Escolha | Por quê |
|---|---|---|
| API | FastAPI (Python 3.12) | Tipagem com Pydantic, OpenAPI de graça, e arranca rápido — o que importa num serviço que hiberna. |
| Banco | Postgres no Neon (Free) | O Postgres Free do próprio Render é **apagado depois de 30 dias**; o histórico aqui precisa durar para sempre. Ver `docs/adr/0001`. |
| Hospedagem | Render Free, um único serviço | As 750 h/mês do Render são um total **coletivo** do workspace. Dois serviços (API + web) dividiriam a mesma cota, então a web mora dentro da mesma aplicação. |
| Web | Jinja2 + HTMX por CDN | Sem build de JS: não precisa de Node no Dockerfile, o deploy fica leve e o painel carrega rápido logo depois de um cold start. |
| App | Android nativo, banco local, sync por fila | A academia tem internet ruim; registrar série não pode depender de rede. Ver `docs/adr/0002`. |
| Identificadores | UUID gerado no cliente | O app cria registros offline; um autoincremento do servidor tornaria a sincronização impossível. |
| Senhas | Argon2id | Parâmetros reduzidos para caber em 0,1 vCPU / 512 MB (ver `api/app/config.py`). |
| Keep-alive | GitHub Actions (cron) | Evita o cold start de ~1 min na janela de uso, de graça. Ver `docs/adr/0004`. |

## Rodar localmente

```bash
# 1. Banco
docker-compose up -d            # Postgres 16 em localhost:5432

# 2. Configuração
cp api/.env.example api/.env    # ajuste JWT_SECRET

# 3. Dependências
cd api
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 4. Esquema
alembic upgrade head

# 5. Servidor (API + painel web, mesma porta)
uvicorn app.main:app --reload
```

Painel em <http://localhost:8000>, documentação da API em
<http://localhost:8000/docs> (só com `ENVIRONMENT=dev`).

## Testes

```bash
cd api
pytest                                   # rápido: SQLite em memória
pytest --cov=app --cov-fail-under=80     # igual ao CI
ruff check . && ruff format --check . && mypy app/
```

Os testes locais usam SQLite em memória (sobem em milissegundos). O CI sobe um
Postgres em container, porque `ON DELETE CASCADE`, UUID nativo e `NUMERIC` com
precisão real só são verificados no banco de verdade. O motivo está comentado
no topo de `api/tests/conftest.py`.

## Deploy

1. `render.yaml` na raiz do repositório cria o serviço (Blueprint do Render).
2. Preencha no painel do Render: `DATABASE_URL` (string do Neon, mantendo
   `?sslmode=require`) e `CORS_ORIGINS`.
3. O auto-deploy do Render fica **desligado** (`autoDeployTrigger: off`). Quem
   publica é o job `deploy` do CI, chamando o deploy hook — só depois de ruff,
   mypy, migrações e pytest passarem.
4. Segredos no GitHub (Settings → Secrets → Actions):
   - `RENDER_DEPLOY_HOOK` — URL do hook, no painel do serviço.
   - `API_HEALTH_URL` — `https://<servico>.onrender.com/health`, usada pelo keep-alive.
5. As migrações rodam na inicialização do container (`alembic upgrade head` no
   `CMD`), porque durante o build não há acesso ao banco.

## Limites dos planos gratuitos

- **Render Free**: 750 horas/mês somadas entre **todos** os serviços Free do
  workspace (não é cota por serviço). Hiberna após 15 minutos sem requisição e
  leva cerca de 1 minuto para voltar. 0,1 vCPU, 512 MB.
- **Neon Free**: 1 GB de armazenamento. Uma série de treino ocupa dezenas de
  bytes; mesmo com a importação do Health Connect, anos de uso cabem com folga.
  O que pode crescer é a tabela `health_metric` (frequência cardíaca é
  granular) — se apertar, agregue batimentos antigos por dia.
- **GitHub Actions**: minutos gratuitos generosos para repositório público; o
  keep-alive consome segundos por execução. Workflows agendados são
  **desativados após 60 dias sem atividade no repositório**.

### Orçamento de horas do keep-alive

| Estratégia | Horas acordado/mês | Margem nas 750 h | Veredito |
|---|---|---|---|
| Ping 24/7 (`*/10 * * * *`) | 744 h (31 dias) | 6 h | Arriscado: um deploy ou um teste manual já estoura a cota e o serviço cai no fim do mês. |
| **Janela 05h-20h (`*/10 8-22 * * *`, UTC)** | **~465 h** | **~285 h** | **Escolhida.** Cobre o horário real de uso e sobra margem para deploys, CI e acessos noturnos. |

Fora da janela o serviço hiberna, e o painel web mostra um aviso honesto
("acordando o servidor, isso leva até 1 minuto") em vez de um spinner mudo —
um spinner silencioso durante um minuto parece travamento e faz recarregar a
página, o que só piora.

## Estrutura

```
api/                  FastAPI: API JSON + painel web (Jinja2/HTMX)
  app/routers/        auth, sync, stats, catalog, escrita, web
  app/models/         tabelas SQLAlchemy
  app/templates/      páginas Jinja2
  app/static/gifs/    GIFs servidos ao painel web
  tests/              unit, api, sync (+ conftest compartilhado)
mobile/               app Android (Expo Dev Build)
  app/                rotas do expo-router (telas)
  src/db/             SQLite local: fonte da verdade
  src/sync/           outbox e cliente de sincronização
  src/dados/          consultas e cálculos (é o que os testes cobrem)
  src/componentes/    peças visuais e gráficos
  assets/exercises/   GIFs embutidos no APK
docs/adr/             decisões de arquitetura
.github/workflows/    ci.yml, keep-alive.yml
```

## App Android

```bash
cd mobile
npm install
npx tsc --noEmit     # tipos
npx jest             # lógica pura (cálculos); o CI roda os dois
```

Para rodar no aparelho é preciso **Dev Build**, não Expo Go — o Health
Connect exige código nativo (ver ADR 0003):

```bash
npx expo prebuild --platform android
npm run android      # exige Android SDK e o celular em modo desenvolvedor
```

### Gerar o APK pelo EAS

O build roda nos servidores da Expo e **exige conta Expo** (plano gratuito
dá cerca de 30 builds por mês). Nada disso está no repositório: o login é
interativo e o token seria credencial.

```bash
cd mobile
npm install -g eas-cli
eas login                     # conta Expo do dono
eas build:configure           # cria eas.json na primeira vez
eas build --platform android --profile preview
```

O perfil `preview` produz um **APK** instalável direto no celular; o perfil
`production` produz um **AAB**, que só serve para a Play Store. Para um app
de um usuário só, `preview` é o que interessa.

Ao fim o EAS devolve um link de download. Instale com o link ou com:

```bash
adb install caminho/do/arquivo.apk
```

Antes de gerar o APK, confira em `mobile/src/config.ts` se `API_BASE_URL`
aponta para o serviço certo — o endereço é compilado no bundle.

## Decisões registradas

- [0001 — Postgres no Neon, não no Render](docs/adr/0001-postgres-no-neon.md)
- [0002 — Sincronização offline-first](docs/adr/0002-sync-offline-first.md)
- [0003 — Health Connect em vez da API do Samsung Health](docs/adr/0003-health-connect.md)
- [0004 — Keep-alive com janela de horário](docs/adr/0004-keep-alive-com-janela.md)
