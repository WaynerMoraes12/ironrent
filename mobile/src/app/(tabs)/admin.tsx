import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';

import { api } from '@/api/client';
import type { AdminPhoto, Booking, Equipment } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { ChargeContestCard } from '@/components/admin/ChargeContestCard';
import { DisputeCard } from '@/components/admin/DisputeCard';
import { LeadsPanel } from '@/components/admin/LeadsPanel';
import { MoneyPanel } from '@/components/admin/MoneyPanel';
import { PhotoReviewCard } from '@/components/admin/PhotoReviewCard';
import { ReviewCard } from '@/components/admin/ReviewCard';
import { ReviewModerationPanel } from '@/components/admin/ReviewModerationPanel';
import { Card, Choice, Empty, ErrorText, Loading, Notice, PageTitle, RequireAuth, Screen } from '@/components/ui';

type View = 'fila' | 'fotos' | 'disputas' | 'avaliacoes' | 'dinheiro' | 'contatos';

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
  const [photos, setPhotos] = useState<AdminPhoto[] | null>(null);
  const [reported, setReported] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!user?.is_admin) return;
    Promise.all([api.adminQueue(), api.disputes(), api.pendingPhotos(), api.moderationReviews('denunciadas')])
      .then(([q, d, p, r]) => {
        setQueue(q);
        setDisputes(d);
        setPhotos(p);
        setReported(r.length);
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
  if (queue === null || disputes === null || photos === null)
    return error ? (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    ) : (
      <Loading />
    );

  const done = (msg: string) => {
    setMessage(msg);
    load();
  };

  return (
    <Screen maxWidth={960}>
      <PageTitle
        title="Moderação"
        subtitle="Anúncios, fotos, disputas, avaliações denunciadas, dinheiro parado e contatos que chegaram pelo site."
      />
      <Choice<View>
        value={view}
        onChange={(v) => {
          setView(v);
          setMessage(null);
        }}
        options={[
          { value: 'fila', label: `Anúncios em análise (${queue.length})` },
          { value: 'fotos', label: `Fotos novas (${photos.length})` },
          { value: 'disputas', label: `Disputas (${disputes.length})` },
          { value: 'avaliacoes', label: `Avaliações (${reported ?? 0})` },
          { value: 'dinheiro', label: 'Dinheiro travado' },
          { value: 'contatos', label: 'Contatos do site' },
        ]}
      />
      {message ? <Notice tone="ok">{message}</Notice> : null}
      <ErrorText error={error} />

      {view === 'contatos' ? (
        <LeadsPanel />
      ) : view === 'avaliacoes' ? (
        <ReviewModerationPanel onDone={done} />
      ) : view === 'dinheiro' ? (
        <MoneyPanel onDone={setMessage} />
      ) : view === 'fila' ? (
        queue.length ? (
          queue.map((eq) => <ReviewCard key={eq.id} eq={eq} onDone={done} />)
        ) : (
          <Card>
            <Empty title="Fila vazia" text="Nenhum anúncio esperando análise." />
          </Card>
        )
      ) : view === 'fotos' ? (
        photos.length ? (
          photos.map((p) => <PhotoReviewCard key={p.photo.id} item={p} onDone={done} />)
        ) : (
          <Card>
            <Empty title="Nenhuma foto nova" text="Fotos enviadas em anúncios já aprovados aparecem aqui antes de irem ao ar." />
          </Card>
        )
      ) : disputes.length ? (
        disputes.map((b) =>
          b.charge_contest === 'ABERTA' ? (
            <ChargeContestCard key={`c${b.id}`} b={b} onDone={done} />
          ) : (
            <DisputeCard key={b.id} b={b} onDone={done} />
          ),
        )
      ) : (
        <Card>
          <Empty title="Nenhuma disputa aberta" />
        </Card>
      )}
    </Screen>
  );
}
