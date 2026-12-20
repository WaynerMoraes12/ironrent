/** Simulador do locador: diária × dias → quanto ele recebe, pela faixa de taxa real do porte. */
import { useState } from 'react';
import { StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import { Choice, Field } from '@/components/ui';
import { money, parseMoney } from '@/lib/format';
import { simulate, TIER_LABEL, type Tier } from '@/lib/simulator';
import { colors, fonts, space } from '@/theme';

import { useSiteConfig } from './SiteConfig';

const pct = (bps: number) => `${(bps / 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`;
const thousands = (cents: number) => `R$ ${(cents / 100_000).toLocaleString('pt-BR')} mil`;

/** Um valor declarado dentro da faixa (o simulador pergunta o porte, não o valor). */
function representative(tiers: Tier[], name: Tier['name']) {
  const i = tiers.findIndex((t) => t.name === name);
  return tiers[i].max_value_cents ?? (tiers[i - 1]?.max_value_cents ?? 0) + 1;
}

export function Simulator() {
  const { tiers } = useSiteConfig();
  const narrow = useWindowDimensions().width < 520;
  const [size, setSize] = useState<Tier['name']>('MEDIO');
  const [rate, setRate] = useState('1.200');
  const [days, setDays] = useState('12');

  const rateCents = parseMoney(rate) ?? 0;
  const dayCount = Math.min(31, Math.max(0, parseInt(days.replace(/\D/g, ''), 10) || 0));
  const r = simulate({ declaredValueCents: representative(tiers, size), dailyRateCents: rateCents, days: dayCount }, tiers);

  const options = tiers.map((t, i) => ({
    value: t.name,
    label: `${TIER_LABEL[t.name]} · ${t.max_value_cents ? `até ${thousands(t.max_value_cents)}` : `acima de ${thousands(tiers[i - 1]?.max_value_cents ?? 0)}`}`,
  }));

  return (
    <View style={styles.wrap}>
      <View style={styles.inputs}>
        <Choice label="Porte da máquina (pelo valor dela)" value={size} onChange={setSize} options={options} />
        <View style={styles.row}>
          <Field label="Diária (R$)" value={rate} onChangeText={setRate} keyboardType="decimal-pad" style={styles.cell} />
          <Field label="Dias alugados no mês" value={days} onChangeText={setDays} keyboardType="number-pad" style={styles.cell} />
        </View>
      </View>
      <View style={styles.result} accessibilityLiveRegion="polite">
        <Text style={styles.resultLabel}>Você recebe no mês</Text>
        <Text style={[styles.big, narrow && styles.bigNarrow]} numberOfLines={1}>
          {money(r.payoutCents)}
        </Text>
        <View style={styles.lines}>
          <Line label={`${dayCount} diárias de ${money(rateCents)}`} value={money(r.subtotalCents)} />
          <Line label={`Taxa IronRent (${pct(r.feeBps)}, ${TIER_LABEL[r.tier].toLowerCase()})`} value={`− ${money(r.feeCents)}`} />
        </View>
        <Text style={styles.note}>Sem mensalidade e sem custo para anunciar. A taxa só existe quando a máquina é alugada.</Text>
      </View>
    </View>
  );
}

function Line({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.line}>
      <Text style={styles.lineText}>{label}</Text>
      <Text style={[styles.lineText, { fontVariant: ['tabular-nums'] }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: space(6), alignItems: 'stretch' },
  inputs: { flexBasis: 320, flexGrow: 1, flexShrink: 1, minWidth: 0, gap: space(4), backgroundColor: colors.superficie, borderRadius: 14, padding: space(6) },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: space(4) },
  cell: { flexBasis: 140, flexGrow: 1, flexShrink: 1, minWidth: 0 },
  result: { flexBasis: 320, flexGrow: 1, flexShrink: 1, minWidth: 0, gap: space(3), justifyContent: 'center', paddingVertical: space(2) },
  resultLabel: { fontFamily: fonts.semibold, fontSize: 16, color: '#EBDDD5' },
  big: { fontFamily: fonts.black, fontSize: 64, lineHeight: 70, letterSpacing: -2, color: colors.areia, fontVariant: ['tabular-nums'] },
  lines: { gap: space(1.5), borderTopWidth: 1, borderTopColor: 'rgba(246,239,233,0.25)', paddingTop: space(3) },
  line: { flexDirection: 'row', justifyContent: 'space-between', gap: space(3) },
  lineText: { fontFamily: fonts.medium, fontSize: 15, lineHeight: 22, color: '#EBDDD5' },
  bigNarrow: { fontSize: 44, lineHeight: 50, letterSpacing: -1.2 },
  note: { fontFamily: fonts.regular, fontSize: 14, lineHeight: 20, color: '#CDBDB4' },
});
