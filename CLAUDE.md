# app-treino

App pessoal de acompanhamento de treinos de musculação. **Um único usuário** (o
dono do projeto), rodando inteiramente em planos gratuitos.

Três superfícies:

- **API + painel web** — FastAPI servindo JSON e páginas Jinja2/HTMX no mesmo serviço
- **App Android** — React Native offline-first, SQLite como fonte da verdade
- **Conta demo** — somente leitura, para demonstrar em entrevista

## Leia antes de mexer

| Documento | O que tem |
|---|---|
| `README.md` | Como rodar, testar e publicar; limites dos planos gratuitos |
| `docs/adr/` | As 4 decisões estruturais, com contexto e consequências |

## Restrições que moldam quase toda decisão

Não são preferências de estilo. São o motivo de várias escolhas parecerem
estranhas fora de contexto.

1. **Render Free hiberna** após 15 min sem tráfego e leva ~1 min para voltar.
   Nada na interface pode ficar bloqueado esperando a rede.
2. **750 horas/mês são um total coletivo** do workspace no Render. Por isso
   API e web vivem no **mesmo serviço** — separar dividiria a cota ao meio.
3. **0,1 vCPU e 512 MB.** Consulta N+1 aparece na tela. Agregue no banco.
4. **Neon Free: 1 GB e 100 CU-hours.** Evite varredura de tabela inteira.
5. **O celular é a fonte da verdade.** O servidor é um ponto de sincronização,
   não o dono do dado.

## Convenções

**Idioma.** Código, comentários, mensagens de commit e nomes de teste em
**português**. O dono está voltando a estudar Python e tem pouca experiência com
testes automatizados: comentários explicam o **porquê** de uma decisão, não o
que a linha faz. Comentário que parafraseia o código é ruído.

**Nomes.** Caminhos de rota em **inglês** (`/v1/stats/progress`). Campos do
corpo das respostas em **português** (`peso_maximo`, `dia`, `valor`). Essa
divisão é deliberada e já causou um bug — veja as armadilhas abaixo.

**Toda tabela sincronizável** carrega `id` (UUID gerado no cliente),
`updated_at`, `deleted_at` e `sync_version`. Sem os quatro, a sincronização
não funciona. Para criar uma tabela nova, siga a skill
`.claude/skills/nova-tabela-sincronizavel/`.

**Exclusão é sempre lógica.** `DELETE` físico é invisível para o outro lado da
sincronização.

**Nunca commite `.env`.** Em produção os valores vão no painel do Render.

## Comandos

```bash
# Subir o Postgres local
docker compose up -d

# Migrações
cd api && alembic upgrade head

# Rodar
cd api && uvicorn app.main:app --reload

# Testes (portão do CI: 80%)
cd api && pytest --cov=app --cov-fail-under=80

# Qualidade (o CI roda os três)
cd api && ruff check app/ tests/ && ruff format --check app/ tests/ && mypy app/

# Popular a conta demo
cd api && python -c "from app.database import SessionLocal; from app.seed_demo import seed_demo; db=SessionLocal(); seed_demo(db); db.commit()"
```

Credenciais da demo: `demo@apptreino.dev` / `demo1234`.

## Estado atual

**Funcionando:**

- API completa: auth (3 perfis), sincronização, estatísticas, catálogo
- Escrita pela web: `routers/escrita.py` — POST/PATCH/DELETE de exercício,
  treino e série, com PR recalculado a cada mudança
- Painel web: 6 páginas; cadastro de exercícios e lançamento de séries em
  `/exercicios` e `/treinos/{id}`
- 144 testes passando, 96% de cobertura; mypy e ruff limpos
- Conta demo semeada: 65 treinos, 616 séries, 64 PRs, 157 pesagens

**Pendente, em ordem de impacto:**

1. **App mobile sem nenhuma tela.** Existem SQLite, outbox, cliente de sync e
   módulo do Health Connect. Falta toda a interface.
