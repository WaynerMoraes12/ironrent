import { Link, useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useAuth } from '@/auth/AuthContext';
import { useSiteConfig } from '@/components/site/SiteConfig';
import { Button, Card, ErrorText, Field, Notice, Screen, T } from '@/components/ui';
import { colors, fonts, space } from '@/theme';

export default function Login() {
  const { signIn } = useAuth();
  const { demo_login } = useSiteConfig();
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError(null);
    setBusy(true);
    try {
      await signIn(email, password);
      if (router.canGoBack()) router.back();
      else router.replace('/');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen maxWidth={440}>
      <View style={styles.brand}>
        <View style={styles.brandRow}>
          <View style={styles.mark} />
          <Text accessibilityRole="header" aria-level={1} style={styles.brandText}>
            Iron<Text style={{ color: colors.terracota }}>Rent</Text>
          </Text>
        </View>
        <T v="body" style={{ color: colors.apagado, fontSize: 16, lineHeight: 24 }}>
          Locação de máquinas pesadas entre quem tem e quem precisa.
        </T>
      </View>
      <Card style={{ gap: space(4) }}>
        <Field
          label="E-mail"
          value={email}
          onChangeText={setEmail}
          autoCapitalize="none"
          keyboardType="email-address"
          autoComplete="email"
        />
        <Field label="Senha" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" onSubmitEditing={submit} />
        <ErrorText error={error} />
        <Button label="Entrar" onPress={submit} loading={busy} disabled={!email || !password} />
        <Link href="/esqueci-senha" style={styles.forgot}>
          Esqueci minha senha
        </Link>
      </Card>
      <Link href="/register" style={styles.register}>
        <T v="body">
          Ainda não tem conta? <Text style={{ color: colors.terracota, fontFamily: fonts.bold }}>Criar conta</Text>
        </T>
      </Link>
      {demo_login ? (
        <Notice title="Contas de demonstração">
          <T v="small" selectable>
            Senha de todas: {demo_login.password}
          </T>
          <T v="small" selectable>
            cliente1@ironrent.dev (cliente)
          </T>
          <T v="small" selectable>
            locadora1@ironrent.dev (locador)
          </T>
          <T v="small" selectable>
            admin@ironrent.dev (administração)
          </T>
        </Notice>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  brand: { gap: space(2), paddingTop: space(4), paddingBottom: space(2) },
  brandRow: { flexDirection: 'row', alignItems: 'center', gap: space(3) },
  mark: { width: 18, height: 34, backgroundColor: colors.terracota, transform: [{ skewX: '-12deg' }] },
  brandText: { fontFamily: fonts.displayBlack, fontSize: 56, lineHeight: 58, color: colors.barro, letterSpacing: 0.4 },
  forgot: { alignSelf: 'center', color: colors.terracota, fontFamily: fonts.semibold, fontSize: 15, textDecorationLine: 'underline' },
  register: { alignSelf: 'center', paddingVertical: space(1) },
});
