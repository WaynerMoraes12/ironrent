import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { api } from '@/api/client';
import type { Booking } from '@/api/types';
import { Button, Divider, ErrorText, Field, Notice, Row, T } from '@/components/ui';
import { addDays, dateRange, money, parseBR, toBR } from '@/lib/format';
import { colors, radius, space } from '@/theme';

/** O cliente contestou uma cobrança que o locador lançou sozinho: não comparecimento ou diárias extras. */
export function ChargeContestCard({ b, onDone }: { b: Booking; onDone: (message: string) => void }) {
  const noShow = b.cancelled_by === 'NO_SHOW';
  const [returned, setReturned] = useState(toBR(b.end_date));
  const [busy, setBusy] = useState<'manter' | 'reverter' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const returnedIso = parseBR(returned);
  const lastValid = b.returned_date ? addDays(b.returned_date, -1) : null;
  const dateOk = noShow || (returnedIso !== null && returnedIso >= b.start_date && lastValid !== null && returnedIso <= lastValid);

  async function decide(uphold: boolean) {
    setBusy(uphold ? 'manter' : 'reverter');
    setError(null);
    try {
      await api.resolveCharge(b.id, uphold, uphold || noShow ? undefined : (returnedIso ?? undefined));
      onDone(
        uphold
          ? `Locação nº ${b.id}: cobrança do locador mantida.`
          : `Locação nº ${b.id}: cobrança revertida e o valor devolvido ao cliente.`,
      );
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  return (
    <View style={styles.card}>
      <View style={{ gap: space(1) }}>
        <T v="heading">
          Locação nº {b.id}: {b.equipment_name}
        </T>
        <T v="small">
          {dateRange(b.start_date, b.end_date)}, {b.units} unidade(s). Cliente: {b.customer_name}. Locador: {b.owner_name}.
        </T>
      </View>

      {noShow ? (
        <Row label="Locador registrou não comparecimento: cliente perdeu a 1ª diária" value={money(b.daily_rate_cents * b.units)} />
      ) : (
        <View style={{ gap: space(2) }}>
          <Row label="Devolução registrada pelo locador" value={b.returned_date ? toBR(b.returned_date) : '—'} />
          <Row label={`Diárias extras cobradas (${b.extra_days})`} value={money(b.extra_subtotal_cents)} />
        </View>
      )}
      {b.charge_contest_reason ? <Notice title="O que o cliente diz">{b.charge_contest_reason}</Notice> : null}

      <Divider />
      <T v="heading">Decisão</T>
      {noShow ? (
        <T v="small">Reverter devolve a 1ª diária ao cliente. Manter libera o valor para o locador.</T>
      ) : (
        <Field
          label="Se reverter: data real da devolução"
          value={returned}
          onChangeText={setReturned}
          placeholder="DD/MM/AAAA"
          error={returned && !dateOk ? `Use uma data entre ${toBR(b.start_date)} e ${lastValid ? toBR(lastValid) : ''}.` : null}
          hint="As diárias depois desta data são devolvidas ao cliente."
        />
      )}
      <ErrorText error={error} />
      <View style={styles.actions}>
        <Button label="Manter a cobrança" variant="secondary" loading={busy === 'manter'} onPress={() => decide(true)} style={styles.action} />
        <Button label="Reverter e devolver" disabled={!dateOk} loading={busy === 'reverter'} onPress={() => decide(false)} style={styles.action} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: space(4), padding: space(4), backgroundColor: colors.superficie, borderRadius: radius.md, borderWidth: 1, borderColor: colors.linha },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3) },
  action: { flexGrow: 1, flexBasis: 160 },
});
