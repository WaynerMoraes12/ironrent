import { Image } from 'expo-image';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { mediaUrl } from '@/api/client';
import type { SearchResult } from '@/api/types';
import { km, money, sizeLabel } from '@/lib/format';
import { colors, fonts, focusRing, radius, space, type } from '@/theme';

/** Linha de resultado: distância à esquerda (o que o cliente decide primeiro), máquina ao centro, diária à direita. */
export function EquipmentRow({ item, selected, onPress }: { item: SearchResult; selected?: boolean; onPress: () => void }) {
  const distance = km(item.distance_km);
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="link"
      accessibilityLabel={`${item.name}, ${item.city}${distance ? `, a ${distance}` : ''}, ${money(item.daily_rate_cents)} por dia`}
      style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [
        styles.row,
        selected && styles.selected,
        pressed && { opacity: 0.8 },
        focused && focusRing,
      ]}>
      <View style={styles.distance}>
        {distance ? (
          <>
            <Text style={styles.distNum}>{distance.replace(' km', '')}</Text>
            <Text style={styles.distUnit}>km</Text>
          </>
        ) : (
          <Text style={styles.distUnit}>—</Text>
        )}
      </View>
      <View style={styles.thumb}>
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
        </Text>
        <Text style={styles.meta}>
          {sizeLabel[item.size_class]}
          {item.units > 1 ? `, ${item.units} unidades` : ''}
          {item.free_units_in_range !== null ? `, ${item.free_units_in_range} livre(s) no período` : ''}
        </Text>
      </View>
      <View style={styles.price}>
        <Text style={styles.priceValue}>{money(item.daily_rate_cents)}</Text>
        <Text style={type.tiny}>por dia</Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space(3.5),
    paddingVertical: space(3.5),
    paddingHorizontal: space(3),
    borderBottomWidth: 1,
    borderBottomColor: colors.linha,
  },
  selected: { backgroundColor: colors.terracotaClara },
  distance: { width: 56, alignItems: 'flex-end' },
  distNum: { fontFamily: fonts.black, fontSize: 24, lineHeight: 26, color: colors.terracota, fontVariant: ['tabular-nums'] },
  distUnit: { fontFamily: fonts.semibold, fontSize: 12, color: colors.terracota },
  thumb: {
    width: 76,
    height: 57,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: colors.linha,
    backgroundColor: colors.branco,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  thumbImg: { width: '100%', height: '100%' },
  noPhoto: { fontFamily: fonts.medium, fontSize: 11, color: colors.apagado },
  body: { flex: 1, gap: 2 },
  meta: { fontFamily: fonts.medium, fontSize: 12, color: colors.oliva, marginTop: 2 },
  price: { alignItems: 'flex-end' },
  priceValue: { fontFamily: fonts.bold, fontSize: 16, color: colors.carvao, fontVariant: ['tabular-nums'] },
});
