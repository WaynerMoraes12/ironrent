import { Stack, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useCallback, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { api } from '@/api/client';
import type { CalendarDay, Equipment } from '@/api/types';
import { AvailabilityStrip, StripLegend } from '@/components/AvailabilityStrip';
import { Button, Choice, ErrorText, Field, Loading, RequireAuth, Screen, T } from '@/components/ui';
import { addDays, dateRange, shortDate, today, toISODate } from '@/lib/format';
import { colors, radius, space } from '@/theme';

const CALENDAR_DAYS = 90;

/** "25/12/2026" → "2026-12-25"; null se a data não existir. */
function parseBR(text: string): string | null {
  const m = text.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!m) return null;
  const [d, mo, y] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const date = new Date(y, mo - 1, d);
  return date.getFullYear() === y && date.getMonth() === mo - 1 && date.getDate() === d ? toISODate(date) : null;
}

const toBR = (iso: string) => iso.split('-').reverse().join('/');

/** "17 dez a 16 mar de 2027", ou com os dois anos quando o período atravessa a virada. */
function windowLabel(start: string, end: string) {
  const [ys, ye] = [start.slice(0, 4), end.slice(0, 4)];
  return ys === ye ? `${dateRange(start, end)} de ${ys}` : `${shortDate(start)} de ${ys} a ${shortDate(end)} de ${ye}`;
}

type Preset = '30' | '90' | '180';

export default function AvailabilityScreen() {
  return (
    <RequireAuth why="Entre para gerenciar seus anúncios.">
      <Inner />
    </RequireAuth>
  );
}

function Inner() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [eq, setEq] = useState<Equipment | null>(null);
  const [days, setDays] = useState<CalendarDay[]>([]);
  const [start, setStart] = useState(toBR(today()));
  const [end, setEnd] = useState(toBR(addDays(today(), 29)));
  const [preset, setPreset] = useState<Preset | null>('30');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    const from = today();
    Promise.all([api.equipment(Number(id)), api.calendar(Number(id), from, addDays(from, CALENDAR_DAYS - 1))])
      .then(([e, c]) => {
        setEq(e);
        setDays(c);
      })
      .catch((e) => setError((e as Error).message));
  }, [id]);
  useFocusEffect(load);

  if (!eq) return error ? <Screen><ErrorText error={error} /></Screen> : <Loading />;

  function applyPreset(p: Preset) {
    setPreset(p);
    setStart(toBR(today()));
    setEnd(toBR(addDays(today(), Number(p) - 1)));
  }

  async function run(key: string, fn: () => Promise<unknown>) {
    setBusy(key);
    setError(null);
    try {
      await fn();
      load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const s = parseBR(start);
  const e = parseBR(end);
  const formError = !s ? 'Data inicial inválida. Use DD/MM/AAAA.' : !e ? 'Data final inválida. Use DD/MM/AAAA.' : e < s ? 'A data final vem antes da inicial.' : null;
  const windows = [...eq.windows].sort((a, b) => a.start_date.localeCompare(b.start_date));

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Períodos disponíveis' }} />
      <View style={{ gap: space(1) }}>
        <T v="title">{eq.name}</T>
        <T v="body">Libere os períodos em que a máquina pode ser alugada. Cada reserva ocupa unidades e a disponibilidade diminui sozinha.</T>
      </View>

      <View style={{ gap: space(2) }}>
        <T v="heading">Próximos {CALENDAR_DAYS} dias</T>
        <AvailabilityStrip days={days} totalUnits={eq.units} units={1} />
        <StripLegend />
      </View>

      <View style={{ gap: space(3) }}>
        <T v="heading">Períodos liberados</T>
        {windows.length === 0 ? <T v="small">Nenhum ainda. A máquina não aparece para reserva até você liberar um período.</T> : null}
        {windows.map((w) => (
          <View key={w.id} style={styles.window}>
            <T v="body" style={{ flex: 1 }}>
              {windowLabel(w.start_date, w.end_date)}
            </T>
            <Button
              label="Remover"
              variant="ghost"
              loading={busy === `del-${w.id}`}
              onPress={() => run(`del-${w.id}`, () => api.deleteWindow(eq.id, w.id))}
              accessibilityHint={`Remove o período ${dateRange(w.start_date, w.end_date)}`}
            />
          </View>
        ))}
      </View>

      <View style={[styles.box, { gap: space(4) }]}>
        <T v="heading">Liberar novo período</T>
        <Choice<Preset>
          label="Atalhos"
          value={preset}
          onChange={applyPreset}
          options={[
            { value: '30', label: 'Próximos 30 dias' },
            { value: '90', label: 'Próximos 90 dias' },
            { value: '180', label: 'Próximos 6 meses' },
          ]}
        />
        <View style={styles.pair}>
          <Field
            style={styles.half}
            label="De"
            value={start}
            onChangeText={(t) => {
              setStart(t);
              setPreset(null);
            }}
            placeholder="DD/MM/AAAA"
            keyboardType="numbers-and-punctuation"
          />
          <Field
            style={styles.half}
            label="Até"
            value={end}
            onChangeText={(t) => {
              setEnd(t);
              setPreset(null);
            }}
            placeholder="DD/MM/AAAA"
            keyboardType="numbers-and-punctuation"
          />
        </View>
        {formError ? <T v="small" style={{ color: colors.erro }}>{formError}</T> : null}
        <Button
          label="Liberar período"
          disabled={!!formError}
          loading={busy === 'add'}
          onPress={() => s && e && run('add', () => api.addWindow(eq.id, s, e))}
        />
      </View>

      <ErrorText error={error} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  box: { padding: space(4), backgroundColor: colors.superficie, borderRadius: radius.md, borderWidth: 1, borderColor: colors.linha },
  window: { flexDirection: 'row', alignItems: 'center', gap: space(3), paddingVertical: space(1), borderBottomWidth: 1, borderBottomColor: colors.linha },
  pair: { flexDirection: 'row', flexWrap: 'wrap', gap: space(4) },
  half: { flexGrow: 1, flexBasis: 160 },
});
