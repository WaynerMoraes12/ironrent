/** Moldura das páginas do site: título e descrição para buscadores, rolagem e rodapé. */
import { Link } from 'expo-router';
import { type ReactNode } from 'react';
import { ScrollView, StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';

import { colors, fonts, space, type } from '@/theme';

import { Seo } from './Seo';
import { useSiteConfig } from './SiteConfig';

export { Seo };

export function SitePage({ title, description, path, children }: { title: string; description: string; path: string; children: ReactNode }) {
  return (
    <ScrollView style={styles.page} contentContainerStyle={{ flexGrow: 1 }} keyboardShouldPersistTaps="handled">
      <Seo title={title} description={description} path={path} />
      <View style={{ flexGrow: 1 }}>{children}</View>
      <SiteFooter />
    </ScrollView>
  );
}

/** Faixa de conteúdo com largura máxima, centralizada. */
export function Band({ children, tone = 'areia', style }: { children: ReactNode; tone?: 'areia' | 'superficie' | 'barro'; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[styles.band, { backgroundColor: tone === 'barro' ? colors.barro : tone === 'superficie' ? colors.superficie : colors.areia }]}>
      <View style={[styles.bandInner, style]}>{children}</View>
    </View>
  );
}

/** Texto corrido de página interna (termos, privacidade, como funciona). */
export function Prose({ children }: { children: ReactNode }) {
  return <View style={styles.prose}>{children}</View>;
}

export function H1({ children, light }: { children: ReactNode; light?: boolean }) {
  return (
    <Text accessibilityRole="header" aria-level={1} style={[styles.h1, light && { color: colors.areia }]}>
      {children}
    </Text>
  );
}

export function H2({ children, light }: { children: ReactNode; light?: boolean }) {
  return (
    <Text accessibilityRole="header" aria-level={2} style={[styles.h2, light && { color: colors.areia }]}>
      {children}
    </Text>
  );
}

export function P({ children, light, style }: { children: ReactNode; light?: boolean; style?: StyleProp<ViewStyle> }) {
  return <Text style={[styles.p, light && { color: '#EBDDD5' }, style as never]}>{children}</Text>;
}

export function SiteFooter() {
  const { company } = useSiteConfig();
  const year = new Date().getFullYear();
  return (
    <View style={styles.footer} accessibilityRole="contentinfo">
      <View style={styles.footerInner}>
        <View style={styles.footerCol}>
          <Text style={styles.footerBrand}>IronRent</Text>
          <Text style={styles.footerText}>Locação de máquinas pesadas, da mais próxima da sua obra.</Text>
          {company.name ? <Text style={styles.footerText}>{company.name}</Text> : null}
          {company.cnpj ? <Text style={styles.footerText}>CNPJ {company.cnpj}</Text> : null}
          {company.contact_email ? <Text style={styles.footerText}>{company.contact_email}</Text> : null}
        </View>
        <View style={styles.footerCol}>
          <Text style={styles.footerHead}>Para quem aluga</Text>
          <Link href="/buscar" style={styles.footerLink}>Buscar máquina</Link>
          <Link href="/como-funciona" style={styles.footerLink}>Como funciona</Link>
          <Link href="/perguntas-frequentes" style={styles.footerLink}>Perguntas frequentes</Link>
        </View>
        <View style={styles.footerCol}>
          <Text style={styles.footerHead}>Para quem tem máquina</Text>
          <Link href="/anuncie" style={styles.footerLink}>Anuncie sua máquina</Link>
          <Link href="/owner" style={styles.footerLink}>Área do locador</Link>
        </View>
        <View style={styles.footerCol}>
          <Text style={styles.footerHead}>IronRent</Text>
          <Link href="/contato" style={styles.footerLink}>Contato</Link>
          <Link href="/termos" style={styles.footerLink}>Termos de uso</Link>
          <Link href="/privacidade" style={styles.footerLink}>Privacidade</Link>
        </View>
      </View>
      <Text style={[styles.footerText, styles.copy]}>© {year} IronRent</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: colors.areia },
  band: { width: '100%' },
  bandInner: { width: '100%', maxWidth: 1180, alignSelf: 'center', paddingHorizontal: space(5), paddingVertical: space(14), gap: space(6) },
  prose: { width: '100%', maxWidth: 720, alignSelf: 'center', paddingHorizontal: space(5), paddingVertical: space(10), gap: space(4) },
  h1: { fontFamily: fonts.black, fontSize: 40, lineHeight: 44, letterSpacing: -1.2, color: colors.barro },
  h2: { fontFamily: fonts.bold, fontSize: 28, lineHeight: 33, letterSpacing: -0.6, color: colors.barro },
  p: { ...type.body, fontSize: 17, lineHeight: 27, maxWidth: 680 },
  footer: { backgroundColor: colors.carvao, paddingVertical: space(12), paddingHorizontal: space(5), gap: space(8) },
  footerInner: { width: '100%', maxWidth: 1180, alignSelf: 'center', flexDirection: 'row', flexWrap: 'wrap', gap: space(10) },
  footerCol: { gap: space(2), flexBasis: 200, flexGrow: 1 },
  footerBrand: { fontFamily: fonts.black, fontSize: 22, color: colors.areia, letterSpacing: -0.6 },
  footerHead: { fontFamily: fonts.semibold, fontSize: 14, color: colors.areia },
  footerText: { fontFamily: fonts.regular, fontSize: 14, lineHeight: 21, color: '#CDBDB4' },
  footerLink: { fontFamily: fonts.regular, fontSize: 14, lineHeight: 24, color: '#CDBDB4', textDecorationLine: 'none' },
  copy: { width: '100%', maxWidth: 1180, alignSelf: 'center' },
});
