import { useState } from 'react';
import { View } from 'react-native';

import { api } from '@/api/client';
import type { Booking, Review } from '@/api/types';
import { Button, Card, ErrorText, Field, Notice, T } from '@/components/ui';
import { canReview, reviewDeadline } from '@/lib/reviews';
import { space } from '@/theme';

import { ReviewItem } from './ReviewList';
import { StarInput } from './Stars';

/** Na página da locação: o cliente avalia; o locador vê a avaliação e responde. */
export function ReviewBox({
  booking: b,
  viewer,
  onChange,
}: {
  booking: Booking;
  viewer: 'customer' | 'owner' | 'other';
  onChange: (r: Review) => void;
}) {
  if (b.review) {
    return (
      <Card title={viewer === 'customer' ? 'Sua avaliação' : 'Avaliação do cliente'}>
        <ReviewItem review={b.review} canReply={viewer === 'owner' && !b.review.hidden} onReplied={onChange} />
        {b.review.hidden ? (
          <T v="small">A moderação escondeu esta avaliação do anúncio. Ela não conta na nota e só aparece aqui, para as partes.</T>
        ) : viewer === 'owner' ? (
          <ReportReview reviewId={b.review.id} />
        ) : null}
      </Card>
    );
  }
  if (viewer === 'customer' && canReview(b)) return <ReviewForm booking={b} onDone={onChange} />;
  return null;
}

/** O locador não apaga avaliação: denuncia o que for ofensivo ou de outra locação, e a moderação decide. */
function ReportReview({ reviewId }: { reviewId: number }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      await api.reportReview(reviewId, reason.trim());
      setSent(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (sent) return <Notice tone="ok">Denúncia enviada. A moderação lê e decide se a avaliação fica no anúncio.</Notice>;
  if (!open)
    return <Button label="Denunciar esta avaliação" variant="ghost" onPress={() => setOpen(true)} style={{ alignSelf: 'flex-start' }} />;
  return (
    <View style={{ gap: space(2) }}>
      <T v="small">
        Denuncie se a avaliação tem ofensa, dado pessoal ou fala de outra locação. Nota baixa por si só não é motivo: nesse caso, responda
        acima.
      </T>
      <Field label="O que há de errado" value={reason} onChangeText={setReason} multiline maxLength={1000} />
      <ErrorText error={error} />
      <View style={{ flexDirection: 'row', gap: space(2), flexWrap: 'wrap' }}>
        <Button label="Enviar denúncia" variant="secondary" onPress={send} loading={busy} disabled={reason.trim().length < 3} />
        <Button label="Cancelar" variant="ghost" onPress={() => setOpen(false)} />
      </View>
    </View>
  );
}

function ReviewForm({ booking: b, onDone }: { booking: Booking; onDone: (r: Review) => void }) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      onDone(await api.review(b.id, rating, comment.trim()));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Como foi a locação?">
      <View style={{ gap: space(3) }}>
        <T v="small">
          A nota aparece no anúncio e na página do locador e ajuda quem vai alugar depois. Dá para avaliar até{' '}
          {reviewDeadline(b.review_until!)}.
        </T>
        <StarInput value={rating} onChange={setRating} />
        <Field
          label="Comentário (opcional)"
          value={comment}
          onChangeText={setComment}
          multiline
          maxLength={1000}
          placeholder="Estado da máquina, pontualidade da entrega, atendimento."
        />
        <ErrorText error={error} />
        <Button label="Publicar avaliação" onPress={send} loading={busy} disabled={rating === 0} />
      </View>
    </Card>
  );
}
