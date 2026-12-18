# App mobile

React Native com Expo **Dev Build** — não Expo Go.

O Health Connect precisa de código nativo, e o Expo Go não suporta módulos
nativos de terceiros. Essa decisão foi tomada no primeiro dia de propósito:
migrar de Expo Go para dev build depois custa caro.

## Rodar

```bash
npm install
npx expo prebuild --platform android
npm run android      # exige Android SDK instalado
```

## Pré-requisitos no aparelho

- Samsung Health 6.22.5 ou superior
- Samsung Health → Configurações → Health Connect → Permissões de aplicativos
- Android 14 já traz o Health Connect no sistema; versões anteriores exigem o
  aplicativo da Play Store

## GIFs dos exercícios

Ficam em `assets/exercises/`, embutidos no bundle. Não há storage em nuvem:
com os exercícios cadastrados manualmente são poucas dezenas de arquivos, e
embutir garante funcionamento offline sem cache nenhum.

O campo `video_url` de cada exercício abre o YouTube pelo botão "Vídeo",
disponível apenas quando há internet.
