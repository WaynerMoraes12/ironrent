import { Image } from 'expo-image';
import type { ReactNode } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { mediaUrl } from '@/api/client';
import { addDays, money, toBR, weekday } from '@/lib/format';
import { periodDays } from '@/lib/period';
import { colors, fonts, radius, space } from '@/theme';

/** Resumo fixo das etapas da reserva: a máquina, retirada e devolução, a conta e o total. */
export function ReservationSummary({
  name,
  city,
  photo,
  start,
  end,
  units,
  dailyRateCents,
  totalCents,
  footer,
}: {
  name: string;
  city: string;
  photo?: string | null;
  start: string;
  end: string;
  units: number;
  dailyRateCents: number;
  totalCents: number;
  footer?: ReactNode;
}) {
  const n = periodDays(start, end);
  return (
    <View style={styles.box} accessibilityLabel="Resumo da reserva">
      <Text style={styles.title}>Resumo da reserva</Text>
      <View style={styles.machine}>
        {photo ? (
          <View style={styles.thumb}>
            <Image source={mediaUrl(photo)} style={styles.img} contentFit="contain" accessible={false} />
          </View>
        ) : null}
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={styles.name}>{name}</Text>
          <Text style={styles.city}>Retirada em {city}</Text>
        </View>
      </View>
      <View style={styles.when}>
        <When label="Retirada" iso={start} />
        <When label="Devolução" iso={end} />
      </View>
      <View style={styles.bill}>
        <Line
          label={`${money(dailyRateCents)} × ${n} ${n === 1 ? 'diária' : 'diárias'}${units > 1 ? ` × ${units} unidades` : ''}`}
          value={money(dailyRateCents * n * units)}
        />
        <Line label="Taxa de serviço para o cliente" value={money(0)} />
      </View>
      <View style={styles.total}>
        <Text style={styles.totalLabel}>Total</Text>
        <Text style={styles.totalValue}>{money(totalCents)}</Text>
      </View>
      <Text style={styles.city}>
        {`Cancelamento grátis até ${toBR(addDays(start, -7))}. Até ${toBR(addDays(start, -2))}, metade volta; depois, nada volta (no máximo uma semana de diárias fica retida). Se a máquina for alugada de novo nas suas datas, a retenção volta para você quando o período terminar.`}
      </Text>
      {footer}
    </View>
  );
}

function When({ label, iso }: { label: string; iso: string }) {
  return (
    <View style={styles.whenBox}>
      <Text style={styles.whenLabel}>{label}</Text>
      <Text style={styles.whenDate}>{toBR(iso)}</Text>
      <Text style={styles.whenDay}>{weekday(iso)}</Text>
    </View>
  );
}

function Line({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.line}>
      <Text style={styles.lineLabel}>{label}</Text>
      <Text style={styles.lineValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    gap: space(4),
    padding: space(5),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
  },
  title: { fontFamily: fonts.display, fontSize: 24, lineHeight: 26, color: colors.barro },
  machine: { flexDirection: 'row', gap: space(3), alignItems: 'center' },
  thumb: {
    width: 84,
    height: 64,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.linha,
    padding: 4,
    backgroundColor: colors.branco,
  },
  img: { width: '100%', height: '100%' },
  name: { fontFamily: fonts.bold, fontSize: 16, lineHeight: 21, color: colors.carvao },
  city: { fontFamily: fonts.medium, fontSize: 13, color: colors.apagado },
  when: { flexDirection: 'row', gap: space(3) },
  whenBox: { flex: 1, padding: space(3), borderRadius: radius.md, backgroundColor: colors.areia, gap: 1 },
  whenLabel: { fontFamily: fonts.semibold, fontSize: 12, color: colors.apagado },
  whenDate: { fontFamily: fonts.bold, fontSize: 16, color: colors.carvao, fontVariant: ['tabular-nums'] },
  whenDay: { fontFamily: fonts.medium, fontSize: 12, color: colors.apagado },
  bill: { gap: space(2) },
  line: { flexDirection: 'row', justifyContent: 'space-between', gap: space(3) },
  lineLabel: { flex: 1, fontFamily: fonts.regular, fontSize: 14, color: colors.carvao },
  lineValue: { fontFamily: fonts.medium, fontSize: 14, color: colors.carvao, fontVariant: ['tabular-nums'] },
  total: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    paddingTop: space(3),
    borderTopWidth: 1,
    borderTopColor: colors.linha,
  },
  totalLabel: { fontFamily: fonts.bold, fontSize: 16, color: colors.carvao },
  totalValue: { fontFamily: fonts.display, fontSize: 32, lineHeight: 34, color: colors.barro, fontVariant: ['tabular-nums'] },
});
