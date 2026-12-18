# Relatório da noite — 18/12/2026

Branch `features`, PR #1 para `main`. Nada foi mesclado: produção continua
exatamente como estava.

## O que foi feito

| Commit | Entrega |
|---|---|
| `b10c8b7` | Base do mobile: `tsconfig` estrito, tema, cálculos puros e 18 testes |
| `a34103b` | Todas as telas do app Android + correção no Health Connect |
| `177f368` | CI passa a checar tipos e testes do mobile |
| `79f8fba` | Peso corporal na API e na web + correção de XSS nos templates |
| `08c0257` | Resumo corrigido, gráficos e layout de celular |

### 1. App Android — a interface inteira

Não existia nenhuma tela. Agora existem:

- **Login** com aviso de servidor hibernando. Depois de 6 s sem resposta a
  tela explica o cold start do Render em vez de parecer travada.
- **Treinos**: lista com volume agregado no SQL, treino em andamento em
  destaque, botão de começar.
- **Registro de série** (a tela mais usada): ajuste de peso de 2,5 em 2,5 kg
  com botões de 56 dp, RPE opcional, marcação de aquecimento, e o formulário
  **não limpa** depois de salvar — mantém exercício, peso e reps e só avança
  o número da série. Aviso de recorde calculado localmente, sem rede.
- **Catálogo de exercícios** com cadastro inline, detalhe com GIF do bundle,
  botão "Vídeo" **desabilitado** (não escondido) quando offline, e gráfico de
  carga de 90 dias.
- **Progresso**: peso corporal com média móvel de 7 dias, recordes e evolução
  de carga com seletor de 15/30/60/90 dias.
- **Sincronização**: fila pendente, último envio, botão de sincronizar, e
  destaque só para o que falhou mais de 10 vezes.

Toda escrita grava no SQLite e enfileira no outbox **na mesma transação**, e
a tela responde antes de qualquer rede. Não há `fetch` no caminho de nenhum
toque, exceto o login.

### 2. Peso corporal na web

`POST`/`GET`/`DELETE` em `/v1/body-weight` e a página `/peso`: formulário
antes do gráfico, média móvel, variação do período, lista e exclusão lógica.
A leitura agregada já existia em `/v1/stats/body-weight` e continua sendo a
fonte do gráfico.

### 3. Três bugs encontrados e corrigidos

- **Health Connect nunca teria funcionado.** O módulo lia `resposta.changes`
  e `mudanca.changeType`; a biblioteca devolve `upsertionChanges`,
  `deletionChanges` e `changesTokenExpired`. Nenhuma métrica incremental
  entraria, e sem erro nenhum. Só apareceu porque o `tsc` passou a rodar.
- **XSS em três templates.** Nome de exercício e campos da API indo crus para
  o `innerHTML`, na mesma aba que guarda o token — exatamente a armadilha já
  registrada no `CLAUDE.md`. Corrigido em `/evolucao`, `/` e `/treinos`, com
  teste travando cada trecho.
- **O Resumo mostrava "Exercício: ()" em todo recorde.** A página lia `valor`
  e `data`; a API devolve `value` e `achieved_at`. É a divergência web/API de
  novo, e ela não dá erro: só mostra vazio.

### 4. Polimento e acessibilidade

Atalho "pular para o conteúdo", `:focus-visible`, alvo de toque de 44 px,
tabela com rolagem própria no celular, estados vazios com explicação em vez
de lista em branco, datas nos eixos dos gráficos e piso de escala de 5% (uma
troca de anilha deixou de virar uma serra de ponta a ponta).

### 5. GIFs

Mecanismo pronto dos dois lados, **sem baixar nenhum arquivo de terceiros**:
`mobile/assets/exercises/` + o mapa explícito em `src/dados/gifs.ts` (o Metro
resolve `require()` em compilação, então não existe `require(variável)`), e
`api/app/static/gifs/` para a web. Cada pasta tem README com o passo a passo
e uma tabela para anotar origem e licença. Sem GIF, a tela mostra as
instruções em texto — ausência é estado normal, não erro.

