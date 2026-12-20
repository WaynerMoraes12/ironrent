import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';

import { api } from '@/api/client';
import { Button, Loading, Notice, PageTitle, Screen } from '@/components/ui';

import { Seo } from './SitePage';

/** Abre o link do e-mail e confirma (ou cancela) o aviso de máquina. */
export function AlertTokenPage({ action, title, done }: { action: 'confirm' | 'cancel'; title: string; done: string }) {
  const { token } = useLocalSearchParams<{ token?: string }>();
  const router = useRouter();
  const [state, setState] = useState<'busy' | 'ok' | string>(token ? 'busy' : 'Este link está incompleto. Abra de novo pelo e-mail.');

  useEffect(() => {
    if (!token) return;
    (action === 'confirm' ? api.confirmAlert(token) : api.cancelAlert(token))
      .then(() => setState('ok'))
      .catch((e) => setState((e as Error).message));
  }, [action, token]);

  return (
    <Screen maxWidth={520}>
      <Seo
        title={title}
        description="Aviso de máquina disponível do IronRent."
        path={action === 'confirm' ? '/confirmar-alerta' : '/cancelar-alerta'}
      />
      <PageTitle title={title} />
      {state === 'busy' ? <Loading /> : state === 'ok' ? <Notice tone="ok">{done}</Notice> : <Notice tone="bad">{state}</Notice>}
      <Button label="Buscar máquinas" variant="secondary" onPress={() => router.replace('/buscar')} />
    </Screen>
  );
}
