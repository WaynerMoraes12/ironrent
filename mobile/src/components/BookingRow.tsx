import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { Booking, BookingStatus } from '@/api/types';
import { Badge } from '@/components/ui';
import { bookingStatusLabel, dateRange, money } from '@/lib/format';
import { colors, focusRing, fonts, space, type } from '@/theme';

export const statusTone = (s: BookingStatus) =>
  (
    ({
      PRE_RESERVADA: 'warn',
      PAGA: 'brand',
      EM_ANDAMENTO: 'ok',
      DEVOLVIDA: 'warn',
      EM_DISPUTA: 'bad',
      CONCLUIDA: 'neutral',
      CANCELADA: 'neutral',
      EXPIRADA: 'neutral',
    }) as const
  )[s];

export function BookingRow({ b, perspective, onPress }: { b: Booking; perspective: 'cliente' | 'locador'; onPress: () => void }) {
  const value = perspective === 'locador' ? b.payout_cents : b.subtotal_cents;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="link"
      style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [styles.row, pressed && { opacity: 0.8 }, focused && focusRing]}>
      <View style={styles.dates}>
        <Text style={styles.dateText}>{dateRange(b.start_date, b.end_date)}</Text>
        <Text style={type.tiny}>{b.days} dia(s)</Text>
      </View>
      <View style={{ flex: 1, gap: space(1) }}>
        <Text style={type.heading} numberOfLines={1}>
          {b.equipment_name}
        </Text>
        <Text style={type.small} numberOfLines={1}>
          {perspective === 'locador' ? `Cliente: ${b.customer_name}` : `Locador: ${b.owner_name}`}
        </Text>
        <Badge label={bookingStatusLabel[b.status]} tone={statusTone(b.status)} />
      </View>
      <View style={{ alignItems: 'flex-end' }}>
        <Text style={styles.value}>{money(value)}</Text>
        <Text style={type.tiny}>{perspective === 'locador' ? 'você recebe' : 'total'}</Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', gap: space(3.5), paddingVertical: space(3.5), borderBottomWidth: 1, borderBottomColor: colors.linha, alignItems: 'center' },
  dates: { width: 78 },
  dateText: { fontFamily: fonts.bold, fontSize: 14, color: colors.terracota },
  value: { fontFamily: fonts.bold, fontSize: 15, color: colors.carvao, fontVariant: ['tabular-nums'] },
});
