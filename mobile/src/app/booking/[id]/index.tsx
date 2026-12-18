import { Stack, useFocusEffect, useLocalSearchParams, useRouter, type Href } from 'expo-router';
import { useCallback, useState } from 'react';
import { Image, StyleSheet, View } from 'react-native';

import { api, mediaUrl } from '@/api/client';
import type { Booking } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { statusTone } from '@/components/BookingRow';
import { Badge, Button, Divider, ErrorText, Field, Loading, Notice, RequireAuth, Row, Screen, T } from '@/components/ui';
import { bookingStatusLabel, damageStatusLabel, dateRange, money, pct, shortDate, today } from '@/lib/format';
import { colors, radius, space } from '@/theme';

export default function BookingScreen() {
  return (
    <RequireAuth why="Entre para ver esta locação.">
      <BookingInner />
    </RequireAuth>
  );
}

function BookingInner() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [b, setB] = useState<Booking | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const [showReason, setShowReason] = useState<'contest' | 'report' | null>(null);

  const load = useCallback(() => {
    api.booking(Number(id)).then(setB).catch((e) => setError((e as Error).message));
  }, [id]);
  useFocusEffect(load);

  if (!b) return error ? <Screen><ErrorText error={error} /></Screen> : <Loading />;

  const isCustomer = user?.id === b.customer_id;
  const isOwner = user?.id === b.owner_id;
  const now = today();

  async function act(key: string, fn: () => Promise<Booking>) {
    setBusy(key);
    setError(null);
    try {
      setB(await fn());
      setShowReason(null);
      setReason('');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const damageTotal = b.damage_amount_cents;

  return (
    <Screen>
      <Stack.Screen options={{ title: `Locação nº ${b.id}` }} />
      <View style={{ gap: space(2) }}>
        <Badge label={bookingStatusLabel[b.status]} tone={statusTone(b.status)} />
        <T v="title">{b.equipment_name}</T>
        <T v="body">
          {dateRange(b.start_date, b.end_date)} ({b.days} dia(s)), {b.units} unidade(s), em {b.equipment_city}.
        </T>
        <T v="small">{isOwner ? `Cliente: ${b.customer_name}` : `Locador: ${b.owner_name}`}</T>
      </View>

      <View style={styles.box}>
        <Row label={`${money(b.daily_rate_cents)} × ${b.days} dia(s) × ${b.units}`} value={money(b.subtotal_cents)} />
        {b.extra_days > 0 ? <Row label={`Diárias extras (${b.extra_days} dia(s) de atraso)`} value={money(b.extra_subtotal_cents)} /> : null}
        {isOwner ? (
          <>
            <Row label={`Taxa da plataforma (${pct(b.fee_bps)})`} value={`− ${money(b.fee_cents)}`} />
            <Divider />
            <Row label="Você recebe" value={money(b.payout_cents)} strong />
            <T v="small">O repasse é liberado quando a locação é concluída.</T>
          </>
        ) : (
          <>
            <Divider />
            <Row label="Total" value={money(b.subtotal_cents + b.extra_subtotal_cents)} strong />
          </>
        )}
      </View>

      {b.damage_items.length > 0 || b.damage_status !== 'NENHUM' ? (
        <View style={{ gap: space(2.5) }}>
          <T v="heading">Laudo de danos</T>
          <Badge label={damageStatusLabel[b.damage_status]} tone={b.damage_status === 'PENDENTE' ? 'warn' : 'neutral'} />
          {b.damage_items.map((d) => (
            <View key={d.unit_index} style={styles.damage}>
              <Row label={`Unidade ${d.unit_index + 1}: ${pct(d.pct_bps)} de dano`} value={money(Math.round((b.declared_value_cents * d.pct_bps) / 10000))} />
              {d.description ? <T v="small">{d.description}</T> : null}
              {d.photo_url ? <Image source={{ uri: mediaUrl(d.photo_url) }} style={styles.photo} accessibilityLabel={`Foto do dano na unidade ${d.unit_index + 1}`} /> : null}
            </View>
          ))}
          <Row label={`Total do dano (sobre ${money(b.declared_value_cents)} declarados)`} value={money(damageTotal)} strong />
          {b.dispute_reason ? <Notice title="Motivo informado pelo cliente">{b.dispute_reason}</Notice> : null}
        </View>
      ) : null}

      <ErrorText error={error} />

      {/* Ações do cliente */}
      {isCustomer && b.status === 'PRE_RESERVADA' ? (
        <Button label="Pagar agora" onPress={() => router.push(`/booking/${b.id}/pay`)} />
      ) : null}
      {isCustomer && (b.status === 'PRE_RESERVADA' || (b.status === 'PAGA' && now < b.start_date)) ? (
        <Button label="Cancelar locação" variant="secondary" loading={busy === 'cancel'} onPress={() => act('cancel', () => api.cancel(b.id))} />
      ) : null}
      {isCustomer && b.status === 'PAGA' && now >= b.start_date ? (
        <T v="small">A partir do dia da retirada o cancelamento não é mais possível pelo app.</T>
      ) : null}
      {isCustomer && b.status === 'DEVOLVIDA' && b.damage_status === 'PENDENTE' ? (
        <View style={{ gap: space(3) }}>
          <Notice tone="warn" title="O locador registrou danos na devolução">
            {`Aceite para pagar ${money(damageTotal)} e encerrar a locação, ou conteste para a administração analisar.`}
          </Notice>
          <Button label={`Aceitar e pagar ${money(damageTotal)}`} loading={busy === 'accept'} onPress={() => act('accept', () => api.acceptDamage(b.id))} />
          <Button label="Contestar o laudo" variant="secondary" onPress={() => setShowReason('contest')} />
        </View>
      ) : null}
      {isCustomer && b.status === 'EM_ANDAMENTO' && now > b.end_date ? (
        <Button label="Já devolvi, mas o locador não registrou" variant="secondary" onPress={() => setShowReason('report')} />
      ) : null}
      {showReason ? (
        <View style={{ gap: space(3) }}>
          <Field
            label={showReason === 'contest' ? 'Por que você discorda do laudo?' : 'Quando e como você devolveu?'}
            value={reason}
            onChangeText={setReason}
            multiline
          />
          <Button
            label={showReason === 'contest' ? 'Enviar contestação' : 'Informar devolução'}
            disabled={reason.trim().length < 3}
            loading={busy === 'reason'}
            onPress={() => act('reason', () => (showReason === 'contest' ? api.contestDamage(b.id, reason) : api.reportReturn(b.id, reason)))}
          />
        </View>
      ) : null}

      {/* Ações do locador */}
      {isOwner && b.status === 'PAGA' ? (
        <View style={{ gap: space(3) }}>
          <Button
            label="Registrar retirada"
            disabled={now < b.start_date}
            loading={busy === 'start'}
            onPress={() => act('start', () => api.startBooking(b.id))}
            accessibilityHint={`Disponível a partir de ${shortDate(b.start_date)}`}
          />
          {now < b.start_date ? <T v="small">A retirada pode ser registrada a partir de {shortDate(b.start_date)}.</T> : null}
          {now > b.start_date ? (
            <Button label="Cliente não compareceu" variant="secondary" loading={busy === 'noshow'} onPress={() => act('noshow', () => api.noShow(b.id))} />
          ) : null}
          <Button label="Cancelar e reembolsar o cliente" variant="ghost" loading={busy === 'cancel'} onPress={() => act('cancel', () => api.cancel(b.id))} />
        </View>
      ) : null}
      {isOwner && b.status === 'EM_ANDAMENTO' ? (
        <Button label="Registrar devolução" onPress={() => router.push(`/owner/return/${b.id}` as Href)} />
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  box: { gap: space(3), padding: space(4), backgroundColor: colors.superficie, borderRadius: radius.md, borderWidth: 1, borderColor: colors.linha },
  damage: { gap: space(1.5), paddingLeft: space(3), borderLeftWidth: 3, borderLeftColor: colors.ambar },
  photo: { width: 220, height: 150, borderRadius: radius.md, backgroundColor: colors.linha },
});
