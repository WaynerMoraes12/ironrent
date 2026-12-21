import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { OwnerProfile } from '@/api/types';
import { EquipmentRow } from '@/components/EquipmentRow';
import { ReviewList } from '@/components/reviews/ReviewList';
import { Stars } from '@/components/reviews/Stars';
import { Seo } from '@/components/site/Seo';
import { Card, ErrorText, Loading, Plate, PlateValue, Screen, T } from '@/components/ui';
import { ratingText } from '@/lib/reviews';
import { colors, fonts, space } from '@/theme';

/** Página pública do locador: quem é, onde está, as máquinas e o que dizem os clientes. */
export default function OwnerPage() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [p, setP] = useState<OwnerProfile | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .ownerProfile(Number(id))
      .then((v) => alive && setP(v))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [id]);

  if (error)
    return (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    );
  if (!p) return <Loading />;

  const since = new Date(p.member_since).getFullYear();
  return (
    <Screen maxWidth={820}>
      <Stack.Screen options={{ title: p.name }} />
      <Seo
        title={`${p.name}: máquinas para alugar`}
        description={`${p.equipments.length} máquina(s) de ${p.name} em ${p.cities.join(', ')}. ${ratingText(p.rating_avg, p.rating_count)}.`}
        path={`/locador/${p.id}`}
      />
      <View style={{ gap: space(2) }}>
        <Text style={styles.kicker}>Locador no IronRent desde {since}</Text>
        <Text accessibilityRole="header" aria-level={1} style={styles.name}>
          {p.name}
        </Text>
        <T v="small">{p.cities.join(', ')}</T>
        {p.rating_count ? (
          <View style={styles.rating}>
            <Stars value={p.rating_avg} size={20} />
            <T v="body">{ratingText(p.rating_avg, p.rating_count)}</T>
          </View>
        ) : null}
      </View>

      <Plate style={styles.plate}>
        <PlateValue value={String(p.equipments.length)} label={p.equipments.length === 1 ? 'máquina anunciada' : 'máquinas anunciadas'} />
        <PlateValue value={String(p.completed_rentals)} label={p.completed_rentals === 1 ? 'locação concluída' : 'locações concluídas'} />
        <PlateValue
          value={p.rating_avg === null ? 'Nova' : p.rating_avg.toLocaleString('pt-BR', { minimumFractionDigits: 1 })}
          label={p.rating_avg === null ? 'sem avaliações ainda' : 'nota média'}
        />
      </Plate>

      <View style={{ gap: space(3) }}>
        <T v="title">Máquinas</T>
        <View style={styles.machines}>
          {p.equipments.map((e) => (
            <EquipmentRow
              key={e.id}
              item={{ ...e, distance_km: null, free_units_in_range: null }}
              onPress={() => router.push(`/equipment/${e.id}`)}
            />
          ))}
        </View>
      </View>

      <Card title={p.reviews.length ? 'O que dizem os clientes' : 'Avaliações'}>
        {p.reviews.length ? (
          <ReviewList reviews={p.reviews} showMachine />
        ) : (
          <T v="small">Ainda não há avaliações. Elas aparecem aqui depois das primeiras locações concluídas.</T>
        )}
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  kicker: { fontFamily: fonts.bold, fontSize: 14, color: colors.terracota },
  name: { fontFamily: fonts.displayBlack, fontSize: 46, lineHeight: 46, color: colors.barro },
  rating: { flexDirection: 'row', alignItems: 'center', gap: space(2) },
  plate: { flexDirection: 'row', flexWrap: 'wrap', gap: space(10), rowGap: space(4) },
  machines: { marginHorizontal: -space(5) },
});
