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
import { orderNote, PRICE_CAPS, type SearchSort } from '@/lib/searchFilters';
import { findCity, normalize } from '@/lib/text';
import { colors, focusRing, fonts, radius, space, WIDE } from '@/theme';

type Place = { label: string; lat: number; lon: number } | null;
type Filters = { category: string | null; maxRate: number | null; sort: SearchSort };
const NO_FILTERS: Filters = { category: null, maxRate: null, sort: null };

const query = (text: string, p: Place, f: Filters) => ({
  q: text,
  lat: p?.lat,
  lon: p?.lon,
  radius_km: p ? 300 : undefined,
  category: f.category ?? undefined,
  max_rate_cents: f.maxRate ?? undefined,
  sort: f.sort ?? undefined,
});

export default function SearchScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ q?: string; cidade?: string; tipo?: string }>();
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
  const [filters, setFilters] = useState<Filters>({ ...NO_FILTERS, category: params.tipo ?? null });
  const [categories, setCategories] = useState<{ name: string; count: number }[]>([]);

  useEffect(() => {
    api
      .cities()
      .then(setCities)
      .catch(() => setCities([]));
    api
      .categories()
      .then(setCategories)
      .catch(() => setCategories([]));
  }, []);

  // Só a busca mais recente mostra resultado: uma resposta lenta de um filtro anterior é descartada.
  const lastSearch = useRef(0);

  async function search(nextPlace: Place = place, text = q, f: Filters = filters) {
    const mine = ++lastSearch.current;
    setLoading(true);
    setError(null);
    try {
      const res = await api.search(query(text, nextPlace, f));
      if (mine !== lastSearch.current) return;
      setResults(res);
      setSearched(text);
      setSelected(wide && res.length ? res[0].id : null);
    } catch (e) {
      if (mine === lastSearch.current) setError((e as Error).message);
    } finally {
      if (mine === lastSearch.current) setLoading(false);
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
      .search(query(text, p, { ...NO_FILTERS, category: params.tipo ?? null }))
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

  const filtered = filters.category !== null || filters.maxRate !== null;

  function setFilter(change: Partial<Filters>) {
    const next = { ...filters, ...change };
    setFilters(next);
    search(place, searched, next);
  }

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
          <T v="small">{orderNote(filters.sort, place?.label ?? null)}</T>
        </View>
        <Button label="Buscar" onPress={() => search()} loading={loading} />
      </Card>
      <View style={styles.filters}>
        {categories.length ? (
          <FilterRow
            label="Tipo"
            value={filters.category}
            onChange={(v) => setFilter({ category: v })}
            options={categories.map((c) => ({ value: c.name, label: `${c.name} (${c.count})` }))}
            allLabel="Todos"
          />
        ) : null}
        <FilterRow
          label="Diária"
          value={filters.maxRate === null ? null : String(filters.maxRate)}
          onChange={(v) => setFilter({ maxRate: v === null ? null : Number(v) })}
          options={PRICE_CAPS.map((c) => ({ value: String(c.cents), label: c.label }))}
          allLabel="Qualquer valor"
        />
        <FilterRow
          label="Ordem"
          value={filters.sort}
          onChange={(v) => setFilter({ sort: v as SearchSort })}
          options={[
            { value: 'preco', label: 'Menor diária' },
            { value: 'avaliacao', label: 'Mais bem avaliadas' },
          ]}
          allLabel={place ? 'Mais perto' : 'Nome'}
        />
      </View>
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
              text={
                filtered
                  ? 'Nenhuma máquina passa em todos os filtros escolhidos.'
                  : place
                    ? 'Tente outro nome ou outra cidade. Buscamos num raio de 300 km.'
                    : 'Tente outro nome de máquina.'
              }
              action={filtered ? <Button label="Limpar filtros" variant="secondary" onPress={() => setFilter(NO_FILTERS)} /> : undefined}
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

/** Uma linha de filtro: "todos" mais as opções, roláveis na horizontal. */
function FilterRow({
  label,
  value,
  onChange,
  options,
  allLabel,
}: {
  label: string;
  value: string | null;
  onChange: (v: string | null) => void;
  options: { value: string; label: string }[];
  allLabel: string;
}) {
  const all = [{ value: null as string | null, label: allLabel }, ...options];
  return (
    <View style={styles.filterRow}>
      <Text style={styles.filterLabel}>{label}</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.filterChips}>
        <View accessibilityRole="radiogroup" accessibilityLabel={label} style={styles.filterChips}>
          {all.map((o) => {
            const active = o.value === value;
            return (
              <Pressable
                key={o.value ?? 'todos'}
                accessibilityRole="radio"
                accessibilityState={{ checked: active }}
                onPress={() => onChange(o.value)}
                style={({ focused }: { pressed: boolean; focused?: boolean }) => [
                  styles.filterChip,
                  active && styles.filterChipOn,
                  focused && focusRing,
                ]}>
                <Text style={[styles.filterChipText, active && styles.filterChipTextOn]}>{o.label}</Text>
              </Pressable>
            );
          })}
        </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  filters: { gap: space(2.5) },
  filterRow: { flexDirection: 'row', alignItems: 'center', gap: space(3) },
  filterLabel: { width: 52, fontFamily: fonts.bold, fontSize: 13, color: colors.apagado },
  filterChips: { flexDirection: 'row', gap: space(2), paddingVertical: 2 },
  filterChip: {
    paddingHorizontal: space(3),
    minHeight: 34,
    justifyContent: 'center',
    borderRadius: 999,
    borderWidth: 1.5,
    borderColor: colors.linhaForte,
    backgroundColor: colors.superficie,
  },
  filterChipOn: { borderColor: colors.barro, backgroundColor: colors.barro },
  filterChipText: { fontFamily: fonts.semibold, fontSize: 13, color: colors.carvao },
  filterChipTextOn: { color: colors.branco },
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