## O que foi testado, e como

- **API**: 172 testes, 96% de cobertura. `ruff`, `ruff format --check` e
  `mypy` limpos. 11 testes novos só para peso corporal (faixa plausível,
  isolamento entre usuários, lápide da exclusão, bloqueio da demo) e 6 para o
  contrato das páginas.
- **Mobile**: 18 testes sobre os cálculos (1RM de Epley, volume × recorde,
  média móvel, sugestão da próxima série) e `tsc --noEmit` limpo.
- **Painel web**: subi a API localmente com a conta demo semeada e tirei
  screenshot das 5 páginas em 1100 px e em 412 px (largura do S24+). Foi
  assim que os bugs do Resumo apareceram — nenhum deles dava erro.
- **CI do PR**: verde.

## Decisões que tomei sozinho

1. **Gráficos no mobile com `View`, sem `react-native-svg`.** São duas formas
   só; um módulo nativo a mais é mais uma peça do prebuild para quebrar num
   projeto que o CI não consegue rodar em aparelho.
2. **As telas leem do SQLite, não de `/v1/stats`.** Os números são os mesmos,
   mas pedir ao servidor faria a tela esperar a rede — e o aparelho é a fonte
   da verdade.
3. **Não renomeei `value`/`achieved_at` para português.** A convenção do
   projeto pede campos em português, mas
   `tests/api/test_catalog_e_stats.py:236` trava esses nomes de propósito.
   Mudar seria quebrar um contrato deliberado às escuras. Corrigi a página.
   **Se você quiser a renomeação, é um commit pequeno — me avise.**
4. **Tema escuro fixo, acento único, abas sem ícone.** Ícone ambíguo com
   rótulo embaixo é ruído ocupando altura; a aba ativa é marcada por uma
   barra fina de acento.
5. **Instalei duas dependências**: `expo-network` (para desabilitar o botão
   de vídeo offline) e `expo-status-bar`. Ambas são do próprio SDK do Expo e
   entram pelo autolinking do prebuild.
6. **Liguei `noUncheckedIndexedAccess` no `tsconfig`.** Encontrou dois
   acessos sem verificação no código já existente.

## Riscos do merge

- **Migração: nenhuma.** Não criei nem alterei tabela. O schema é o mesmo.
- **Contrato da API: só adição.** Três rotas novas sob `/v1/body-weight`.
  Nenhuma rota ou campo existente mudou de nome ou de forma.
- **Mobile: zero risco para produção.** O Render serve só `api/`; nada em
  `mobile/` é publicado.
- **O risco real é o inverso**: o app nunca rodou em aparelho. Espere ajustes
  na primeira execução — é a parte que não tive como verificar.
- O CI agora tem um job a mais (`npm ci` + `tsc` + `jest`). São uns 2 minutos
  de Actions por push, dentro da cota gratuita.

## O que você precisa fazer de manhã, em ordem

1. Abrir o PR #1 e ler o diff de `app/templates/` — são as correções de XSS e
   do Resumo, e é o que vai para produção.
2. Mesclar o PR. O deploy sai sozinho quando o CI passar.
3. Conferir `/peso` e `/` na produção depois do deploy (eu não alcanço
   `*.onrender.com` daqui).
4. Colar o `RENDER_DEPLOY_HOOK` nos segredos do GitHub, se ainda não colou —
   sem ele o deploy é pulado com aviso.
5. `cd mobile && npm install && npx expo prebuild --platform android && npm run android`
   com o celular ligado. É aqui que os problemas de verdade vão aparecer.
6. Testar o Health Connect no aparelho: abrir o app, conceder a permissão e
   ver se métrica entra. A correção é plausível, mas não foi executada.
7. Quando quiser o APK: `eas login` e `eas build --profile preview` (passos
   no README). Precisa da sua conta Expo.
