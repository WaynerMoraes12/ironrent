import { Stack, useLocalSearchParams } from 'expo-router';

import { EquipmentDetail } from '@/components/EquipmentDetail';
import { Screen } from '@/components/ui';

export default function EquipmentScreen() {
  // de/ate: período escolhido na busca, que já chega preenchido no resumo da reserva.
  const { id, de, ate } = useLocalSearchParams<{ id: string; de?: string; ate?: string }>();
  return (
    <Screen maxWidth={1200}>
      <Stack.Screen options={{ title: 'Máquina' }} />
      <EquipmentDetail id={Number(id)} withSeo initial={{ start: de ?? null, end: ate ?? null }} />
    </Screen>
  );
}
