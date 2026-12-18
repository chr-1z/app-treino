# 0001 — Postgres no Neon, não no Render

Status: aceito · Data: 2026-12-17

## Contexto

O app precisa guardar o histórico de treinos indefinidamente ("vai deixar
armazenado sempre"): é justamente o histórico que alimenta os gráficos de
15/30/60/90 dias e os recordes pessoais. O orçamento é de até US$ 10/mês, e na
prática queremos ficar no gratuito.

O Render oferece Postgres no plano Free, o que seria a opção mais simples
(banco e serviço no mesmo lugar, rede interna, uma conta só). Mas o Postgres
Free do Render é **removido depois de 30 dias**. Um banco que se apaga sozinho
é incompatível com o único requisito inegociável deste projeto.

## Decisão

Usar o Neon Free como banco de produção: 1 GB de armazenamento, sem prazo de
validade. O serviço de aplicação continua no Render Free.

Consequências diretas no código:

- `pool_pre_ping=True` e `pool_recycle=300` em `app/database.py`, porque o Neon
  encerra conexões ociosas e o serviço do Render hiberna — conexão morta no
  pool é a regra, não a exceção.
- `DATABASE_URL` mantém `?sslmode=require`.
- Localmente e no CI o banco é um Postgres em container, mesma versão maior.

## Consequências

- O histórico sobrevive a períodos de inatividade.
- Latência um pouco maior: banco e aplicação ficam em provedores diferentes.
  Para um usuário só, não é perceptível.
- 1 GB é o teto. O risco está em `health_metric` (frequência cardíaca é
  granular); se chegar perto do limite, agregar batimentos antigos por dia.
- O compute do Neon também suspende quando ocioso, somando alguns segundos à
  primeira consulta. Por isso `/health` **não** toca no banco: ele precisa
  responder rápido para o keep-alive e para o aquecimento da tela de login.
