import { Tabs } from 'expo-router';
import { Text, type ColorValue } from 'react-native';

import { useAuth } from '@/auth/AuthContext';
import { colors, fonts } from '@/theme';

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
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.terracota,
        tabBarInactiveTintColor: colors.apagado,
        tabBarStyle: { backgroundColor: colors.superficie, borderTopColor: colors.linha },
        tabBarLabelStyle: { fontFamily: fonts.semibold, fontSize: 12 },
      }}>
      <Tabs.Screen name="index" options={{ title: 'Buscar', tabBarIcon: icon('⌕') }} />
      <Tabs.Screen name="bookings" options={{ title: 'Minhas locações', tabBarIcon: icon('▤') }} />
      <Tabs.Screen name="owner" options={{ title: 'Sou locador', tabBarIcon: icon('⚙') }} />
      <Tabs.Screen name="admin" options={{ title: 'Moderação', tabBarIcon: icon('✓'), href: user?.is_admin ? undefined : null }} />
    </Tabs>
  );
}
