import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';

import { api } from '@/api/client';
import type { Booking } from '@/api/types';
import { BookingRow } from '@/components/BookingRow';
import { AccountBar, Button, Empty, ErrorText, Loading, RequireAuth, Screen, T } from '@/components/ui';

export default function MyBookings() {
  return (
    <RequireAuth why="Suas pré-reservas e locações aparecem aqui.">
      <MyBookingsInner />
    </RequireAuth>
  );
}

function MyBookingsInner() {
  const router = useRouter();
  const [items, setItems] = useState<Booking[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      api.myBookings().then(setItems).catch((e) => setError((e as Error).message));
    }, []),
  );

  return (
    <Screen>
      <T v="title">Minhas locações</T>
      <ErrorText error={error} />
      {items === null ? (
        <Loading />
      ) : items.length === 0 ? (
        <Empty
          title="Você ainda não alugou nenhuma máquina"
          text="Busque pelo nome da máquina e veja primeiro as mais próximas."
          action={<Button label="Buscar máquinas" onPress={() => router.navigate('/')} />}
        />
      ) : (
        items.map((b) => <BookingRow key={b.id} b={b} perspective="cliente" onPress={() => router.push(`/booking/${b.id}`)} />)
      )}
      <AccountBar />
    </Screen>
  );
}
