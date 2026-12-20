import { Link, useRouter } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { useAuth } from '@/auth/AuthContext';
import { useSiteConfig } from '@/components/site/SiteConfig';
import { Button, ErrorText, Field, Notice, Screen, T } from '@/components/ui';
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
      <T v="display">IronRent</T>
      <T v="body">Locação de máquinas pesadas entre quem tem e quem precisa.</T>
      <View style={{ gap: space(4), marginTop: space(2) }}>
        <Field label="E-mail" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
        <Field label="Senha" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" onSubmitEditing={submit} />
        <ErrorText error={error} />
        <Button label="Entrar" onPress={submit} loading={busy} disabled={!email || !password} />
        <Link href="/esqueci-senha" style={{ alignSelf: 'center', color: colors.terracota, fontFamily: fonts.medium }}>
          Esqueci minha senha
        </Link>
        <Link href="/register" style={{ alignSelf: 'center' }}>
          <T v="small">Ainda não tem conta? Criar conta</T>
        </Link>
      </View>
      {demo_login ? (
        <Notice title="Contas de demonstração">
          <T v="small" selectable>Senha de todas: {demo_login.password}</T>
          <T v="small" selectable>cliente1@ironrent.dev (cliente)</T>
          <T v="small" selectable>locadora1@ironrent.dev (locador)</T>
          <T v="small" selectable>admin@ironrent.dev (administração)</T>
        </Notice>
      ) : null}
    </Screen>
  );
}
