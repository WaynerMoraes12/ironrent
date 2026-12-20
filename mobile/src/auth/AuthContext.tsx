import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { api, ApiError, loadToken, saveToken } from '@/api/client';
import type { User } from '@/api/types';

interface AuthState {
  user: User | null;
  ready: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, name: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  /** troca os dados do usuário depois de salvar o perfil */
  replaceUser: (u: User) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        if (await loadToken()) setUser(await api.me());
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) await saveToken(null);
      } finally {
        setReady(true);
      }
    })();
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const res = await api.login(email.trim(), password);
    await saveToken(res.token);
    setUser(res.user);
  }, []);

  const signUp = useCallback(async (email: string, name: string, password: string) => {
    const res = await api.register(email.trim(), name.trim(), password);
    await saveToken(res.token);
    setUser(res.user);
  }, []);

  const signOut = useCallback(async () => {
    await saveToken(null);
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, ready, signIn, signUp, signOut, replaceUser: setUser }), [user, ready, signIn, signUp, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth precisa estar dentro de <AuthProvider>');
  return ctx;
}
