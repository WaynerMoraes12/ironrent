/** Página inicial do site: busca no topo (quem aluga) e bloco forte para quem tem máquina. */
import { Image } from 'expo-image';
import { Link, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, useWindowDimensions, View } from 'react-native';

import { api, mediaUrl } from '@/api/client';
import type { City, SearchResult } from '@/api/types';
import { Button, Plate } from '@/components/ui';
import { featuredMachines } from '@/lib/featured';
import { money } from '@/lib/format';
import { findCity, normalize } from '@/lib/text';
import { colors, focusRing, fonts, lift, radius, space } from '@/theme';

import { CATEGORIES, OWNER_STEPS, RENTER_STEPS, SAFETY } from './content';
import { Contours } from './Contours';
import { Faq } from './Faq';
import { LeadForm } from './LeadForm';
import { Simulator } from './Simulator';
import { Band, H2, P, SitePage } from './SitePage';

type Hover = { pressed: boolean; focused?: boolean; hovered?: boolean };

export function Landing() {
  const [items, setItems] = useState<SearchResult[]>([]);
  useEffect(() => {
    api
      .search({})
      .then((r) => setItems(featuredMachines(r, 8)))
      .catch(() => setItems([]));
  }, []);

  return (
    <SitePage
      title="IronRent: aluguel de máquinas pesadas perto da sua obra"
      description="Alugue retroescavadeira, escavadeira, rolo compactador e outras máquinas pesadas perto da obra. Veja a agenda, pague no site e o locador só recebe depois da devolução. Tem máquina? Anuncie sem mensalidade."
      path="/">
      <Hero spotlight={items.find((x) => x.photos.length)} />
      <Steps />
      <Featured items={items} />
      <Safety />
      <OwnerBlock />
      <Band>
        <H2>Perguntas frequentes</H2>
        <Faq only="renter" />
        <Link href="/perguntas-frequentes" style={styles.more}>
          Ver todas as perguntas
        </Link>
      </Band>
      <FinalCall />
    </SitePage>
  );
}

function Hero({ spotlight }: { spotlight?: SearchResult }) {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const [q, setQ] = useState('');
  const [city, setCity] = useState('');
  const [cities, setCities] = useState<City[]>([]);
  const [picked, setPicked] = useState<City | null>(null);
  // Atalhos pelos tipos que têm anúncio no ar; a lista fixa só aparece se a API não responder.
  const [kinds, setKinds] = useState<string[]>([...CATEGORIES]);

  useEffect(() => {
    api
      .cities()
      .then(setCities)
      .catch(() => setCities([]));
    api
      .categories()
      .then((list) => list.length && setKinds(list.slice(0, 8).map((c) => c.name)))
      .catch(() => undefined);
  }, []);

  const matches = city.trim() && !picked ? cities.filter((c) => normalize(c.name).startsWith(normalize(city))).slice(0, 5) : [];

  function go(machine = q, kind?: string) {
    const c = picked ?? findCity(cities, city);
    router.push({
      pathname: '/buscar',
      params: {
        q: machine.trim() || undefined,
        tipo: kind,
        cidade: c ? `${c.name}/${c.uf}` : city.trim() || undefined,
      },
    });
  }

  const big = width >= 1000 ? 104 : width >= 640 ? 76 : 54;

  return (
    <View style={styles.hero}>
      <Contours color="rgba(224,154,58,0.17)" />
      <View style={styles.heroInner}>
        <View style={styles.heroText}>
          <Text accessibilityRole="header" aria-level={1} style={[styles.h1, { fontSize: big, lineHeight: big * 0.92 }]}>
            Máquina pesada perto da sua obra.
          </Text>
          <P light style={{ fontSize: 18, lineHeight: 28, maxWidth: 560 }}>
            Busque pela cidade, veja a agenda de cada máquina e pague no site. O locador só recebe depois que a máquina volta.
          </P>
          <View style={styles.search} accessibilityRole="search">
            <View style={styles.searchField}>
              <Text style={styles.searchLabel}>Qual máquina?</Text>
              <TextInput
                value={q}
                onChangeText={setQ}
                placeholder="Retroescavadeira, rolo, plataforma…"
                placeholderTextColor="#998A82"
                onSubmitEditing={() => go()}
                returnKeyType="search"
                accessibilityLabel="Qual máquina?"
                style={styles.searchInput}
              />
            </View>
            <View style={[styles.searchField, styles.searchCity]}>
              <Text style={styles.searchLabel}>Onde é a obra?</Text>
              <TextInput
                value={city}
                onChangeText={(t) => {
                  setCity(t);
                  setPicked(null);
                }}
                placeholder="Cidade"
                placeholderTextColor="#998A82"
                onSubmitEditing={() => go()}
                accessibilityLabel="Onde é a obra?"
                style={styles.searchInput}
              />
              {matches.length ? (
                <View style={styles.suggest} accessibilityRole="list">
                  {matches.map((c) => (
                    <Pressable
                      key={`${c.name}-${c.uf}`}
                      accessibilityRole="button"
                      onPress={() => {
                        setPicked(c);
                        setCity(`${c.name}/${c.uf}`);
                      }}
                      style={({ focused, hovered }: Hover) => [
                        styles.suggestItem,
                        (focused || hovered) && {
                          backgroundColor: colors.terracotaClara,
                        },
                      ]}>
                      <Text style={styles.suggestText}>
                        {c.name}/{c.uf}
                      </Text>
                    </Pressable>
                  ))}
                </View>
              ) : null}
            </View>
            <Button label="Buscar máquina" onPress={() => go()} style={styles.searchButton} />
          </View>
          <View style={styles.cats}>
            {kinds.map((c) => (
              <Pressable
                key={c}
                accessibilityRole="link"
                onPress={() => go('', c)}
                style={({ focused, hovered }: Hover) => [styles.cat, hovered && styles.catHover, focused && focusRing]}>
                <Text style={styles.catText}>{c}</Text>
              </Pressable>
            ))}
          </View>
        </View>
        {spotlight ? <Spotlight item={spotlight} /> : null}
      </View>
    </View>
  );
}

