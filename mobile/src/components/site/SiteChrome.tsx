/** Cabeçalho, faixa de demonstração e botão de WhatsApp do site (só no web). */
import { Link, usePathname } from 'expo-router';
import { useState } from 'react';
import { Linking, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import { useAuth } from '@/auth/AuthContext';
import { privateTitle } from '@/lib/seoFiles';
import { colors, focusRing, fonts, radius, space } from '@/theme';

import { Seo } from './Seo';
import { useSiteConfig } from './SiteConfig';

type Href = Parameters<typeof Link>[0]['href'];

function NavLink({ href, label, strong }: { href: Href; label: string; strong?: boolean }) {
  const path = usePathname();
  const active = typeof href === 'string' && (href === '/' ? path === '/' : path.startsWith(href));
  return (
    <Link href={href} style={[styles.link, active && styles.linkActive, strong && styles.linkStrong]} aria-current={active ? 'page' : undefined}>
      {label}
    </Link>
  );
}

export function SiteHeader() {
  const { user } = useAuth();
  const path = usePathname();
  const width = useWindowDimensions().width;
  // Logado, o menu tem mais links (e a moderação, para o admin): passa a "Menu" mais cedo.
  const compact = width < (user ? (user.is_admin ? 1120 : 1010) : 780);
  // O menu aberto vale só para a página em que foi aberto: ao navegar, ele fecha sozinho.
  const [openAt, setOpenAt] = useState<string | null>(null);
  const open = compact && openAt === path;
  const setOpen = (v: boolean) => setOpenAt(v ? path : null);
  if (Platform.OS !== 'web') return null;

  const links = (
    <>
      <NavLink href="/buscar" label="Buscar máquina" />
      <NavLink href="/como-funciona" label="Como funciona" />
      <NavLink href="/anuncie" label="Anuncie sua máquina" />
      {user ? (
        <>
          <NavLink href="/bookings" label="Minhas locações" />
          <NavLink href="/owner" label="Área do locador" />
          {user.is_admin ? <NavLink href="/admin" label="Moderação" /> : null}
          <NavLink href="/conta" label="Minha conta" strong />
        </>
      ) : (
        <NavLink href="/login" label="Entrar" strong />
      )}
    </>
  );

  return (
    <View style={styles.header} accessibilityRole="banner">
      <View style={styles.headerInner}>
        <Link href="/" asChild>
          <Pressable accessibilityRole="link" accessibilityLabel="IronRent, página inicial" style={styles.logoWrap}>
            <View style={styles.logoMark} />
            <Text style={styles.logo}>
              Iron<Text style={styles.logoRent}>Rent</Text>
            </Text>
          </Pressable>
        </Link>
        {compact ? (
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ expanded: open }}
            accessibilityLabel={open ? 'Fechar menu' : 'Abrir menu'}
            onPress={() => setOpen(!open)}
            style={({ focused }: { pressed: boolean; focused?: boolean }) => [styles.menuButton, focused && focusRing]}>
            <View style={styles.burger}>
              <View style={[styles.burgerLine, open && { transform: [{ translateY: 6 }, { rotate: '45deg' }] }]} />
              <View style={[styles.burgerLine, open && { opacity: 0 }]} />
              <View style={[styles.burgerLine, open && { transform: [{ translateY: -6 }, { rotate: '-45deg' }] }]} />
            </View>
            <Text style={styles.menuText}>Menu</Text>
          </Pressable>
        ) : (
          <View style={styles.nav} accessibilityRole="navigation">
            {links}
          </View>
        )}
      </View>
      {compact && open ? (
        <View style={styles.drawer} accessibilityRole="navigation">
          {links}
        </View>
      ) : null}
    </View>
  );
}

/** Título das telas de conta, locação e pagamento, todas fora do Google. */
export function PrivateTitle() {
  const path = usePathname();
  const title = privateTitle(path);
  return title ? <Seo title={title} path={path} noindex /> : null;
}

