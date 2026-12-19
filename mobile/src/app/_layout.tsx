import {
  Archivo_400Regular,
  Archivo_500Medium,
  Archivo_600SemiBold,
  Archivo_700Bold,
  Archivo_800ExtraBold,
  useFonts,
} from '@expo-google-fonts/archivo';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';

import { AuthProvider } from '@/auth/AuthContext';
import { colors, fonts } from '@/theme';

SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  const [loaded, error] = useFonts({ Archivo_400Regular, Archivo_500Medium, Archivo_600SemiBold, Archivo_700Bold, Archivo_800ExtraBold });

  useEffect(() => {
    if (loaded || error) SplashScreen.hideAsync();
  }, [loaded, error]);

  if (!loaded && !error) return null;

  return (
    <AuthProvider>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: colors.areia },
          headerTintColor: colors.terracota,
          headerTitleStyle: { fontFamily: fonts.bold, color: colors.carvao },
          headerShadowVisible: false,
          contentStyle: { backgroundColor: colors.areia },
          headerBackButtonDisplayMode: 'minimal',
        }}>
        <Stack.Screen name="(tabs)" options={{ headerShown: false, title: 'IronRent' }} />
        <Stack.Screen name="(auth)/login" options={{ title: 'Entrar', presentation: 'modal' }} />
        <Stack.Screen name="(auth)/register" options={{ title: 'Criar conta', presentation: 'modal' }} />
      </Stack>
    </AuthProvider>
  );
}
