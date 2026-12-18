# 0004 — Keep-alive com janela de horário

Status: aceito · Data: 2026-12-17

## Contexto

O plano Free do Render hiberna o serviço após 15 minutos sem requisição, e
voltar leva cerca de 1 minuto. Abrir o app entre uma série e outra e esperar
um minuto é inaceitável.

A cota do Render Free é de **750 horas/mês somadas entre todos os serviços
Free do workspace** — não é uma cota por serviço. Um mês de 31 dias tem 744
horas. Um keep-alive 24/7 consumiria praticamente tudo, deixando 6 horas de
margem; qualquer deploy, rebuild ou teste manual estouraria o limite e
derrubaria o serviço no fim do mês, justamente sem aviso.

Um serviço pago de ping (UptimeRobot no intervalo curto, cron-job.org) não
resolve o problema de cota — ele é quem causa o consumo.

## Decisão

Keep-alive por GitHub Actions (`.github/workflows/keep-alive.yml`), cron
`*/10 8-22 * * *`. O cron do GitHub roda em UTC e São Paulo é UTC-3, então a
janela efetiva é **05h-20h local** (o último ping às 19h50 sustenta o serviço
até cerca de 20h05, pelo residual de 15 minutos).

| Estratégia | Horas/mês | Margem | Veredito |
|---|---|---|---|
| Ping 24/7 | 744 h | 6 h | Arriscado |
| Janela 05h-20h | ~465 h | ~285 h | Escolhida |

Complementos que tornam a hibernação suportável fora da janela:

- `/health` não consulta o banco, para responder assim que o processo sobe.
- O painel web dispara `GET /health` no carregamento da página de login: o
  servidor acorda enquanto o usuário digita e-mail e senha.
- Aviso honesto ("acordando o servidor, isso leva até 1 minuto") em vez de
  spinner mudo. Um spinner silencioso por um minuto parece travamento e leva o
  usuário a recarregar a página, o que reinicia a espera.
- `workflow_dispatch` habilitado, para acordar o serviço sob demanda à noite.

## Consequências

- Nenhum custo, e a janela de uso real fica sem cold start.
- Acesso fora da janela paga ~1 minuto de espera, com o usuário informado.
- O GitHub **desativa workflows agendados após 60 dias sem atividade no
  repositório**: um período longo sem commits para o keep-alive em silêncio.
  É preciso reativar na aba Actions.
- O horário do cron do GitHub tem atraso de minutos em horários de pico; com
  intervalo de 10 minutos contra uma hibernação de 15, há folga suficiente.
- Se o projeto mudar de hábito de horário, muda-se uma linha de cron e
  reavalia-se a tabela acima.
