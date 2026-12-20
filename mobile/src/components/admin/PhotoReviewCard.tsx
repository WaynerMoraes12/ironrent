import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { AdminPhoto } from '@/api/types';
import { PhotoPair } from '@/components/photos/PhotoPair';
import { Button, ErrorText, Field, T } from '@/components/ui';
import { colors, fonts, radius, space } from '@/theme';

/** Foto nova num anúncio já aprovado: só vai ao ar depois desta decisão. */
export function PhotoReviewCard({ item, onDone }: { item: AdminPhoto; onDone: (message: string) => void }) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState<'approve' | 'reject' | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function act(key: 'approve' | 'reject') {
    setBusy(key);
    setError(null);
    try {
      if (key === 'approve') {
        await api.approvePhoto(item.photo.id);
        onDone(`Foto de "${item.equipment_name}" aprovada; já aparece para os clientes.`);
      } else {
        await api.rejectPhoto(item.photo.id, reason.trim());
        onDone(`Foto de "${item.equipment_name}" recusada. O locador vê o motivo.`);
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
          {item.equipment_name}
        </Text>
        <T v="small">Locador: {item.owner_name}. Confira se é a mesma máquina do anúncio e se a tratada não esconde nada.</T>
      </View>
      <PhotoPair photo={item.photo} />
      <ErrorText error={error} />
      {rejecting ? (
        <View style={{ gap: space(3) }}>
          <Field
            label="Motivo da recusa"
            value={reason}
            onChangeText={setReason}
            multiline
            placeholder="Ex.: a foto mostra outra máquina."
            hint="O locador lê exatamente este texto."
          />
          <View style={styles.actions}>
            <Button
              label="Recusar foto"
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
          <Button label="Aprovar foto" loading={busy === 'approve'} onPress={() => act('approve')} style={styles.action} />
          <Button label="Recusar" variant="secondary" onPress={() => setRejecting(true)} style={styles.action} />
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
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3), paddingTop: space(4), borderTopWidth: 1, borderTopColor: colors.linha },
  action: { flexGrow: 1, flexBasis: 160 },
});
