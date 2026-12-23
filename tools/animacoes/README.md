# Animações de execução

Dezoito padrões de movimento, desenhados por código: um boneco articulado em
vista lateral, com cinemática direta a partir do quadril. Cada exercício é um
par de posturas (início e fim da repetição) interpolado com suavização.

## Por que existem

GIF de demonstração que circula na internet é material protegido. Sem arquivo
nenhum, a tela de execução ficava vazia desde sempre.

## O que eles são, e o que não são

São um **esquema do padrão**: que articulação dobra, em que ordem, até onde.
Servem de lembrete entre uma série e outra.

**Não substituem ver a execução.** Para isso existe o botão de vídeo na tela
do exercício. Um boneco não mostra posição de escápula nem apoio do pé.

## De onde vêm os ângulos

Da literatura de biomecânica, não do olho:

- **Agachamento** — flexão de joelho de 90° a 120° no agachamento completo;
  tronco entre 45° e 90°; quadril, joelho e tornozelo flexionam juntos.
- **Stiff / terra romeno** — o joelho fica em ~15° de flexão do começo ao
  fim. É isso, e não a profundidade, que separa a dobradiça de quadril do
  agachamento. Flexão de quadril até ~80°.
- **Elevação lateral** — para em 90° de abdução: o deltoide governa de 15° a
  90°, e acima disso quem trabalha é a rotação da escápula. Subir mais na
  animação ensinaria o movimento errado.
- **Puxada alta** — adução e extensão de ombro com flexão de cotovelo.

## Convenção de ângulos

0° aponta para a direita, sentido anti-horário, e o boneco olha para a
direita. `tronco` é absoluto; o resto é relativo ao segmento anterior, que é
como articulação funciona.

**Com o braço pendendo, flexionar o cotovelo AUMENTA o ângulo.** Errar esse
sinal faz a rosca subir para trás — aconteceu, e só apareceu ao olhar o
quadro desenhado.

## Regerar

```bash
cd tools/animacoes
pip install cairocffi pillow
python gerar.py
```
