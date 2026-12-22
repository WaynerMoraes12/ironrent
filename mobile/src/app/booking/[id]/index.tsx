import { Stack, useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Image, Linking, StyleSheet, Text, View } from 'react-native';

import { api, mediaUrl } from '@/api/client';
import type { Booking } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { statusTone } from '@/components/BookingRow';
import { MessageThread } from '@/components/messages/MessageThread';
import { formatHours } from '@/lib/rentalRules';
import { CancelFeeNote, CustomerCancel, ExtendBox, HourMeterCard, OwnerPickup } from '@/components/booking/RentalRules';
import { Timeline } from '@/components/booking/Timeline';
import { ReviewBox } from '@/components/reviews/ReviewBox';
import { Badge, Button, Card, Divider, ErrorText, Field, Loading, Notice, PageTitle, RequireAuth, Row, Screen, T } from '@/components/ui';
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
  const [showReason, setShowReason] = useState<'contest' | 'report' | 'charge' | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [loadedAt, setLoadedAt] = useState(0); // hora da última leitura: o prazo de contestação é conferido contra ela

  const load = useCallback(() => {
    api
      .booking(Number(id))
      .then((bk) => {
        setB(bk);
        setLoadedAt(Date.now());
      })
      .catch((e) => setError((e as Error).message));
  }, [id]);
  useFocusEffect(load);

  if (!b)
    return error ? (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    ) : (
      <Loading />
    );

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
  const noShow = b.cancelled_by === 'NO_SHOW';
  const firstDay = b.daily_rate_cents * b.units; // retida no não comparecimento
  const contestOpen =
    b.charge_contest === null && b.charge_contest_until !== null && loadedAt <= new Date(b.charge_contest_until).getTime();
  // depois de revertidas, extra_days já foi corrigido: o texto não usa a contagem
  const chargeLabel = noShow
    ? 'o não comparecimento registrado pelo locador'
    : b.charge_contest === 'REVERTIDA'
      ? 'a cobrança do locador'
      : `a cobrança de ${[
          b.extra_days > 0 ? `${b.extra_days} diária(s) extra(s)` : '',
          b.extra_hours > 0 ? `${formatHours(b.extra_hours)} além da franquia` : '',
        ]
          .filter(Boolean)
          .join(' e ')}`;
  const penaltyPending = b.owner_penalty_cents - b.owner_penalty_paid_cents;
  // prorrogações pagas: cada uma é uma cobrança à parte (as diárias devolvidas saem de unused_refund_cents)
  const extensionCents = b.charge_requests
    .filter((c) => c.kind === 'PRORROGACAO' && c.status === 'PAGA')
    .reduce((sum, c) => sum + c.amount_cents, 0);

  return (
    <Screen>
      <Stack.Screen options={{ title: `Locação nº ${b.id}` }} />
      <View style={{ gap: space(2.5) }}>
        <Badge label={bookingStatusLabel[b.status]} tone={statusTone(b.status)} />
        <PageTitle
          title={b.equipment_name}
          subtitle={`${dateRange(b.start_date, b.end_date)} (${b.days} dia(s)), ${b.units} unidade(s), em ${b.equipment_city}.`}>
          <T v="small">{isOwner ? `Cliente: ${b.customer_name}` : `Locador: ${b.owner_name}`}</T>
          {(isOwner ? b.customer_phone : b.owner_phone) ? (
            <T v="small">
              Telefone:{' '}
              <T v="small" style={{ color: colors.terracota, textDecorationLine: 'underline' }}>
                <Text accessibilityRole="link" onPress={() => Linking.openURL(`tel:${isOwner ? b.customer_phone : b.owner_phone}`)}>
                  {isOwner ? b.customer_phone : b.owner_phone}
                </Text>
              </T>
            </T>
          ) : null}
        </PageTitle>
      </View>

      <Timeline status={b.status} />
      {b.status === 'PAGA' && !isOwner ? (
        <Notice tone="ok" title="Reserva confirmada">
          O pagamento entrou e a máquina é sua nas datas escolhidas. Combine a retirada com o locador pela conversa abaixo.
        </Notice>
      ) : null}

      <Card style={{ gap: space(3) }}>
        <Row label={`${money(b.daily_rate_cents)} × ${b.days - b.extended_days} dia(s) × ${b.units}`} value={money(b.subtotal_cents)} />
        {b.extended_days > 0 ? <Row label={`Prorrogação (${b.extended_days} dia(s))`} value={money(extensionCents)} /> : null}
        {b.extra_days > 0 ? (
          <Row label={`Diárias extras (${b.extra_days} dia(s) de atraso)`} value={money(b.extra_subtotal_cents)} />
        ) : null}
        {b.extra_hours_cents > 0 ? (
          <Row label={`Horas além da franquia (${formatHours(b.extra_hours)})`} value={money(b.extra_hours_cents)} />
        ) : null}
        {b.unused_days > 0 ? (
          <Row label={`Devolução antecipada: ${b.unused_days} diária(s) devolvida(s)`} value={`− ${money(b.unused_refund_cents)}`} />
        ) : null}
        {b.owner_penalty_cents > 0 ? (
          <Row
            label={isOwner ? 'Multa por cancelar (sai do seu saldo)' : 'Multa paga pelo locador, que cancelou'}
            value={isOwner ? `− ${money(b.owner_penalty_cents)}` : money(b.owner_penalty_paid_cents)}
          />
        ) : null}
        {!isOwner && penaltyPending > 0 ? (
          <T v="small">{`Mais ${money(penaltyPending)} da multa chegam a você conforme o locador receber novos repasses.`}</T>
        ) : null}
        {isOwner ? (
          <>
            <Row label={`Taxa da plataforma (${pct(b.fee_bps)})`} value={`− ${money(b.fee_total_cents)}`} />
            <Divider />
            <Row label="Você recebe (com reembolsos e multa)" value={money(b.owner_net_cents)} strong />
            <T v="small">
              O repasse é liberado quando a locação é concluída. Se você lançar diárias extras ou não comparecimento, ele espera o prazo
              para o cliente contestar.
            </T>
          </>
        ) : (
          <>
            <Divider />
            {noShow ? (
              <>
                <Row
                  label={b.charge_contest === 'REVERTIDA' ? 'Devolvido a você (tudo)' : 'Devolvido a você (fica retida a 1ª diária)'}
                  value={`− ${money(b.charge_contest === 'REVERTIDA' ? b.subtotal_cents : b.subtotal_cents - firstDay)}`}
                />
                <Row label="Você pagou" value={money(b.charge_contest === 'REVERTIDA' ? 0 : firstDay)} strong />
              </>
            ) : (
              <Row
                label={
                  b.status === 'CANCELADA' || b.status === 'EXPIRADA'
                    ? b.cancel_fee_cents > 0
                      ? 'Você pagou (retenção do cancelamento)'
                      : 'Valor da locação (cancelada, nada é cobrado)'
                    : 'Total'
                }
                value={money(
                  b.status === 'CANCELADA' || b.status === 'EXPIRADA'
                    ? b.cancel_fee_cents - b.cancel_fee_refunded_cents
                    : b.subtotal_cents + extensionCents + b.extra_subtotal_cents + b.extra_hours_cents - b.unused_refund_cents,
                )}
                strong
              />
            )}
          </>
        )}
      </Card>

      <CancelFeeNote b={b} isOwner={isOwner} />
      <HourMeterCard b={b} />

      {b.damage_items.length > 0 || b.damage_status !== 'NENHUM' ? (
        <Card title="Laudo de danos" style={{ gap: space(3) }}>
          <Badge label={damageStatusLabel[b.damage_status]} tone={b.damage_status === 'PENDENTE' ? 'warn' : 'neutral'} />
          {b.damage_items.map((d) => (
            <View key={d.unit_index} style={styles.damage}>
              <Row
                label={`Unidade ${d.unit_index + 1}: ${pct(d.pct_bps)} de dano`}
                value={money(Math.round((b.declared_value_cents * d.pct_bps) / 10000))}
              />
              {d.description ? <T v="small">{d.description}</T> : null}
              {d.photo_url ? (
                <Image
                  source={{ uri: mediaUrl(d.photo_url) }}
                  style={styles.photo}
                  accessibilityLabel={`Foto do dano na unidade ${d.unit_index + 1}`}
                />
              ) : null}
            </View>
          ))}
          <Row label={`Total do dano (sobre ${money(b.declared_value_cents)} declarados)`} value={money(damageTotal)} strong />
          {b.dispute_reason ? <Notice title="Motivo informado pelo cliente">{b.dispute_reason}</Notice> : null}
        </Card>
      ) : null}

      {b.charge_contest === 'ABERTA' ? (
        <Notice title="Cobrança contestada">{`A administração está analisando ${chargeLabel}. Motivo do cliente: ${b.charge_contest_reason ?? ''}`}</Notice>
      ) : null}
      {b.charge_contest === 'MANTIDA' ? <Notice>{`A administração manteve ${chargeLabel}.`}</Notice> : null}
      {b.charge_contest === 'REVERTIDA' ? (
        <Notice tone="ok">{`A administração reverteu ${chargeLabel}; o valor voltou para o cliente.`}</Notice>
      ) : null}

      <ErrorText error={error} />

      {/* Ações do cliente */}
      {isCustomer && contestOpen ? (
        <View style={{ gap: space(3) }}>
          <Notice tone="warn" title={noShow ? 'O locador registrou que você não compareceu' : 'O locador lançou uma cobrança na devolução'}>
            {`Se não concorda com ${chargeLabel}, conteste até ${new Date(b.charge_contest_until as string).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}. A administração analisa e o locador só recebe depois da decisão.`}
          </Notice>
          <Button label="Contestar esta cobrança" variant="secondary" onPress={() => setShowReason('charge')} />
        </View>
      ) : null}
      {isCustomer && b.status === 'PRE_RESERVADA' ? (
        <Button label="Pagar agora" onPress={() => router.push(`/booking/${b.id}/pay`)} />
      ) : null}
      {b.charge_requests
        .filter((c) => c.status === 'PENDENTE' && c.kind !== 'PRORROGACAO')
        .map((c) => (
          <View key={c.id} style={{ gap: space(2) }}>
            <Notice
              tone="warn"
              title={
                c.kind === 'DANO'
                  ? 'Pagamento do dano'
                  : c.kind === 'HORAS_EXTRAS'
                    ? 'Pagamento das horas extras'
                    : 'Pagamento das diárias extras'
              }>
              {isCustomer
                ? `Falta pagar ${money(c.amount_cents)}. O repasse ao locador espera este pagamento.`
                : `O cliente ainda não pagou ${money(c.amount_cents)}. O seu repasse desta locação sai depois desse pagamento.`}
            </Notice>
            {isCustomer && c.payment_url ? (
              <Button label={`Pagar ${money(c.amount_cents)}`} onPress={() => Linking.openURL(c.payment_url!)} />
            ) : null}
          </View>
        ))}
      {isCustomer && b.status === 'PRE_RESERVADA' ? (
        <Button
          label="Cancelar locação"
          variant="secondary"
          loading={busy === 'cancel'}
          onPress={() => act('cancel', () => api.cancel(b.id))}
        />
      ) : null}
      {isCustomer && b.status === 'PAGA' && now < b.start_date ? <CustomerCancel b={b} today={now} busy={busy} act={act} /> : null}
      {isCustomer && b.status === 'EM_ANDAMENTO' ? <ExtendBox b={b} busy={busy} act={act} /> : null}
      {isCustomer && b.status === 'PAGA' && now >= b.start_date ? (
        <T v="small">A partir do dia da retirada o cancelamento não é mais possível pelo app.</T>
      ) : null}
      {isCustomer && b.status === 'DEVOLVIDA' && b.damage_status === 'PENDENTE' ? (
        <View style={{ gap: space(3) }}>
          <Notice tone="warn" title="O locador registrou danos na devolução">
            {`Aceite para pagar ${money(damageTotal)} e encerrar a locação, ou conteste para a administração analisar.`}
          </Notice>
          <Button
            label={`Aceitar e pagar ${money(damageTotal)}`}
            loading={busy === 'accept'}
            onPress={() => act('accept', () => api.acceptDamage(b.id))}
          />
          <Button label="Contestar o laudo" variant="secondary" onPress={() => setShowReason('contest')} />
        </View>
      ) : null}
      {isCustomer && b.status === 'EM_ANDAMENTO' && now > b.end_date ? (
        <Button label="Já devolvi, mas o locador não registrou" variant="secondary" onPress={() => setShowReason('report')} />
      ) : null}
      {showReason ? (
        <View style={{ gap: space(3) }}>
          <Field
            label={
              showReason === 'contest'
                ? 'Por que você discorda do laudo?'
                : showReason === 'charge'
                  ? noShow
                    ? 'Conte o que aconteceu na retirada'
                    : 'O que está errado na cobrança, e como você comprova? (data da devolução, leitura do horímetro)'
                  : 'Quando e como você devolveu?'
            }
            value={reason}
            onChangeText={setReason}
            multiline
          />
          <Button
            label={showReason === 'report' ? 'Informar devolução' : 'Enviar contestação'}
            disabled={reason.trim().length < 3}
            loading={busy === 'reason'}
            onPress={() =>
              act('reason', () =>
                showReason === 'contest'
                  ? api.contestDamage(b.id, reason)
                  : showReason === 'charge'
                    ? api.contestCharge(b.id, reason)
                    : api.reportReturn(b.id, reason),
              )
            }
          />
        </View>
      ) : null}

      {/* Ações do locador */}
      {isOwner && b.status === 'PAGA' ? (
        <View style={{ gap: space(3) }}>
          <OwnerPickup b={b} today={now} busy={busy} act={act} />
          {now < b.start_date ? <T v="small">A retirada pode ser registrada a partir de {shortDate(b.start_date)}.</T> : null}
          {now > b.start_date ? (
            <Button
              label="Cliente não compareceu"
              variant="secondary"
              loading={busy === 'noshow'}
              onPress={() => act('noshow', () => api.noShow(b.id))}
            />
          ) : null}
          {confirmCancel ? (
            <View style={{ gap: space(3) }}>
              <Notice tone="warn" title="Cancelar uma locação paga gera multa">
                O cliente recebe todo o valor de volta e mais uma multa, descontada do seu saldo de repasses.
              </Notice>
              <Button
                label="Confirmar cancelamento"
                variant="danger"
                loading={busy === 'cancel'}
                onPress={() => act('cancel', () => api.cancel(b.id))}
              />
              <Button label="Voltar" variant="ghost" onPress={() => setConfirmCancel(false)} />
            </View>
          ) : (
            <Button label="Cancelar e reembolsar o cliente" variant="ghost" onPress={() => setConfirmCancel(true)} />
          )}
        </View>
      ) : null}
      {isOwner && b.status === 'EM_ANDAMENTO' ? (
        <Button label="Registrar devolução" onPress={() => router.push(`/owner/return/${b.id}`)} />
      ) : null}
      <MessageThread booking={b} viewer={isCustomer ? 'customer' : isOwner ? 'owner' : 'admin'} />
      <ReviewBox booking={b} viewer={isCustomer ? 'customer' : isOwner ? 'owner' : 'other'} onChange={(review) => setB({ ...b, review })} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  damage: { gap: space(1.5), paddingLeft: space(3.5), borderLeftWidth: 4, borderLeftColor: colors.ambar },
  photo: { width: 220, height: 150, borderRadius: radius.md, backgroundColor: colors.linha },
});