export function DemoStrip() {
  const { demo, test_payments } = useSiteConfig();
  if (!demo && !test_payments) return null;
  return (
    <View style={styles.demo} accessibilityRole="alert">
      <Text style={styles.demoText}>
        {demo
          ? 'Demonstração: anúncios de exemplo e pagamento em modo de teste. Nenhum valor é cobrado de verdade.'
          : 'Pagamento em modo de teste: nenhum valor é cobrado de verdade.'}
      </Text>
    </View>
  );
}

export function WhatsAppButton() {
  const { whatsapp } = useSiteConfig();
  if (!whatsapp) return null;
  const url = `https://wa.me/${whatsapp}?text=${encodeURIComponent('Olá! Vim pelo site do IronRent.')}`;
  return (
    <Pressable
      accessibilityRole="link"
      accessibilityLabel="Conversar pelo WhatsApp"
      onPress={() => Linking.openURL(url)}
      style={({ pressed }) => [styles.whats, pressed && { opacity: 0.85 }]}>
      <Text style={styles.whatsText}>WhatsApp</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  header: { backgroundColor: colors.barro, borderBottomWidth: 3, borderBottomColor: colors.terracota },
  headerInner: {
    width: '100%',
    maxWidth: 1180,
    alignSelf: 'center',
    paddingHorizontal: space(5),
    paddingVertical: space(3.5),
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    rowGap: space(2),
    columnGap: space(6),
  },
  logo: { fontFamily: fonts.displayBlack, fontSize: 30, lineHeight: 32, letterSpacing: 0.4, color: colors.branco, textDecorationLine: 'none' },
  logoWrap: { flexDirection: 'row', alignItems: 'center', gap: space(2) },
  menuButton: { flexDirection: 'row', alignItems: 'center', gap: space(2), minHeight: 44, paddingHorizontal: space(3), borderRadius: radius.md, borderWidth: 1.5, borderColor: 'rgba(233,221,214,0.35)' },
  burger: { width: 18, gap: 4 },
  burgerLine: { height: 2, borderRadius: 1, backgroundColor: colors.branco },
  menuText: { fontFamily: fonts.semibold, fontSize: 15, color: colors.branco },
  drawer: { paddingHorizontal: space(5), paddingTop: space(1), paddingBottom: space(5), gap: space(2), alignItems: 'flex-start', borderTopWidth: 1, borderTopColor: 'rgba(233,221,214,0.15)' },
  logoMark: { width: 14, height: 22, backgroundColor: colors.terracota, transform: [{ skewX: '-12deg' }] },
  logoRent: { color: colors.cobre },
  nav: { flexDirection: 'row', flexWrap: 'wrap', flexShrink: 1, maxWidth: '100%', alignItems: 'center', columnGap: space(5), rowGap: space(1) },
  link: {
    fontFamily: fonts.medium,
    fontSize: 15,
    color: colors.sobreEscuro,
    paddingVertical: space(1.5),
    textDecorationLine: 'none',
    borderBottomWidth: 2,
    borderBottomColor: 'transparent',
  },
  linkActive: { color: colors.branco, borderBottomColor: colors.cobre },
  linkStrong: {
    fontFamily: fonts.bold,
    color: colors.branco,
    backgroundColor: colors.terracota,
    paddingHorizontal: space(4),
    paddingVertical: space(2),
    borderRadius: radius.md,
    borderBottomWidth: 0,
  },
  demo: { backgroundColor: colors.cobre, paddingVertical: space(1.5), paddingHorizontal: space(5) },
  demoText: { fontFamily: fonts.semibold, fontSize: 13, lineHeight: 18, color: colors.barro, textAlign: 'center' },
  whats: {
    position: Platform.OS === 'web' ? ('fixed' as 'absolute') : 'absolute',
    right: space(5),
    bottom: space(5),
    backgroundColor: '#1F7A4D',
    paddingHorizontal: space(5),
    minHeight: 48,
    borderRadius: 24,
    justifyContent: 'center',
    shadowColor: '#000',
    shadowOpacity: 0.2,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 3 },
  },
  whatsText: { fontFamily: fonts.bold, fontSize: 15, color: colors.branco },
});
