// Regras da locação na página dela: cancelamento com a política à vista, prorrogação com a obra
// atrasada e o horímetro (franquia de horas por diária).
import { useState } from 'react';
import { Linking, View } from 'react-native';

import { api } from '@/api/client';
import type { Booking } from '@/api/types';
import { DateField } from '@/components/search/DateField';
import { Button, Card, Divider, Field, Notice, Row, T } from '@/components/ui';
import { money, shortDate } from '@/lib/format';
import { cancelPreview, extensionPrice, formatHours, parseHours } from '@/lib/rentalRules';
import { space } from '@/theme';

type Act = (key: string, fn: () => Promise<Booking>) => void;

const tierText = {
  gratis: 'Cancelando hoje, você recebe tudo de volta.',
  metade: 'Faltam menos de 7 dias para a retirada: metade do valor fica com o locador, que segurou a máquina para você.',
  tudo: 'Falta menos de 2 dias para a retirada: o valor fica com o locador (no máximo uma semana de diárias).',
};

/** Cliente com locação paga, antes da retirada: mostra quanto volta antes de confirmar. */
export function CustomerCancel({ b, today, busy, act }: { b: Booking; today: string; busy: string | null; act: Act }) {
  const [confirm, setConfirm] = useState(false);
  const p = cancelPreview(b, today);
  return (
    <Card title="Cancelamento" style={{ gap: space(2.5) }}>
      <Row label={`Até ${shortDate(b.cancel_free_until)}`} value="devolve tudo" />
      <Row label={`Até ${shortDate(b.cancel_half_until)}`} value="devolve metade" />
      <Row label="Depois disso" value="não devolve" />
      <T v="small">
        A retenção nunca passa de uma semana de diárias. Se a máquina for alugada de novo nas suas datas, o valor retido volta para você na
        proporção dos dias, quando o período terminar.
      </T>
      {confirm ? (
        <View style={{ gap: space(2.5) }}>
          <Notice tone={p.tier === 'gratis' ? 'neutral' : 'warn'} title={`Você recebe ${money(p.refund)}`}>
            {tierText[p.tier]}
          </Notice>
          <Button
            label="Confirmar cancelamento"
            variant="danger"
            loading={busy === 'cancel'}
            onPress={() => act('cancel', () => api.cancel(b.id))}
          />
          <Button label="Voltar" variant="ghost" onPress={() => setConfirm(false)} />
        </View>
      ) : (
        <Button label="Cancelar locação" variant="secondary" onPress={() => setConfirm(true)} />
      )}
    </Card>
  );
}

/** Depois de cancelada: o que ficou retido e o que já voltou porque as datas foram realugadas. */
export function CancelFeeNote({ b, isOwner }: { b: Booking; isOwner: boolean }) {
  if (b.status !== 'CANCELADA' || b.cancel_fee_cents === 0) return null;
  const kept = b.cancel_fee_cents - b.cancel_fee_refunded_cents;
  return (
    <Notice title={isOwner ? 'Cancelada perto da retirada' : 'Retenção do cancelamento'}>
      {`${money(b.cancel_fee_cents)} ficaram com o locador pela política de cancelamento.${
        b.cancel_fee_refunded_cents > 0
          ? ` A máquina foi alugada de novo nessas datas e ${money(b.cancel_fee_refunded_cents)} voltaram ao cliente. Fica retido: ${money(kept)}.`
          : ' Se a máquina for alugada de novo nessas datas, o valor volta ao cliente na proporção dos dias, quando o período terminar.'
      }`}
    </Notice>
  );
}

