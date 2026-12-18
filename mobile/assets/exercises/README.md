# GIFs de execução

Cada arquivo aqui é embutido no APK e fica disponível offline. Não há storage
em nuvem: com algumas dezenas de exercícios cadastrados à mão, embutir é mais
barato e mais confiável do que cache.

## Como adicionar

1. Salve o arquivo como `<slug>.gif` — o slug é o mesmo que o campo `gif_asset`
   do exercício (ex.: `supino-reto.gif`).
2. Registre em `src/dados/gifs.ts`:

   ```ts
   'supino-reto': require('../../assets/exercises/supino-reto.gif'),
   ```

   O passo 2 é obrigatório: o Metro resolve `require()` em tempo de compilação,
   então não existe `require(variável)`. Sem a entrada no mapa, o arquivo está
   no repositório mas não no bundle.

3. Reconstrua o dev build (`npm run android`). Asset novo não entra por
   recarregamento a quente.

## Direitos autorais

Só entram arquivos próprios ou com licença livre **verificada e anotada** aqui.
GIF de execução achado em site de treino quase sempre é material protegido.

Enquanto não houver arquivo, a tela do exercício mostra as instruções em texto —
a ausência de GIF é estado normal, não erro.

| Slug | Origem | Licença |
|---|---|---|
| _(vazio)_ | | |
