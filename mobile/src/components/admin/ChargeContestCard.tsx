import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Booking } from '@/api/types';
import { Button, ErrorText, Field, Notice, Row, T } from '@/components/ui';
import { addDays, dateRange, money, parseBR, toBR } from '@/lib/format';
import { formatHours, parseHours } from '@/lib/rentalRules';
import { colors, fonts, radius, space } from '@/theme';

/** O cliente contestou uma cobrança que o locador lançou sozinho: não comparecimento, diárias extras ou horas além da franquia. */
export function ChargeContestCard({ b, onDone }: { b: Booking; onDone: (message: string) => void }) {
  const noShow = b.cancelled_by === 'NO_SHOW';
  const showDate = !noShow && b.extra_days > 0;
  const showMeter = !noShow && b.extra_hours > 0 && b.meter_end !== null;
  const [returned, setReturned] = useState(showDate ? toBR(b.end_date) : '');
  const [meter, setMeter] = useState('');
  const [busy, setBusy] = useState<'manter' | 'reverter' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const returnedIso = parseBR(returned);
  const lastValid = b.returned_date ? addDays(b.returned_date, -1) : null;
  const dateOk = returnedIso !== null && returnedIso >= b.start_date && lastValid !== null && returnedIso <= lastValid;
  const meterEnd = parseHours(meter);
  const meterOk = meterEnd !== null && b.meter_end !== null && meterEnd >= (b.meter_start ?? 0) && meterEnd < b.meter_end;
  const typedWrong = (showDate && returned.trim() !== '' && !dateOk) || (showMeter && meter.trim() !== '' && !meterOk);
  const canRevert = noShow || (!typedWrong && ((showDate && dateOk) || (showMeter && meterOk)));

  async function decide(uphold: boolean) {
    setBusy(uphold ? 'manter' : 'reverter');
    setError(null);
    try {
      const fixDate = !uphold && showDate && dateOk ? (returnedIso ?? undefined) : undefined;
      const fixMeter = !uphold && showMeter && meterOk ? meterEnd : null;
      await api.resolveCharge(b.id, uphold, fixDate, fixMeter);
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
      <View style={styles.head}>
        <Text accessibilityRole="header" aria-level={2} style={styles.title}>
          Locação nº {b.id}: {b.equipment_name}
        </Text>
        <T v="small">
          {dateRange(b.start_date, b.end_date)}, {b.units} unidade(s). Cliente: {b.customer_name}. Locador: {b.owner_name}.
        </T>
      </View>

      {noShow ? (
        <Row label="Locador registrou não comparecimento: cliente perdeu a 1ª diária" value={money(b.daily_rate_cents * b.units)} />
      ) : (
        <View style={{ gap: space(2) }}>
          <Row label="Devolução registrada pelo locador" value={b.returned_date ? toBR(b.returned_date) : '—'} />
          {b.extra_days > 0 ? <Row label={`Diárias extras cobradas (${b.extra_days})`} value={money(b.extra_subtotal_cents)} /> : null}
          {showMeter ? (
            <Row
              label={`Horímetro: ${formatHours(b.meter_start ?? 0)} → ${formatHours(b.meter_end!)}, ${formatHours(b.extra_hours)} além da franquia`}
              value={money(b.extra_hours_cents)}
            />
          ) : null}
        </View>
      )}
      {b.charge_contest_reason ? <Notice title="O que o cliente diz">{b.charge_contest_reason}</Notice> : null}

      <View style={styles.decision}>
        <Text accessibilityRole="header" aria-level={3} style={styles.section}>
          Decisão
        </Text>
        {noShow ? (
          <T v="small">Reverter devolve a 1ª diária ao cliente. Manter libera o valor para o locador.</T>
        ) : (
          <>
            {showDate ? (
              <Field
                label="Se reverter: data real da devolução"
                value={returned}
                onChangeText={setReturned}
                placeholder="DD/MM/AAAA"
                error={returned && !dateOk ? `Use uma data entre ${toBR(b.start_date)} e ${lastValid ? toBR(lastValid) : ''}.` : null}
                hint="As diárias depois desta data são devolvidas ao cliente. Deixe em branco para manter a data."
              />
            ) : null}
            {showMeter ? (
              <Field
                label="Se reverter: leitura correta do horímetro"
                value={meter}
                onChangeText={setMeter}
                keyboardType="decimal-pad"
                placeholder={formatHours(b.meter_end!).replace(' h', '')}
                error={meter.trim() && !meterOk ? `Use uma leitura menor que ${formatHours(b.meter_end!)}.` : null}
                hint="As horas extras são recalculadas com esta leitura; a diferença volta ao cliente."
              />
            ) : null}
          </>
        )}
      </View>
      <ErrorText error={error} />
      <View style={styles.actions}>
        <Button
          label="Manter a cobrança"
          variant="secondary"
          loading={busy === 'manter'}
          onPress={() => decide(true)}
          style={styles.action}
        />
        <Button
          label="Reverter e devolver"
          disabled={!canRevert}
          loading={busy === 'reverter'}
          onPress={() => decide(false)}
          style={styles.action}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: space(4),
    padding: space(5),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
    borderTopWidth: 4,
    borderTopColor: colors.ambar,
  },
  head: { gap: space(1.5), paddingBottom: space(4), borderBottomWidth: 1, borderBottomColor: colors.linha },
  title: { fontFamily: fonts.bold, fontSize: 19, lineHeight: 25, letterSpacing: -0.2, color: colors.carvao },
  section: { fontFamily: fonts.displayBlack, fontSize: 26, lineHeight: 28, color: colors.barro },
  decision: { gap: space(4), padding: space(4), borderRadius: radius.md, backgroundColor: colors.areia },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3), paddingTop: space(4), borderTopWidth: 1, borderTopColor: colors.linha },
  action: { flexGrow: 1, flexBasis: 160 },
});
