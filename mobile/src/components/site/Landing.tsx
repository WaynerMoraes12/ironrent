/** Página inicial do site: busca no topo (quem aluga) e bloco forte para quem tem máquina. */
import { Image } from 'expo-image';
import { Link, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { api, mediaUrl } from '@/api/client';
import type { City, SearchResult } from '@/api/types';
import { Button } from '@/components/ui';
import { money } from '@/lib/format';
import { findCity, normalize } from '@/lib/text';
import { colors, focusRing, fonts, radius, space } from '@/theme';

import { CATEGORIES, OWNER_STEPS, RENTER_STEPS, SAFETY } from './content';
import { Faq } from './Faq';
import { LeadForm } from './LeadForm';
import { Simulator } from './Simulator';
import { Band, H1, H2, P, SitePage } from './SitePage';

export function Landing() {
  return (
    <SitePage
      title="IronRent: aluguel de máquinas pesadas perto da sua obra"
      description="Alugue retroescavadeira, escavadeira, rolo compactador e outras máquinas pesadas perto da obra. Veja a agenda, pague no site e o locador só recebe depois da devolução. Tem máquina? Anuncie sem mensalidade."
      path="/">
      <Hero />
      <Steps />
      <Safety />
      <Featured />
      <OwnerBlock />
      <Band tone="superficie">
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

function Hero() {
  const router = useRouter();
  const [q, setQ] = useState('');
  const [city, setCity] = useState('');
  const [cities, setCities] = useState<City[]>([]);
  const [picked, setPicked] = useState<City | null>(null);

  useEffect(() => {
    api.cities().then(setCities).catch(() => setCities([]));
  }, []);

  const matches = city.trim() && !picked ? cities.filter((c) => normalize(c.name).startsWith(normalize(city))).slice(0, 5) : [];

  function go(machine = q) {
    const c = picked ?? findCity(cities, city);
    router.push({
      pathname: '/buscar',
      params: { q: machine.trim() || undefined, cidade: c ? `${c.name}/${c.uf}` : city.trim() || undefined },
    });
  }

  return (
    <View style={styles.hero}>
      <View style={styles.heroInner}>
        <H1>Máquina pesada perto da sua obra.</H1>
        <P style={{ maxWidth: 620 }}>
          Busque pela cidade, veja a agenda de cada máquina e pague no site. O locador só recebe depois que a máquina volta.
        </P>
        <View style={styles.search} accessibilityRole="search">
          <View style={styles.searchField}>
            <Text style={styles.searchLabel}>Qual máquina?</Text>
            <TextInput
              value={q}
              onChangeText={setQ}
              placeholder="Retroescavadeira, rolo, plataforma…"
              placeholderTextColor="#9C8A82"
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
              placeholderTextColor="#9C8A82"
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
                    style={({ focused, hovered }: { pressed: boolean; focused?: boolean; hovered?: boolean }) => [
                      styles.suggestItem,
                      (focused || hovered) && { backgroundColor: colors.terracotaClara },
                    ]}>
                    <Text style={styles.suggestText}>
                      {c.name}/{c.uf}
                    </Text>
                  </Pressable>
                ))}
              </View>
            ) : null}
          </View>
          <Button label="Buscar" onPress={() => go()} style={styles.searchButton} />
        </View>
        <View style={styles.cats}>
          {CATEGORIES.map((c) => (
            <Pressable
              key={c}
              accessibilityRole="link"
              onPress={() => go(c)}
              style={({ focused, hovered }: { pressed: boolean; focused?: boolean; hovered?: boolean }) => [
                styles.cat,
                hovered && { borderColor: colors.terracota },
                focused && focusRing,
              ]}>
              <Text style={styles.catText}>{c}</Text>
            </Pressable>
          ))}
        </View>
      </View>
    </View>
  );
}

