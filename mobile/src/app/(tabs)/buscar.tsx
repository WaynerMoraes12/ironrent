import * as Location from 'expo-location';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api } from '@/api/client';
import type { City, SearchResult } from '@/api/types';
import { ResultCard } from '@/components/search/ResultCard';
import { TripSearch, type Trip } from '@/components/search/TripSearch';
import { LeadForm } from '@/components/site/LeadForm';
import { Seo } from '@/components/site/SitePage';
import { Button, Empty, ErrorText, Loading, T } from '@/components/ui';
import { dateRange, today } from '@/lib/format';
import { periodCheck, periodText } from '@/lib/period';
import { orderNote, PRICE_CAPS, type SearchSort } from '@/lib/searchFilters';
import { findCity } from '@/lib/text';
import { colors, focusRing, fonts, radius, space } from '@/theme';

type Place = { label: string; lat: number; lon: number } | null;
const HERE = 'Sua localização';
type Filters = { category: string | null; maxRate: number | null; sort: SearchSort };
type Period = { start: string | null; end: string | null };
const NO_FILTERS: Filters = { category: null, maxRate: null, sort: null };
const SIDEBAR = 1000; // a partir daqui, filtros numa coluna ao lado dos resultados

const query = (text: string, p: Place, f: Filters, period: Period) => ({
  q: text,
  lat: p?.lat,
  lon: p?.lon,
  radius_km: p ? 300 : undefined,
  start: period.start ?? undefined,
  end: period.end ?? undefined,
  category: f.category ?? undefined,
  max_rate_cents: f.maxRate ?? undefined,
  sort: f.sort ?? undefined,
});

const placeOf = (c: City | undefined): Place => (c ? { label: `${c.name}/${c.uf}`, lat: c.lat, lon: c.lon } : null);

