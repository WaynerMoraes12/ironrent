import { useRouter } from 'expo-router';
import { useState } from 'react';

import { useAuth } from '@/auth/AuthContext';
import { Button, Card, ErrorText, Field, PageTitle, Screen } from '@/components/ui';
import { space } from '@/theme';

export default function Register() {
  const { signUp } = useAuth();
  const router = useRouter();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const shortPassword = password.length > 0 && password.length < 8;

  async function submit() {
    setError(null);
    setBusy(true);
    try {
      await signUp(email, name, password);
      router.dismissAll();
      router.replace('/');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen maxWidth={440}>
      <PageTitle title="Criar conta" subtitle="Com a mesma conta você aluga máquinas e também anuncia as suas." />
      <Card style={{ gap: space(4) }}>
        <Field label="Nome ou empresa" value={name} onChangeText={setName} autoComplete="name" />
        <Field
          label="E-mail"
          value={email}
          onChangeText={setEmail}
          autoCapitalize="none"
          keyboardType="email-address"
          autoComplete="email"
        />
        <Field
          label="Senha"
          value={password}
          onChangeText={setPassword}
          secureTextEntry
          autoComplete="new-password"
          error={shortPassword ? 'Use pelo menos 8 caracteres.' : null}
          hint="Pelo menos 8 caracteres."
        />
        <ErrorText error={error} />
        <Button label="Criar conta" onPress={submit} loading={busy} disabled={!name || !email || password.length < 8} />
      </Card>
    </Screen>
  );
}
