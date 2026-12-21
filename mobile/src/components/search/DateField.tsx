import { useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';

import { parseBR, toBR } from '@/lib/format';
import { colors, fonts } from '@/theme';

export type DateFieldProps = {
  label: string;
  /** Data ISO (2027-03-10) ou null. */
  value: string | null;
  onChange: (iso: string | null) => void;
  min?: string;
  max?: string;
  /** light: rótulo na cor da marca (barra de busca); plain: rótulo como os outros formulários. */
  tone?: 'light' | 'plain';
};

/** No celular: DD/MM/AAAA com teclado numérico; a barra entra sozinha. */
export function DateField({ label, value, onChange, tone = 'light' }: DateFieldProps) {
  // Enquanto digita, mostra o que foi digitado; fora do campo, a data que vale.
  const [text, setText] = useState('');
  const [focused, setFocused] = useState(false);
  const shown = focused ? text : value ? toBR(value) : '';

  function type(raw: string) {
    const digits = raw.replace(/\D/g, '').slice(0, 8);
    const masked = [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4)].filter(Boolean).join('/');
    setText(masked);
    if (digits.length === 8) onChange(parseBR(masked));
    else if (!digits.length) onChange(null);
  }

  return (
    <View style={styles.wrap}>
      <Text style={[styles.label, tone === 'plain' && styles.labelPlain]}>{label}</Text>
      <TextInput
        value={shown}
        onChangeText={type}
        placeholder="dd/mm/aaaa"
        placeholderTextColor="#998A82"
        keyboardType="number-pad"
        accessibilityLabel={label}
        onFocus={() => {
          setText(value ? toBR(value) : '');
          setFocused(true);
        }}
        onBlur={() => setFocused(false)}
        style={[styles.input, focused && styles.inputFocused]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 4, minWidth: 0 },
  label: { fontFamily: fonts.bold, fontSize: 13, color: colors.terracota },
  labelPlain: { color: colors.carvao, fontFamily: fonts.semibold, fontSize: 14 },
  input: {
    fontFamily: fonts.medium,
    fontSize: 16,
    color: colors.carvao,
    borderBottomWidth: 2,
    borderBottomColor: colors.linha,
    paddingVertical: 8,
    minHeight: 44,
  },
  inputFocused: { borderBottomColor: colors.terracota },
});
