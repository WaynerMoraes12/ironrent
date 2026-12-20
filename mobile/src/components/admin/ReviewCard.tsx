import { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { api, mediaUrl } from '@/api/client';
import type { Equipment } from '@/api/types';
import { PhotoPair } from '@/components/photos/PhotoPair';
import { VideoProof } from '@/components/VideoProof';
import { Button, ErrorText, Field, Notice, Row, T } from '@/components/ui';
import { money, pct, sizeLabel } from '@/lib/format';
import { colors, fonts, radius, space } from '@/theme';

/** Um anúncio na fila: confere o vídeo com o código e os documentos, e decide. */
export function ReviewCard({ eq, onDone }: { eq: Equipment; onDone: (message: string) => void }) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState<'approve' | 'reject' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const videos = eq.media.filter((m) => m.kind === 'VIDEO');
  const docs = eq.media.filter((m) => m.kind === 'DOCUMENTO');

  async function act(key: 'approve' | 'reject') {
    setBusy(key);
    setError(null);
    try {
      if (key === 'approve') {
        await api.approve(
          eq.id,
          eq.photos.map((p) => p.id),
        ); // só as fotos que estavam na tela
        onDone(`"${eq.name}" foi aprovado e já aparece na busca.`);
      } else {
        await api.reject(eq.id, reason.trim());
        onDone(`"${eq.name}" foi reprovado. O locador vê o motivo no painel.`);
      }
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  return (
    <View style={styles.card}>
      <View style={styles.head}>
        <Text accessibilityRole="header" aria-level={2} style={styles.title}>
          {eq.name}
        </Text>
        <T v="small">
          {eq.category} em {eq.city}, {eq.units} unidade(s). Locador: {eq.owner_name}.
        </T>
      </View>
      {eq.description ? <T v="body">{eq.description}</T> : null}

      <View style={styles.facts}>
        <Row label="Valor declarado" value={money(eq.declared_value_cents)} />
        <Row label="Porte e taxa" value={`${sizeLabel[eq.size_class]}, ${pct(eq.fee_bps)}`} />
        <Row label="Diária por unidade" value={money(eq.daily_rate_cents)} />
      </View>

      <View style={styles.codeRow}>
        <T v="small">O vídeo deve mostrar este código no papel, junto da máquina:</T>
        <Text style={styles.code}>{eq.verification_code}</Text>
      </View>

      {videos.length ? (
        videos.map((v) => <VideoProof key={v.id} url={v.url} />)
      ) : (
        <Notice tone="warn">O locador ainda não enviou o vídeo. Só é possível aprovar depois dele.</Notice>
      )}

      {eq.photos.length ? (
        <View style={{ gap: space(3) }}>
          <T v="small">Fotos do anúncio, original e tratada. Confira se a tratada mostra a mesma máquina, no mesmo estado:</T>
          {eq.photos.map((p) => (
            <PhotoPair key={p.id} photo={p} />
          ))}
        </View>
      ) : (
        <T v="small">Sem fotos do anúncio.</T>
      )}

      {docs.length ? (
        <View style={{ gap: space(1) }}>
          <T v="small">Documentos enviados:</T>
          {docs.map((d) => (
            <Pressable key={d.id} accessibilityRole="link" onPress={() => Linking.openURL(mediaUrl(d.url))}>
              <Text style={styles.doc}>{d.original_name}</Text>
            </Pressable>
          ))}
        </View>
      ) : (
        <T v="small">Sem documentos. Confira se o valor declarado é plausível para a máquina.</T>
      )}

      <ErrorText error={error} />
      {rejecting ? (
        <View style={{ gap: space(3) }}>
          <Field
            label="Motivo da reprovação"
            value={reason}
            onChangeText={setReason}
            multiline
            placeholder="Ex.: o código não aparece no vídeo. Grave de novo mostrando o papel ao lado da máquina."
            hint="O locador lê exatamente este texto."
          />
          <View style={styles.actions}>
            <Button
              label="Confirmar reprovação"
              variant="danger"
              disabled={reason.trim().length < 3}
              loading={busy === 'reject'}
              onPress={() => act('reject')}
              style={styles.action}
            />
            <Button label="Voltar" variant="ghost" onPress={() => setRejecting(false)} style={styles.action} />
          </View>
        </View>
      ) : (
        <View style={styles.actions}>
          <Button
            label="Aprovar"
            disabled={!videos.length}
            loading={busy === 'approve'}
            onPress={() => act('approve')}
            style={styles.action}
          />
          <Button label="Reprovar" variant="secondary" onPress={() => setRejecting(true)} style={styles.action} />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: space(4),
    padding: space(5),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
    borderTopWidth: 4,
    borderTopColor: colors.terracota,
  },
  head: { gap: space(1.5), paddingBottom: space(4), borderBottomWidth: 1, borderBottomColor: colors.linha },
  title: { fontFamily: fonts.bold, fontSize: 19, lineHeight: 25, letterSpacing: -0.2, color: colors.carvao },
  section: { fontFamily: fonts.displayBlack, fontSize: 26, lineHeight: 28, color: colors.barro },
  decision: { gap: space(4), padding: space(4), borderRadius: radius.md, backgroundColor: colors.areia },
  facts: { gap: space(2), padding: space(4), borderRadius: radius.md, backgroundColor: colors.areia },
  codeRow: {
    gap: space(1),
    alignSelf: 'flex-start',
    paddingVertical: space(3),
    paddingHorizontal: space(5),
    borderRadius: radius.md,
    borderWidth: 2,
    borderStyle: 'dashed',
    borderColor: colors.terracota,
    backgroundColor: colors.terracotaClara,
  },
  code: { fontFamily: fonts.displayBlack, fontSize: 44, lineHeight: 48, letterSpacing: 8, color: colors.barro },
  doc: { fontFamily: fonts.medium, fontSize: 15, color: colors.terracota, textDecorationLine: 'underline' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3), paddingTop: space(4), borderTopWidth: 1, borderTopColor: colors.linha },
  action: { flexGrow: 1, flexBasis: 160 },
});
