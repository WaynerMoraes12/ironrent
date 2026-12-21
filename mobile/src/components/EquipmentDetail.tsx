import { Link, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { CalendarDay, Equipment, Review } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { AvailabilityStrip, StripLegend, type Range } from '@/components/AvailabilityStrip';
import { Badge, Button, Card, Choice, ErrorText, Loading, Notice, Plate, PlateValue, Row, T } from '@/components/ui';
import { PhotoGallery } from '@/components/photos/PhotoGallery';
import { ReviewList } from '@/components/reviews/ReviewList';
import { Stars } from '@/components/reviews/Stars';
import { Seo } from '@/components/site/Seo';
import { VideoProof } from '@/components/VideoProof';
import { addDays, dateRange, money, parseISODate, sizeLabel, today } from '@/lib/format';
import { ratingText } from '@/lib/reviews';
import { colors, fonts, space } from '@/theme';

const HORIZON_DAYS = 90;

/** withSeo: título e descrição da página da máquina (só na página própria dela, não no painel da busca). */
export function EquipmentDetail({ id, withSeo }: { id: number; withSeo?: boolean }) {
  const router = useRouter();
  const { user } = useAuth();
  const [eq, setEq] = useState<Equipment | null>(null);
  const [days, setDays] = useState<CalendarDay[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [range, setRange] = useState<Range>({ start: null, end: null });
  const [units, setUnits] = useState(1);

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
      })
      .catch((err) => alive && setError((err as Error).message));
    return () => {
      alive = false;
    };
  }, [id]);

  if (error) return <ErrorText error={error} />;
  if (!eq) return <Loading />;

  const video = eq.media.find((m) => m.kind === 'VIDEO');
  const nDays =
    range.start && range.end ? Math.round((parseISODate(range.end).getTime() - parseISODate(range.start).getTime()) / 86_400_000) + 1 : 0;
  const isOwner = user?.id === eq.owner_id;

  function reserve() {
    if (!user) {
      router.push('/login');
      return;
    }
    router.push({
      pathname: '/booking/new',
      params: { equipment: String(eq!.id), start: range.start!, end: range.end!, units: String(units) },
    });
  }

  return (
    <View style={styles.wrap}>
      {withSeo ? (
        <Seo
          title={`${eq.name} para alugar em ${eq.city}`}
          description={`${eq.category} em ${eq.city}: ${money(eq.daily_rate_cents)} por dia. Veja a agenda e pré-reserve no IronRent.`}
          path={`/equipment/${eq.id}`}
        />
      ) : null}
      <PhotoGallery photos={eq.photos} name={eq.name} />
      <View style={{ gap: space(2) }}>
        <Text style={styles.kicker}>
          {eq.category} em {eq.city}
        </Text>
        <Text accessibilityRole="header" aria-level={1} style={styles.name}>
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
        <View style={styles.badges}>
          <Badge label={sizeLabel[eq.size_class]} tone="brand" />
          <Badge label="Posse verificada por vídeo" tone="ok" />
        </View>
      </View>

      <Plate style={styles.plate}>
        <PlateValue value={money(eq.daily_rate_cents)} label="por dia, por unidade" />
        <View style={styles.plateSide}>
          <PlateValue small value={String(eq.units)} label={eq.units > 1 ? 'unidades' : 'unidade'} />
          <PlateValue small value={eq.city.split('/')[0]} label="retirada" />
        </View>
      </Plate>

      {eq.description ? (
        <T v="body" style={{ fontSize: 16, lineHeight: 25 }}>
          {eq.description}
        </T>
      ) : null}

      {video ? <VideoProof url={video.url} /> : null}

      <Card title="Escolha as datas">
        <T v="small">Toque no dia da retirada e depois no dia da devolução.</T>
        {eq.units > 1 ? (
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

      {nDays > 0 ? (
        <View style={styles.summary}>
          <T v="heading">{dateRange(range.start!, range.end!)}</T>
          <Row
            label={`${money(eq.daily_rate_cents)} × ${nDays} dia(s) × ${units} unidade(s)`}
            value={money(eq.daily_rate_cents * nDays * units)}
            strong
          />
          <T v="small">O valor fica retido pela plataforma e só é repassado ao locador quando a locação termina.</T>
        </View>
      ) : null}

      {reviews.length ? (
        <Card title={`Avaliações de quem alugou (${eq.rating_count})`}>
          <ReviewList reviews={reviews} />
        </Card>
      ) : null}

      {isOwner ? (
        <Notice>Este anúncio é seu. Gerencie datas e locações na aba Sou locador.</Notice>
      ) : (
        <Button
          label={user ? 'Pré-reservar' : 'Entrar para pré-reservar'}
          onPress={reserve}
          disabled={!!user && nDays === 0}
          accessibilityHint="Segura a máquina por 30 minutos até o pagamento"
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: space(6) },
  kicker: { fontFamily: fonts.bold, fontSize: 14, color: colors.terracota },
  name: { fontFamily: fonts.displayBlack, fontSize: 46, lineHeight: 46, color: colors.barro },
  byline: { gap: space(1.5) },
  ownerLink: { fontFamily: fonts.bold, color: colors.terracota, textDecorationLine: 'underline' },
  rating: { flexDirection: 'row', alignItems: 'center', gap: space(2) },
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2), marginTop: space(1) },
  plate: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'flex-end',
    rowGap: space(4),
    columnGap: space(8),
  },
  plateSide: { flexDirection: 'row', gap: space(8) },
  summary: {
    gap: space(2.5),
    padding: space(5),
    backgroundColor: colors.superficie,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: colors.linha,
    borderLeftWidth: 5,
    borderLeftColor: colors.terracota,
  },
});