2. **Produção no ar:** https://app-treino-api-xtc3.onrender.com (Render,
   região virginia; Neon em AWS us-east-1). Contas do dono e da demo criadas na
   subida por `app/bootstrap.py`. Segredos do GitHub: `API_HEALTH_URL` (feito)
   e `RENDER_DEPLOY_HOOK` (o dono cola; é credencial).
3. A rede do ambiente do Claude bloqueia `*.onrender.com`: verificar o
   serviço pelo navegador, não com curl.
4. **GIFs dos exercícios** não existem. Vão em `mobile/assets/exercises/` e
   `api/app/static/gifs/`.
5. Página para registrar **peso corporal** pela web ainda não existe.

## Armadilhas já descobertas

Cada uma destas custou tempo. Não repita.

**Texto do usuário no `innerHTML`.** Com a escrita pela web, nome de exercício
é texto livre. Todo dado da API inserido em HTML passa por `Treino.esc()`
(definido em `base.html`). Sem isso é XSS na página que guarda o token.

**Domínio `.local` em e-mail.** `EmailStr` do Pydantic recusa domínios de uso
especial. A conta demo usava `@app-treino.local` e **jamais conseguiria logar**.
Use `@apptreino.dev`.

**Divergência entre web e API.** As duas camadas foram escritas em paralelo e os
nomes das rotas divergiram — a página de evolução chamava `/stats/evolucao`
enquanto a API expunha `/v1/stats/progress`. O prefixo `/v1` agora é acrescentado
num lugar só, no helper `api()` do `base.html`. Ao mudar rota ou nome de campo,
rode `tests/api/test_catalog_e_stats.py`: ele existe para travar esse contrato.

**`ProblemException` precisa do tratador global.** Ele está registrado em
`main.py`. Sem ele, o bloqueio de escrita da conta demo vira **500** em vez do
403 explicativo, em qualquer router que não seja o de auth.

**Prefixo do driver no Neon.** A connection string vem como `postgresql://`.
Troque para **`postgresql+psycopg://`** e mantenha o `?sslmode=require`. Sem
isso o SQLAlchemy procura o psycopg2, que não está instalado.

**Região do Render é permanente.** Não dá para mudar depois: só criando outro
serviço e migrando. Ela precisa casar com a região do Neon — API e banco em
continentes diferentes somam ~120 ms **por consulta**. O Render não tem região
na América do Sul.

**Expo Dev Build, não Expo Go.** O Health Connect exige código nativo. Migrar
depois custa caro.

**Health Connect não tem tempo real.** Leitura em primeiro plano, ou permissão
extra para segundo plano, com período mínimo de 15 minutos. O desenho assume
"quase tempo real": instantâneo ao abrir o app, mais varredura periódica.

**B008 está desligado no ruff.** A regra proíbe chamada de função em valor padrão
de parâmetro, que é exatamente o idioma do FastAPI (`Depends(...)`).

**Aquecimento não conta para PR**, mas conta para o volume do treino. São
perguntas diferentes.

**Em empate de `updated_at`, o celular vence.** É onde o treino é registrado na
hora, com mais contexto. A comparação é estritamente maior.

## Testes

Rodam contra **SQLite em memória** localmente e **Postgres em container** no CI.
A diferença importa: tipo `NUMERIC`, fuso de `DateTime`, `CASCADE` e `ON CONFLICT`
só são validados de verdade no Postgres.

Ordem didática dos arquivos, pensada para quem está aprendendo a testar:

1. `tests/unit/` — funções puras, sem banco. Comece por aqui.
2. `tests/api/` — endpoints, autorização e contrato com a web.
3. `tests/sync/` — os cenários que realmente protegem o sistema.

Ao escrever teste novo, abra o arquivo com um comentário dizendo **o que aquele
grupo protege**. Não descreva o mecanismo.
