import * as Location from 'expo-location';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { FlatList, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api } from '@/api/client';
import type { City, SearchResult } from '@/api/types';
import { EquipmentDetail } from '@/components/EquipmentDetail';
import { EquipmentRow } from '@/components/EquipmentRow';
import { LeadForm } from '@/components/site/LeadForm';
import { Seo } from '@/components/site/SitePage';
import { Button, Card, Empty, ErrorText, Field, Loading, PageTitle, T } from '@/components/ui';
import { findCity, normalize } from '@/lib/text';
import { colors, fonts, radius, space, WIDE } from '@/theme';

type Place = { label: string; lat: number; lon: number } | null;

export default function SearchScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ q?: string; cidade?: string }>();
  const { width } = useWindowDimensions();
  const wide = width >= WIDE;

  const [q, setQ] = useState(params.q ?? '');
  const [searched, setSearched] = useState(params.q ?? '');
  const [place, setPlace] = useState<Place>(null);
  const [cities, setCities] = useState<City[]>([]);
  const [cityQuery, setCityQuery] = useState('');
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .cities()
      .then(setCities)
      .catch(() => setCities([]));
  }, []);

  async function search(nextPlace: Place = place, text = q) {
    setLoading(true);
    setError(null);
    try {
      const res = await api.search({ q: text, lat: nextPlace?.lat, lon: nextPlace?.lon, radius_km: nextPlace ? 300 : undefined });
      setResults(res);
      setSearched(text);
      setSelected(wide && res.length ? res[0].id : null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  // Primeira carga: o que veio da página inicial (máquina e cidade) ou tudo, sem localização.
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    if (params.cidade && !cities.length) return; // espera a lista de cidades para achar a coordenada
    started.current = true;
    const c = params.cidade ? findCity(cities, params.cidade) : undefined;
    const p = c ? { label: `${c.name}/${c.uf}`, lat: c.lat, lon: c.lon } : null;
    const text = params.q ?? '';
    api
      .search({ q: text, lat: p?.lat, lon: p?.lon, radius_km: p ? 300 : undefined })
      .then((res) => {
        setPlace(p);
        setResults(res);
        setSearched(text);
        setSelected(wide && res.length ? res[0].id : null);
        if (params.cidade && !c) {
          setCityQuery(params.cidade);
          setError(`Ainda não temos ${params.cidade} na lista. Digite no campo de cidade a mais próxima da obra.`);
        }
      })
      .catch((e) => setError((e as Error).message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cities]);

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

  const cityMatches = cityQuery.trim() ? cities.filter((c) => normalize(c.name).includes(normalize(cityQuery))).slice(0, 6) : [];

  function open(item: SearchResult) {
    if (wide) setSelected(item.id);
    else router.push(`/equipment/${item.id}`);
  }

  const header = (
    <View style={styles.header}>
      <PageTitle title="Buscar máquina" subtitle="Máquinas pesadas para alugar, da mais próxima para a mais distante." />
      <Card style={{ gap: space(4) }}>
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
          <T v="small">
            {place ? `Ordenado pela distância de ${place.label}, até 300 km.` : 'Sem localização: mostrando todas, em ordem alfabética.'}
          </T>
        </View>
        <Button label="Buscar" onPress={() => search()} loading={loading} />
      </Card>
      <ErrorText error={error} />
      {results?.length ? (
        <Text style={styles.count}>
          {results.length} {results.length === 1 ? 'máquina' : 'máquinas'}
          {searched.trim() ? ` para “${searched.trim()}”` : ''}
        </Text>
      ) : null}
    </View>
  );

  const list =
    results === null ? (
      <Loading />
    ) : (
      <FlatList
        data={results}
        keyExtractor={(r) => String(r.id)}
        ListHeaderComponent={header}
        ListEmptyComponent={
          <View style={styles.narrowPad}>
            <Empty
              title="Nenhuma máquina encontrada"
              text={place ? 'Tente outro nome ou outra cidade. Buscamos num raio de 300 km.' : 'Tente outro nome de máquina.'}
            />
            <View style={styles.alert}>
              <T v="heading">Avisamos quando aparecer</T>
              {place && searched.trim() ? (
                <>
                  <T v="small">
                    Deixe seu contato e mandamos um e-mail quando alguém anunciar {searched.trim()} perto de {place.label}.
                  </T>
                  <LeadForm
                    key={`${searched}-${place.label}`}
                    kind="ALERTA"
                    source="busca"
                    submitLabel="Quero ser avisado"
                    alert={{ machine: searched.trim(), city: place.label, lat: place.lat, lon: place.lon }}
                  />
                </>
              ) : (
                <T v="small">Escreva a máquina e escolha a cidade da obra para receber um aviso quando ela for anunciada.</T>
              )}
            </View>
          </View>
        }
        renderItem={({ item }) => <EquipmentRow item={item} selected={wide && item.id === selected} onPress={() => open(item)} />}
        keyboardShouldPersistTaps="handled"
      />
    );

  return (
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <Seo
        title="Buscar máquinas pesadas para alugar"
        description="Encontre retroescavadeira, escavadeira, rolo compactador e outras máquinas perto da obra, com agenda e preço por dia."
        path="/buscar"
      />
      {wide ? (
        <View style={styles.split}>
          <View style={styles.listCol}>{list}</View>
          <ScrollView style={styles.detailCol} contentContainerStyle={{ padding: space(8), maxWidth: 880, width: '100%', alignSelf: 'center' }}>
            {selected ? (
              <EquipmentDetail key={selected} id={selected} />
            ) : (
              <Empty title="Selecione uma máquina" text="Os detalhes e a agenda aparecem aqui." />
            )}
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
  listCol: { width: 480, borderRightWidth: 1, borderRightColor: colors.linha },
  detailCol: { flex: 1, backgroundColor: colors.superficie },
  header: { gap: space(4), paddingHorizontal: space(5), paddingTop: space(6), paddingBottom: space(2) },
  narrowPad: { paddingHorizontal: space(5) },
  alert: {
    gap: space(3),
    padding: space(5),
    borderRadius: radius.lg,
    backgroundColor: colors.superficie,
    borderWidth: 1,
    borderColor: colors.linha,
    marginBottom: space(8),
  },
  count: { fontFamily: fonts.bold, fontSize: 14, color: colors.apagado, marginTop: space(2) },
  label: { fontFamily: fonts.semibold, fontSize: 14, color: colors.carvao },
  placeRow: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3), alignItems: 'flex-end' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
  chip: {
    paddingHorizontal: space(3),
    minHeight: 38,
    justifyContent: 'center',
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.terracota,
    backgroundColor: colors.terracotaClara,
  },
  chipText: { fontFamily: fonts.semibold, fontSize: 14, color: colors.barro },
});
