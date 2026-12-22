/** Avaliações na moderação: denúncias dos locadores, as mais recentes e as escondidas. */
import { useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { AdminReview, ReviewModerationView } from '@/api/types';
import { Stars } from '@/components/reviews/Stars';
import { Badge, Button, Choice, Empty, ErrorText, Field, Loading, T } from '@/components/ui';
import { toBR } from '@/lib/format';
import { colors, fonts, radius, space } from '@/theme';

const EMPTY: Record<ReviewModerationView, { title: string; text: string }> = {
  denunciadas: { title: 'Nenhuma denúncia aberta', text: 'Quando um locador denunciar uma avaliação, ela aparece aqui para você decidir.' },
  recentes: { title: 'Nenhuma avaliação ainda', text: 'As avaliações dos clientes aparecem aqui assim que são publicadas.' },
  escondidas: { title: 'Nenhuma avaliação escondida', text: 'Avaliações escondidas pela moderação ficam aqui e podem voltar ao ar.' },
};

export function ReviewModerationPanel({ onDone }: { onDone: (msg: string) => void }) {
  const [view, setView] = useState<ReviewModerationView>('denunciadas');
  const [items, setItems] = useState<AdminReview[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .moderationReviews(view)
      .then(setItems)
      .catch((e) => setError((e as Error).message));
  }, [view]);
  useEffect(load, [load]);

  const done = (msg: string) => {
    onDone(msg);
    load();
  };

  return (
    <View style={{ gap: space(4) }}>
      <Choice<ReviewModerationView>
        value={view}
        onChange={(v) => {
          setItems(null);
          setError(null);
          setView(v);
        }}
        options={[
          { value: 'denunciadas', label: 'Denunciadas' },
          { value: 'recentes', label: 'Mais recentes' },
          { value: 'escondidas', label: 'Escondidas' },
        ]}
      />
      <ErrorText error={error} />
      {items === null ? (
        error ? null : (
          <Loading />
        )
      ) : items.length ? (
        items.map((r) => <ModerationCard key={r.id} review={r} onDone={done} onError={setError} />)
      ) : (
        <Empty {...EMPTY[view]} />
      )}
    </View>
  );
}

function ModerationCard({
  review: r,
  onDone,
  onError,
}: {
  review: AdminReview;
  onDone: (msg: string) => void;
  onError: (e: string) => void;
}) {
  const router = useRouter();
  const [hiding, setHiding] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const openReport = r.reported_at && !r.report_closed_at && !r.hidden;

  async function act(fn: () => Promise<unknown>, msg: string) {
    setBusy(true);
    try {
      await fn();
      onDone(msg);
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <View style={styles.card}>
      <View style={styles.head}>
        <Stars value={r.rating} />
        <Text style={styles.author}>{r.author_name}</Text>
        <T v="tiny">{toBR(r.created_at)}</T>
        <View style={{ flex: 1 }} />
        {r.hidden ? <Badge label="Escondida" tone="neutral" /> : openReport ? <Badge label="Denúncia aberta" tone="warn" /> : null}
      </View>
      <T v="small">
        {r.equipment_name}, de {r.owner_name}
      </T>
      <Text style={styles.comment}>{r.comment || 'Sem comentário, só a nota.'}</Text>
      {r.owner_reply ? (
        <View style={styles.quote}>
          <Text style={styles.label}>Resposta do locador</Text>
          <Text style={styles.comment}>{r.owner_reply}</Text>
        </View>
      ) : null}
      {r.report_reason ? (
        <View style={[styles.quote, styles.reportQuote]}>
          <Text style={[styles.label, { color: colors.carvao }]}>Denúncia do locador, {toBR(r.reported_at!)}</Text>
          <Text style={styles.comment}>{r.report_reason}</Text>
        </View>
      ) : null}
      {r.hidden && r.hidden_reason ? <T v="small">Escondida porque: {r.hidden_reason}</T> : null}

      {hiding ? (
        <View style={{ gap: space(2) }}>
          <Field
            label="Por que esconder (o cliente e o locador veem este motivo)"
            value={reason}
            onChangeText={setReason}
            multiline
            maxLength={500}
            placeholder="Ex.: linguagem ofensiva; avaliação de outra máquina."
          />
          <View style={styles.actions}>
            <Button
              label="Esconder do anúncio"
              loading={busy}
              disabled={reason.trim().length < 3}
              onPress={() => act(() => api.hideReview(r.id, reason.trim()), 'Avaliação escondida. A nota saiu da média do anúncio.')}
            />
            <Button label="Cancelar" variant="ghost" onPress={() => setHiding(false)} />
          </View>
        </View>
      ) : (
        <View style={styles.actions}>
          {r.hidden ? (
            <Button
              label="Mostrar de novo"
              variant="secondary"
              loading={busy}
              onPress={() => act(() => api.showReview(r.id), 'Avaliação de volta ao anúncio, e a nota voltou a contar.')}
            />
          ) : (
            <>
              <Button label="Esconder" variant={openReport ? 'primary' : 'secondary'} onPress={() => setHiding(true)} />
              {openReport ? (
                <Button
                  label="Manter no ar"
                  variant="secondary"
                  loading={busy}
                  onPress={() => act(() => api.keepReview(r.id), 'Denúncia encerrada. A avaliação continua no anúncio.')}
                />
              ) : null}
            </>
          )}
          <Button
            label="Ver a locação"
            variant="ghost"
            onPress={() => router.push({ pathname: '/booking/[id]', params: { id: String(r.booking_id) } })}
          />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: space(2.5),
    padding: space(5),
    borderRadius: radius.lg,
    backgroundColor: colors.superficie,
    borderWidth: 1,
    borderColor: colors.linha,
  },
  head: { flexDirection: 'row', alignItems: 'center', gap: space(2.5), flexWrap: 'wrap' },
  author: { fontFamily: fonts.bold, fontSize: 14, color: colors.carvao },
  comment: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 22, color: colors.carvao },
  quote: { gap: space(1), paddingLeft: space(3), borderLeftWidth: 3, borderLeftColor: colors.terracota },
  reportQuote: { borderLeftColor: colors.ambar },
  label: { fontFamily: fonts.bold, fontSize: 12, color: colors.terracota },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: space(2),
    marginTop: space(1),
    paddingTop: space(3),
    borderTopWidth: 1,
    borderTopColor: colors.linha,
  },
});