/** A máquina com foto em destaque no topo: foto branca e a plaqueta com o preço. */
function Spotlight({ item }: { item: SearchResult }) {
  return (
    <Link href={`/equipment/${item.id}`} asChild>
      <Pressable style={styles.spot} accessibilityLabel={`${item.name}, ${money(item.daily_rate_cents)} por dia`}>
        <View style={styles.spotPhoto}>
          <Image source={mediaUrl(item.photos[0].url)} style={{ width: '100%', height: '100%' }} contentFit="contain" alt={item.name} />
        </View>
        <Plate style={styles.spotPlate}>
          <Text style={styles.spotName} numberOfLines={2}>
            {item.name}
          </Text>
          <View style={styles.spotRow}>
            <Text style={styles.spotPrice}>
              {money(item.daily_rate_cents)}
              <Text style={styles.spotUnit}> por dia</Text>
            </Text>
            <Text style={styles.spotCity}>{item.city}</Text>
          </View>
        </Plate>
      </Pressable>
    </Link>
  );
}

function Steps() {
  return (
    <Band tone="superficie">
      <H2 sub="Sem orçamento por telefone e sem esperar retorno: a agenda e o preço estão no anúncio.">Como alugar</H2>
      <View style={styles.grid3}>
        {RENTER_STEPS.map((s, i) => (
          <View key={s.title} style={styles.step}>
            <View style={styles.stepTop}>
              <Text style={styles.stepNum}>{i + 1}</Text>
              <View style={styles.stepRule} />
            </View>
            <Text style={styles.cardTitle}>{s.title}</Text>
            <Text style={styles.cardText}>{s.text}</Text>
          </View>
        ))}
      </View>
      <Link href="/como-funciona" style={styles.more}>
        Entenda pagamento, devolução e dano
      </Link>
    </Band>
  );
}

