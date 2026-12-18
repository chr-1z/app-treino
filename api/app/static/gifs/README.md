# GIFs de execução (painel web)

Servidos como arquivo estático em `/static/gifs/<gif_asset>`. O campo
`gif_asset` do exercício guarda o nome do arquivo com extensão
(`supino-reto.gif`), e a página de exercícios monta a URL com
`encodeURIComponent`.

**Quando não houver arquivo, a página simplesmente não mostra imagem** — a
ausência de GIF é estado normal, não erro. O navegador registra um 404 no
console e nada mais quebra.

## Relação com o app

O app Android **não** usa esta pasta: lá os GIFs vão embutidos no bundle,
em `mobile/assets/exercises/`, porque na academia não há rede confiável. O
mesmo slug vale nos dois lados; o que muda é a extensão (`gif_asset` aqui
inclui `.gif`, e no mapa do mobile a chave é só o slug).

## Direitos autorais

Só entram arquivos próprios ou com licença livre verificada e anotada. GIF de
execução achado em site de treino quase sempre é material protegido.

| Arquivo | Origem | Licença |
|---|---|---|
| _(vazio)_ | | |
