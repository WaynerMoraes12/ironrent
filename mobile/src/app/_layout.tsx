import {
  Archivo_400Regular,
  Archivo_500Medium,
  Archivo_600SemiBold,
  Archivo_700Bold,
  Archivo_800ExtraBold,
  useFonts,
} from '@expo-google-fonts/archivo';
import { BigShouldersDisplay_800ExtraBold, BigShouldersDisplay_900Black } from '@expo-google-fonts/big-shoulders-display';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { Platform, View } from 'react-native';

import { AuthProvider } from '@/auth/AuthContext';
import { DemoStrip, PrivateTitle, SiteHeader, WhatsAppButton } from '@/components/site/SiteChrome';
import { SiteConfigProvider } from '@/components/site/SiteConfig';
import { colors, fonts } from '@/theme';

const SITE_PAGES = ['index', 'como-funciona', 'anuncie', 'perguntas-frequentes', 'contato', 'termos', 'privacidade'];

SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  const [loaded, error] = useFonts({
    Archivo_400Regular,
    Archivo_500Medium,
    Archivo_600SemiBold,
    Archivo_700Bold,
    Archivo_800ExtraBold,
    BigShouldersDisplay_800ExtraBold,
    BigShouldersDisplay_900Black,
  });

  useEffect(() => {
    if (loaded || error) SplashScreen.hideAsync();
  }, [loaded, error]);

  // No app, espera a fonte (sem "pulo" de texto). No site, a página gerada no build já sai com o
  // conteúdo, para buscadores e para abrir rápido; a fonte entra quando chegar.
  if (!loaded && !error && Platform.OS !== 'web') return null;

  return (
    <AuthProvider>
      <SiteConfigProvider>
        <StatusBar style="dark" />
        <View style={{ flex: 1, backgroundColor: colors.areia }}>
          <DemoStrip />
          <SiteHeader />
          <PrivateTitle />
          <Stack
            screenOptions={{
              // No site, o cabeçalho escuro já está no topo e cada tela tem o próprio título.
              headerShown: Platform.OS !== 'web',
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
            {SITE_PAGES.map((name) => (
              <Stack.Screen key={name} name={name} options={{ headerShown: false }} />
            ))}
            <Stack.Screen name="conta" options={{ title: 'Minha conta', headerShown: Platform.OS !== 'web' }} />
            <Stack.Screen name="esqueci-senha" options={{ title: 'Esqueci minha senha' }} />
            <Stack.Screen name="redefinir-senha" options={{ title: 'Nova senha' }} />
            <Stack.Screen name="confirmar-alerta" options={{ title: 'Aviso de máquina' }} />
            <Stack.Screen name="cancelar-alerta" options={{ title: 'Aviso de máquina' }} />
          </Stack>
          <WhatsAppButton />
        </View>
      </SiteConfigProvider>
    </AuthProvider>
  );
}
