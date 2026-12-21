import { Image } from 'expo-image';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { mediaUrl } from '@/api/client';
import type { SearchResult } from '@/api/types';
import { distanceText, km, money, sizeLabel } from '@/lib/format';
import { ratingShort } from '@/lib/reviews';
import { colors, fonts, focusRing, radius, space, type } from '@/theme';

/** Linha de resultado: distância à esquerda (o que o cliente decide primeiro), máquina ao centro, diária à direita. */
export function EquipmentRow({ item, selected, onPress }: { item: SearchResult; selected?: boolean; onPress: () => void }) {
  const distance = km(item.distance_km);
  const rating = ratingShort(item.rating_avg, item.rating_count);
  // Linha estreita (coluna da busca, celular): o preço desce para baixo do nome, que fica com a largura toda.
  // Bem estreita (celular): a distância vai para a linha da cidade e a foto encolhe.
  const [width, setWidth] = useState(600);
  const narrow = width < 470;
  const compact = width < 400;
  const price = (
    <View style={narrow ? styles.priceInline : styles.price}>
      <Text style={styles.priceValue}>{money(item.daily_rate_cents)}</Text>
      <Text style={type.tiny}>por dia</Text>
    </View>
  );
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="link"
      accessibilityLabel={`${item.name}, ${item.city}${distance ? `, a ${distance}` : ''}, ${money(item.daily_rate_cents)} por dia`}
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
      style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [
        styles.row,
        selected && styles.selected,
        pressed && { opacity: 0.8 },
        focused && focusRing,
      ]}>
      {distance && !compact ? (
        <View style={styles.distance}>
          <Text style={styles.distNum}>{distance.replace(' km', '')}</Text>
          <Text style={styles.distUnit}>km</Text>
        </View>
      ) : null}
      <View style={[styles.thumb, compact && styles.thumbCompact]}>
        {item.photos.length ? (
          <Image source={mediaUrl(item.photos[0].url)} style={styles.thumbImg} contentFit="contain" />
        ) : (
          <Text style={styles.noPhoto}>sem foto</Text>
        )}
      </View>
      <View style={styles.body}>
        <Text style={type.heading} numberOfLines={2}>
          {item.name}
        </Text>
        <Text style={type.small} numberOfLines={1}>
          {item.city}
          {distance && compact ? `, ${distanceText(item.distance_km)}` : ''}
          {rating ? (
            <Text accessibilityLabel={`nota ${rating.replace(' (', ', ').replace(')', ' avaliações')}`}>
              {'   '}
              <Text style={styles.star}>★</Text> {rating}
            </Text>
          ) : null}
        </Text>
        <Text style={styles.meta}>
          {sizeLabel[item.size_class]}
          {item.units > 1 ? `, ${item.units} unidades` : ''}
          {item.free_units_in_range !== null ? `, ${item.free_units_in_range} livre(s) no período` : ''}
        </Text>
        {narrow ? price : null}
      </View>
      {narrow ? null : price}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space(3.5),
    paddingVertical: space(3.5),
    paddingHorizontal: space(3.5),
    marginHorizontal: space(5),
    marginBottom: space(2.5),
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1.5,
    borderColor: colors.linha,
  },
  selected: { borderColor: colors.terracota, backgroundColor: '#FFF8F5' },
  distance: { width: 52, alignItems: 'center' },
  distNum: { fontFamily: fonts.displayBlack, fontSize: 30, lineHeight: 30, color: colors.terracota, fontVariant: ['tabular-nums'] },
  distUnit: { fontFamily: fonts.bold, fontSize: 12, color: colors.terracota },
  thumb: {
    width: 112,
    height: 84,
    borderRadius: radius.md,
    backgroundColor: colors.concretoEscuro,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  thumbCompact: { width: 88, height: 66 },
  thumbImg: { width: '100%', height: '100%', backgroundColor: colors.branco },
  noPhoto: { fontFamily: fonts.medium, fontSize: 11, color: colors.apagado },
  body: { flex: 1, gap: 2 },
  star: { color: colors.ambar },
  meta: { fontFamily: fonts.semibold, fontSize: 12, color: colors.oliva, marginTop: 2 },
  price: { alignItems: 'flex-end' },
  priceInline: { flexDirection: 'row', alignItems: 'baseline', gap: space(1.5), marginTop: space(1) },
  priceValue: { fontFamily: fonts.displayBlack, fontSize: 22, lineHeight: 24, color: colors.barro, fontVariant: ['tabular-nums'] },
});
