import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { CalendarDay, Equipment } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { AvailabilityStrip, StripLegend, type Range } from '@/components/AvailabilityStrip';
import { Badge, Button, Choice, Divider, ErrorText, Loading, Notice, Row, T } from '@/components/ui';
import { PhotoGallery } from '@/components/photos/PhotoGallery';
import { Seo } from '@/components/site/Seo';
import { VideoProof } from '@/components/VideoProof';
import { addDays, dateRange, money, parseISODate, sizeLabel, today } from '@/lib/format';
import { colors, fonts, space } from '@/theme';

const HORIZON_DAYS = 90;

/** withSeo: título e descrição da página da máquina (só na página própria dela, não no painel da busca). */
export function EquipmentDetail({ id, withSeo }: { id: number; withSeo?: boolean }) {
  const router = useRouter();
  const { user } = useAuth();
  const [eq, setEq] = useState<Equipment | null>(null);
  const [days, setDays] = useState<CalendarDay[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [range, setRange] = useState<Range>({ start: null, end: null });
  const [units, setUnits] = useState(1);

  // O componente é remontado (key) quando muda de máquina, então o estado começa limpo.
  useEffect(() => {
    let alive = true;
    const start = today();
    Promise.all([api.equipment(id), api.calendar(id, start, addDays(start, HORIZON_DAYS - 1))])
      .then(([e, cal]) => {
        if (!alive) return;
        setEq(e);
        setDays(cal);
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
        <T v="display" style={styles.name}>
          {eq.name}
        </T>
        <T v="body">
          {eq.category} em {eq.city}, anunciada por {eq.owner_name}.
        </T>
        <View style={styles.badges}>
          <Badge label={sizeLabel[eq.size_class]} tone="brand" />
          <Badge label="Posse verificada por vídeo" tone="ok" />
        </View>
      </View>

      <View style={styles.priceLine}>
        <Text style={styles.price}>{money(eq.daily_rate_cents)}</Text>
        <T v="small">por dia, por unidade</T>
      </View>

      {eq.description ? <T v="body">{eq.description}</T> : null}

      {video ? <VideoProof url={video.url} /> : null}

      <Divider />

      <View style={{ gap: space(2.5) }}>
        <T v="title">Escolha as datas</T>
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
      </View>

      {nDays > 0 ? (
        <View style={styles.summary}>
          <T v="heading">{dateRange(range.start!, range.end!)}</T>
          <Row label={`${money(eq.daily_rate_cents)} × ${nDays} dia(s) × ${units} unidade(s)`} value={money(eq.daily_rate_cents * nDays * units)} strong />
          <T v="small">O valor fica retido pela plataforma e só é repassado ao locador quando a locação termina.</T>
        </View>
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
  wrap: { gap: space(5) },
  name: { fontSize: 28, lineHeight: 32 },
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
  priceLine: { flexDirection: 'row', alignItems: 'baseline', gap: space(2) },
  price: { fontFamily: fonts.black, fontSize: 26, color: colors.terracota, fontVariant: ['tabular-nums'] },
  summary: { gap: space(2), padding: space(4), backgroundColor: colors.superficie, borderRadius: 8, borderWidth: 1, borderColor: colors.linha },
});
