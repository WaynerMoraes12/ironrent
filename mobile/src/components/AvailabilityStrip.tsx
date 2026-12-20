import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import type { CalendarDay } from '@/api/types';
import { parseISODate, weekday } from '@/lib/format';
import { colors, fonts, radius, space } from '@/theme';

const MONTHS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const MAX_PIPS = 5;

export interface Range {
  start: string | null;
  end: string | null;
}

/**
 * Régua de disponibilidade: um dia por coluna, com uma marca por unidade.
 * Marca cheia = unidade livre; vazada = já locada. Toque no primeiro e no último dia
 * para escolher o período (só dias com unidades suficientes).
 */
export function AvailabilityStrip({
  days,
  totalUnits,
  units,
  range,
  onChange,
}: {
  days: CalendarDay[];
  totalUnits: number;
  units: number;
  range?: Range;
  onChange?: (r: Range) => void;
}) {
  const selectable = !!onChange;
  const index = (iso: string | null) => (iso ? days.findIndex((d) => d.date === iso) : -1);
  const s = index(range?.start ?? null);
  const e = index(range?.end ?? null);

  function tap(i: number) {
    if (!onChange) return;
    const day = days[i];
    if (day.free_units < units) return;
    if (s < 0 || i < s || (e >= 0 && e !== s)) {
      onChange({ start: day.date, end: day.date });
      return;
    }
    // estender até i, se todos os dias do meio comportarem as unidades
    const ok = days.slice(s, i + 1).every((d) => d.free_units >= units);
    onChange(ok ? { start: days[s].date, end: day.date } : { start: day.date, end: day.date });
  }

  return (
    <ScrollView horizontal showsHorizontalScrollIndicator contentContainerStyle={styles.strip}>
      {days.map((d, i) => {
        const date = parseISODate(d.date);
        const inRange = s >= 0 && i >= s && i <= (e >= 0 ? e : s);
        const enough = d.free_units >= units;
        const closed = d.free_units === 0;
        const showMonth = i === 0 || date.getDate() === 1;
        const pips = Math.min(totalUnits, MAX_PIPS);
        const label = `${date.getDate()} de ${MONTHS[date.getMonth()]}: ${
          closed ? 'indisponível' : `${d.free_units} de ${totalUnits} livre${d.free_units > 1 ? 's' : ''}`
        }`;
        return (
          <View key={d.date} style={styles.col}>
            <Text style={styles.month}>{showMonth ? MONTHS[date.getMonth()] : ' '}</Text>
            <Pressable
              accessibilityRole={selectable ? 'button' : undefined}
              accessibilityLabel={label}
              accessibilityState={{ selected: inRange, disabled: !enough }}
              disabled={!selectable || !enough}
              onPress={() => tap(i)}
              style={[styles.day, closed && styles.dayClosed, inRange && styles.daySelected]}>
              <Text style={[styles.weekday, inRange && styles.onSelected]}>{weekday(d.date)}</Text>
              <Text style={[styles.num, closed && styles.numClosed, inRange && styles.onSelected]}>{date.getDate()}</Text>
              <View style={styles.pips}>
                {totalUnits > MAX_PIPS ? (
                  <Text style={[styles.count, inRange && styles.onSelected]}>{d.free_units}</Text>
                ) : (
                  Array.from({ length: pips }, (_, k) => (
                    <View
                      key={k}
                      style={[
                        styles.pip,
                        k < d.free_units ? styles.pipFree : styles.pipTaken,
                        inRange && (k < d.free_units ? styles.pipFreeSel : styles.pipTakenSel),
                      ]}
                    />
                  ))
                )}
              </View>
            </Pressable>
          </View>
        );
      })}
    </ScrollView>
  );
}

export function StripLegend() {
  return (
    <View style={styles.legend}>
      <View style={[styles.pip, styles.pipFree]} />
      <Text style={styles.legendText}>unidade livre</Text>
      <View style={[styles.pip, styles.pipTaken, { marginLeft: space(3) }]} />
      <Text style={styles.legendText}>já locada</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  strip: { gap: space(1.5), paddingVertical: space(1) },
  col: { width: 50 },
  // Mais largo que a coluna: o nome do mês transborda sobre as colunas vizinhas, que não têm rótulo.
  month: { fontFamily: fonts.bold, fontSize: 12, color: colors.terracota, height: 18, width: 120 },
  day: {
    alignItems: 'center',
    paddingVertical: space(2),
    gap: 2,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.linhaForte,
    backgroundColor: colors.superficie,
  },
  dayClosed: { backgroundColor: colors.areia, borderColor: colors.linha, borderStyle: 'dashed' },
  daySelected: { backgroundColor: colors.barro, borderColor: colors.barro },
  weekday: { fontFamily: fonts.medium, fontSize: 11, color: colors.apagado },
  num: { fontFamily: fonts.displayBlack, fontSize: 22, lineHeight: 24, color: colors.carvao, fontVariant: ['tabular-nums'] },
  numClosed: { color: '#B9A89F' },
  onSelected: { color: colors.branco },
  pips: { flexDirection: 'column-reverse', gap: 3, marginTop: space(1), minHeight: 8 },
  pip: { width: 18, height: 5, borderRadius: 2 },
  pipFree: { backgroundColor: colors.oliva },
  pipTaken: { borderWidth: 1, borderColor: '#C9B6AC' },
  pipFreeSel: { backgroundColor: colors.cobre },
  pipTakenSel: { borderColor: colors.sobreEscuroApagado },
  count: { fontFamily: fonts.semibold, fontSize: 12, color: colors.oliva },
  legend: { flexDirection: 'row', alignItems: 'center', gap: space(1.5) },
  legendText: { fontFamily: fonts.medium, fontSize: 12, color: colors.apagado },
});
