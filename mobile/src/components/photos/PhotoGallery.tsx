import { Image } from 'expo-image';
import { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { mediaUrl } from '@/api/client';
import type { Photo } from '@/api/types';
import { colors, focusRing, fonts, radius, space, type } from '@/theme';

/** O que foi feito na foto, dito ao cliente sem rodeio. */
export function treatmentNote(p: Photo, showingOriginal: boolean): string {
  if (showingOriginal || !p.use_treated) return 'Foto original, como o locador enviou.';
  return p.treatment === 'FUNDO_BRANCO'
    ? 'Fundo trocado por branco; luz e cor da foto inteira ajustadas. A máquina não foi retocada.'
    : 'Luz e cor da foto inteira ajustadas. A máquina não foi retocada.';
}

/** Fotos do anúncio para o cliente, com acesso à original de cada uma. */
export function PhotoGallery({ photos, name }: { photos: Photo[]; name: string }) {
  const [index, setIndex] = useState(0);
  const [showOriginal, setShowOriginal] = useState(false);
  if (!photos.length) return null;
  const i = Math.min(index, photos.length - 1);
  const p = photos[i];
  const original = showOriginal || !p.use_treated;

  return (
    <View style={{ gap: space(2) }}>
      <View style={styles.frame}>
        <Image
          source={mediaUrl(original ? p.original_url : p.treated_url)}
          style={styles.fill}
          contentFit="contain"
          transition={120}
          accessibilityLabel={`${name}, foto ${i + 1} de ${photos.length}${original ? ', original' : ''}`}
        />
      </View>
      <View style={styles.noteRow}>
        <Text style={[type.small, { flex: 1 }]}>{treatmentNote(p, showOriginal)}</Text>
        {p.use_treated ? (
          <Pressable
            accessibilityRole="button"
            onPress={() => setShowOriginal((v) => !v)}
            style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [styles.link, pressed && { opacity: 0.7 }, focused && focusRing]}>
            <Text style={styles.linkText}>{showOriginal ? 'Ver foto tratada' : 'Ver foto original'}</Text>
          </Pressable>
        ) : null}
      </View>
      {p.credit ? (
        <Text style={styles.credit}>
          Foto:{' '}
          {p.credit_url ? (
            <Text accessibilityRole="link" style={styles.creditLink} onPress={() => Linking.openURL(p.credit_url!)}>
              {p.credit}
            </Text>
          ) : (
            p.credit
          )}
        </Text>
      ) : null}
      {photos.length > 1 ? (
        <View style={styles.thumbs}>
          {photos.map((ph, k) => (
            <Pressable
              key={ph.id}
              accessibilityRole="button"
              accessibilityLabel={`Foto ${k + 1} de ${photos.length}`}
              accessibilityState={{ selected: k === i }}
              onPress={() => {
                setIndex(k);
                setShowOriginal(false);
              }}
              style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [styles.thumb, k === i && styles.thumbOn, pressed && { opacity: 0.8 }, focused && focusRing]}>
              <Image source={mediaUrl(ph.url)} style={styles.fill} contentFit="cover" />
            </Pressable>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  frame: {
    aspectRatio: 4 / 3,
    maxHeight: 440,
    width: '100%',
    backgroundColor: colors.branco,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
    overflow: 'hidden',
  },
  fill: { width: '100%', height: '100%' },
  noteRow: { flexDirection: 'row', alignItems: 'flex-start', gap: space(3), flexWrap: 'wrap' },
  link: { paddingVertical: 2 },
  linkText: { fontFamily: fonts.semibold, fontSize: 14, color: colors.terracota, textDecorationLine: 'underline' },
  credit: { fontFamily: fonts.regular, fontSize: 12, lineHeight: 16, color: colors.apagado },
  creditLink: { textDecorationLine: 'underline' },
  thumbs: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
  thumb: {
    width: 64,
    height: 48,
    borderRadius: radius.sm,
    borderWidth: 2,
    borderColor: 'transparent',
    backgroundColor: colors.branco,
    overflow: 'hidden',
  },
  thumbOn: { borderColor: colors.terracota },
});
