/**
 * Catálogo de exercícios e cadastro.
 *
 * O cadastro é inline, não em outra tela: são três campos, e abrir uma tela
 * para três campos é um toque a mais sem nada em troca.
 */

import React, { useState } from 'react';
import { FlatList, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Botao, Rotulo, Vazio } from '../../src/componentes/Base';
import { useBanco, useSessao } from '../../src/estado/sessao';
import { useConsulta } from '../../src/estado/useConsulta';
import { criarExercicio, listarExercicios, type Exercicio } from '../../src/dados/repositorio';
import { sugerirChaveGif } from '../../src/dados/gifs';
import { ALVO_TOQUE, cores, espaco, raio, tipo } from '../../src/tema';

export default function Exercicios() {
  const db = useBanco();
  const router = useRouter();
  const { atualizarPendentes } = useSessao();

  const [aberto, setAberto] = useState(false);
  const [nome, setNome] = useState('');
  const [grupo, setGrupo] = useState('');
  const [equipamento, setEquipamento] = useState('');
  const [salvando, setSalvando] = useState(false);

  const consulta = useConsulta<Exercicio[]>(() => listarExercicios(db), [db]);
  const exercicios = consulta.dados ?? [];

  async function salvar() {
    if (nome.trim().length === 0) return;
    setSalvando(true);
    try {
      await criarExercicio(db, {
        name: nome,
        muscle_group: grupo,
        equipment: equipamento,
        // O slug já nasce preenchido: quando o GIF for adicionado ao bundle,
        // basta o arquivo ter esse nome.
        gif_asset: sugerirChaveGif(nome),
      });
      await atualizarPendentes();
      setNome('');
      setGrupo('');
      setEquipamento('');
      setAberto(false);
      consulta.recarregar();
    } finally {
      setSalvando(false);
    }
  }

  return (
    <View style={e.tela}>
      <FlatList
        data={exercicios}
        keyExtractor={(x) => x.id}
        contentContainerStyle={e.conteudo}
        ListHeaderComponent={
          <View style={{ marginBottom: espaco.lg }}>
            {aberto ? (
              <View style={e.formulario}>
                <Rotulo>Nome</Rotulo>
                <TextInput
                  style={e.campo}
                  value={nome}
                  onChangeText={setNome}
                  placeholder="Supino reto"
                  placeholderTextColor={cores.textoFraco}
                  accessibilityLabel="Nome do exercício"
                  autoFocus
                />
                <Rotulo>Grupo muscular</Rotulo>
                <TextInput
                  style={e.campo}
                  value={grupo}
                  onChangeText={setGrupo}
                  placeholder="Peito"
                  placeholderTextColor={cores.textoFraco}
                  accessibilityLabel="Grupo muscular"
                />
                <Rotulo>Equipamento</Rotulo>
                <TextInput
                  style={e.campo}
                  value={equipamento}
                  onChangeText={setEquipamento}
                  placeholder="Barra"
                  placeholderTextColor={cores.textoFraco}
                  accessibilityLabel="Equipamento"
                />
                <View style={{ flexDirection: 'row', gap: espaco.md, marginTop: espaco.lg }}>
                  <View style={{ flex: 1 }}>
                    <Botao
                      titulo="Cancelar"
                      variante="secundario"
                      onPress={() => setAberto(false)}
                    />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Botao
                      titulo="Salvar"
                      onPress={() => void salvar()}
                      carregando={salvando}
                      desabilitado={nome.trim().length === 0}
                      dica="Salva no aparelho; sincroniza depois"
                    />
                  </View>
                </View>
              </View>
            ) : (
              <Botao titulo="Novo exercício" variante="secundario" onPress={() => setAberto(true)} />
            )}
          </View>
        }
        ListEmptyComponent={
          consulta.carregando ? null : (
            <Vazio
              titulo="Catálogo vazio."
              detalhe="Cadastre os exercícios que você faz. Eles aparecem na hora de registrar a série."
            />
          )
        }
        renderItem={({ item }) => (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`${item.name}, ${item.muscle_group || 'sem grupo'}`}
            onPress={() => router.push(`/exercicio/${item.id}`)}
            style={({ pressed }) => [e.item, pressed && { opacity: 0.7 }]}
          >
            <View style={{ flex: 1 }}>
              <Text style={tipo.corpo}>{item.name}</Text>
              <Text style={[tipo.fraco, { marginTop: 2 }]}>
                {[item.muscle_group, item.equipment].filter(Boolean).join(' · ') || '—'}
              </Text>
            </View>
            <Text style={tipo.fraco}>›</Text>
          </Pressable>
        )}
      />
    </View>
  );
}

const e = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: espaco.lg, paddingBottom: espaco.xxl },
  formulario: {
    backgroundColor: cores.superficie,
    borderRadius: raio.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: cores.borda,
    padding: espaco.lg,
    gap: espaco.xs,
  },
  campo: {
    marginTop: espaco.xs,
    marginBottom: espaco.md,
    minHeight: ALVO_TOQUE,
    borderRadius: raio.sm,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficieAlta,
    paddingHorizontal: espaco.md,
    color: cores.texto,
    fontSize: 16,
  },
  item: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: espaco.md,
    paddingVertical: espaco.lg,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: cores.borda,
  },
});
