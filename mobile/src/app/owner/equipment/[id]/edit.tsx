import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';

import { api } from '@/api/client';
import type { Equipment } from '@/api/types';
import { EquipmentForm } from '@/components/EquipmentForm';
import { BackLink } from '@/components/BackLink';
import { ErrorText, Loading, PageTitle, RequireAuth, Screen } from '@/components/ui';

export default function EditEquipmentScreen() {
  return (
    <RequireAuth why="Entre para editar seus anúncios.">
      <EditInner />
    </RequireAuth>
  );
}

function EditInner() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [eq, setEq] = useState<Equipment | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .equipment(Number(id))
      .then((e) => alive && setEq(e))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [id]);

  if (!eq)
    return error ? (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    ) : (
      <Loading />
    );

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Editar anúncio' }} />
      <BackLink href={`/owner/equipment/${eq.id}`} label={eq.name} />
      <PageTitle title="Editar anúncio" subtitle={eq.name} />
      <EquipmentForm
        initial={eq}
        submitLabel="Salvar alterações"
        onSubmit={async (data) => {
          await api.updateEquipment(eq.id, data);
          router.back();
        }}
      />
    </Screen>
  );
}
