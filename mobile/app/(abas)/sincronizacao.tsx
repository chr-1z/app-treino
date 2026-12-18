/**
 * Estado da sincronização.
 *
 * Existe para responder uma pergunta só: "o que eu registrei está seguro?".
 * Por isso a primeira coisa na tela é a afirmação de que está tudo gravado no
 * aparelho, e só depois vem a fila para o servidor.
 *
 * Fila com pendência NÃO é erro: na academia o normal é estar sem sinal. Erro
 * é só o que falhou muitas vezes seguidas, e esse sim aparece destacado.
 */

import React from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Botao, Cartao, Metrica, Rotulo, Vazio } from '../../src/componentes/Base';
import { useBanco, useSessao } from '../../src/estado/sessao';
import { useConsulta } from '../../src/estado/useConsulta';
import { nextBatch, type OutboxEntry } from '../../src/sync/outbox';
import { cores, espaco, raio, tipo } from '../../src/tema';

/** Mais de 10 tentativas quase sempre é bug de dados, não falta de rede. */
const TENTATIVAS_SUSPEITAS = 10;

const NOME_TABELA: Record<string, string> = {
  exercise: 'Exercício',
  workout_session: 'Treino',
  set_log: 'Série',
  personal_record: 'Recorde',
  body_weight: 'Pesagem',
  health_metric: 'Saúde',
};

function quando(iso: string | null): string {
  if (!iso) return 'ainda não nesta sessão';
  return new Date(iso).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

export default function Sincronizacao() {
  const db = useBanco();
  const { pendentes, ultimoSync, sincronizando, erroSync, sincronizarAgora, email, sair } =
    useSessao();

  const fila = useConsulta<OutboxEntry[]>(() => nextBatch(db, 50), [db, pendentes]);
  const itens = fila.dados ?? [];
  const travados = itens.filter((i) => i.attempts >= TENTATIVAS_SUSPEITAS);

  return (
    <ScrollView style={e.tela} contentContainerStyle={e.conteudo}>
      <Cartao>
        <Text style={tipo.corpo}>
          Tudo que você registrou já está salvo neste aparelho.
        </Text>
        <Text style={[tipo.fraco, { marginTop: espaco.xs }]}>
          A fila abaixo é só a cópia para o servidor. Ela sai sozinha quando houver
          internet — nada se perde enquanto isso.
        </Text>
        <View style={{ flexDirection: 'row', marginTop: espaco.lg }}>
          <Metrica rotulo="Na fila" valor={pendentes} destaque={pendentes > 0} />
          <Metrica rotulo="Último envio" valor={quando(ultimoSync)} />
        </View>
        <View style={{ marginTop: espaco.lg }}>
          <Botao
            titulo="Sincronizar agora"
            onPress={() => void sincronizarAgora()}
            carregando={sincronizando}
            dica="Acorda o servidor e envia a fila; pode levar até um minuto"
          />
        </View>
        {sincronizando ? (
          <Text style={[tipo.fraco, { marginTop: espaco.md }]}>
            O servidor hiberna no plano gratuito. A primeira tentativa do dia pode
            levar cerca de um minuto.
          </Text>
        ) : null}
      </Cartao>

      {erroSync ? (
        <View style={[e.aviso, { borderLeftColor: cores.textoFraco }]}>
          <Rotulo>Última tentativa não concluiu</Rotulo>
          <Text style={[tipo.fraco, { marginTop: espaco.xs }]} numberOfLines={3}>
            {erroSync}
          </Text>
          <Text style={[tipo.fraco, { marginTop: espaco.xs }]}>
            A fila continua intacta e será reenviada.
          </Text>
        </View>
      ) : null}

      {travados.length > 0 ? (
        <View style={[e.aviso, { borderLeftColor: cores.erro }]}>
          <Rotulo>Precisa de atenção</Rotulo>
          <Text style={[tipo.corpo, { marginTop: espaco.xs }]}>
            {travados.length} {travados.length === 1 ? 'operação falhou' : 'operações falharam'} mais
            de {TENTATIVAS_SUSPEITAS} vezes. Isso costuma ser dado inválido, não falta de rede.
          </Text>
        </View>
      ) : null}

      <View style={e.secao}>
        <Rotulo>Fila</Rotulo>
        {itens.length === 0 ? (
          <Vazio titulo="Fila vazia." detalhe="Tudo que estava no aparelho já chegou ao servidor." />
        ) : (
          itens.map((item) => (
            <View key={item.id} style={e.item}>
              <View style={{ flex: 1 }}>
                <Text style={tipo.corpo}>
                  {NOME_TABELA[item.entity_table] ?? item.entity_table}
                  {item.operation === 'delete' ? ' · exclusão' : ''}
                </Text>
                <Text style={[tipo.fraco, { marginTop: 2 }]}>
                  {new Date(item.created_at).toLocaleString('pt-BR')}
                  {item.attempts > 0 ? ` · ${item.attempts} tentativa(s)` : ''}
                </Text>
              </View>
              {item.attempts >= TENTATIVAS_SUSPEITAS ? (
                <Text style={[tipo.fraco, { color: cores.erro }]}>!</Text>
              ) : null}
            </View>
          ))
        )}
      </View>

      <View style={[e.secao, { marginTop: espaco.xxl }]}>
        <Rotulo>Conta</Rotulo>
        <Text style={[tipo.fraco, { marginTop: espaco.xs }]}>{email ?? '—'}</Text>
        <View style={{ marginTop: espaco.md }}>
          <Botao
            titulo="Sair"
            variante="secundario"
            onPress={() => void sair()}
            dica="Esquece o acesso. Os treinos continuam no aparelho."
          />
        </View>
      </View>
    </ScrollView>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: espaco.lg, paddingBottom: espaco.xxl },
  secao: { marginTop: espaco.xl },
  aviso: {
    marginTop: espaco.lg,
    padding: espaco.lg,
    borderRadius: raio.md,
    borderLeftWidth: 3,
    backgroundColor: cores.superficie,
  },
  item: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: espaco.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
});
