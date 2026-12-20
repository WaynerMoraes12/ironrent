import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, focusRing, fonts, space } from '@/theme';

import { FAQ } from './content';

/** Perguntas que abrem e fecham. A resposta fica no HTML (para buscadores) e só é escondida visualmente. */
export function Faq({ only }: { only?: 'owner' | 'renter' }) {
  const items = FAQ.filter((f) => (only === 'owner' ? f.owner : only === 'renter' ? !f.owner : true));
  const [open, setOpen] = useState<number | null>(0);
  return (
    <View style={styles.list}>
      {items.map((f, i) => {
        const isOpen = open === i;
        return (
          <View key={f.q} style={styles.item}>
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ expanded: isOpen }}
              onPress={() => setOpen(isOpen ? null : i)}
              style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [styles.q, pressed && { opacity: 0.8 }, focused && focusRing]}>
              <Text style={styles.qText}>{f.q}</Text>
              <Text style={styles.sign} aria-hidden>
                {isOpen ? '−' : '+'}
              </Text>
            </Pressable>
            <Text style={[styles.a, !isOpen && styles.hidden]}>{f.a}</Text>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { borderTopWidth: 1, borderTopColor: colors.linha, maxWidth: 820 },
  item: { borderBottomWidth: 1, borderBottomColor: colors.linha },
  q: { flexDirection: 'row', alignItems: 'center', gap: space(4), paddingVertical: space(4) },
  qText: { flex: 1, fontFamily: fonts.semibold, fontSize: 17, lineHeight: 24, color: colors.carvao },
  sign: { fontFamily: fonts.bold, fontSize: 22, color: colors.terracota, width: 20, textAlign: 'center' },
  a: { fontFamily: fonts.regular, fontSize: 16, lineHeight: 25, color: colors.carvao, paddingBottom: space(5), maxWidth: 700 },
  hidden: { display: 'none' },
});
