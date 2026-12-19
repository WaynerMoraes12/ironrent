import * as Location from 'expo-location';
import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { FlatList, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api } from '@/api/client';
import type { City, SearchResult } from '@/api/types';
import { EquipmentDetail } from '@/components/EquipmentDetail';
import { EquipmentRow } from '@/components/EquipmentRow';
import { Button, Empty, ErrorText, Field, Loading, T } from '@/components/ui';
import { normalize } from '@/lib/text';
import { colors, fonts, radius, space, WIDE } from '@/theme';

type Place = { label: string; lat: number; lon: number } | null;

export default function SearchScreen() {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const wide = width >= WIDE;

  const [q, setQ] = useState('');
  const [place, setPlace] = useState<Place>(null);
  const [cities, setCities] = useState<City[]>([]);
  const [cityQuery, setCityQuery] = useState('');
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.cities().then(setCities).catch(() => setCities([]));
  }, []);

  async function search(nextPlace: Place = place) {
    setLoading(true);
    setError(null);
    try {
      const res = await api.search({ q, lat: nextPlace?.lat, lon: nextPlace?.lon, radius_km: nextPlace ? 300 : undefined });
      setResults(res);
      setSelected(wide && res.length ? res[0].id : null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  // Primeira carga: lista tudo (sem localização ainda)
  useEffect(() => {
    let alive = true;
    api
      .search({})
      .then((res) => alive && setResults(res))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, []);

  async function useMyLocation() {
    setLocating(true);
    setError(null);
    try {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') {
        setError('Sem permissão de localização. Escolha uma cidade abaixo para ver as máquinas mais próximas.');
        return;
      }
      const pos = await Location.getCurrentPositionAsync({});
      const p = { label: 'Sua localização', lat: pos.coords.latitude, lon: pos.coords.longitude };
      setPlace(p);
      await search(p);
    } catch {
      setError('Não foi possível obter sua localização. Escolha uma cidade abaixo.');
    } finally {
      setLocating(false);
    }
  }

  function pickCity(c: City) {
    const p = { label: `${c.name}/${c.uf}`, lat: c.lat, lon: c.lon };
    setPlace(p);
    setCityQuery('');
    search(p);
  }

  const cityMatches = cityQuery.trim()
    ? cities.filter((c) => normalize(c.name).includes(normalize(cityQuery))).slice(0, 6)
    : [];

  function open(item: SearchResult) {
    if (wide) setSelected(item.id);
    else router.push(`/equipment/${item.id}`);
  }

  const header = (
    <View style={styles.header}>
      <View style={{ gap: space(1) }}>
        <Text style={styles.brand}>IronRent</Text>
        <T v="body">Máquinas pesadas para alugar, da mais próxima para a mais distante.</T>
      </View>
      <Field
        label="Qual máquina você precisa?"
        placeholder="retroescavadeira, rolo compactador, trator…"
        value={q}
        onChangeText={setQ}
        onSubmitEditing={() => search()}
        returnKeyType="search"
      />
      <View style={{ gap: space(2) }}>
        <Text style={styles.label}>Perto de onde?</Text>
        <View style={styles.placeRow}>
          <Button label="Usar minha localização" variant="secondary" onPress={useMyLocation} loading={locating} style={{ flexGrow: 1 }} />
          <View style={{ flexGrow: 2, minWidth: 180 }}>
            <Field label="Ou digite a cidade" value={cityQuery} onChangeText={setCityQuery} placeholder="Campinas" />
          </View>
        </View>
        {cityMatches.length ? (
          <View style={styles.chips}>
            {cityMatches.map((c) => (
              <Pressable key={`${c.name}-${c.uf}`} onPress={() => pickCity(c)} style={styles.chip} accessibilityRole="button">
                <Text style={styles.chipText}>
                  {c.name}/{c.uf}
                </Text>
              </Pressable>
            ))}
          </View>
        ) : null}
        <T v="small">{place ? `Ordenado pela distância de ${place.label}, até 300 km.` : 'Sem localização: mostrando todas, em ordem alfabética.'}</T>
      </View>
      <Button label="Buscar" onPress={() => search()} loading={loading} />
      <ErrorText error={error} />
    </View>
  );

  const list =
    results === null ? (
      <Loading />
    ) : (
      <FlatList
        data={results}
        keyExtractor={(r) => String(r.id)}
        ListHeaderComponent={wide ? header : <View style={styles.narrowPad}>{header}</View>}
        ListEmptyComponent={
          <Empty
            title="Nenhuma máquina encontrada"
            text={place ? 'Tente outro nome ou outra cidade. Buscamos num raio de 300 km.' : 'Tente outro nome de máquina.'}
          />
        }
        renderItem={({ item }) => <EquipmentRow item={item} selected={wide && item.id === selected} onPress={() => open(item)} />}
        keyboardShouldPersistTaps="handled"
      />
    );

  return (
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      {wide ? (
        <View style={styles.split}>
          <View style={styles.listCol}>{list}</View>
          <ScrollView style={styles.detailCol} contentContainerStyle={{ padding: space(8) }}>
            {selected ? <EquipmentDetail key={selected} id={selected} /> : <Empty title="Selecione uma máquina" text="Os detalhes e a agenda aparecem aqui." />}
          </ScrollView>
        </View>
      ) : (
        list
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.areia },
  split: { flex: 1, flexDirection: 'row' },
  listCol: { width: 460, borderRightWidth: 1, borderRightColor: colors.linha },
  detailCol: { flex: 1, backgroundColor: colors.superficie },
  header: { gap: space(4), padding: space(5) },
  narrowPad: {},
  brand: { fontFamily: fonts.black, fontSize: 40, lineHeight: 42, letterSpacing: -1.2, color: colors.terracota },
  label: { fontFamily: fonts.semibold, fontSize: 14, color: colors.carvao },
  placeRow: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3), alignItems: 'flex-end' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
  chip: {
    paddingHorizontal: space(3),
    minHeight: 36,
    justifyContent: 'center',
    borderRadius: radius.lg,
    backgroundColor: colors.terracotaClara,
  },
  chipText: { fontFamily: fonts.semibold, fontSize: 14, color: colors.barro },
});
