import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { colors, fonts } from '@/theme';

import type { DateFieldProps } from './DateField';

/** No navegador: o seletor de data do próprio sistema (calendário, teclado e leitor de tela já resolvidos). */
export function DateField({ label, value, onChange, min, max, tone = 'light' }: DateFieldProps) {
  const [focused, setFocused] = useState(false);
  return (
    <View style={styles.wrap}>
      <Text style={[styles.label, tone === 'plain' && styles.labelPlain]}>{label}</Text>
      <input
        type="date"
        aria-label={label}
        value={value ?? ''}
        min={min}
        max={max}
        onChange={(e) => onChange(e.currentTarget.value || null)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        style={{
          fontFamily: fonts.medium,
          fontSize: 16,
          color: value ? colors.carvao : '#998A82',
          background: 'transparent',
          border: 'none',
          borderBottom: `2px solid ${focused ? colors.terracota : colors.linha}`,
          padding: '8px 0',
          minHeight: 44,
          width: '100%',
          outline: 'none',
          colorScheme: 'light',
          boxSizing: 'border-box',
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 4, minWidth: 0 },
  label: { fontFamily: fonts.bold, fontSize: 13, color: colors.terracota },
  labelPlain: { color: colors.carvao, fontFamily: fonts.semibold, fontSize: 14 },
});