export default function SearchScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ q?: string; cidade?: string; tipo?: string; de?: string; ate?: string }>();
  const { width } = useWindowDimensions();
  const side = width >= SIDEBAR;

  // Datas da URL só valem se formam um período aceito pela busca.
  const urlPeriod: Period =
    params.de && params.ate && !periodCheck(params.de, params.ate, today())
      ? { start: params.de, end: params.ate }
      : { start: null, end: null };

  const [searched, setSearched] = useState(params.q ?? '');
  const [place, setPlace] = useState<Place>(null);
  const [period, setPeriod] = useState<Period>(urlPeriod);
  const [cities, setCities] = useState<City[]>([]);
  const [citiesState, setCitiesState] = useState<'carregando' | 'ok' | 'erro'>('carregando');
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>({ ...NO_FILTERS, category: params.tipo ?? null });
  const [categories, setCategories] = useState<{ name: string; count: number }[]>([]);
  const [barKey, setBarKey] = useState(0);
  const [barInitial, setBarInitial] = useState<Trip>({
    q: params.q ?? '',
    city: params.cidade ?? '',
    start: urlPeriod.start,
    end: urlPeriod.end,
  });

  useEffect(() => {
    api
      .cities()
      .then((list) => {
        setCities(list);
        setCitiesState('ok');
      })
      .catch(() => setCitiesState('erro'));
    api
      .categories()
      .then(setCategories)
      .catch(() => setCategories([]));
  }, []);

  // Só a busca mais recente mostra resultado: uma resposta lenta de um filtro anterior é descartada.
  const lastSearch = useRef(0);

  async function search(nextPlace: Place = place, text = searched, f: Filters = filters, p: Period = period) {
    const mine = ++lastSearch.current;
    setLoading(true);
    setError(null);
    try {
      const res = await api.search(query(text, nextPlace, f, p));
      if (mine !== lastSearch.current) return;
      setResults(res);
      setSearched(text);
      setPlace(nextPlace);
      setPeriod(p);
    } catch (e) {
      if (mine === lastSearch.current) setError((e as Error).message);
    } finally {
      if (mine === lastSearch.current) setLoading(false);
    }
  }

  // Primeira carga: o que veio da página inicial (máquina, cidade, tipo e datas) ou tudo.
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    if (params.cidade && citiesState === 'carregando') return; // espera a lista de cidades para achar a coordenada
    started.current = true;
    const c = params.cidade ? findCity(cities, params.cidade) : undefined;
    const p = placeOf(c);
    const mine = ++lastSearch.current;
    api
      .search(query(params.q ?? '', p, filters, urlPeriod))
      .then((res) => {
        if (mine !== lastSearch.current) return;
        setResults(res);
        setPlace(p);
        if (params.cidade && !c)
          setError(
            citiesState === 'erro'
              ? 'Não carregamos a lista de cidades. Mostrando as máquinas sem a distância até a obra.'
              : `Ainda não temos ${params.cidade} na lista. Digite a cidade mais próxima da obra.`,
          );
      })
      .catch((e) => mine === lastSearch.current && setError((e as Error).message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [citiesState]);

  async function useMyLocation() {
    setLocating(true);
    setError(null);
    try {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') {
        setError('Sem permissão de localização. Digite a cidade da obra.');
        return;
      }
      const pos = await Location.getCurrentPositionAsync({});
      await search({ label: HERE, lat: pos.coords.latitude, lon: pos.coords.longitude });
    } catch {
      setError('Não foi possível obter sua localização. Digite a cidade da obra.');
    } finally {
      setLocating(false);
    }
  }

  async function onTrip(trip: Trip, city: City | undefined) {
    const typed = trip.city.trim();
    // Campo vazio depois de "Usar minha localização": continua medindo a distância de onde a pessoa está.
    const p = city ? placeOf(city) : typed || place?.label === HERE ? place : null;
    await search(p, trip.q.trim(), filters, { start: trip.start, end: trip.end });
    if (typed && !city) setError(`Não achamos “${typed}”. Escolha uma cidade da lista que aparece ao digitar.`);
  }

  function setFilter(change: Partial<Filters>) {
    const next = { ...filters, ...change };
    setFilters(next);
    search(place, searched, next);
  }

  function choose(item: SearchResult) {
    router.push({
      pathname: '/equipment/[id]',
      params: { id: String(item.id), ...(period.start && period.end ? { de: period.start, ate: period.end } : {}) },
    });
  }

  function clearAll() {
    setFilters(NO_FILTERS);
    setBarInitial({ q: '', city: '', start: null, end: null });
    setBarKey((k) => k + 1);
    search(null, '', NO_FILTERS, { start: null, end: null });
  }

  const filtered = filters.category !== null || filters.maxRate !== null;
  const filterGroups = (
    <>
      {categories.length ? (
        <FilterGroup
          label="Tipo de máquina"
          value={filters.category}
          onChange={(v) => setFilter({ category: v })}
          options={categories.map((c) => ({ value: c.name, label: c.name, count: c.count }))}
          allLabel="Todos os tipos"
          vertical={side}
        />
      ) : null}
      <FilterGroup
        label="Diária máxima"
        value={filters.maxRate === null ? null : String(filters.maxRate)}
        onChange={(v) => setFilter({ maxRate: v === null ? null : Number(v) })}
        options={PRICE_CAPS.map((c) => ({ value: String(c.cents), label: c.label }))}
        allLabel="Qualquer valor"
        vertical={side}
      />
      <FilterGroup
        label="Ordenar por"
        value={filters.sort}
        onChange={(v) => setFilter({ sort: v as SearchSort })}
        options={[
          { value: 'preco', label: 'Menor diária' },
          { value: 'avaliacao', label: 'Mais bem avaliadas' },
        ]}
        allLabel={place ? 'Mais perto da obra' : 'Nome'}
        vertical={side}
      />
    </>
  );

  const summary = (
    <View style={styles.summary}>
      <Text style={styles.count} accessibilityRole="header" aria-level={1}>
        {results === null
          ? 'Buscando máquinas…'
          : `${results.length} ${results.length === 1 ? 'máquina' : 'máquinas'}${searched.trim() ? ` para “${searched.trim()}”` : ''}`}
      </Text>
      <T v="small">
        {period.start && period.end ? `Livres de ${dateRange(period.start, period.end)} (${periodText(period.start, period.end)}). ` : ''}
        {orderNote(filters.sort, place?.label ?? null)}
      </T>
    </View>
  );

  const emptyState = (
    <View style={{ gap: space(4) }}>
      <Empty
        title="Nenhuma máquina encontrada"
        text={
          filtered
            ? 'Nenhuma máquina passa em todos os filtros escolhidos.'
            : period.start
              ? 'Nenhuma máquina livre em todo o período. Tente outras datas.'
              : place
                ? 'Tente outro nome ou outra cidade. Buscamos num raio de 300 km.'
                : 'Tente outro nome de máquina.'
        }
        action={<Button label="Limpar busca e filtros" variant="secondary" onPress={clearAll} />}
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
  );

  return (
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <Seo
        title="Buscar máquinas pesadas para alugar"
        description="Encontre retroescavadeira, escavadeira, rolo compactador e outras máquinas perto da obra, com agenda e preço por dia."
        path="/buscar"
      />
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.scroll}>
        <View style={styles.band}>
          <View style={styles.inner}>
            <TripSearch
              key={barKey}
              initial={barInitial}
              cities={cities}
              onSearch={onTrip}
              busy={loading}
              onUseLocation={useMyLocation}
              locating={locating}
              submitLabel="Atualizar busca"
            />
          </View>
        </View>

        <View style={[styles.inner, styles.content, side && styles.contentSide]}>
          {side ? (
            <View style={styles.sidebar} accessibilityLabel="Filtros">
              <Text style={styles.sideTitle}>Filtros</Text>
              {filterGroups}
            </View>
          ) : null}
          <View style={styles.results}>
            {summary}
            {!side ? <View style={styles.inlineFilters}>{filterGroups}</View> : null}
            <ErrorText error={error} />
            {results === null ? (
              <Loading />
            ) : results.length ? (
              <View style={styles.list}>
                {results.map((item) => (
                  <ResultCard key={item.id} item={item} start={period.start} end={period.end} onChoose={() => choose(item)} />
                ))}
              </View>
            ) : (
              emptyState
            )}
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

