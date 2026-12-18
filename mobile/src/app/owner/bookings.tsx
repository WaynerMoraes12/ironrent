import { Stack, useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { View } from 'react-native';

import { api } from '@/api/client';
import type { Booking, BookingStatus } from '@/api/types';
import { BookingRow } from '@/components/BookingRow';
import { Empty, ErrorText, Loading, RequireAuth, Screen, T } from '@/components/ui';
import { space } from '@/theme';

const OPEN: BookingStatus[] = ['PRE_RESERVADA', 'PAGA', 'EM_ANDAMENTO', 'DEVOLVIDA', 'EM_DISPUTA'];

export default function ReceivedBookings() {
  return (
    <RequireAuth why="Entre para ver as locações das suas máquinas.">
      <Inner />
    </RequireAuth>
  );
}

function Inner() {
  const router = useRouter();
  const [items, setItems] = useState<Booking[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      api.received().then(setItems).catch((e) => setError((e as Error).message));
    }, []),
  );

  const open = items?.filter((b) => OPEN.includes(b.status)) ?? [];
  const closed = items?.filter((b) => !OPEN.includes(b.status)) ?? [];
  const row = (b: Booking) => <BookingRow key={b.id} b={b} perspective="locador" onPress={() => router.push(`/booking/${b.id}`)} />;

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Locações recebidas' }} />
      <ErrorText error={error} />
      {items === null ? (
        <Loading />
      ) : items.length === 0 ? (
        <Empty title="Nenhuma locação ainda" text="Quando alguém reservar uma das suas máquinas, ela aparece aqui." />
      ) : (
        <>
          <View>
            <T v="heading">Em aberto</T>
            {open.length ? open.map(row) : <T v="small">Nada em aberto agora.</T>}
          </View>
          {closed.length ? (
            <View style={{ gap: space(1) }}>
              <T v="heading">Encerradas</T>
              {closed.map(row)}
            </View>
          ) : null}
        </>
      )}
    </Screen>
  );
}
