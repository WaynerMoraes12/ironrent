import { Image } from 'expo-image';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { mediaUrl } from '@/api/client';
import type { SearchResult } from '@/api/types';
import { Button } from '@/components/ui';
import { distanceText, money, sizeLabel } from '@/lib/format';
import { periodDays, periodText } from '@/lib/period';
import { ratingShort } from '@/lib/reviews';
import { colors, focusRing, fonts, radius, space } from '@/theme';

type Hover = { pressed: boolean; focused?: boolean; hovered?: boolean };

/**
 * Cartão de resultado da busca: foto em fundo branco, o que a máquina é e onde está, e o preço
 * do jeito que o cliente decide: a diária e, com datas, o total do período.
 */
export function ResultCard({
  item,
  start,
  end,
  onChoose,
}: {
  item: SearchResult;
  start: string | null;
  end: string | null;
  onChoose: () => void;
}) {
  const [width, setWidth] = useState(720);
  const stacked = width < 560;
  const days = start && end ? periodDays(start, end) : 0;
  const rating = ratingShort(item.rating_avg, item.rating_count);
  const distance = distanceText(item.distance_km);

  return (
    <Pressable
      onPress={onChoose}
      accessibilityRole="link"
      accessibilityLabel={`${item.name}, ${item.city}${distance ? `, ${distance}` : ''}, ${money(item.daily_rate_cents)} por dia`}
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
      style={({ hovered, focused }: Hover) => [
        styles.card,
        stacked && styles.cardStacked,
        hovered && styles.cardHover,
        focused && focusRing,
      ]}>
      <View style={[styles.photo, stacked && styles.photoStacked]}>
        {item.photos.length ? (
          <Image source={mediaUrl(item.photos[0].url)} style={styles.img} contentFit="contain" accessible={false} />
        ) : (
          <Text style={styles.noPhoto}>sem foto</Text>
        )}
      </View>

      <View style={[styles.body, stacked && styles.bodyStacked]}>
        <Text style={styles.category}>{item.category}</Text>
        <Text style={styles.name} numberOfLines={2}>
          {item.name}
        </Text>
        <Text style={styles.where}>
          {item.city}
          {distance ? <Text style={styles.distance}>{`  ${distance}`}</Text> : null}
        </Text>
        <View style={styles.specs}>
          <Spec label={sizeLabel[item.size_class]} />
          <Spec label={item.units > 1 ? `${item.units} unidades` : '1 unidade'} />
          {item.free_units_in_range !== null ? <Spec label={`${item.free_units_in_range} livre(s) nas datas`} ok /> : null}
          <Spec label="Posse verificada" ok />
        </View>
        {rating ? (
          <Text style={styles.rating}>
            <Text style={styles.star}>★</Text> {rating}
          </Text>
        ) : (
          <Text style={styles.noRating}>Ainda sem avaliações</Text>
        )}
      </View>

      <View style={[styles.price, stacked && styles.priceStacked]}>
        {days ? (
          <>
            <Text style={styles.totalLabel}>Total, {periodText(start!, end!)}</Text>
            <Text style={styles.total}>{money(item.daily_rate_cents * days)}</Text>
            <Text style={styles.perDay}>{money(item.daily_rate_cents)} por dia</Text>
          </>
        ) : (
          <>
            <Text style={styles.totalLabel}>Diária</Text>
            <Text style={styles.total}>{money(item.daily_rate_cents)}</Text>
            <Text style={styles.perDay}>por unidade</Text>
          </>
        )}
        <Button label="Escolher" onPress={onChoose} style={styles.choose} />
      </View>
    </Pressable>
  );
}

function Spec({ label, ok }: { label: string; ok?: boolean }) {
  return (
    <View style={[styles.spec, ok && styles.specOk]}>
      <Text style={[styles.specText, ok && styles.specTextOk]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'stretch',
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
    overflow: 'hidden',
  },
  cardStacked: { flexDirection: 'column' },
  cardHover: { borderColor: colors.linhaForte },
  photo: { width: 230, minHeight: 170, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.branco, padding: space(3) },
  photoStacked: { width: '100%', height: 190 },
  img: { width: '100%', height: '100%', minHeight: 150 },
  noPhoto: { fontFamily: fonts.medium, fontSize: 13, color: colors.apagado },
  body: { flex: 1, gap: space(1.5), padding: space(5), borderLeftWidth: 1, borderLeftColor: colors.linha },
  bodyStacked: { borderLeftWidth: 0, borderTopWidth: 1, borderTopColor: colors.linha },
  category: { fontFamily: fonts.bold, fontSize: 12, color: colors.terracota },
  name: { fontFamily: fonts.bold, fontSize: 19, lineHeight: 24, color: colors.carvao },
  where: { fontFamily: fonts.medium, fontSize: 14, color: colors.apagado },
  distance: { fontFamily: fonts.semibold, color: colors.carvao },
  specs: { flexDirection: 'row', flexWrap: 'wrap', gap: space(1.5), marginTop: space(1) },
  spec: { paddingHorizontal: space(2), paddingVertical: 3, borderRadius: radius.sm, backgroundColor: colors.areia },
  specOk: { backgroundColor: colors.olivaClara },
  specText: { fontFamily: fonts.semibold, fontSize: 12, color: colors.carvao },
  specTextOk: { color: '#34481D' },
  rating: { fontFamily: fonts.semibold, fontSize: 13, color: colors.carvao, marginTop: space(1) },
  star: { color: colors.ambar },
  noRating: { fontFamily: fonts.medium, fontSize: 13, color: colors.apagado, marginTop: space(1) },
  price: {
    width: 210,
    padding: space(5),
    gap: 2,
    justifyContent: 'center',
    alignItems: 'flex-end',
    backgroundColor: '#FBF9F7',
    borderLeftWidth: 1,
    borderLeftColor: colors.linha,
  },
  priceStacked: { width: '100%', borderLeftWidth: 0, borderTopWidth: 1, borderTopColor: colors.linha, alignItems: 'stretch' },
  totalLabel: { fontFamily: fonts.semibold, fontSize: 13, color: colors.apagado },
  total: { fontFamily: fonts.display, fontSize: 34, lineHeight: 38, color: colors.barro, fontVariant: ['tabular-nums'] },
  perDay: { fontFamily: fonts.medium, fontSize: 13, color: colors.apagado },
  choose: { marginTop: space(3), alignSelf: 'stretch' },
});