/** Um grupo de filtro: escolha única. Na coluna lateral vira lista; no celular, botões roláveis. */
function FilterGroup({
  label,
  value,
  onChange,
  options,
  allLabel,
  vertical,
}: {
  label: string;
  value: string | null;
  onChange: (v: string | null) => void;
  options: { value: string; label: string; count?: number }[];
  allLabel: string;
  vertical: boolean;
}) {
  const all = [{ value: null as string | null, label: allLabel, count: undefined as number | undefined }, ...options];
  const items = all.map((o) => {
    const active = o.value === value;
    return (
      <Pressable
        key={o.value ?? 'todos'}
        accessibilityRole="radio"
        accessibilityState={{ checked: active }}
        onPress={() => onChange(o.value)}
        style={({ focused, hovered }: { pressed: boolean; focused?: boolean; hovered?: boolean }) => [
          vertical ? styles.option : styles.chip,
          vertical && hovered && styles.optionHover,
          !vertical && active && styles.chipOn,
          focused && focusRing,
        ]}>
        {vertical ? <View style={[styles.radio, active && styles.radioOn]}>{active ? <View style={styles.radioDot} /> : null}</View> : null}
        <Text style={[vertical ? styles.optionText : styles.chipText, active && (vertical ? styles.optionTextOn : styles.chipTextOn)]}>
          {o.label}
        </Text>
        {vertical && o.count !== undefined ? <Text style={styles.optionCount}>{o.count}</Text> : null}
      </Pressable>
    );
  });
  return (
    <View style={styles.group}>
      <Text style={styles.groupLabel}>{label}</Text>
      {vertical ? (
        <View accessibilityRole="radiogroup" accessibilityLabel={label}>
          {items}
        </View>
      ) : (
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <View accessibilityRole="radiogroup" accessibilityLabel={label} style={styles.chips}>
            {items}
          </View>
        </ScrollView>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.areia },
  scroll: { paddingBottom: space(12) },
  band: { backgroundColor: colors.barro, paddingVertical: space(6), paddingHorizontal: space(5), zIndex: 2 },
  inner: { width: '100%', maxWidth: 1200, alignSelf: 'center' },
  content: { paddingHorizontal: space(5), paddingTop: space(6), gap: space(6) },
  contentSide: { flexDirection: 'row', alignItems: 'flex-start' },
  sidebar: {
    width: 260,
    gap: space(6),
    padding: space(5),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
  },
  sideTitle: { fontFamily: fonts.display, fontSize: 26, lineHeight: 28, color: colors.barro },
  results: { flex: 1, gap: space(4), minWidth: 0 },
  summary: { gap: space(1) },
  count: { fontFamily: fonts.display, fontSize: 30, lineHeight: 32, color: colors.barro },
  inlineFilters: { gap: space(3) },
  list: { gap: space(4) },
  group: { gap: space(2) },
  groupLabel: { fontFamily: fonts.bold, fontSize: 13, color: colors.apagado },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space(2.5),
    minHeight: 36,
    paddingHorizontal: space(1),
    borderRadius: radius.sm,
  },
  optionHover: { backgroundColor: colors.areia },
  optionText: { flex: 1, fontFamily: fonts.medium, fontSize: 14, color: colors.carvao },
  optionTextOn: { fontFamily: fonts.bold },
  optionCount: { fontFamily: fonts.medium, fontSize: 13, color: colors.apagado, fontVariant: ['tabular-nums'] },
  radio: {
    width: 18,
    height: 18,
    borderRadius: 9,
    borderWidth: 2,
    borderColor: colors.linhaForte,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioOn: { borderColor: colors.terracota },
  radioDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: colors.terracota },
  chips: { flexDirection: 'row', gap: space(2), paddingVertical: 2 },
  chip: {
    paddingHorizontal: space(3),
    minHeight: 36,
    justifyContent: 'center',
    borderRadius: 999,
    borderWidth: 1.5,
    borderColor: colors.linhaForte,
    backgroundColor: colors.superficie,
  },
  chipOn: { borderColor: colors.barro, backgroundColor: colors.barro },
  chipText: { fontFamily: fonts.semibold, fontSize: 13, color: colors.carvao },
  chipTextOn: { color: colors.branco },
  alert: {
    gap: space(3),
    padding: space(5),
    borderRadius: radius.lg,
    backgroundColor: colors.superficie,
    borderWidth: 1,
    borderColor: colors.linha,
  },
});