function Featured({ items }: { items: SearchResult[] }) {
  const { width } = useWindowDimensions();
  if (!items.length) return null;
  const cols = width >= 1100 ? 4 : width >= 780 ? 3 : width >= 520 ? 2 : 1;
  return (
    <Band>
      <View style={styles.featHead}>
        <H2>Máquinas anunciadas</H2>
        <Link href="/buscar" style={styles.more}>
          Ver todas e buscar perto de você
        </Link>
      </View>
      <View style={styles.grid4}>
        {items.map((e) => (
          <View key={e.id} style={[styles.cell, { width: `${100 / cols}%` }]}>
            <Link href={`/equipment/${e.id}`} asChild>
              <Pressable style={styles.machine}>
                <View style={[styles.machineImg, !e.photos.length && styles.machineNoImg]}>
                  {e.photos.length ? (
                    <Image source={mediaUrl(e.photos[0].url)} style={{ width: '100%', height: '100%' }} contentFit="contain" alt={e.name} />
                  ) : (
                    <Text style={styles.noPhoto}>{e.category}</Text>
                  )}
                </View>
                <View style={styles.machineBody}>
                  <Text style={styles.machineName} numberOfLines={2}>
                    {e.name}
                  </Text>
                  <Text style={styles.machineCity}>{e.city}</Text>
                </View>
                <View style={styles.machinePrice}>
                  <Text style={styles.price}>{money(e.daily_rate_cents)}</Text>
                  <Text style={styles.priceUnit}>por dia</Text>
                </View>
              </Pressable>
            </Link>
          </View>
        ))}
      </View>
    </Band>
  );
}

function Safety() {
  return (
    <Band tone="superficie">
      <H2 sub="O dinheiro só anda quando a máquina anda.">O que protege quem aluga</H2>
      <View style={styles.grid2}>
        {SAFETY.map((s) => (
          <View key={s.title} style={styles.safe}>
            <View style={styles.safeMark} />
            <View style={{ flex: 1, gap: space(2) }}>
              <Text style={styles.cardTitle}>{s.title}</Text>
              <Text style={styles.cardText}>{s.text}</Text>
            </View>
          </View>
        ))}
      </View>
    </Band>
  );
}

function OwnerBlock() {
  return (
    <Band tone="ferro">
      <View style={{ gap: space(4) }}>
        <Text style={styles.ownerKicker}>Para quem tem máquina</Text>
        <H2 light>Máquina parada no pátio não paga a parcela.</H2>
        <P light>
          Anuncie sem mensalidade. O cliente paga no site antes de você entregar, e você recebe por Pix depois da devolução. Faça a conta:
        </P>
      </View>
      <Simulator />
      <View style={styles.grid3}>
        {OWNER_STEPS.map((s, i) => (
          <View key={s.title} style={styles.step}>
            <View style={styles.stepTop}>
              <Text style={[styles.stepNum, { color: colors.cobre }]}>{i + 1}</Text>
              <View style={[styles.stepRule, { backgroundColor: 'rgba(233,221,214,0.3)' }]} />
            </View>
            <Text style={[styles.cardTitle, { color: colors.branco }]}>{s.title}</Text>
            <Text style={[styles.cardText, { color: colors.sobreEscuro }]}>{s.text}</Text>
          </View>
        ))}
      </View>
      <View style={styles.ownerForm}>
        <View
          style={{
            gap: space(3),
            flexBasis: 280,
            flexGrow: 1,
            flexShrink: 1,
            minWidth: 0,
          }}>
          <Text style={styles.ownerFormTitle}>Quer ajuda para anunciar?</Text>
          <Text style={[styles.cardText, { color: colors.sobreEscuro }]}>
            Deixe seu contato e a gente liga para cadastrar com você. Se preferir fazer sozinho, leva uns 10 minutos.
          </Text>
          <Link href="/anuncie" style={[styles.more, { color: colors.branco }]}>
            Ver tudo sobre anunciar
          </Link>
        </View>
        <View style={{ flexBasis: 420, flexGrow: 2, flexShrink: 1, minWidth: 0 }}>
          <LeadForm kind="LOCADOR" source="inicio" submitLabel="Quero anunciar" dark />
        </View>
      </View>
    </Band>
  );
}

