import { useState } from 'react';

import { api } from '@/api/client';
import { Seo } from '@/components/site/SitePage';
import { Button, Card, ErrorText, Field, Notice, PageTitle, Screen } from '@/components/ui';

export default function EsqueciSenha() {
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function send() {
    setError(null);
    setBusy(true);
    try {
      await api.forgotPassword(email.trim());
      setSent(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen maxWidth={480}>
      <Seo title="Esqueci minha senha" description="Receba um link por e-mail para criar uma senha nova." path="/esqueci-senha" />
      {sent ? (
        <>
          <PageTitle title="Esqueci minha senha" />
          <Notice tone="ok" title="Confira seu e-mail">
            Se houver uma conta com {email.trim()}, mandamos um link para criar uma senha nova. Ele vale por 1 hora e só pode ser usado uma
            vez.
          </Notice>
        </>
      ) : (
        <>
          <PageTitle
            title="Esqueci minha senha"
            subtitle="Digite o e-mail da sua conta. Mandamos um link para você criar uma senha nova."
          />
          <Card>
            <Field
              label="E-mail"
              value={email}
              onChangeText={setEmail}
              autoCapitalize="none"
              keyboardType="email-address"
              autoComplete="email"
              onSubmitEditing={send}
            />
            <ErrorText error={error} />
            <Button label="Enviar link" onPress={send} loading={busy} disabled={!email.includes('@')} />
          </Card>
        </>
      )}
    </Screen>
  );
}
