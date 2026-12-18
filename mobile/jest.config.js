// Só a lógica pura roda aqui. Renderizar tela nativa exige emulador, que não
// existe no CI gratuito — e o que quebra de verdade é cálculo, não layout.
module.exports = {
  preset: 'jest-expo',
  testMatch: ['**/__tests__/**/*.test.ts'],
  collectCoverageFrom: ['src/dados/**/*.ts'],
};
