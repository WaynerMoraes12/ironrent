import { Stack, useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { View } from 'react-native';

import { api } from '@/api/client';
import type { Booking, BookingStatus } from '@/api/types';
import { BookingRow } from '@/components/BookingRow';
import { useUnread } from '@/components/messages/useUnread';
import { BackLink } from '@/components/BackLink';
import { Card, Empty, ErrorText, Loading, PageTitle, RequireAuth, Screen, T } from '@/components/ui';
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
      api
        .received()
        .then(setItems)
        .catch((e) => setError((e as Error).message));
    }, []),
  );

  const unread = useUnread();
  const open = items?.filter((b) => OPEN.includes(b.status)) ?? [];
  const closed = items?.filter((b) => !OPEN.includes(b.status)) ?? [];
  const row = (b: Booking) => <BookingRow key={b.id} b={b} perspective="locador" unread={unread[b.id]} onPress={() => router.push(`/booking/${b.id}`)} />;

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Locações recebidas' }} />
      <BackLink href="/owner" label="Área do locador" />
      <PageTitle title="Locações recebidas" subtitle="Todas as reservas das suas máquinas, das em aberto às encerradas." />
      <ErrorText error={error} />
      {items === null ? (
        <Loading />
      ) : items.length === 0 ? (
        <Card>
          <Empty title="Nenhuma locação ainda" text="Quando alguém reservar uma das suas máquinas, ela aparece aqui." />
        </Card>
      ) : (
        <>
          <Card title="Em aberto">{open.length ? <View>{open.map(row)}</View> : <T v="small">Nada em aberto agora.</T>}</Card>
          {closed.length ? (
            <Card title="Encerradas">
              <View style={{ gap: space(1) }}>{closed.map(row)}</View>
            </Card>
          ) : null}
        </>
      )}
    </Screen>
  );
}
