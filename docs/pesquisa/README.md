# Levantamentos de literatura

Dois relatórios encomendados em 18/12/2026, para o caso específico do dono:
perfil falso magro, treinando 7 dias por semana, objetivo de recomposição.

| Relatório | O que tem |
|---|---|
| Recomposição corporal em estatura muito alta | Recomposição, proteína, gasto energético e o que as equações erram em estatura extrema |
| Seleção de exercícios e organização de treino | Seleção por grupo, amplitude, volume semanal, divisão de 7 dias |

**Os arquivos NÃO ficam aqui, e isso é deliberado.** Este repositório é
público, e os dois relatórios são escritos para um caso pessoal: trazem
composição corporal, medidas e rotina de uma pessoa identificável.
Versioná-los seria publicar dado de saúde onde qualquer um lê. Ficam fora do
git, com o dono — e o `.gitignore` recusa `docs/pesquisa/*.pdf` para que não
entrem por descuido.

O que entra aqui é a **decisão**, não o documento. Cada escolha que o código
faz por causa deles está comentada no próprio código, com o raciocínio junto:
veja `app/domain/volume.py` e `app/domain/plano.py`.

**Não são prescrição.** Os dois declaram isso na primeira página e listam o
que exige avaliação profissional.

## O que já virou código

- Alvos de volume por grupo, na base efetiva — `app/domain/volume.py`
- Contagem de volume indireto — mesma origem
- A Divisão A de 7 dias, com a conferência automática — `app/domain/plano.py`
- RIR por série — migração `b1c2d3e4f5a6`

## O que ainda não virou

Em ordem do impacto que os próprios relatórios atribuem:

1. **Gasto energético medido** (método intake-balance): precisa de registro
   de calorias com marcação de qualidade do registro. É a ação de maior
   valor do relatório de nutrição — as equações provavelmente subestimam o
   gasto neste perfil em 130 a 300 kcal/dia, e a pior delas é justamente a
   que usa massa magra.
2. **Desvio-padrão pessoal do peso**: puramente derivado do que já existe.
   Define o limiar de "isto é sinal" em qualquer tela de tendência.
3. **Circunferências**: melhor relação sinal/custo para acompanhar
   recomposição. Cintura caindo com braço e coxa estáveis é a assinatura.
4. **Composição corporal**: a massa livre de gordura destrava proteína por
   kg de MLG e disponibilidade energética. Depende de DEXA.
5. **Bem-estar diário** e alerta de queda de desempenho.

## O que os relatórios mandam NÃO construir

Percentual de gordura estimado a partir de circunferências, gráfico de
bioimpedância em valor absoluto, alerta clínico a partir de exame de sangue,
conversão de ganho de carga em kg de massa magra, e score de prontidão a
partir de HRV — o consenso ECSS/ACSM classifica HRV e frequência cardíaca de
repouso como não confiáveis para detectar overreaching, e o marcador que ele
endossa é queda de desempenho, que o app já registra.
