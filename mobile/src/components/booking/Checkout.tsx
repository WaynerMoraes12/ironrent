import type { ReactNode } from 'react';
import { Platform, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import type { BookingStepKey } from '@/lib/period';
import { colors, fonts, space } from '@/theme';

import { Steps } from './Steps';

/** Esqueleto das etapas da reserva: etapas no topo, a etapa à esquerda e o resumo fixo à direita. */
export function Checkout({
  step,
  title,
  summary,
  children,
}: {
  step: BookingStepKey;
  title: string;
  summary: ReactNode;
  children: ReactNode;
}) {
  const { width } = useWindowDimensions();
  const wide = width >= 960;
  return (
    <View style={styles.wrap}>
      <Steps current={step} />
      <Text accessibilityRole="header" aria-level={1} style={[styles.title, !wide && styles.titleNarrow]}>
        {title}
      </Text>
      {wide ? (
        <View style={styles.columns}>
          <View style={styles.main}>{children}</View>
          <View style={styles.side}>{summary}</View>
        </View>
      ) : (
        <View style={styles.main}>
          {summary}
          {children}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: space(5) },
  title: { fontFamily: fonts.displayBlack, fontSize: 44, lineHeight: 46, color: colors.barro },
  titleNarrow: { fontSize: 34, lineHeight: 36 },
  columns: { flexDirection: 'row', alignItems: 'flex-start', gap: space(8) },
  main: { flex: 1, minWidth: 0, gap: space(5) },
  side: { width: 360, ...(Platform.OS === 'web' ? ({ position: 'sticky', top: space(4) } as object) : {}) },
});