/** Cliente com a máquina na obra pede mais dias. */
export function ExtendBox({ b, busy, act }: { b: Booking; busy: string | null; act: Act }) {
  const [end, setEnd] = useState<string | null>(null);
  const [key, setKey] = useState(() => `ext-${b.id}-${Date.now()}`);
  const pending = b.charge_requests.find((c) => c.kind === 'PRORROGACAO' && c.status === 'PENDENTE');
  if (pending) {
    return (
      <View style={{ gap: space(2) }}>
        <Notice tone="warn" title={`Prorrogação até ${shortDate(pending.extend_to ?? b.end_date)} aguardando pagamento`}>
          {`Pague ${money(pending.amount_cents)} para garantir os dias. Eles ficam guardados para você até ${
            pending.expires_at
              ? new Date(pending.expires_at).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
              : 'o prazo'
          }; depois voltam a ficar livres para outros clientes.`}
        </Notice>
        {pending.payment_url ? (
          <Button label={`Pagar ${money(pending.amount_cents)}`} onPress={() => Linking.openURL(pending.payment_url!)} />
        ) : null}
      </View>
    );
  }
  const price = end ? extensionPrice(b, end) : 0;
  return (
    <Card title="A obra atrasou?" style={{ gap: space(2.5) }}>
      <T v="small">{`Peça mais dias com a máquina. A diária é a mesma desta locação (${money(b.daily_rate_cents)}), e a nova data só vale depois do pagamento.`}</T>
      <DateField tone="plain" label="Nova data de devolução" value={end} min={b.end_date} onChange={setEnd} />
      {price > 0 ? <Row label="Valor da prorrogação" value={money(price)} strong /> : null}
      <Button
        label={price > 0 ? `Prorrogar até ${shortDate(end!)}` : 'Escolha uma data depois da devolução'}
        disabled={price <= 0}
        loading={busy === 'extend'}
        onPress={() =>
          act('extend', async () => {
            const out = await api.extend(b.id, end!, key);
            setKey(`ext-${b.id}-${Date.now()}`); // a próxima prorrogação é outro pedido
            setEnd(null);
            return out;
          })
        }
      />
    </Card>
  );
}

/** Franquia de horas e leituras do horímetro. */
export function HourMeterCard({ b }: { b: Booking }) {
  if (b.meter_start === null) return null;
  return (
    <Card title="Horímetro" style={{ gap: space(2) }}>
      <Row label="Na retirada" value={formatHours(b.meter_start)} />
      {b.meter_end !== null ? <Row label="Na devolução" value={formatHours(b.meter_end)} /> : null}
      {b.meter_end !== null ? <Row label="Horas usadas" value={formatHours(Math.round((b.meter_end - b.meter_start) * 10) / 10)} /> : null}
      <Divider />
      <Row label="Franquia" value={`${b.hours_per_day} h por diária`} />
      <Row label="Hora além da franquia" value={money(b.extra_hour_cents)} />
      {b.extra_hours > 0 ? <Row label={`Horas extras (${formatHours(b.extra_hours)})`} value={money(b.extra_hours_cents)} strong /> : null}
    </Card>
  );
}

/** Locador registra a retirada, com a leitura do horímetro quando a locação é de uma máquina. */
export function OwnerPickup({ b, today, busy, act }: { b: Booking; today: string; busy: string | null; act: Act }) {
  const [meter, setMeter] = useState('');
  const reading = parseHours(meter);
  const invalid = meter.trim() !== '' && reading === null;
  return (
    <View style={{ gap: space(2.5) }}>
      {b.units === 1 ? (
        <Field
          label="Horímetro na retirada"
          value={meter}
          onChangeText={setMeter}
          keyboardType="decimal-pad"
          placeholder="1.234,5"
          error={invalid ? 'Use só números, como 1.234,5.' : undefined}
          hint={`Cada diária inclui ${b.hours_per_day} h de uso; a hora a mais custa ${money(b.extra_hour_cents)}. Sem leitura, as horas não são conferidas.`}
        />
      ) : null}
      <Button
        label="Registrar retirada"
        disabled={today < b.start_date || invalid}
        loading={busy === 'start'}
        onPress={() => act('start', () => api.startBooking(b.id, reading))}
        accessibilityHint={`Disponível a partir de ${shortDate(b.start_date)}`}
      />
    </View>
  );
}
