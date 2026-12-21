import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Balance, Booking, Equipment } from '@/api/types';
import { BookingRow } from '@/components/BookingRow';
import { useUnread } from '@/components/messages/useUnread';
import {
  AccountBar,
  Badge,
  Button,
  Card,
  Empty,
  ErrorText,
  Loading,
  PageTitle,
  Plate,
  PlateValue,
  RequireAuth,
  Screen,
  T,
} from '@/components/ui';
import { equipmentStatusLabel, equipmentTone, money } from '@/lib/format';
import { colors, focusRing, fonts, radius, space, type } from '@/theme';

export default function OwnerTab() {
  return (
    <RequireAuth why="Anuncie suas máquinas e acompanhe as locações e os repasses.">
      <Inner />
    </RequireAuth>
  );
}

function Inner() {
  const router = useRouter();
  const [equipments, setEquipments] = useState<Equipment[] | null>(null);
  const [received, setReceived] = useState<Booking[]>([]);
  const [balance, setBalance] = useState<Balance | null>(null);
  const [error, setError] = useState<string | null>(null);
  const unread = useUnread();

  useFocusEffect(
    useCallback(() => {
      Promise.all([api.myEquipments(), api.received(), api.balance()])
        .then(([e, r, bal]) => {
          setEquipments(e);
          setReceived(r);
          setBalance(bal);
        })
        .catch((e) => setError((e as Error).message));
    }, []),
  );

  if (equipments === null)
    return error ? (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    ) : (
      <Loading />
    );

  const needsYou = received.filter((b) => b.status === 'PAGA' || b.status === 'EM_ANDAMENTO');

  return (
    <Screen>
      <PageTitle title="Sou locador" subtitle="Suas máquinas, as locações em curso e o que você tem a receber." />

      {balance ? (
        <Plate style={styles.balance}>
          <View style={styles.balanceCell}>
            <PlateValue value={money(balance.pending_cents)} label="a receber, quando as locações em curso terminarem" />
          </View>
          <View style={styles.balanceCell}>
            <Text style={styles.available}>{money(balance.available_cents)}</Text>
            <Text style={styles.availableLabel}>já liberado para você</Text>
          </View>
        </Plate>
      ) : null}

      <Card title="Locações em curso" action={<Button label="Ver todas" variant="ghost" onPress={() => router.push('/owner/bookings')} />}>
        {needsYou.length ? (
          <View style={styles.list}>
            {needsYou.map((b) => (
              <BookingRow key={b.id} b={b} perspective="locador" unread={unread[b.id]} onPress={() => router.push(`/booking/${b.id}`)} />
            ))}
          </View>
        ) : (
          <T v="small">Nenhuma retirada ou devolução pendente.</T>
        )}
      </Card>

      <View style={{ gap: space(3) }}>
        <View style={styles.sectionHead}>
          <Text accessibilityRole="header" aria-level={2} style={styles.sectionTitle}>
            Minhas máquinas
          </Text>
        </View>
        {equipments.length === 0 ? (
          <Card>
            <Empty
              title="Anuncie sua primeira máquina"
              text="Cadastre os dados, grave um vídeo curto para provar que ela é sua e libere as datas."
            />
          </Card>
        ) : (
          equipments.map((eq) => (
            <Pressable
              key={eq.id}
              accessibilityRole="link"
              onPress={() => router.push(`/owner/equipment/${eq.id}`)}
              style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [
                styles.eqRow,
                pressed && { opacity: 0.85 },
                focused && focusRing,
              ]}>
              <View style={{ flex: 1, gap: space(1) }}>
                <Text style={type.heading} numberOfLines={1}>
                  {eq.name}
                </Text>
                <Text style={type.small} numberOfLines={1}>
                  {eq.city}, {eq.units} unidade(s)
                </Text>
                <Badge label={equipmentStatusLabel[eq.status]} tone={equipmentTone(eq.status)} />
              </View>
              <View style={{ alignItems: 'flex-end' }}>
                <Text style={styles.rate}>{money(eq.daily_rate_cents)}</Text>
                <Text style={type.tiny}>por dia</Text>
              </View>
            </Pressable>
          ))
        )}
        <Button label="Cadastrar máquina" onPress={() => router.push('/owner/equipment/new')} />
      </View>
      <ErrorText error={error} />
      <AccountBar />
    </Screen>
  );
}

const styles = StyleSheet.create({
  balance: { flexDirection: 'row', flexWrap: 'wrap', columnGap: space(8), rowGap: space(5) },
  balanceCell: { flexGrow: 1, flexBasis: 220, flexShrink: 1, minWidth: 0 },
  available: { fontFamily: fonts.displayBlack, fontSize: 38, lineHeight: 40, color: '#B9D58F', fontVariant: ['tabular-nums'] },
  availableLabel: { fontFamily: fonts.medium, fontSize: 13, lineHeight: 18, color: colors.sobreEscuroApagado, marginTop: 2 },
  list: { gap: space(2.5) },
  sectionHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: space(2) },
  sectionTitle: { fontFamily: fonts.displayBlack, fontSize: 30, lineHeight: 32, color: colors.barro },
  eqRow: {
    flexDirection: 'row',
    gap: space(3.5),
    padding: space(4),
    alignItems: 'center',
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1.5,
    borderColor: colors.linha,
  },
  rate: { fontFamily: fonts.displayBlack, fontSize: 22, lineHeight: 24, color: colors.barro, fontVariant: ['tabular-nums'] },
});
