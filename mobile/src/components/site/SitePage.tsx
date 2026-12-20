/** Moldura das páginas do site: título e descrição para buscadores, rolagem e rodapé. */
import { Link } from 'expo-router';
import { type ReactNode } from 'react';
import { ScrollView, StyleSheet, Text, View, type StyleProp, type TextStyle, type ViewStyle } from 'react-native';

import { colors, fonts, space, type } from '@/theme';

import { Contours } from './Contours';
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
const BAND_BG = { areia: colors.areia, superficie: colors.superficie, barro: colors.barro, ferro: colors.terracotaEscura } as const;

export function Band({ children, tone = 'areia', style }: { children: ReactNode; tone?: keyof typeof BAND_BG; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[styles.band, { backgroundColor: BAND_BG[tone] }]}>
      <View style={[styles.bandInner, style]}>{children}</View>
    </View>
  );
}

/** Topo escuro das páginas internas do site, com as curvas de nível ao fundo. */
export function PageHero({ title, intro, children }: { title: string; intro?: string; children?: ReactNode }) {
  return (
    <View style={styles.pageHero}>
      <Contours color="rgba(224,154,58,0.14)" />
      <View style={styles.pageHeroInner}>
        <H1 light>{title}</H1>
        {intro ? <P light style={{ fontSize: 18, lineHeight: 28 }}>{intro}</P> : null}
        {children}
      </View>
    </View>
  );
}

/** Texto corrido de página interna (termos, privacidade, como funciona). */
export function Prose({ children }: { children: ReactNode }) {
  return <View style={styles.prose}>{children}</View>;
}

export function H1({ children, light }: { children: ReactNode; light?: boolean }) {
  return (
    <Text accessibilityRole="header" aria-level={1} style={[styles.h1, light && { color: colors.branco }]}>
      {children}
    </Text>
  );
}

export function H2({ children, light, sub, small }: { children: ReactNode; light?: boolean; sub?: string; small?: boolean }) {
  return (
    <View style={[styles.h2Wrap, small && { marginTop: space(4), gap: space(2) }]}>
      {small ? null : <View style={[styles.h2Bar, light && { backgroundColor: colors.cobre }]} />}
      <Text accessibilityRole="header" aria-level={2} style={[styles.h2, small && styles.h2Small, light && { color: colors.branco }]}>
        {children}
      </Text>
      {sub ? <Text style={[styles.p, light && { color: colors.sobreEscuro }]}>{sub}</Text> : null}
    </View>
  );
}

export function P({ children, light, style }: { children: ReactNode; light?: boolean; style?: StyleProp<TextStyle> }) {
  return <Text style={[styles.p, light && { color: colors.sobreEscuro }, style]}>{children}</Text>;
}

export function SiteFooter() {
  const { company } = useSiteConfig();
  const year = new Date().getFullYear();
  return (
    <View style={styles.footer} accessibilityRole="contentinfo">
      <View style={styles.footerInner}>
        <View style={styles.footerCol}>
          <Text style={styles.footerBrand}>
            Iron<Text style={{ color: colors.cobre }}>Rent</Text>
          </Text>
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
  bandInner: { width: '100%', maxWidth: 1180, alignSelf: 'center', paddingHorizontal: space(5), paddingVertical: space(16), gap: space(8) },
  prose: { width: '100%', maxWidth: 720, alignSelf: 'center', paddingHorizontal: space(5), paddingVertical: space(12), gap: space(4) },
  h1: { fontFamily: fonts.displayBlack, fontSize: 64, lineHeight: 62, color: colors.barro, maxWidth: 900 },
  h2Wrap: { gap: space(3) },
  h2Bar: { width: 44, height: 5, backgroundColor: colors.terracota, borderRadius: 1 },
  h2: { fontFamily: fonts.displayBlack, fontSize: 42, lineHeight: 44, color: colors.barro, maxWidth: 820 },
  h2Small: { fontFamily: fonts.display, fontSize: 30, lineHeight: 32 },
  pageHero: { backgroundColor: colors.barro, overflow: 'hidden' },
  pageHeroInner: { width: '100%', maxWidth: 1180, alignSelf: 'center', paddingHorizontal: space(5), paddingTop: space(16), paddingBottom: space(14), gap: space(5) },
  p: { ...type.body, fontSize: 17, lineHeight: 27, maxWidth: 680 },
  footer: { backgroundColor: colors.barro, paddingVertical: space(14), gap: space(10), borderTopWidth: 3, borderTopColor: colors.terracota },
  footerInner: { width: '100%', maxWidth: 1180, alignSelf: 'center', paddingHorizontal: space(5), flexDirection: 'row', flexWrap: 'wrap', gap: space(10) },
  footerCol: { gap: space(2), flexBasis: 200, flexGrow: 1 },
  footerBrand: { fontFamily: fonts.displayBlack, fontSize: 34, lineHeight: 36, color: colors.branco, letterSpacing: 0.4 },
  footerHead: { fontFamily: fonts.bold, fontSize: 15, color: colors.branco, marginBottom: space(1) },
  footerText: { fontFamily: fonts.regular, fontSize: 14, lineHeight: 21, color: colors.sobreEscuroApagado },
  footerLink: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 26, color: colors.sobreEscuro, textDecorationLine: 'none' },
  copy: { width: '100%', maxWidth: 1140, alignSelf: 'center', borderTopWidth: 1, borderTopColor: 'rgba(233,221,214,0.15)', paddingTop: space(6) },
});
