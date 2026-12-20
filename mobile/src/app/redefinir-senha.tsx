import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';

import { api } from '@/api/client';
import { Seo } from '@/components/site/SitePage';
import { Button, Card, ErrorText, Field, Notice, PageTitle, Screen } from '@/components/ui';

export default function RedefinirSenha() {
  const { token } = useLocalSearchParams<{ token?: string }>();
  const router = useRouter();
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function save() {
    setError(null);
    if (password.length < 8) return setError('A senha precisa ter pelo menos 8 caracteres.');
    if (password !== again) return setError('As duas senhas não são iguais.');
    setBusy(true);
    try {
      await api.resetPassword(token ?? '', password);
      setDone(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen maxWidth={480}>
      <Seo title="Nova senha" description="Crie uma senha nova para sua conta IronRent." path="/redefinir-senha" />
      <PageTitle title="Criar senha nova" />
      {!token ? (
        <Notice tone="bad">Este link está incompleto. Peça um novo em “Esqueci minha senha”.</Notice>
      ) : done ? (
        <>
          <Notice tone="ok">Senha trocada. Por segurança, você saiu de todos os aparelhos; entre de novo com a senha nova.</Notice>
          <Button label="Entrar" onPress={() => router.replace('/login')} />
        </>
      ) : (
        <Card>
          <Field label="Senha nova" value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
          <Field
            label="Repita a senha nova"
            value={again}
            onChangeText={setAgain}
            secureTextEntry
            autoComplete="new-password"
            onSubmitEditing={save}
          />
          <ErrorText error={error} />
          <Button label="Salvar senha nova" onPress={save} loading={busy} />
        </Card>
      )}
    </Screen>
  );
}
