import { Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import type { Booking, BookingStatus } from '@/api/types';
import { Badge } from '@/components/ui';
import { bookingStatusLabel, dateRange, money } from '@/lib/format';
import { unreadLabel } from '@/lib/messages';
import { colors, focusRing, fonts, radius, space, type } from '@/theme';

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

export function BookingRow({
  b,
  perspective,
  onPress,
  unread = 0,
}: {
  b: Booking;
  perspective: 'cliente' | 'locador';
  onPress: () => void;
  unread?: number;
}) {
  const news = unreadLabel(unread);
  const value = perspective === 'locador' ? b.payout_cents : b.subtotal_cents;
  const narrow = useWindowDimensions().width < 520;
  const price = (
    <View style={narrow ? styles.priceInline : { alignItems: 'flex-end' }}>
      <Text style={styles.value}>{money(value)}</Text>
      <Text style={type.tiny}>{perspective === 'locador' ? 'você recebe' : 'total'}</Text>
    </View>
  );
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="link"
      style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [
        styles.row,
        pressed && { opacity: 0.8 },
        focused && focusRing,
      ]}>
      <View style={styles.dates}>
        <Text style={styles.dateText}>{dateRange(b.start_date, b.end_date)}</Text>
        <Text style={type.tiny}>{b.days} dia(s)</Text>
      </View>
      <View style={{ flex: 1, gap: space(1) }}>
        <Text style={type.heading} numberOfLines={2}>
          {b.equipment_name}
        </Text>
        <Text style={type.small} numberOfLines={1}>
          {perspective === 'locador' ? `Cliente: ${b.customer_name}` : `Locador: ${b.owner_name}`}
        </Text>
        <View style={styles.badges}>
          <Badge label={bookingStatusLabel[b.status]} tone={statusTone(b.status)} />
          {news ? <Badge label={news} tone="bad" /> : null}
        </View>
        {narrow ? price : null}
      </View>
      {narrow ? null : price}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
  row: {
    flexDirection: 'row',
    gap: space(3.5),
    padding: space(4),
    alignItems: 'center',
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
  },
  dates: { width: 84, gap: 2, borderRightWidth: 1, borderRightColor: colors.linha, paddingRight: space(3) },
  dateText: { fontFamily: fonts.bold, fontSize: 14, lineHeight: 18, color: colors.terracota },
  priceInline: { flexDirection: 'row', alignItems: 'baseline', gap: space(1.5), marginTop: space(1) },
  value: { fontFamily: fonts.displayBlack, fontSize: 22, lineHeight: 24, color: colors.barro, fontVariant: ['tabular-nums'] },
});
