---
description: Roda o portÃ£o completo de qualidade (testes, cobertura, lint, formataÃ§Ã£o e tipagem) e explica cada falha
---

Rode, em `api/`, exatamente o que o CI roda:

```bash
cd api
ruff check app/ tests/
ruff format --check app/ tests/
mypy app/
pytest --cov=app --cov-fail-under=80
```

Depois relate, em portuguÃªs:

- Qual etapa falhou e quantos problemas
- Para cada falha, **o que ela significa na prÃ¡tica** â€” nÃ£o repita a mensagem
  da ferramenta, explique a consequÃªncia
- O que Ã© correÃ§Ã£o mecÃ¢nica (`ruff check --fix`, `ruff format`) e o que exige
  decisÃ£o humana
- Se tudo passar, diga o nÃºmero de testes e a cobertura, e pare

NÃ£o corrija nada sem perguntar, a menos que seja formataÃ§Ã£o.
