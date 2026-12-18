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
