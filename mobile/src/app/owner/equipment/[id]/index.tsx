import { Stack, useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { api, mediaUrl } from '@/api/client';
import type { Equipment, MediaKind, PickedFile } from '@/api/types';
import { OwnerPhotos } from '@/components/photos/OwnerPhotos';
import { VideoProof } from '@/components/VideoProof';
import { BackLink } from '@/components/BackLink';
import { Badge, Button, Card, ErrorText, Loading, Notice, PageTitle, Plate, PlateValue, RequireAuth, Screen, T } from '@/components/ui';
import { dateRange, equipmentStatusLabel, equipmentTone, money, pct, sizeLabel } from '@/lib/format';
import { pickDocument, pickVideo } from '@/lib/pick';
import { colors, fonts, radius, space } from '@/theme';

const STEPS = [
  'Escreva o código acima numa folha de papel, em letras grandes.',
  'Comece o vídeo mostrando a folha ao lado da máquina, com os dois no mesmo quadro.',
  'Dê uma volta completa pela máquina e aproxime da placa ou do número de série.',
  'Ligue o motor e movimente o braço, a caçamba ou o que ela tiver.',
  'De 30 segundos a 2 minutos é suficiente. Arquivos .mp4, .mov ou .webm, até 200 MB.',
];

export default function OwnerEquipmentScreen() {
  return (
    <RequireAuth why="Entre para ver seus anúncios.">
      <Inner />
    </RequireAuth>
  );
}

function Inner() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [eq, setEq] = useState<Equipment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState<MediaKind | null>(null);
  const [feedback, setFeedback] = useState<{ kind: MediaKind; tone: 'ok' | 'bad'; text: string } | null>(null);

  const load = useCallback(() => {
    api
      .equipment(Number(id))
      .then(setEq)
      .catch((e) => setError((e as Error).message));
  }, [id]);
  useFocusEffect(load);

  if (!eq)
    return error ? (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    ) : (
      <Loading />
    );

  async function upload(kind: MediaKind, pick: () => Promise<PickedFile | null>) {
    if (!eq) return;
    setFeedback(null);
    const file = await pick();
    if (!file) return;
    setUploading(kind);
    try {
      await api.uploadMedia(eq.id, kind, file);
      setFeedback({
        kind,
        tone: 'ok',
        text: kind === 'VIDEO' ? 'Vídeo enviado. A equipe confere e aprova o anúncio.' : `Documento "${file.name}" enviado.`,
      });
      setEq(await api.equipment(eq.id));
    } catch (e) {
      setFeedback({ kind, tone: 'bad', text: (e as Error).message });
    } finally {
      setUploading(null);
    }
  }

  const videos = eq.media.filter((m) => m.kind === 'VIDEO');
  const docs = eq.media.filter((m) => m.kind === 'DOCUMENTO');
  const feePerDay = Math.floor((eq.daily_rate_cents * eq.fee_bps + 5000) / 10000);

  return (
    <Screen>
      <Stack.Screen options={{ title: eq.name }} />
      <BackLink href="/owner" label="Área do locador" />

      <PageTitle title={eq.name} subtitle={`${eq.category} em ${eq.city}, ${eq.units} unidade(s).`}>
        <Badge label={equipmentStatusLabel[eq.status]} tone={equipmentTone(eq.status)} />
      </PageTitle>

      {eq.status === 'REPROVADO' ? (
        <Notice tone="bad" title="Anúncio reprovado">
          {`${eq.rejection_reason ?? 'Sem motivo informado.'} Corrija o que foi pedido e envie um vídeo ou documento novo: o anúncio volta para análise.`}
        </Notice>
      ) : null}
      {eq.status === 'APROVADO' ? (
        <Notice tone="ok">Aprovado e visível na busca. Clientes já podem reservar nos períodos que você liberou.</Notice>
      ) : null}

      <View style={{ gap: space(2) }}>
        <Plate>
          <PlateValue value={money(eq.daily_rate_cents - feePerDay)} label="Você recebe por dia, por unidade" />
          <View style={styles.plateLines}>
            <PlateLine label="Diária por unidade" value={money(eq.daily_rate_cents)} />
            <PlateLine
              label={`Taxa da plataforma (${sizeLabel[eq.size_class].toLowerCase()}, ${pct(eq.fee_bps)})`}
              value={`− ${money(feePerDay)}`}
            />
          </View>
        </Plate>
        <T v="small">Valor declarado: {money(eq.declared_value_cents)}. Ele define o porte, a taxa e o cálculo de danos.</T>
      </View>

      <View style={styles.actions}>
        <Button label="Períodos disponíveis" onPress={() => router.push(`/owner/equipment/${eq.id}/availability`)} style={styles.action} />
        <Button
          label="Editar dados"
          variant="secondary"
          onPress={() => router.push(`/owner/equipment/${eq.id}/edit`)}
          style={styles.action}
        />
      </View>
      {eq.windows.length ? (
        <T v="small">Liberada em: {eq.windows.map((w) => dateRange(w.start_date, w.end_date)).join('; ')}.</T>
      ) : (
        <T v="small">Nenhum período liberado ainda: sem isso a máquina não aparece para reserva.</T>
      )}

      <OwnerPhotos eq={eq} onChange={setEq} />

      {/* Prova de posse */}
      <Card title="Vídeo de comprovação">
        {eq.verification_code ? (
          <View style={styles.codeCard}>
            <Text style={styles.codeLabel}>Seu código</Text>
            <Text style={styles.code} selectable accessibilityLabel={`Código ${eq.verification_code.split('').join(' ')}`}>
              {eq.verification_code}
            </Text>
          </View>
        ) : null}
        <View style={{ gap: space(2) }}>
          {STEPS.map((s, i) => (
            <View key={i} style={styles.step}>
              <Text style={styles.stepNum}>{i + 1}</Text>
              <T v="body" style={{ flex: 1 }}>
                {s}
              </T>
            </View>
          ))}
        </View>
        <Button
          label={videos.length ? 'Enviar outro vídeo' : 'Enviar o vídeo'}
          onPress={() => upload('VIDEO', pickVideo)}
          loading={uploading === 'VIDEO'}
          disabled={uploading !== null}
        />
        {feedback?.kind === 'VIDEO' ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
        {videos.map((v) => (
          <VideoProof key={v.id} url={v.url} />
        ))}
      </Card>

      <Card title="Documentos (opcional)">
        <T v="small">
          Nota fiscal, recibo de compra ou documento do equipamento, em PDF ou foto. Só você e a moderação veem. Ajudam a aprovar mais
          rápido e a comprovar o valor declarado.
        </T>
        {docs.map((d) => (
          <Pressable key={d.id} accessibilityRole="link" onPress={() => Linking.openURL(mediaUrl(d.url))} style={styles.doc}>
            <Text style={styles.docText}>{d.original_name}</Text>
          </Pressable>
        ))}
        <Button
          label="Enviar documento"
          variant="secondary"
          onPress={() => upload('DOCUMENTO', pickDocument)}
          loading={uploading === 'DOCUMENTO'}
          disabled={uploading !== null}
        />
        {feedback?.kind === 'DOCUMENTO' ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      </Card>
    </Screen>
  );
}

function PlateLine({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.plateLine}>
      <Text style={styles.plateLineText}>{label}</Text>
      <Text style={[styles.plateLineText, { fontVariant: ['tabular-nums'] }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  plateLines: { gap: space(1.5), borderTopWidth: 1, borderTopColor: 'rgba(233,221,214,0.22)', paddingTop: space(3) },
  plateLine: { flexDirection: 'row', justifyContent: 'space-between', gap: space(3) },
  plateLineText: { fontFamily: fonts.medium, fontSize: 14, lineHeight: 20, color: colors.sobreEscuro, flexShrink: 1 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3) },
  action: { flexGrow: 1, flexBasis: 200 },
  codeCard: {
    alignSelf: 'flex-start',
    paddingVertical: space(3),
    paddingHorizontal: space(6),
    borderRadius: radius.md,
    borderWidth: 2,
    borderStyle: 'dashed',
    borderColor: colors.terracota,
    backgroundColor: colors.terracotaClara,
  },
  codeLabel: { fontFamily: fonts.bold, fontSize: 13, color: colors.terracota },
  code: {
    fontFamily: fonts.displayBlack,
    fontSize: 56,
    lineHeight: 60,
    letterSpacing: 10,
    color: colors.barro,
    fontVariant: ['tabular-nums'],
  },
  step: { flexDirection: 'row', gap: space(3), alignItems: 'flex-start' },
  stepNum: {
    width: 26,
    height: 26,
    borderRadius: radius.sm,
    textAlign: 'center',
    lineHeight: 26,
    fontFamily: fonts.bold,
    fontSize: 13,
    color: colors.branco,
    backgroundColor: colors.terracota,
    overflow: 'hidden',
  },
  doc: { paddingVertical: space(2), borderBottomWidth: 1, borderBottomColor: colors.linha },
  docText: { fontFamily: fonts.medium, fontSize: 15, color: colors.terracota, textDecorationLine: 'underline' },
});
