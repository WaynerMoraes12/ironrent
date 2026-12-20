import { Stack, useRouter } from 'expo-router';

import { api } from '@/api/client';
import { EquipmentForm } from '@/components/EquipmentForm';
import { BackLink } from '@/components/BackLink';
import { Notice, PageTitle, RequireAuth, Screen } from '@/components/ui';

export default function NewEquipmentScreen() {
  const router = useRouter();
  return (
    <RequireAuth why="Entre para anunciar suas máquinas.">
      <Screen>
        <Stack.Screen options={{ title: 'Nova máquina' }} />
        <BackLink href="/owner" label="Área do locador" />
        <PageTitle title="Nova máquina" />
        <Notice tone="brand">
          Depois de salvar, você grava um vídeo curto mostrando a máquina com um código que vamos te dar. É assim que comprovamos que ela é
          sua.
        </Notice>
        <EquipmentForm
          submitLabel="Salvar e gravar o vídeo"
          onSubmit={async (data) => {
            const eq = await api.createEquipment(data);
            router.replace(`/owner/equipment/${eq.id}`);
          }}
        />
      </Screen>
    </RequireAuth>
  );
}
