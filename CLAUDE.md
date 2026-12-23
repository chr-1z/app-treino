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
  treino, série e **peso corporal**, com PR recalculado a cada mudança
- Painel web: 9 páginas, incluindo `/plano` (divisão de referência com os
  substitutos de cada slot), `/volume` (efetivo por grupo contra a faixa-alvo)
  e `/peso` (registro, gráfico com média móvel
  e exclusão), estados vazios, foco visível e layout de celular
- App mobile com **todas as telas**: login, lista e registro de treino,
  catálogo de exercícios, progresso (peso corporal, recordes e evolução de
  15/30/60/90 dias), **plano do dia com substitutos** e sincronização. Tudo
  grava primeiro no SQLite + outbox; o plano fica em cache e abre offline
- 266 testes na API (95% de cobertura) e 56 no mobile; `mypy`, `ruff` e
  `tsc --noEmit` limpos. O CI agora checa as duas superfícies
- Conta demo semeada: 65 treinos, 616 séries, 64 PRs, 157 pesagens
- Produção no ar: https://app-treino-api-xtc3.onrender.com (Render, região
  virginia; Neon em AWS us-east-1)

**Pendente, em ordem de impacto:**

1. **Nada do mobile foi executado em aparelho.** Os tipos e os cálculos estão
   verificados, mas nenhuma tela foi aberta: não há emulador no CI gratuito.
   O primeiro `npm run android` é o teste de verdade.
2. **Health Connect nunca rodou.** O módulo foi corrigido (ver armadilha
   abaixo), mas só um aparelho com Samsung Health confirma.
3. **APK não gerado**: o EAS exige login interativo. Passos no README.
4. **Substituição de exercício ainda não TROCA nada.** As 101 alternativas
   dos 39 slots aparecem na web e no app, e cada `slug` de slot é estável
   para a escolha se ancorar — mas não existe tabela de escolha nem botão
   que aplique. Foi decisão do dono: primeiro ver as opções, escolher
   depois. Para implementar, siga a skill `nova-tabela-sincronizavel`.
5. **Animações de execução: 18 padrões, desenhados por código.** Ficam em
   `mobile/assets/exercises/` e `api/app/static/gifs/`, geradas por
   `tools/animacoes/`. São ESQUEMA do padrão de movimento, não demonstração:
   o botão de vídeo continua sendo o caminho para ver a execução. GIF de
   demonstração da internet é material protegido e não entra. A chave é o
   padrão (`agachamento`), não o exercício, e o nome do exercício casa com
   ela por substring nos dois lados — ordem importa, teste trava.
6. `RENDER_DEPLOY_HOOK` ainda precisa ser colado nos segredos do GitHub
   (é credencial; o passo de deploy avisa e passa sem ele).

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

**`android.minSdkVersion` no `app.json` não existe.** O Expo ignora a chave
em silêncio, e o template fica com `minSdk 24`. O Health Connect exige 26, e
o build nativo morre no merge do manifesto — não no CI, que não compila
nativo. Quem define isso é o plugin `expo-build-properties`.

**`npm install` instala a versão errada de pacote do Expo.** Use
`npx expo install <pacote>`: ele resolve a versão compatível com o SDK. O
`expo-status-bar` entrou como `^58` num projeto SDK 52 e passou por `tsc` e
por `jest` sem reclamar; só o build nativo acusou.

**Kotlin 1.9.24 x Compose Compiler 1.5.15.** O `expo-modules-core` usa o
Compose Compiler 1.5.15, que exige Kotlin 1.9.25; o plugin do React Native
traz 1.9.24. O `ext.kotlinVersion` do `build.gradle` sozinho não resolve: sem
versão no `classpath('org.jetbrains.kotlin:kotlin-gradle-plugin')`, quem vence
é a do React Native. Quem conserta é `kotlinVersion` no
`expo-build-properties` — ele reescreve justamente essa linha.

**Dependência transitiva do `expo-router` resolve para versão errada.** O
`react-native-screens` não estava declarado no `package.json` e entrava de
carona, resolvendo para a 4.31 — nova demais para o React Native 0.76. O
bundle morre em `Unknown prop type for "onAppear"`. O `expo-router@4.0.22`
também usa `query-string` sem declarar. Os dois estão declarados agora.

**Verifique o bundle, não só o `tsc`.** Nada disso aparece em `tsc` nem em
`jest`: são erros de resolução e de versão nativa, que só o Metro acusa.
`npx expo export --platform android` empacota o app inteiro em segundos e
pega tudo de uma vez — rode antes de empacotar um APK.

**Expo Dev Build, não Expo Go.** O Health Connect exige código nativo. Migrar
depois custa caro.

**Health Connect não tem tempo real.** Leitura em primeiro plano, ou permissão
extra para segundo plano, com período mínimo de 15 minutos. O desenho assume
"quase tempo real": instantâneo ao abrir o app, mais varredura periódica.