function Steps() {
  return (
    <Band tone="superficie">
      <H2>Como alugar</H2>
      <View style={styles.grid3}>
        {RENTER_STEPS.map((s, i) => (
          <View key={s.title} style={styles.step}>
            <Text style={styles.stepNum}>{i + 1}</Text>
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

function Safety() {
  return (
    <Band>
      <H2>O que protege quem aluga</H2>
      <View style={styles.grid2}>
        {SAFETY.map((s) => (
          <View key={s.title} style={styles.safe}>
            <Text style={styles.cardTitle}>{s.title}</Text>
            <Text style={styles.cardText}>{s.text}</Text>
          </View>
        ))}
      </View>
    </Band>
  );
}

function Featured() {
  const [items, setItems] = useState<SearchResult[]>([]);
  useEffect(() => {
    api
      .search({})
      .then((r) => setItems(r.filter((x) => x.photos.length).slice(0, 4)))
      .catch(() => setItems([]));
  }, []);
  if (!items.length) return null;
  return (
    <Band tone="superficie">
      <H2>Máquinas anunciadas</H2>
      <View style={styles.grid4}>
        {items.map((e) => (
          <Link key={e.id} href={`/equipment/${e.id}`} asChild>
            <Pressable style={({ hovered, focused }: { pressed: boolean; hovered?: boolean; focused?: boolean }) => [styles.machine, hovered && { borderColor: colors.terracota }, focused && focusRing]}>
              <View style={styles.machineImg}>
                <Image source={mediaUrl(e.photos[0].url)} style={{ width: '100%', height: '100%' }} contentFit="contain" alt={e.name} />
              </View>
              <Text style={styles.cardTitle} numberOfLines={2}>
                {e.name}
              </Text>
              <Text style={styles.cardText}>{e.city}</Text>
              <Text style={styles.price}>
                {money(e.daily_rate_cents)} <Text style={styles.cardText}>por dia</Text>
              </Text>
            </Pressable>
          </Link>
        ))}
      </View>
      <Link href="/buscar" style={styles.more}>
        Ver todas e buscar perto de você
      </Link>
    </Band>
  );
}

function OwnerBlock() {
  return (
    <Band tone="barro">
      <View style={{ gap: space(3) }}>
        <Text style={styles.ownerKicker}>Para quem tem máquina</Text>
        <H2 light>Máquina parada no pátio não paga a parcela.</H2>
        <P light>
          Anuncie sem mensalidade. O cliente paga no site antes de você entregar, e você recebe por Pix depois da devolução. Faça a conta:
        </P>
      </View>
      <Simulator />
      <View style={styles.grid3}>
        {OWNER_STEPS.map((s, i) => (
          <View key={s.title} style={styles.ownerStep}>
            <Text style={[styles.stepNum, { color: colors.cobre }]}>{i + 1}</Text>
            <Text style={[styles.cardTitle, { color: colors.areia }]}>{s.title}</Text>
            <Text style={[styles.cardText, { color: '#EBDDD5' }]}>{s.text}</Text>
          </View>
        ))}
      </View>
      <View style={styles.ownerForm}>
        <View style={{ gap: space(2), flexBasis: 280, flexGrow: 1, flexShrink: 1, minWidth: 0 }}>
          <Text style={[styles.cardTitle, { color: colors.areia, fontSize: 22, lineHeight: 28 }]}>Quer ajuda para anunciar?</Text>
          <Text style={[styles.cardText, { color: '#EBDDD5' }]}>
            Deixe seu contato e a gente liga para cadastrar com você. Se preferir fazer sozinho, leva uns 10 minutos.
          </Text>
          <Link href="/anuncie" style={[styles.more, { color: colors.areia }]}>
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
    <Band>
      <View style={styles.final}>
        <H2>Precisa de uma máquina ou tem uma parada?</H2>
        <View style={styles.finalButtons}>
          <Button label="Buscar máquina" onPress={() => router.push('/buscar')} />
          <Button label="Anunciar minha máquina" variant="secondary" onPress={() => router.push('/anuncie')} />
        </View>
      </View>
    </Band>
  );
}

const styles = StyleSheet.create({
  hero: { backgroundColor: colors.areia, borderBottomWidth: 1, borderBottomColor: colors.linha },
  heroInner: { width: '100%', maxWidth: 1180, alignSelf: 'center', paddingHorizontal: space(5), paddingTop: space(16), paddingBottom: space(12), gap: space(5) },
  search: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    gap: space(3),
    backgroundColor: colors.superficie,
    borderWidth: 1.5,
    borderColor: colors.linha,
    borderRadius: radius.lg,
    padding: space(4),
    maxWidth: 980,
    zIndex: 2,
  },
  searchField: { flexBasis: 260, flexGrow: 2, flexShrink: 1, minWidth: 0, gap: space(1) },
  searchCity: { flexGrow: 1, flexBasis: 200 },
  searchLabel: { fontFamily: fonts.semibold, fontSize: 13, color: colors.apagado },
  searchInput: { minHeight: 48, fontFamily: fonts.medium, fontSize: 18, color: colors.carvao, borderBottomWidth: 1.5, borderBottomColor: colors.linha },
  searchButton: { flexBasis: 140, flexGrow: 0, minHeight: 52 },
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
  },
  suggestItem: { paddingHorizontal: space(3), paddingVertical: space(2.5) },
  suggestText: { fontFamily: fonts.medium, fontSize: 15, color: colors.carvao },
  cats: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2), maxWidth: 980 },
  cat: { borderWidth: 1.5, borderColor: colors.linha, borderRadius: 999, paddingHorizontal: space(3.5), paddingVertical: space(2), backgroundColor: colors.superficie },
  catText: { fontFamily: fonts.medium, fontSize: 14, color: colors.barro },
  grid3: { flexDirection: 'row', flexWrap: 'wrap', gap: space(8) },
  grid2: { flexDirection: 'row', flexWrap: 'wrap', gap: space(6) },
  grid4: { flexDirection: 'row', flexWrap: 'wrap', gap: space(5) },
  step: { flexBasis: 260, flexGrow: 1, flexShrink: 1, minWidth: 0, gap: space(2) },
  stepNum: { fontFamily: fonts.black, fontSize: 44, lineHeight: 48, color: colors.terracota },
  cardTitle: { fontFamily: fonts.bold, fontSize: 18, lineHeight: 24, color: colors.carvao },
  cardText: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 23, color: colors.apagado },
  safe: { flexBasis: 420, flexGrow: 1, flexShrink: 1, minWidth: 0, gap: space(2), borderLeftWidth: 3, borderLeftColor: colors.terracota, paddingLeft: space(4) },
  machine: { flexBasis: 230, flexGrow: 1, flexShrink: 1, minWidth: 0, maxWidth: 360, gap: space(1.5), borderWidth: 1.5, borderColor: colors.linha, borderRadius: radius.lg, padding: space(3), backgroundColor: colors.branco },
  machineImg: { height: 170, borderRadius: radius.md, overflow: 'hidden', backgroundColor: colors.branco, marginBottom: space(1) },
  price: { fontFamily: fonts.bold, fontSize: 17, color: colors.barro },
  more: { fontFamily: fonts.semibold, fontSize: 16, color: colors.terracota, textDecorationLine: 'underline', alignSelf: 'flex-start' },
  ownerKicker: { fontFamily: fonts.semibold, fontSize: 16, color: colors.cobre },
  ownerStep: { flexBasis: 260, flexGrow: 1, flexShrink: 1, minWidth: 0, gap: space(2) },
  ownerForm: { flexDirection: 'row', flexWrap: 'wrap', gap: space(8), borderTopWidth: 1, borderTopColor: 'rgba(246,239,233,0.25)', paddingTop: space(8) },
  final: { gap: space(5), alignItems: 'flex-start' },
  finalButtons: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3) },
});
