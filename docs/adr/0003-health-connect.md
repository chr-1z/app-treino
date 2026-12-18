# 0003 — Health Connect em vez da API do Samsung Health

Status: aceito · Data: 2026-12-17

## Contexto

Os dados do relógio (passos, frequência cardíaca, sono, calorias ativas) devem
aparecer centralizados dentro do app, com atualização próxima do tempo real,
como acontece no próprio Samsung Health.

O SDK de parceiro do Samsung Health exige aprovação comercial da Samsung,
inviável para um app pessoal. O Health Connect é a camada oficial do Android
para dados de saúde: o Samsung Health escreve nele, e qualquer app com
permissão do usuário lê de lá.

## Decisão

Ler do **Health Connect** no dispositivo, com as permissões concedidas pelo
usuário, e sincronizar para a API as métricas lidas (tabela `health_metric`).

- `health_connect_id` guarda o identificador do registro de origem, com
  restrição de unicidade por usuário. É por ele que uma exclusão feita no
  Samsung Health é propagada: sem esse id, dado apagado lá ficaria órfão aqui
  para sempre.
- "Tempo real" é aproximado por leitura incremental quando o app está em
  primeiro plano, mais uma sincronização periódica em segundo plano. O Health
  Connect não entrega push contínuo, e um polling agressivo consumiria bateria.

## Consequências

- Só Android — exatamente o escopo do projeto (Galaxy S24+).
- Depende do Samsung Health continuar escrevendo no Health Connect; se parar,
  a importação para, sem perder nada do que já veio.
- As permissões de saúde são sensíveis e revogáveis: o app precisa tratar
  permissão negada como estado normal, não como erro.
- O painel web mostra essas métricas, mas nunca as origina — quem escreve é o
  celular.