**B008 está desligado no ruff.** A regra proíbe chamada de função em valor padrão
de parâmetro, que é exatamente o idioma do FastAPI (`Depends(...)`).

**A API de mudanças do Health Connect não é `changes`.** O módulo lia
`resposta.changes` e `mudanca.changeType`, que não existem na biblioteca: o
certo é `upsertionChanges`, `deletionChanges` e `changesTokenExpired`. Como
estava, nenhuma métrica incremental jamais entraria — e sem erro nenhum.
Token expirado vem como campo da resposta, não como exceção.

**Nome de campo da API no JavaScript.** A mesma divergência web/API de novo:
o Resumo lia `valor` e `data` em `prs_recentes`, mas a API devolve `value` e
`achieved_at`. Todo recorde aparecia como "Exercício: ()" — sem erro no
console, sem 404, sem nada. Ao consumir um endpoint novo pela web, confira o
schema em `app/routers/` e trave com teste em `tests/api/test_web.py`.

**O servidor devolve `user_id`; o SQLite do app não tem essa coluna.** O
`pull` montava o INSERT a partir das chaves do JSON e estourava com "table
exercise has no column named user_id", derrubando a transação do lote: nada
vindo do servidor jamais chegava ao aparelho. O cliente filtra as colunas
pelo `PRAGMA table_info` da tabela local.

**A `Idempotency-Key` identifica o LOTE, não a primeira operação.** Usar
`lote[0].idempotency_key` parece equivalente e não é: depois de um envio cuja
resposta se perdeu, a fila ganha operações novas, o lote seguinte começa na
mesma entrada e repete a chave. O servidor reconhece, devolve a resposta
antiga sem aplicar nada, e o app apaga da fila o que nunca chegou. A chave
vem do conjunto de operações — ver `chaveDoLote` e seus testes.

**O access token dura 15 minutos; a sincronização roda a cada 30.** Sem usar
o refresh token, a SEGUNDA sincronização do dia já vai vencida e leva 401. O
refresh era guardado no login e nunca lido. O servidor ROTACIONA: o refresh
apresentado morre, então o novo precisa ser guardado.

**Cold start do Render aparece como 502, não só como demora.** O container
subindo responde 502/503/504 em meio segundo. Tratar só o timeout fazia a
tela de login dizer "Falha no login (HTTP 502)", como se fosse senha errada.

**O cron do GitHub Actions é melhor esforço: ele descarta execuções.** Em
18/12/2026 o keep-alive de 10 em 10 minutos rodou UMA vez em vez de ~60. O
serviço ficou três horas sem tráfego, hibernou e **travou no cold start**:
502 por três horas, sem um log sequer, e o `Restart service` não resolveu —
só um `Deploy latest commit`. Por isso existe `app/keep_alive.py`, que mantém
o serviço de pé por dentro. Os dois são necessários: o GitHub ACORDA o que
está hibernado, coisa que um serviço hibernado não pode fazer por si.

**A janela do keep-alive existe nos DOIS lugares e tem que ser a mesma.**
`.github/workflows/keep-alive.yml` e `app/keep_alive.py`: 05h00–19h50 de São
Paulo. Ampliar para 24/7 gastaria 744 das 750 horas coletivas do Render e
derrubaria a produção antes do fim do mês. `tests/unit/test_keep_alive.py`
trava a janela.

**`<circle>` sem `fill` é PRETO, não a cor do texto.** O SVG não herda
`color` para preenchimento. Os pontos de pesagem crua — que existem para
provar que a média móvel não escondeu dado — eram pretos sobre fundo quase
preto e simplesmente não apareciam. Regra em `app.css`: `.grafico circle {
fill: currentColor }`.

**`viewBox` fixo escala o TEXTO junto com o desenho.** Com
`viewBox="0 0 640 …"` e `width:100%`, o mesmo rótulo de eixo saía a 25px no
desktop e a 11px no celular — maior que a métrica num caso, ilegível no
outro. Os dois gráficos agora montam o `viewBox` na largura real medida do
elemento, e o texto fica em 19px nas duas larguras.

**Eixo por índice mente sobre o tempo.** A evolução espaçava os pontos pela
posição no array: dois treinos com 2 dias de intervalo ficavam à mesma
distância de dois com 15. Escale pela data. (A página de peso não sofre: a
série vem dia a dia e completa, com as mesmas datas nos dois arrays.)

**`overflow-x: auto` numa tabela esconde a coluna de AÇÃO.** No celular o
link "abrir" começava depois da borda visível: existia só arrastando de
lado, e ninguém descobre uma ação fora da tela. Abaixo de 640px a linha
vira bloco em grade. Como o `thead` some junto, as células de dado levam
`data-rotulo` — senão "11" e "4.307,5" ficam sem dizer o que são.