function FinalCall() {
  const router = useRouter();
  return (
    <View style={styles.final}>
      <Contours color="rgba(224,154,58,0.12)" />
      <View style={styles.finalInner}>
        <Text accessibilityRole="header" aria-level={2} style={styles.finalTitle}>
          Precisa de uma máquina ou tem uma parada?
        </Text>
        <View style={styles.finalButtons}>
          <Button label="Buscar máquina" onPress={() => router.push('/buscar')} />
          <Button label="Anunciar minha máquina" variant="secondary" onPress={() => router.push('/anuncie')} />
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  hero: { backgroundColor: colors.barro, overflow: 'hidden' },
  heroInner: {
    width: '100%',
    maxWidth: 1180,
    alignSelf: 'center',
    paddingHorizontal: space(5),
    paddingTop: space(16),
    paddingBottom: space(16),
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: space(12),
  },
  heroText: {
    flexBasis: 560,
    flexGrow: 3,
    flexShrink: 1,
    minWidth: 0,
    gap: space(6),
    zIndex: 2,
  },
  h1: { fontFamily: fonts.displayBlack, color: colors.branco, maxWidth: 760 },
  search: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    gap: space(4),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    padding: space(5),
    maxWidth: 820,
    zIndex: 2,
    ...lift,
  },
  searchField: {
    flexBasis: 240,
    flexGrow: 2,
    flexShrink: 1,
    minWidth: 0,
    gap: space(1),
  },
  searchCity: { flexGrow: 1, flexBasis: 180 },
  searchLabel: {
    fontFamily: fonts.bold,
    fontSize: 13,
    color: colors.terracota,
  },
  searchInput: {
    minHeight: 46,
    fontFamily: fonts.medium,
    fontSize: 18,
    color: colors.carvao,
    borderBottomWidth: 2,
    borderBottomColor: colors.linha,
  },
  searchButton: { flexBasis: 170, flexGrow: 1, minHeight: 54 },
  suggest: {
    position: 'absolute',
    top: '100%',
    left: 0,
    right: 0,
    marginTop: space(1),
    backgroundColor: colors.superficie,
    borderWidth: 1,
    borderColor: colors.linha,
    borderRadius: radius.md,
    zIndex: 10,
    ...lift,
  },
  suggestItem: { paddingHorizontal: space(3), paddingVertical: space(2.5) },
  suggestText: { fontFamily: fonts.medium, fontSize: 15, color: colors.carvao },
  cats: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: space(2),
    maxWidth: 820,
  },
  cat: {
    borderWidth: 1.5,
    borderColor: 'rgba(233,221,214,0.35)',
    borderRadius: radius.md,
    paddingHorizontal: space(3.5),
    paddingVertical: space(2),
  },
  catHover: {
    borderColor: colors.cobre,
    backgroundColor: 'rgba(224,154,58,0.12)',
  },
  catText: {
    fontFamily: fonts.medium,
    fontSize: 14,
    color: colors.sobreEscuro,
  },
  spot: {
    flexBasis: 320,
    flexGrow: 1,
    flexShrink: 1,
    maxWidth: 420,
    minWidth: 0,
  },
  spotPhoto: {
    height: 260,
    backgroundColor: colors.branco,
    borderTopLeftRadius: radius.lg,
    borderTopRightRadius: radius.lg,
    padding: space(4),
  },
  spotPlate: {
    borderTopLeftRadius: 0,
    borderTopRightRadius: 0,
    backgroundColor: colors.barroMedio,
    borderColor: '#6B3528',
  },
  spotName: {
    fontFamily: fonts.bold,
    fontSize: 17,
    lineHeight: 22,
    color: colors.branco,
  },
  spotRow: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: space(3),
    flexWrap: 'wrap',
  },
  spotPrice: {
    fontFamily: fonts.displayBlack,
    fontSize: 34,
    lineHeight: 36,
    color: colors.branco,
    fontVariant: ['tabular-nums'],
  },
  spotUnit: {
    fontFamily: fonts.medium,
    fontSize: 14,
    color: colors.sobreEscuroApagado,
  },
  spotCity: {
    fontFamily: fonts.medium,
    fontSize: 14,
    color: colors.sobreEscuro,
    paddingBottom: 4,
  },
  grid3: { flexDirection: 'row', flexWrap: 'wrap', gap: space(10) },
  grid2: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    columnGap: space(12),
    rowGap: space(10),
  },
  grid4: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    marginHorizontal: -space(2.5),
    rowGap: space(5),
  },
  cell: { paddingHorizontal: space(2.5) },
  step: {
    flexBasis: 260,
    flexGrow: 1,
    flexShrink: 1,
    minWidth: 0,
    gap: space(2.5),
  },
  stepTop: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space(4),
    marginBottom: space(1),
  },
  stepNum: {
    fontFamily: fonts.displayBlack,
    fontSize: 72,
    lineHeight: 72,
    color: colors.terracota,
  },
  stepRule: { flex: 1, height: 2, backgroundColor: colors.linhaForte },
  cardTitle: {
    fontFamily: fonts.bold,
    fontSize: 19,
    lineHeight: 25,
    color: colors.carvao,
  },
  cardText: {
    fontFamily: fonts.regular,
    fontSize: 16,
    lineHeight: 25,
    color: colors.apagado,
  },
  safe: {
    flexBasis: 420,
    flexGrow: 1,
    flexShrink: 1,
    minWidth: 0,
    flexDirection: 'row',
    gap: space(4),
  },
  safeMark: {
    width: 12,
    height: 12,
    backgroundColor: colors.terracota,
    marginTop: 7,
    transform: [{ skewX: '-12deg' }],
  },
  featHead: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: space(4),
  },
  machine: {
    flex: 1,
    borderWidth: 1,
    borderColor: colors.linha,
    borderRadius: radius.lg,
    backgroundColor: colors.branco,
    overflow: 'hidden',
  },
  machineImg: {
    height: 180,
    padding: space(3),
    backgroundColor: colors.branco,
    alignItems: 'center',
    justifyContent: 'center',
  },
  machineNoImg: { backgroundColor: colors.concretoEscuro },
  noPhoto: {
    fontFamily: fonts.displayBlack,
    fontSize: 28,
    lineHeight: 30,
    color: '#B3A49A',
    textAlign: 'center',
  },
  machineBody: {
    paddingHorizontal: space(4),
    paddingVertical: space(4),
    gap: space(1),
    flexGrow: 1,
  },
  machineName: {
    fontFamily: fonts.bold,
    fontSize: 17,
    lineHeight: 22,
    color: colors.carvao,
  },
  machineCity: {
    fontFamily: fonts.medium,
    fontSize: 14,
    color: colors.apagado,
  },
  machinePrice: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: space(1.5),
    backgroundColor: colors.barro,
    paddingHorizontal: space(4),
    paddingVertical: space(3),
  },
  price: {
    fontFamily: fonts.displayBlack,
    fontSize: 26,
    lineHeight: 28,
    color: colors.branco,
    fontVariant: ['tabular-nums'],
  },
  priceUnit: {
    fontFamily: fonts.medium,
    fontSize: 13,
    color: colors.sobreEscuroApagado,
  },
  more: {
    fontFamily: fonts.bold,
    fontSize: 16,
    color: colors.terracota,
    textDecorationLine: 'underline',
    alignSelf: 'flex-start',
  },
  ownerKicker: { fontFamily: fonts.bold, fontSize: 16, color: colors.cobre },
  ownerForm: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: space(10),
    borderTopWidth: 1,
    borderTopColor: 'rgba(233,221,214,0.25)',
    paddingTop: space(10),
  },
  ownerFormTitle: {
    fontFamily: fonts.displayBlack,
    fontSize: 34,
    lineHeight: 36,
    color: colors.branco,
  },
  final: { backgroundColor: colors.barro, overflow: 'hidden' },
  finalInner: {
    width: '100%',
    maxWidth: 1180,
    alignSelf: 'center',
    paddingHorizontal: space(5),
    paddingVertical: space(20),
    gap: space(8),
    alignItems: 'flex-start',
  },
  finalTitle: {
    fontFamily: fonts.displayBlack,
    fontSize: 52,
    lineHeight: 52,
    color: colors.branco,
    maxWidth: 760,
  },
  finalButtons: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3) },
});
