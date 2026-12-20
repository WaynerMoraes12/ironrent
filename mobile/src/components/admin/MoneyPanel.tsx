/** Dinheiro travado: cobranças que o cliente não paga (seguram o repasse) e transferências sem resposta. */
import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { api } from '@/api/client';
import type { AdminCharge, AdminPayout } from '@/api/types';
import { Badge, Button, Empty, ErrorText, Field, Loading, T } from '@/components/ui';
import { money, toBR } from '@/lib/format';
import { colors, radius, space } from '@/theme';

const CHARGE_KIND: Record<AdminCharge['kind'], string> = { DIARIAS_EXTRAS: 'Diárias extras', DANO: 'Dano' };
const PAYOUT_STATUS: Record<string, [string, 'warn' | 'bad' | 'neutral']> = {
  FILA: ['Na fila de envio', 'neutral'],
  PENDENTE: ['Sem resposta do meio de pagamento', 'warn'],
  FALHOU: ['Multa não enviada', 'bad'],
};

export function MoneyPanel({ onDone }: { onDone: (msg: string) => void }) {
  const [charges, setCharges] = useState<AdminCharge[] | null>(null);
  const [payouts, setPayouts] = useState<AdminPayout[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api.pendingCharges(), api.stuckPayouts()])
      .then(([c, p]) => {
        setCharges(c);
        setPayouts(p);
      })
      .catch((e) => setError((e as Error).message));
  }, []);
  useEffect(load, [load]);

  async function run(action: () => Promise<unknown>, msg: string) {
    setError(null);
    try {
      await action();
      onDone(msg);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (charges === null || payouts === null) return error ? <ErrorText error={error} /> : <Loading />;
  return (
    <View style={{ gap: space(4) }}>
      <ErrorText error={error} />
      <T v="heading">Cobranças não pagas</T>
      <T v="small">Enquanto uma cobrança está aberta, o repasse da locação fica retido. Encerre só depois de tentar falar com o cliente.</T>
      {charges.length ? (
        charges.map((c) => (
          <ChargeCard
            key={c.id}
            c={c}
            onWaive={() => run(() => api.waiveCharge(c.id), `Cobrança da locação #${c.booking_id} encerrada.`)}
          />
        ))
      ) : (
        <Empty title="Nenhuma cobrança aberta" />
      )}
      <T v="heading">Transferências</T>
      <T v="small">Confira no painel do Asaas antes de marcar. Saque que não saiu volta ao saldo do locador.</T>
      {payouts.length ? (
        payouts.map((p) => (
          <PayoutCard
            key={p.id}
            p={p}
            onSettle={(done, reason) =>
              run(
                () => api.settlePayout(p.id, done, reason),
                done ? 'Transferência marcada como concluída.' : 'Transferência marcada como não concluída.',
              )
            }
          />
        ))
      ) : (
        <Empty title="Nenhuma transferência parada" />
      )}
    </View>
  );
}

function ChargeCard({ c, onWaive }: { c: AdminCharge; onWaive: () => void }) {
  const [confirm, setConfirm] = useState(false);
  return (
    <View style={styles.card}>
      <View style={styles.head}>
        <T v="heading" style={{ flex: 1 }}>
          {CHARGE_KIND[c.kind]}: {money(c.amount_cents)}
        </T>
        <Badge label={`Locação #${c.booking_id}`} tone="neutral" />
      </View>
      <T v="small">Cobrada em {toBR(c.created_at)}</T>
      <View style={styles.actions}>
        {confirm ? (
          <>
            <Button label="Confirmar: não cobrar" variant="secondary" onPress={onWaive} />
            <Button label="Voltar" variant="ghost" onPress={() => setConfirm(false)} />
          </>
        ) : (
          <Button label="Encerrar cobrança" variant="ghost" onPress={() => setConfirm(true)} />
        )}
      </View>
    </View>
  );
}

function PayoutCard({ p, onSettle }: { p: AdminPayout; onSettle: (done: boolean, reason?: string) => void }) {
  const [reason, setReason] = useState('');
  const [label, tone] = PAYOUT_STATUS[p.status] ?? [p.status, 'neutral'];
  return (
    <View style={styles.card}>
      <View style={styles.head}>
        <T v="heading" style={{ flex: 1 }}>
          {p.kind === 'SAQUE' ? 'Saque' : 'Multa ao cliente'}: {money(p.amount_cents)}
        </T>
        <Badge label={label} tone={tone} />
      </View>
      <T v="small">
        {p.user_name} ({p.user_email}) · pedido em {toBR(p.created_at)}
        {p.booking_id ? ` · locação #${p.booking_id}` : ''}
      </T>
      {p.fail_reason ? <T v="body">{p.fail_reason}</T> : null}
      {p.status === 'PENDENTE' ? (
        <>
          <Field label="Motivo, se não saiu" value={reason} onChangeText={setReason} />
          <View style={styles.actions}>
            <Button label="Saiu" variant="secondary" onPress={() => onSettle(true)} />
            <Button label="Não saiu" variant="ghost" onPress={() => onSettle(false, reason.trim() || undefined)} />
          </View>
        </>
      ) : null}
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
  head: { flexDirection: 'row', alignItems: 'center', gap: space(2), flexWrap: 'wrap' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2), marginTop: space(2), paddingTop: space(3), borderTopWidth: 1, borderTopColor: colors.linha },
});