**A chave canônica do grupo não serve de rótulo.** `normalizar()` tira
acento de propósito, para "Bíceps", "biceps" e "BICEPS" caírem no mesmo
balde. Essa chave vazava para a tela e o painel em português mostrava
"Triceps", "Gluteo", "Antebraco". Rótulo é campo próprio (`grupo_rotulo`).

**Casamento por substring no mapa de secundários exige ORDEM.** Já errou
duas vezes. "Flexão de punho" casava com `flexao`, que existe para flexão de
BRAÇO: o plano mostrava tríceps 17 quando eram 14,5. "Panturrilha no leg
press" casava com `leg press` e ganhava glúteo: 14,0 em vez de 12,5, o que
encostava o glúteo no teto da faixa (10–14) e fazia a tela dizer "no limite"
quando era o meio. Chave específica vem antes da genérica que a contém, e
`punho` e `panturrilha` vêm primeiro devolvendo vazio.
`tests/unit/test_alternativas.py::TestPalpiteDeSecundarios` roda o mapa
contra TODOS os nomes do plano e das alternativas — ordem é exatamente o
tipo de coisa de que ninguém lembra.

**`as Plano` em TypeScript é cast, não validação.** O app lia a resposta de
`/v1/stats/plan` com um cast: campo renomeado na API não acusa no `tsc` nem
no `jest`, estoura no aparelho (em `alternativas.length`) ou some calado (o
`motivo` de 101 alternativas). `planoUtilizavel()` é o par, no app, do teste
de contrato que já existia na API.

**`.tabela { display: block }` no celular esconde o cabeçalho de TODAS as
tabelas.** Quem aplica a regra tem que acrescentar `data-rotulo` em cada
célula de dado, em cada template que usa `.tabela` — hoje são `treinos`,
`treino`, `peso` e `plano`. Meia aplicação deixa a página pior do que
estava: "9" e "7.8" lado a lado, sem dizer qual é repetição e qual é RPE.
O `<td colspan>` dos estados vazios precisa de regra própria, senão
"Carregando..." vai para a coluna da ação.

**Todo limite de rede do app tem que caber no cold start do Render.** A
tela do plano nasceu com 8 s de limite, e o serviço leva ~1 min para
acordar: ela declarava "conecte-se uma vez" para quem estava conectado. Use
os mesmos 90 s/30 s da sincronização e trate 502/503/504 como "acordando",
não como falha.

**`withTransactionAsync` do expo-sqlite NÃO é exclusiva.** Está escrito na
documentação do próprio pacote. Outras consultas da MESMA conexão entram no
meio da transação aberta. O `pull` de um lote fica aberto por dezenas de
segundos (cold start + Neon); se o dono registrar uma série nesse intervalo,
o INSERT dela cai dentro da transação do `pull`, e um `aplicarRegistro` que
falhe leva junto a série e a entrada de outbox. Na tela: a série aparece
(o estado do React já mudou) e SOME ao voltar para a tela, sem erro e sem a
fila acusar — linha e outbox somem juntos. Use
`withExclusiveTransactionAsync(async (txn) => …)` e as consultas no `txn`.

**`PRAGMA foreign_keys` é por CONEXÃO e não persiste no arquivo**, ao
contrário de `journal_mode = WAL`. Estava dentro da migração 0, e
`aplicarMigracoes` retorna cedo em toda abertura depois da primeira: as
chaves estrangeiras valiam na primeiríssima execução do app e nunca mais.
Vai em `abrirBanco`, a cada abertura. O efeito é invisível aqui e aparece no
Postgres, que tem a restrição de verdade: a série vira entrada travada na
fila. E instalação nova se comporta diferente de instalação antiga.

**Todo caminho que DESLOGA precisa separar recusa de falha de rede.** O
`renovarToken` tratava qualquer resposta não-ok como sessão expirada. A
sincronização das 30 min vai com o access token de 15 min vencido, leva 401,
pede renovação, o Render hibernado responde 502, e o app deslogava sozinho —
o dono abria na tela de login sem ter feito nada. Só 401 e 403 são recusa;
502/503/504 e timeout são "tente de novo". E todo `fetch` desse caminho
precisa de `AbortController`: um pendurado deixava `sincronizando` preso em
true e matava a sincronização até reiniciar o app.

**Campo novo OBRIGATÓRIO no schema quebra o cliente da versão anterior.** O
app na branch nova exigia `slug` e `alternativas`; a API em produção roda
`main` e não os tem, então a guarda recusava a resposta inteira e a tela
dizia "o plano não foi baixado" com tudo funcionando dos dois lados. Campo
novo nasce com `default`, o cliente exige só o que impede a tela de quebrar,
e a web cai para o valor antigo (`g.grupo_rotulo || g.grupo`).

**Sugestão calculada e descartada grava dado errado.** `proximaSerieSugerida`
devolvia peso e reps, e só o `set_number` era usado: o formulário reabria em
20 kg × 8 depois de remontar a tela, com o botão dizendo "Registrar série 4".
Entre séries ninguém lê o campo antes de tocar.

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
