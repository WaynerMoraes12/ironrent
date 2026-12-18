import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Balance, Booking, Equipment } from '@/api/types';
import { BookingRow } from '@/components/BookingRow';
import { AccountBar, Badge, Button, Empty, ErrorText, Loading, RequireAuth, Screen, T } from '@/components/ui';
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

  if (equipments === null) return error ? <Screen><ErrorText error={error} /></Screen> : <Loading />;

  const needsYou = received.filter((b) => b.status === 'PAGA' || b.status === 'EM_ANDAMENTO');

  return (
    <Screen>
      <T v="title">Sou locador</T>

      {balance ? (
        <View style={styles.balance}>
          <View style={styles.balanceCell}>
            <Text style={styles.balanceValue}>{money(balance.pending_cents)}</Text>
            <T v="small">a receber, quando as locações em curso terminarem</T>
          </View>
          <View style={styles.balanceCell}>
            <Text style={[styles.balanceValue, { color: colors.oliva }]}>{money(balance.available_cents)}</Text>
            <T v="small">já liberado para você</T>
          </View>
        </View>
      ) : null}

      <View>
        <View style={styles.sectionHead}>
          <T v="heading">Locações em curso</T>
          <Button label="Ver todas" variant="ghost" onPress={() => router.push('/owner/bookings')} />
        </View>
        {needsYou.length ? (
          needsYou.map((b) => <BookingRow key={b.id} b={b} perspective="locador" onPress={() => router.push(`/booking/${b.id}`)} />)
        ) : (
          <T v="small">Nenhuma retirada ou devolução pendente.</T>
        )}
      </View>

      <View style={{ gap: space(2) }}>
        <View style={styles.sectionHead}>
          <T v="heading">Minhas máquinas</T>
        </View>
        {equipments.length === 0 ? (
          <Empty
            title="Anuncie sua primeira máquina"
            text="Cadastre os dados, grave um vídeo curto para provar que ela é sua e libere as datas."
          />
        ) : (
          equipments.map((eq) => (
            <Pressable
              key={eq.id}
              accessibilityRole="link"
              onPress={() => router.push(`/owner/equipment/${eq.id}`)}
              style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [styles.eqRow, pressed && { opacity: 0.8 }, focused && focusRing]}>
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
  balance: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3) },
  balanceCell: {
    flexGrow: 1,
    flexBasis: 200,
    gap: space(1),
    padding: space(4),
    borderRadius: radius.md,
    backgroundColor: colors.superficie,
    borderWidth: 1,
    borderColor: colors.linha,
  },
  balanceValue: { fontFamily: fonts.black, fontSize: 28, lineHeight: 34, color: colors.argila, fontVariant: ['tabular-nums'] },
  sectionHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  eqRow: { flexDirection: 'row', gap: space(3.5), paddingVertical: space(3.5), borderBottomWidth: 1, borderBottomColor: colors.linha, alignItems: 'center' },
  rate: { fontFamily: fonts.bold, fontSize: 15, color: colors.carvao, fontVariant: ['tabular-nums'] },
});
