import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';

import { api } from '@/api/client';
import type { Booking, Equipment } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { DisputeCard } from '@/components/admin/DisputeCard';
import { ReviewCard } from '@/components/admin/ReviewCard';
import { Choice, Empty, ErrorText, Loading, Notice, RequireAuth, Screen, T } from '@/components/ui';

type View = 'fila' | 'disputas';

export default function AdminTab() {
  return (
    <RequireAuth why="Área da moderação.">
      <Inner />
    </RequireAuth>
  );
}

function Inner() {
  const { user } = useAuth();
  const [view, setView] = useState<View>('fila');
  const [queue, setQueue] = useState<Equipment[] | null>(null);
  const [disputes, setDisputes] = useState<Booking[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!user?.is_admin) return;
    Promise.all([api.adminQueue(), api.disputes()])
      .then(([q, d]) => {
        setQueue(q);
        setDisputes(d);
      })
      .catch((e) => setError((e as Error).message));
  }, [user?.is_admin]);
  useFocusEffect(load);

  if (!user?.is_admin)
    return (
      <Screen>
        <Empty title="Acesso restrito" text="Esta área é só para a equipe de moderação." />
      </Screen>
    );
  if (queue === null || disputes === null) return error ? <Screen><ErrorText error={error} /></Screen> : <Loading />;

  const done = (msg: string) => {
    setMessage(msg);
    load();
  };

  return (
    <Screen>
      <T v="title">Moderação</T>
      <Choice<View>
        value={view}
        onChange={(v) => {
          setView(v);
          setMessage(null);
        }}
        options={[
          { value: 'fila', label: `Anúncios em análise (${queue.length})` },
          { value: 'disputas', label: `Disputas (${disputes.length})` },
        ]}
      />
      {message ? <Notice tone="ok">{message}</Notice> : null}
      <ErrorText error={error} />

      {view === 'fila' ? (
        queue.length ? (
          queue.map((eq) => <ReviewCard key={eq.id} eq={eq} onDone={done} />)
        ) : (
          <Empty title="Fila vazia" text="Nenhum anúncio esperando análise." />
        )
      ) : disputes.length ? (
        disputes.map((b) => <DisputeCard key={b.id} b={b} onDone={done} />)
      ) : (
        <Empty title="Nenhuma disputa aberta" />
      )}
    </Screen>
  );
}
