/** Cabeçalho, faixa de demonstração e botão de WhatsApp do site (só no web). */
import { Link, usePathname } from 'expo-router';
import { Linking, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '@/auth/AuthContext';
import { privateTitle } from '@/lib/seoFiles';
import { colors, fonts, space } from '@/theme';

import { Seo } from './Seo';
import { useSiteConfig } from './SiteConfig';

type Href = Parameters<typeof Link>[0]['href'];

function NavLink({ href, label, strong }: { href: Href; label: string; strong?: boolean }) {
  const path = usePathname();
  const active = typeof href === 'string' && (href === '/' ? path === '/' : path.startsWith(href));
  return (
    <Link href={href} style={[styles.link, active && styles.linkActive, strong && styles.linkStrong]}>
      {label}
    </Link>
  );
}

export function SiteHeader() {
  const { user } = useAuth();
  if (Platform.OS !== 'web') return null;
  return (
    <View style={styles.header} accessibilityRole="banner">
      <View style={styles.headerInner}>
        <Link href="/" style={styles.logo} accessibilityLabel="IronRent, página inicial">
          Iron<Text style={styles.logoRent}>Rent</Text>
        </Link>
        <View style={styles.nav} accessibilityRole="navigation">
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
        </View>
      </View>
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
  header: { backgroundColor: colors.superficie, borderBottomWidth: 1, borderBottomColor: colors.linha },
  headerInner: {
    width: '100%',
    maxWidth: 1180,
    alignSelf: 'center',
    paddingHorizontal: space(5),
    paddingVertical: space(3),
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    rowGap: space(2),
    columnGap: space(6),
  },
  logo: { fontFamily: fonts.black, fontSize: 24, letterSpacing: -0.8, color: colors.barro, textDecorationLine: 'none' },
  logoRent: { color: colors.terracota },
  nav: { flexDirection: 'row', flexWrap: 'wrap', flexShrink: 1, maxWidth: '100%', alignItems: 'center', columnGap: space(5), rowGap: space(1) },
  link: { fontFamily: fonts.medium, fontSize: 15, color: colors.carvao, paddingVertical: space(1.5), textDecorationLine: 'none' },
  linkActive: { color: colors.terracota, textDecorationLine: 'underline' },
  linkStrong: { fontFamily: fonts.semibold, color: colors.terracota },
  demo: { backgroundColor: colors.ambarClara, paddingVertical: space(2), paddingHorizontal: space(5) },
  demoText: { fontFamily: fonts.medium, fontSize: 13, lineHeight: 18, color: '#6B4F0E', textAlign: 'center' },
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
