import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import type { City } from '@/api/types';
import { Button } from '@/components/ui';
import { addDays, today } from '@/lib/format';
import { MAX_SEARCH_DAYS, periodCheck } from '@/lib/period';
import { findCity, normalize } from '@/lib/text';
import { colors, focusRing, fonts, lift, radius, space } from '@/theme';

import { DateField } from './DateField';

export type Trip = { q: string; city: string; start: string | null; end: string | null };
type Hover = { pressed: boolean; focused?: boolean; hovered?: boolean };

/**
 * A busca no formato de quem aluga: o quê, onde, retirada e devolução.
 * Em tela larga é uma barra só; estreita, vira um bloco de dois em dois campos.
 */
export function TripSearch({
  initial,
  cities,
  onSearch,
  busy,
  onUseLocation,
  locating,
  submitLabel = 'Buscar máquinas',
}: {
  initial: Trip;
  cities: City[];
  onSearch: (trip: Trip, city: City | undefined) => void;
  busy?: boolean;
  onUseLocation?: () => void;
  locating?: boolean;
  submitLabel?: string;
}) {
  const [trip, setTrip] = useState<Trip>(initial);
  const [picked, setPicked] = useState<City | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [width, setWidth] = useState(0);
  const row = width >= 860;
  const now = today();

  const set = (change: Partial<Trip>) => {
    setTrip((t) => ({ ...t, ...change }));
    setError(null);
  };
  const matches = trip.city.trim() && !picked ? cities.filter((c) => normalize(c.name).startsWith(normalize(trip.city))).slice(0, 5) : [];

  function submit() {
    const problem = periodCheck(trip.start, trip.end, now);
    if (problem) {
      setError(problem);
      return;
    }
    onSearch(trip, picked ?? findCity(cities, trip.city));
  }

  return (
    <View onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={styles.box} accessibilityRole="search">
      <View style={[styles.fields, row && styles.fieldsRow]}>
        <View style={[styles.cell, row ? { flex: 1.25 } : styles.full]}>
          <Text style={styles.label}>Qual máquina?</Text>
          <TextInput
            value={trip.q}
            onChangeText={(q) => set({ q })}
            placeholder="Retroescavadeira, rolo…"
            placeholderTextColor="#998A82"
            onSubmitEditing={submit}
            returnKeyType="search"
            accessibilityLabel="Qual máquina?"
            style={styles.input}
          />
        </View>
        <View style={[styles.cell, row ? { flex: 1.1 } : styles.full, { zIndex: 5 }]}>
          <Text style={styles.label}>Onde é a obra?</Text>
          <TextInput
            value={trip.city}
            onChangeText={(city) => {
              set({ city });
              setPicked(null);
            }}
            placeholder="Cidade"
            placeholderTextColor="#998A82"
            onSubmitEditing={submit}
            accessibilityLabel="Onde é a obra?"
            style={styles.input}
          />
          {matches.length ? (
            <View style={styles.suggest} accessibilityRole="list">
              {matches.map((c) => (
                <Pressable
                  key={`${c.name}-${c.uf}`}
                  accessibilityRole="button"
                  onPress={() => {
                    setPicked(c);
                    set({ city: `${c.name}/${c.uf}` });
                  }}
                  style={({ focused, hovered }: Hover) => [styles.suggestItem, (focused || hovered) && styles.suggestOn]}>
                  <Text style={styles.suggestText}>
                    {c.name}/{c.uf}
                  </Text>
                </Pressable>
              ))}
            </View>
          ) : null}
        </View>
        <View style={[styles.cell, row ? { flex: 0.8 } : styles.half]}>
          <DateField
            label="Retirada"
            value={trip.start}
            min={now}
            onChange={(start) => set({ start, end: trip.end && start && trip.end < start ? null : trip.end })}
          />
        </View>
        <View style={[styles.cell, row ? { flex: 0.8 } : styles.half]}>
          <DateField
            label="Devolução"
            value={trip.end}
            min={trip.start ?? now}
            max={trip.start ? addDays(trip.start, MAX_SEARCH_DAYS - 1) : undefined}
            onChange={(end) => set({ end })}
          />
        </View>
        <Button label={submitLabel} onPress={submit} loading={busy} style={[styles.button, !row && styles.full]} />
      </View>
      <View style={styles.footer}>
        {error ? (
          <Text style={styles.error} accessibilityRole="alert">
            {error}
          </Text>
        ) : (
          <Text style={styles.hint}>Com as datas, só aparecem máquinas livres no período, já com o total.</Text>
        )}
        {onUseLocation ? (
          <Pressable
            accessibilityRole="button"
            onPress={onUseLocation}
            disabled={locating}
            style={({ focused }: Hover) => [styles.locate, focused && focusRing]}>
            <Text style={styles.locateText}>{locating ? 'Localizando…' : 'Usar minha localização'}</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    padding: space(5),
    gap: space(3),
    ...lift,
  },
  fields: { flexDirection: 'row', flexWrap: 'wrap', gap: space(4) },
  fieldsRow: { flexWrap: 'nowrap', alignItems: 'flex-end' },
  cell: { gap: 4, minWidth: 0 },
  full: { flexBasis: '100%' },
  half: { flexBasis: '45%', flexGrow: 1 },
  label: { fontFamily: fonts.bold, fontSize: 13, color: colors.terracota },
  input: {
    fontFamily: fonts.medium,
    fontSize: 16,
    color: colors.carvao,
    borderBottomWidth: 2,
    borderBottomColor: colors.linha,
    paddingVertical: 8,
    minHeight: 44,
  },
  button: { minHeight: 52, paddingHorizontal: space(6) },
  suggest: {
    position: 'absolute',
    top: 70,
    left: 0,
    right: 0,
    backgroundColor: colors.superficie,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.linha,
    paddingVertical: space(1),
    zIndex: 10,
    ...lift,
  },
  suggestItem: { paddingHorizontal: space(3), minHeight: 40, justifyContent: 'center' },
  suggestOn: { backgroundColor: colors.terracotaClara },
  suggestText: { fontFamily: fonts.medium, fontSize: 15, color: colors.carvao },
  locate: { alignSelf: 'flex-start', minHeight: 28, justifyContent: 'center' },
  locateText: { fontFamily: fonts.semibold, fontSize: 13, color: colors.terracota, textDecorationLine: 'underline' },
  footer: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: space(3) },
  hint: { fontFamily: fonts.medium, fontSize: 13, color: colors.apagado },
  error: { fontFamily: fonts.semibold, fontSize: 14, color: colors.erro },
});
