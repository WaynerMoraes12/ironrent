import { StyleSheet, Text, View } from 'react-native';

import type { CalendarDay, Equipment } from '@/api/types';
import type { Range } from '@/components/AvailabilityStrip';
import { DateField } from '@/components/search/DateField';
import { Button, Choice, Notice } from '@/components/ui';
import { money } from '@/lib/format';
import { periodDays, rangeProblem } from '@/lib/period';
import { ratingShort } from '@/lib/reviews';
import { colors, fonts, lift, radius, space } from '@/theme';

/**
 * Resumo da reserva ao lado da máquina: diária, período (pela agenda ou pelos campos), unidades,
 * a conta do total e o botão para seguir. Em tela larga fica parado na lateral enquanto a página rola.
 */
export function BookingPanel({
  eq,
  days,
  range,
  onRange,
  units,
  onUnits,
  onContinue,
  signedIn,
  isOwner,
}: {
  eq: Equipment;
  days: CalendarDay[];
  range: Range;
  onRange: (r: Range) => void;
  units: number;
  onUnits: (n: number) => void;
  onContinue: () => void;
  signedIn: boolean;
  isOwner: boolean;
}) {
  const first = days[0]?.date;
  const last = days[days.length - 1]?.date;
  const complete = !!(range.start && range.end);
  const problem = complete ? rangeProblem(days, range.start!, range.end!, units) : null;
  const n = complete && !problem ? periodDays(range.start!, range.end!) : 0;
  const total = eq.daily_rate_cents * n * units;
  const rating = ratingShort(eq.rating_avg, eq.rating_count);

  return (
    <View style={styles.panel} accessibilityLabel="Resumo da reserva">
      <View style={styles.head}>
        <Text style={styles.rate}>{money(eq.daily_rate_cents)}</Text>
        <Text style={styles.per}>por dia, por unidade</Text>
        {rating ? (
          <Text style={styles.rating}>
            <Text style={{ color: colors.ambar }}>★</Text> {rating}
          </Text>
        ) : null}
      </View>

      <View style={styles.dates}>
        <View style={styles.date}>
          <DateField
            tone="plain"
            label="Retirada"
            value={range.start}
            min={first}
            max={last}
            onChange={(start) => onRange({ start, end: range.end && start && range.end < start ? null : range.end })}
          />
        </View>
        <View style={styles.date}>
          <DateField
            tone="plain"
            label="Devolução"
            value={range.end}
            min={range.start ?? first}
            max={last}
            onChange={(end) => onRange({ ...range, end })}
          />
        </View>
      </View>

      {eq.units > 1 ? (
        <Choice
          label="Unidades"
          value={String(units)}
          onChange={(v) => onUnits(Number(v))}
          options={Array.from({ length: eq.units }, (_, i) => ({ value: String(i + 1), label: String(i + 1) }))}
        />
      ) : null}

      {problem ? (
        <Text style={styles.problem} accessibilityRole="alert">
          {problem}
        </Text>
      ) : null}

      {n ? (
        <View style={styles.bill}>
          <View style={styles.line}>
            <Text style={styles.lineLabel}>
              {money(eq.daily_rate_cents)} × {n} {n === 1 ? 'diária' : 'diárias'}
              {units > 1 ? ` × ${units} unidades` : ''}
            </Text>
            <Text style={styles.lineValue}>{money(total)}</Text>
          </View>
          <View style={styles.line}>
            <Text style={styles.lineLabel}>Taxa de serviço para o cliente</Text>
            <Text style={styles.lineValue}>{money(0)}</Text>
          </View>
          <View style={[styles.line, styles.totalLine]}>
            <Text style={styles.totalLabel}>Total</Text>
            <Text style={styles.totalValue}>{money(total)}</Text>
          </View>
        </View>
      ) : !complete ? (
        <Text style={styles.hint}>Escolha a retirada e a devolução aqui ou tocando na agenda.</Text>
      ) : null}

      {isOwner ? (
        <Notice>Este anúncio é seu. Gerencie datas e locações na Área do locador.</Notice>
      ) : (
        <Button
          label={signedIn ? 'Continuar a reserva' : 'Entrar para reservar'}
          onPress={onContinue}
          disabled={signedIn && !n}
          accessibilityHint="Segura a máquina por 30 minutos até o pagamento"
        />
      )}
      <View style={styles.promises}>
        <Text style={styles.promise}>Nada é cobrado agora. A máquina fica segura por 30 minutos até o pagamento.</Text>
        <Text style={styles.promise}>O locador só recebe depois que a máquina volta.</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: space(4),
    padding: space(6),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
    borderTopWidth: 5,
    borderTopColor: colors.terracota,
    ...lift,
  },
  head: { gap: 2 },
  rate: { fontFamily: fonts.displayBlack, fontSize: 40, lineHeight: 42, color: colors.barro, fontVariant: ['tabular-nums'] },
  per: { fontFamily: fonts.medium, fontSize: 13, color: colors.apagado },
  rating: { fontFamily: fonts.semibold, fontSize: 13, color: colors.carvao, marginTop: space(1) },
  dates: { flexDirection: 'row', gap: space(3) },
  date: { flex: 1, minWidth: 0 },
  problem: { fontFamily: fonts.semibold, fontSize: 14, color: colors.erro },
  hint: { fontFamily: fonts.medium, fontSize: 14, color: colors.apagado },
  bill: { gap: space(2), paddingTop: space(3), borderTopWidth: 1, borderTopColor: colors.linha },
  line: { flexDirection: 'row', justifyContent: 'space-between', gap: space(3) },
  lineLabel: { flex: 1, fontFamily: fonts.regular, fontSize: 14, color: colors.carvao },
  lineValue: { fontFamily: fonts.medium, fontSize: 14, color: colors.carvao, fontVariant: ['tabular-nums'] },
  totalLine: { paddingTop: space(2), borderTopWidth: 1, borderTopColor: colors.linha, alignItems: 'baseline' },
  totalLabel: { fontFamily: fonts.bold, fontSize: 16, color: colors.carvao },
  totalValue: { fontFamily: fonts.display, fontSize: 30, lineHeight: 32, color: colors.barro, fontVariant: ['tabular-nums'] },
  promises: { gap: space(1.5) },
  promise: { fontFamily: fonts.medium, fontSize: 12, lineHeight: 17, color: colors.apagado },
});
