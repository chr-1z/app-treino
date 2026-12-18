/**
 * Endereço da API.
 *
 * Fica em constante e não em variável de ambiente porque o app tem um usuário
 * só e um servidor só; `.env` no mobile exigiria plugin de build e não
 * resolveria nada aqui.
 */
export const API_BASE_URL = 'https://app-treino-api-xtc3.onrender.com';

/**
 * O Render Free hiberna após 15 min sem tráfego e leva cerca de 1 min para
 * voltar. Este número é usado só para dizer ao usuário o que esperar na tela
 * de login — nenhuma outra tela espera a rede.
 */
export const SEGUNDOS_ACORDAR_SERVIDOR = 60;
