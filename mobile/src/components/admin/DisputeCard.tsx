import { useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';

import { api, mediaUrl } from '@/api/client';
import type { Booking } from '@/api/types';
import { Button, ErrorText, Field, Notice, Row, T } from '@/components/ui';
import { dateRange, money, parseBR, parsePct, toBR } from '@/lib/format';
import { formatHours, parseHours } from '@/lib/rentalRules';
import { colors, fonts, radius, space } from '@/theme';

/** Vazio ou "0" = sem dano; senão o percentual de 0 a 100. */
const decisionBps = (text: string) => (text.trim() === '' || Number(text.replace(',', '.')) === 0 ? 0 : parsePct(text));

const bpsToText = (bps: number) => (bps / 100).toLocaleString('pt-BR', { maximumFractionDigits: 2 });

/** Uma disputa: o motivo do cliente, o laudo do locador e a decisão por unidade. */
export function DisputeCard({ b, onDone }: { b: Booking; onDone: (message: string) => void }) {
  const [pcts, setPcts] = useState<string[]>(() =>
    Array.from({ length: b.units }, (_, i) => {
      const item = b.damage_items.find((d) => d.unit_index === i);
      return item ? bpsToText(item.pct_bps) : '0';
    }),
  );
  const needsDate = b.returned_date === null;
  const [returned, setReturned] = useState(toBR(b.end_date));
  const needsMeter = needsDate && b.meter_start !== null; // retirada com horímetro: a leitura da devolução é obrigatória
  const [meter, setMeter] = useState('');
  const meterEnd = parseHours(meter);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const parsed = pcts.map(decisionBps);
  const returnedIso = needsDate ? parseBR(returned) : null;
  const invalid =
    parsed.some((p) => p === null) || (needsDate && !returnedIso) || (needsMeter && (meterEnd === null || meterEnd < (b.meter_start ?? 0)));
  const total = parsed.reduce<number>((sum, p) => sum + Math.round((b.declared_value_cents * (p ?? 0)) / 10000), 0);

  async function resolve() {
    setBusy(true);
    setError(null);
    try {
      const items = parsed.map((p, i) => ({ unit_index: i, pct_bps: p ?? 0 })).filter((it) => it.pct_bps > 0);
      await api.resolve(b.id, items, returnedIso ?? undefined, needsMeter ? meterEnd : null);
      onDone(`Locação nº ${b.id} decidida: ${total ? `${money(total)} cobrados do cliente` : 'sem cobrança de dano'}.`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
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

      {b.dispute_reason ? <Notice title="O que o cliente diz">{b.dispute_reason}</Notice> : null}

      {b.damage_items.length ? (
        <View style={{ gap: space(3) }}>
          <T v="small">Laudo do locador (valor declarado {money(b.declared_value_cents)} por unidade):</T>
          {b.damage_items.map((d) => (
            <View key={d.unit_index} style={styles.item}>
              <T v="body">
                Unidade {d.unit_index + 1}: {bpsToText(d.pct_bps)}% de dano
              </T>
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
        </View>
      ) : (
        <T v="small">O locador não registrou a devolução: o cliente diz que devolveu e o caso veio direto para cá.</T>
      )}

      <View style={styles.decision}>
        <Text accessibilityRole="header" aria-level={3} style={styles.section}>
          Decisão
        </Text>
        {needsDate ? (
          <Field
            label="Data em que a máquina foi devolvida"
            value={returned}
            onChangeText={setReturned}
            placeholder="DD/MM/AAAA"
            error={returned && !returnedIso ? 'Use DD/MM/AAAA.' : null}
            hint="Dias depois da data combinada viram diárias extras para o cliente."
          />
        ) : null}
        {needsMeter ? (
          <Field
            label="Horímetro na devolução"
            value={meter}
            onChangeText={setMeter}
            keyboardType="decimal-pad"
            placeholder="1.234,5"
            error={
              meter.trim() && (meterEnd === null || meterEnd < (b.meter_start ?? 0))
                ? `Use uma leitura a partir de ${formatHours(b.meter_start ?? 0)}.`
                : null
            }
            hint={`Na retirada: ${formatHours(b.meter_start ?? 0)}. As horas além de ${b.hours_per_day} h por diária são cobradas do cliente.`}
          />
        ) : null}
        {pcts.map((text, i) => (
          <Field
            key={i}
            label={`Unidade ${i + 1}: percentual de dano (%)`}
            value={text}
            onChangeText={(t) => setPcts((all) => all.map((x, j) => (j === i ? t : x)))}
            keyboardType="decimal-pad"
            error={parsed[i] === null ? 'Use um número de 0 a 100.' : null}
          />
        ))}
        <Row label="Cobrança de dano ao cliente" value={money(total)} strong />
      </View>
      <ErrorText error={error} />
      <Button
        label={total ? `Decidir e cobrar ${money(total)}` : 'Decidir sem cobrança de dano'}
        disabled={invalid}
        loading={busy}
        onPress={resolve}
      />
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
  item: { gap: space(1.5), paddingLeft: space(4), borderLeftWidth: 4, borderLeftColor: colors.ambar },
  photo: { width: 220, height: 150, borderRadius: radius.md, backgroundColor: colors.linha },
});
