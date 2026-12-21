import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';

import { api } from '@/api/client';
import type { Booking } from '@/api/types';
import { BookingRow } from '@/components/BookingRow';
import { useUnread } from '@/components/messages/useUnread';
import { AccountBar, Button, Empty, ErrorText, Loading, PageTitle, RequireAuth, Screen } from '@/components/ui';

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
  const unread = useUnread();

  useFocusEffect(
    useCallback(() => {
      api
        .myBookings()
        .then(setItems)
        .catch((e) => setError((e as Error).message));
    }, []),
  );

  return (
    <Screen>
      <PageTitle title="Minhas locações" subtitle="Pré-reservas, locações em andamento e o histórico das máquinas que você alugou." />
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
        items.map((b) => <BookingRow key={b.id} b={b} perspective="cliente" unread={unread[b.id]} onPress={() => router.push(`/booking/${b.id}`)} />)
      )}
      <AccountBar />
    </Screen>
  );
}
