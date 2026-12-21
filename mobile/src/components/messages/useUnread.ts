import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';

import { api } from '@/api/client';
import { useAuth } from '@/auth/AuthContext';

/** Mensagens não lidas por locação, relidas sempre que a tela volta ao foco. */
export function useUnread(): Record<number, number> {
  const { user } = useAuth();
  const [map, setMap] = useState<Record<number, number>>({});
  useFocusEffect(
    useCallback(() => {
      if (!user) return;
      let alive = true;
      api
        .unread()
        .then((u) => alive && setMap(Object.fromEntries(u.bookings.map((x) => [x.booking_id, x.count]))))
        .catch(() => undefined);
      return () => {
        alive = false;
      };
    }, [user]),
  );
  return map;
}
