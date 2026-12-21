import { Pressable, StyleSheet, Text, View } from 'react-native';

import { RATING_WORDS, starsFor } from '@/lib/reviews';
import { colors, focusRing, fonts, space } from '@/theme';

/** Cinco estrelas de leitura: cheias até a média arredondada. */
export function Stars({ value, size = 16 }: { value: number | null; size?: number }) {
  const full = starsFor(value);
  return (
    <Text
      accessibilityLabel={value === null ? 'Sem nota' : `Nota ${value.toLocaleString('pt-BR')} de 5`}
      style={[styles.stars, { fontSize: size, lineHeight: size * 1.15 }]}>
      <Text style={styles.on}>{'★'.repeat(full)}</Text>
      <Text style={styles.off}>{'★'.repeat(5 - full)}</Text>
    </Text>
  );
}

/** Escolha da nota: cinco botões de rádio, com a palavra da nota ao lado. */
export function StarInput({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  return (
    <View style={styles.inputRow}>
      <View accessibilityRole="radiogroup" accessibilityLabel="Nota" style={styles.inputStars}>
        {[1, 2, 3, 4, 5].map((n) => (
          <Pressable
            key={n}
            accessibilityRole="radio"
            accessibilityLabel={`${n} de 5, ${RATING_WORDS[n].toLowerCase()}`}
            accessibilityState={{ checked: value === n }}
            onPress={() => onChange(n)}
            hitSlop={4}
            style={({ focused }: { pressed: boolean; focused?: boolean }) => [styles.starButton, focused && focusRing]}>
            <Text style={[styles.bigStar, n <= value ? styles.on : styles.off]}>★</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.word}>{value ? RATING_WORDS[value] : 'Toque numa estrela'}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  stars: { letterSpacing: 1 },
  on: { color: colors.ambar },
  off: { color: colors.linhaForte },
  inputRow: { flexDirection: 'row', alignItems: 'center', gap: space(3), flexWrap: 'wrap' },
  inputStars: { flexDirection: 'row', gap: space(1) },
  starButton: { borderRadius: 6, paddingHorizontal: 2 },
  bigStar: { fontSize: 34, lineHeight: 38 },
  word: { fontFamily: fonts.semibold, fontSize: 15, color: colors.carvao },
});
