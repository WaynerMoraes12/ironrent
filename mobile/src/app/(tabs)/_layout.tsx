import { Tabs } from 'expo-router';
import { Platform, Text, useWindowDimensions, type ColorValue } from 'react-native';

import { useAuth } from '@/auth/AuthContext';
import { colors, fonts, WIDE } from '@/theme';

// Ícones como glifos simples: sem dependência extra e legíveis em todas as plataformas.
const icon = (glyph: string) =>
  function TabIcon({ color }: { color: ColorValue }) {
    return (
      <Text aria-hidden accessibilityElementsHidden importantForAccessibility="no" style={{ color, fontSize: 18, fontFamily: fonts.bold }}>
        {glyph}
      </Text>
    );
  };

export default function TabsLayout() {
  const { user } = useAuth();
  const { width } = useWindowDimensions();
  // No site em tela larga a navegação fica no cabeçalho; as abas ficam para o app e o celular.
  const siteHeader = Platform.OS === 'web' && width >= WIDE;
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.terracota,
        tabBarInactiveTintColor: colors.apagado,
        tabBarStyle: siteHeader
          ? { display: 'none' }
          : {
              backgroundColor: colors.superficie,
              borderTopColor: colors.linha,
              borderTopWidth: 1,
              height: Platform.OS === 'web' ? 64 : undefined,
            },
        tabBarItemStyle: { paddingVertical: 4 },
        tabBarLabelStyle: { fontFamily: fonts.semibold, fontSize: 12 },
      }}>
      <Tabs.Screen name="buscar" options={{ title: 'Buscar', tabBarIcon: icon('⌕') }} />
      <Tabs.Screen name="bookings" options={{ title: 'Minhas locações', tabBarIcon: icon('▤') }} />
      <Tabs.Screen name="owner" options={{ title: 'Sou locador', tabBarIcon: icon('⚙') }} />
      <Tabs.Screen name="admin" options={{ title: 'Moderação', tabBarIcon: icon('✓'), href: user?.is_admin ? undefined : null }} />
    </Tabs>
  );
}
