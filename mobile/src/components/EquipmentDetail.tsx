import { Link, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Platform, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import { api } from '@/api/client';
import type { CalendarDay, Equipment, Review } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { AvailabilityStrip, StripLegend, type Range } from '@/components/AvailabilityStrip';
import { BookingPanel } from '@/components/booking/BookingPanel';
import { Badge, Card, Choice, ErrorText, Loading, Notice, T } from '@/components/ui';
import { PhotoGallery } from '@/components/photos/PhotoGallery';
import { ReviewList } from '@/components/reviews/ReviewList';
import { Stars } from '@/components/reviews/Stars';
import { Seo } from '@/components/site/Seo';
import { VideoProof } from '@/components/VideoProof';
import { addDays, money, sizeLabel, today } from '@/lib/format';
import { rangeProblem } from '@/lib/period';
import { ratingText } from '@/lib/reviews';
import { colors, fonts, space } from '@/theme';

const HORIZON_DAYS = 90;

/** withSeo: título e descrição da página da máquina (só na página própria dela, não no painel da busca). */
export function EquipmentDetail({ id, withSeo, initial }: { id: number; withSeo?: boolean; initial?: Range }) {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const wide = width >= 1060;
  const [note, setNote] = useState<string | null>(null);
  const { user } = useAuth();
  const [eq, setEq] = useState<Equipment | null>(null);
  const [days, setDays] = useState<CalendarDay[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [range, setRange] = useState<Range>({ start: null, end: null });
  const [units, setUnits] = useState(1);

  const wantStart = initial?.start ?? null;
  const wantEnd = initial?.end ?? null;

  // O componente é remontado (key) quando muda de máquina, então o estado começa limpo.
  useEffect(() => {
    let alive = true;
    const start = today();
    Promise.all([api.equipment(id), api.calendar(id, start, addDays(start, HORIZON_DAYS - 1)), api.equipmentReviews(id).catch(() => [])])
      .then(([e, cal, revs]) => {
        if (!alive) return;
        setEq(e);
        setDays(cal);
        setReviews(revs);
        // Datas vindas da busca: entram já escolhidas se couberem na agenda.
        if (wantStart && wantEnd) {
          const why = rangeProblem(cal, wantStart, wantEnd, 1);
          if (why) setNote(`As datas da busca não servem aqui: ${why}`);
          else setRange({ start: wantStart, end: wantEnd });
        }
      })
      .catch((err) => alive && setError((err as Error).message));
    return () => {
      alive = false;
    };
  }, [id, wantStart, wantEnd]);

  if (error) return <ErrorText error={error} />;
  if (!eq) return <Loading />;

  const video = eq.media.find((m) => m.kind === 'VIDEO');
  const isOwner = user?.id === eq.owner_id;

  function reserve() {
    if (!user) {
      router.push('/login');
      return;
    }
    if (!range.start || !range.end || rangeProblem(days, range.start, range.end, units)) return;
    router.push({
      pathname: '/booking/new',
      params: { equipment: String(eq!.id), start: range.start!, end: range.end!, units: String(units) },
    });
  }

  const panel = (
    <BookingPanel
      eq={eq}
      days={days}
      range={range}
      onRange={(r) => {
        setRange(r);
        setNote(null);
      }}
      units={units}
      onUnits={setUnits}
      onContinue={reserve}
      signedIn={!!user}
      isOwner={isOwner}
    />
  );

  const main = (
    <View style={styles.main}>
      <PhotoGallery photos={eq.photos} name={eq.name} />
      <View style={{ gap: space(2) }}>
        <Text style={styles.kicker}>
          {eq.category} em {eq.city}
        </Text>
        <Text accessibilityRole="header" aria-level={1} style={[styles.name, !wide && styles.nameNarrow]}>
          {eq.name}
        </Text>
        <View style={styles.byline}>
          <T v="small">
            Anunciada por{' '}
            <Link href={{ pathname: '/locador/[id]', params: { id: String(eq.owner_id) } }} style={styles.ownerLink}>
              {eq.owner_name}
            </Link>
          </T>
          {eq.rating_count ? (
            <View style={styles.rating}>
              <Stars value={eq.rating_avg} />
              <T v="small">{ratingText(eq.rating_avg, eq.rating_count)}</T>
            </View>
          ) : null}
        </View>
      </View>

      <View style={styles.facts}>
        <Fact label="Porte" value={sizeLabel[eq.size_class].replace(' porte', '')} />
        <Fact label="Unidades" value={String(eq.units)} />
        <Fact label="Retirada em" value={eq.city} />
        <Fact label="Valor declarado" value={money(eq.declared_value_cents)} />
        <Fact label="Uso incluído" value={`${eq.hours_per_day} h por diária`} />
        <Fact label="Hora extra" value={money(eq.extra_hour_cents)} />
      </View>
      <View style={styles.badges}>
        <Badge label="Posse verificada por vídeo" tone="ok" />
        <Badge label="Pagamento só pelo site" tone="brand" />
      </View>

      {eq.description ? (
        <View style={{ gap: space(2) }}>
          <T v="heading">Sobre a máquina</T>
          <T v="body" style={{ fontSize: 16, lineHeight: 25 }}>
            {eq.description}
          </T>
        </View>
      ) : null}

      {video ? <VideoProof url={video.url} /> : null}

      <Card title="Agenda dos próximos 90 dias">
        <T v="small">Toque no dia da retirada e depois no dia da devolução. Cada marca é uma unidade: cheia está livre.</T>
        {eq.units > 1 && wide ? null : eq.units > 1 ? (
          <Choice
            label="Unidades"
            value={String(units)}
            onChange={(v) => {
              setUnits(Number(v));
              setRange({ start: null, end: null });
            }}
            options={Array.from({ length: eq.units }, (_, i) => ({ value: String(i + 1), label: String(i + 1) }))}
          />
        ) : null}
        <AvailabilityStrip days={days} totalUnits={eq.units} units={units} range={range} onChange={setRange} />
        <StripLegend />
      </Card>

      {!wide ? panel : null}

      {reviews.length ? (
        <Card title={`Avaliações de quem alugou (${eq.rating_count})`}>
          <ReviewList reviews={reviews} />
        </Card>
      ) : null}
    </View>
  );

  return (
    <View style={styles.wrap}>
      {withSeo ? (
        <Seo
          title={`${eq.name} para alugar em ${eq.city}`}
          description={`${eq.category} em ${eq.city}: ${money(eq.daily_rate_cents)} por dia. Veja a agenda e pré-reserve no IronRent.`}
          path={`/equipment/${eq.id}`}
        />
      ) : null}
      {note ? <Notice tone="warn">{note}</Notice> : null}
      {wide ? (
        <View style={styles.columns}>
          {main}
          <View style={styles.side}>{panel}</View>
        </View>
      ) : (
        main
      )}
    </View>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.fact}>
      <Text style={styles.factLabel}>{label}</Text>
      <Text style={styles.factValue} numberOfLines={1}>
        {value}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: space(5) },
  columns: { flexDirection: 'row', alignItems: 'flex-start', gap: space(8) },
  main: { flex: 1, minWidth: 0, gap: space(6) },
  side: {
    width: 360,
    ...(Platform.OS === 'web' ? ({ position: 'sticky', top: space(4) } as object) : {}),
  },
  kicker: { fontFamily: fonts.bold, fontSize: 14, color: colors.terracota },
  name: { fontFamily: fonts.displayBlack, fontSize: 50, lineHeight: 50, color: colors.barro },
  nameNarrow: { fontSize: 38, lineHeight: 40 },
  byline: { gap: space(1.5) },
  ownerLink: { fontFamily: fonts.bold, color: colors.terracota, textDecorationLine: 'underline' },
  rating: { flexDirection: 'row', alignItems: 'center', gap: space(2) },
  facts: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    borderWidth: 1,
    borderColor: colors.linha,
    borderRadius: 10,
    backgroundColor: colors.superficie,
    overflow: 'hidden',
  },
  fact: {
    flexGrow: 1,
    flexBasis: 150,
    gap: 2,
    paddingVertical: space(3),
    paddingHorizontal: space(4),
    borderRightWidth: 1,
    borderRightColor: colors.linha,
  },
  factLabel: { fontFamily: fonts.semibold, fontSize: 12, color: colors.apagado },
  factValue: { fontFamily: fonts.bold, fontSize: 16, color: colors.carvao },
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
});
