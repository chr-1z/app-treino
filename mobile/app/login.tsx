/**
 * Login.
 *
 * Única tela do app que espera a rede de propósito: sem token não existe nada
 * para mostrar. Como o Render Free hiberna depois de 15 min e leva cerca de um
 * minuto para voltar, depois de 6 segundos sem resposta a tela passa a explicar
 * o que está acontecendo. Sem esse aviso, um minuto de espera parece travamento
 * e o usuário mata o app justamente quando faltava pouco.
 */

import React, { useEffect, useRef, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';
import { Botao } from '../src/componentes/Base';
import { useSessao } from '../src/estado/sessao';
import { cores, espaco, raio, tipo } from '../src/tema';

export default function Login() {
  const { entrar, servidorSubindo } = useSessao();
  const router = useRouter();

  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [acordando, setAcordando] = useState(false);
  const timerAcordando = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (timerAcordando.current) clearTimeout(timerAcordando.current);
    },
    [],
  );

  async function aoEntrar() {
    setErro(null);
    setEnviando(true);
    timerAcordando.current = setTimeout(() => setAcordando(true), 6_000);
    try {
      await entrar(email, senha);
      router.replace('/(abas)');
    } catch (e) {
      const mensagem = e instanceof Error ? e.message : String(e);
      // AbortError é o timeout de 90 s: quase sempre é o servidor ainda subindo,
      // não credencial errada. Dizer "senha incorreta" aqui seria mentira.
      setErro(
        mensagem.includes('Abort')
          ? 'O servidor não respondeu a tempo. Ele hiberna no plano gratuito — tente de novo em um minuto.'
          : mensagem,
      );
    } finally {
      if (timerAcordando.current) clearTimeout(timerAcordando.current);
      setAcordando(false);
      setEnviando(false);
    }
  }

  const podeEnviar = email.trim().length > 0 && senha.length > 0;

  return (
    <KeyboardAvoidingView
      style={e.tela}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={e.conteudo} keyboardShouldPersistTaps="handled">
        <View style={e.marca}>
          <View style={e.barraMarca} />
          <Text style={e.titulo}>Treino</Text>
          <Text style={tipo.fraco}>Registro de musculação, offline primeiro.</Text>
        </View>

        <Text style={tipo.rotulo}>E-mail</Text>
        <TextInput
          style={e.campo}
          value={email}
          onChangeText={setEmail}
          autoCapitalize="none"
          autoComplete="email"
          keyboardType="email-address"
          placeholder="voce@apptreino.dev"
          placeholderTextColor={cores.textoFraco}
          accessibilityLabel="E-mail"
          editable={!enviando}
        />

        <Text style={[tipo.rotulo, { marginTop: espaco.lg }]}>Senha</Text>
        <TextInput
          style={e.campo}
          value={senha}
          onChangeText={setSenha}
          secureTextEntry
          autoComplete="current-password"
          placeholder="••••••••"
          placeholderTextColor={cores.textoFraco}
          accessibilityLabel="Senha"
          editable={!enviando}
          onSubmitEditing={() => podeEnviar && void aoEntrar()}
        />

        <View style={{ marginTop: espaco.xl }}>
          <Botao
            titulo="Entrar"
            onPress={() => void aoEntrar()}
            carregando={enviando}
            desabilitado={!podeEnviar}
            dica="Conecta ao servidor e guarda o acesso no aparelho"
          />
        </View>

        {acordando || servidorSubindo ? (
          <View style={[e.aviso, { borderColor: cores.borda }]}>
            <Text style={tipo.corpo}>Acordando o servidor…</Text>
            <Text style={[tipo.fraco, { marginTop: espaco.xs }]}>
              No plano gratuito ele hiberna depois de 15 minutos parado. O app
              está tentando sozinho — a primeira entrada do dia leva cerca de um
              minuto, depois fica rápido.
            </Text>
          </View>
        ) : null}

        {erro ? (
          <View
            accessibilityLiveRegion="polite"
            style={[e.aviso, { borderColor: cores.erro }]}
          >
            <Text style={[tipo.corpo, { color: cores.erro }]}>{erro}</Text>
          </View>
        ) : null}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: espaco.xl, paddingTop: espaco.xxl * 2, flexGrow: 1 },
  marca: { marginBottom: espaco.xxl },
  // Barra de acento no lugar de logotipo: o app tem um usuário, não precisa de
  // marca, mas precisa de um ponto visual que oriente a leitura.
  barraMarca: {
    width: 40,
    height: 4,
    backgroundColor: cores.acento,
    borderRadius: 2,
    marginBottom: espaco.md,
  },
  titulo: { fontSize: 34, fontWeight: '800', color: cores.texto, letterSpacing: -0.5 },
  campo: {
    marginTop: espaco.sm,
    minHeight: 52,
    borderRadius: raio.md,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
    paddingHorizontal: espaco.lg,
    color: cores.texto,
    fontSize: 16,
  },
  aviso: {
    marginTop: espaco.xl,
    padding: espaco.lg,
    borderRadius: raio.md,
    borderWidth: 1,
    backgroundColor: cores.superficie,
  },
});
