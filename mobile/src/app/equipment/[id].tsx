import { Stack, useLocalSearchParams } from 'expo-router';

import { EquipmentDetail } from '@/components/EquipmentDetail';
import { Screen } from '@/components/ui';

export default function EquipmentScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return (
    <Screen>
      <Stack.Screen options={{ title: 'Máquina' }} />
      <EquipmentDetail id={Number(id)} withSeo />
    </Screen>
  );
}
