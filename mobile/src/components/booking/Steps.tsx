import { StyleSheet, Text, View } from 'react-native';

import { BOOKING_STEPS, type BookingStepKey } from '@/lib/period';
import { colors, fonts, space } from '@/theme';

/** Etapas da reserva, numeradas porque são uma sequência: o cliente sabe onde está e quanto falta. */
export function Steps({ current }: { current: BookingStepKey }) {
  const at = BOOKING_STEPS.findIndex((s) => s.key === current);
  return (
    <View style={styles.row} accessibilityRole="list" accessibilityLabel={`Etapa ${at + 1} de ${BOOKING_STEPS.length}`}>
      {BOOKING_STEPS.map((s, i) => {
        const done = i < at;
        const now = i === at;
        return (
          <View key={s.key} style={styles.step} accessibilityRole="listitem" aria-current={now ? 'step' : undefined}>
            <View style={[styles.dot, done && styles.dotDone, now && styles.dotNow]}>
              <Text style={[styles.num, (done || now) && styles.numOn]}>{done ? '✓' : i + 1}</Text>
            </View>
            <Text style={[styles.label, now && styles.labelNow, done && styles.labelDone]} numberOfLines={1}>
              {s.label}
            </Text>
            {i < BOOKING_STEPS.length - 1 ? <View style={[styles.bar, done && styles.barDone]} /> : null}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: space(2), flexWrap: 'wrap' },
  step: { flexDirection: 'row', alignItems: 'center', gap: space(2), flexShrink: 1 },
  dot: {
    width: 28,
    height: 28,
    borderRadius: 14,
    borderWidth: 2,
    borderColor: colors.linhaForte,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.superficie,
  },
  dotDone: { backgroundColor: colors.oliva, borderColor: colors.oliva },
  dotNow: { backgroundColor: colors.terracota, borderColor: colors.terracota },
  num: { fontFamily: fonts.bold, fontSize: 13, color: colors.apagado },
  numOn: { color: colors.branco },
  label: { fontFamily: fonts.medium, fontSize: 14, color: colors.apagado },
  labelNow: { fontFamily: fonts.bold, color: colors.carvao },
  labelDone: { color: colors.carvao },
  bar: { width: 28, height: 2, backgroundColor: colors.linhaForte, marginHorizontal: space(1) },
  barDone: { backgroundColor: colors.oliva },
});
