import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Review } from '@/api/types';
import { Button, ErrorText, Field } from '@/components/ui';
import { colors, fonts, space, type } from '@/theme';

import { Stars } from './Stars';

const monthYear = (iso: string) =>
  new Date(iso).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric', timeZone: 'America/Sao_Paulo' });

/** Avaliações publicadas. showMachine: mostra de qual máquina é (na página do locador). */
export function ReviewList({ reviews, showMachine }: { reviews: Review[]; showMachine?: boolean }) {
  return (
    <View style={styles.list}>
      {reviews.map((r, i) => (
        <ReviewItem key={r.id} review={r} showMachine={showMachine} last={i === reviews.length - 1} />
      ))}
    </View>
  );
}

export function ReviewItem({
  review: r,
  showMachine,
  canReply,
  onReplied,
  last = true,
}: {
  review: Review;
  showMachine?: boolean;
  last?: boolean;
  canReply?: boolean;
  onReplied?: (r: Review) => void;
}) {
  return (
    <View style={[styles.item, last && styles.lastItem]}>
      <View style={styles.head}>
        <Stars value={r.rating} />
        <Text style={styles.author}>{r.author_name}</Text>
        <Text style={type.tiny}>{monthYear(r.created_at)}</Text>
      </View>
      {showMachine ? <Text style={styles.machine}>{r.equipment_name}</Text> : null}
      {r.comment ? <Text style={styles.comment}>{r.comment}</Text> : null}
      {r.owner_reply ? (
        <View style={styles.reply}>
          <Text style={styles.replyLabel}>Resposta do locador</Text>
          <Text style={styles.comment}>{r.owner_reply}</Text>
        </View>
      ) : canReply && onReplied ? (
        <ReplyForm review={r} onReplied={onReplied} />
      ) : null}
    </View>
  );
}

function ReplyForm({ review, onReplied }: { review: Review; onReplied: (r: Review) => void }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function send() {
    setBusy(true);
    setError(null);
    try {
      onReplied(await api.replyReview(review.id, text.trim()));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <View style={{ gap: space(2), marginTop: space(1) }}>
      <Field
        label="Responder (uma vez, aparece junto da avaliação)"
        value={text}
        onChangeText={setText}
        multiline
        maxLength={1000}
        placeholder="Agradeça ou explique o que aconteceu."
      />
      <ErrorText error={error} />
      <Button label="Publicar resposta" variant="secondary" onPress={send} loading={busy} disabled={text.trim().length < 2} />
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: space(3) },
  item: {
    gap: space(1.5),
    paddingBottom: space(3),
    borderBottomWidth: 1,
    borderBottomColor: colors.linha,
  },
  lastItem: { paddingBottom: 0, borderBottomWidth: 0 },
  head: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', columnGap: space(2.5), rowGap: space(1) },
  author: { fontFamily: fonts.bold, fontSize: 14, color: colors.carvao },
  machine: { fontFamily: fonts.semibold, fontSize: 13, color: colors.terracota },
  comment: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 22, color: colors.carvao },
  reply: {
    gap: space(1),
    marginTop: space(1),
    paddingLeft: space(3),
    borderLeftWidth: 3,
    borderLeftColor: colors.terracota,
  },
  replyLabel: { fontFamily: fonts.bold, fontSize: 12, color: colors.terracota },
});
