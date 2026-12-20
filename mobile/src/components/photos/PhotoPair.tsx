import { Image } from 'expo-image';
import { StyleSheet, Text, View } from 'react-native';

import { mediaUrl } from '@/api/client';
import type { Photo } from '@/api/types';
import { colors, fonts, radius, space } from '@/theme';

/** Original e tratada lado a lado, marcando a que os clientes veem (locador e moderação). */
export function PhotoPair({ photo }: { photo: Photo }) {
  const sides = [
    { key: 'original', label: 'Original', url: photo.original_url, shown: !photo.use_treated },
    {
      key: 'tratada',
      label: photo.treatment === 'FUNDO_BRANCO' ? 'Tratada: fundo branco' : 'Tratada: só luz e cor',
      url: photo.treated_url,
      shown: photo.use_treated,
    },
  ];
  return (
    <View style={styles.pair}>
      {sides.map((s) => (
        <View key={s.key} style={styles.side}>
          <View style={[styles.frame, s.shown && styles.frameOn]}>
            <Image source={mediaUrl(s.url)} style={styles.fill} contentFit="contain" accessibilityLabel={`Foto ${s.label.toLowerCase()}`} />
          </View>
          <Text style={styles.label}>{s.label}</Text>
          {s.shown ? <Text style={styles.shown}>Os clientes veem esta</Text> : null}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  pair: { flexDirection: 'row', gap: space(3) },
  side: { flex: 1, gap: space(1.5) },
  frame: {
    aspectRatio: 4 / 3,
    backgroundColor: colors.branco,
    borderRadius: radius.md,
    borderWidth: 2,
    borderColor: colors.linhaForte,
    overflow: 'hidden',
  },
  frameOn: { borderColor: colors.terracota, borderWidth: 3 },
  fill: { width: '100%', height: '100%' },
  label: { fontFamily: fonts.semibold, fontSize: 13, color: colors.carvao },
  shown: { fontFamily: fonts.bold, fontSize: 13, color: colors.terracota },
});
