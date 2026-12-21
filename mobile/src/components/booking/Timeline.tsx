import { StyleSheet, Text, View } from 'react-native';

import { bookingTimeline } from '@/lib/period';
import { colors, fonts, radius, space } from '@/theme';

/** Onde a locação está: pré-reservada, paga, retirada, devolvida, concluída. Some para cancelada ou expirada. */
export function Timeline({ status }: { status: string }) {
  const steps = bookingTimeline(status);
  if (!steps) return null;
  return (
    <View style={styles.box} accessibilityRole="list" accessibilityLabel="Andamento da locação">
      {steps.map((s, i) => (
        <View key={s.label} style={styles.step} accessibilityRole="listitem" aria-current={s.state === 'atual' ? 'step' : undefined}>
          <View style={styles.track}>
            <View style={[styles.line, i === 0 && styles.hidden, s.state !== 'proxima' && styles.lineDone]} />
            <View style={[styles.dot, s.state === 'feita' && styles.dotDone, s.state === 'atual' && styles.dotNow]}>
              {s.state === 'feita' ? <Text style={styles.tick}>✓</Text> : null}
            </View>
            <View style={[styles.line, i === steps.length - 1 && styles.hidden, s.state === 'feita' && styles.lineDone]} />
          </View>
          <Text style={[styles.label, s.state === 'atual' && styles.labelNow, s.state === 'proxima' && styles.labelNext]}>{s.label}</Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    flexDirection: 'row',
    paddingVertical: space(4),
    paddingHorizontal: space(2),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
  },
  step: { flex: 1, alignItems: 'center', gap: space(2), minWidth: 0 },
  track: { flexDirection: 'row', alignItems: 'center', alignSelf: 'stretch' },
  line: { flex: 1, height: 3, backgroundColor: colors.linha },
  lineDone: { backgroundColor: colors.oliva },
  hidden: { opacity: 0 },
  dot: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 2,
    borderColor: colors.linhaForte,
    backgroundColor: colors.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dotDone: { backgroundColor: colors.oliva, borderColor: colors.oliva },
  dotNow: { borderColor: colors.terracota, borderWidth: 6 },
  tick: { color: colors.branco, fontFamily: fonts.bold, fontSize: 12, lineHeight: 14 },
  label: { fontFamily: fonts.semibold, fontSize: 12, color: colors.carvao, textAlign: 'center' },
  labelNow: { fontFamily: fonts.bold, color: colors.terracota },
  labelNext: { color: colors.apagado },
});
