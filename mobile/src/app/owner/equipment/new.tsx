import { Stack, useRouter } from 'expo-router';

import { api } from '@/api/client';
import { EquipmentForm } from '@/components/EquipmentForm';
import { RequireAuth, Screen, T } from '@/components/ui';

export default function NewEquipmentScreen() {
  const router = useRouter();
  return (
    <RequireAuth why="Entre para anunciar suas máquinas.">
      <Screen>
        <Stack.Screen options={{ title: 'Nova máquina' }} />
        <T v="body">
          Depois de salvar, você grava um vídeo curto mostrando a máquina com um código que vamos te dar. É assim que comprovamos que ela é sua.
        </T>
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
