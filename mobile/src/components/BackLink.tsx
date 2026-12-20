/** Volta para a tela de cima. Só no site: no app o cabeçalho nativo já tem a seta. */
import { Link } from 'expo-router';
import { Platform, StyleSheet } from 'react-native';

import { colors, fonts, space } from '@/theme';

type Href = Parameters<typeof Link>[0]['href'];

export function BackLink({ href, label }: { href: Href; label: string }) {
  if (Platform.OS !== 'web') return null;
  return (
    <Link href={href} style={styles.link}>
      ‹ {label}
    </Link>
  );
}

const styles = StyleSheet.create({
  link: { alignSelf: 'flex-start', fontFamily: fonts.semibold, fontSize: 14, color: colors.terracota, paddingVertical: space(1) },
});
