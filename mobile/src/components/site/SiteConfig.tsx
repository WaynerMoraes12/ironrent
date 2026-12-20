import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';

import { api } from '@/api/client';
import type { SiteConfig } from '@/api/types';
import { DEFAULT_TIERS } from '@/lib/simulator';

/** Antes de a API responder (e na página gerada no build), vale o seguro: demonstração e pagamento de teste. */
export const FALLBACK_CONFIG: SiteConfig = {
  tiers: DEFAULT_TIERS,
  demo: false,
  demo_login: null,
  payments: 'simulated',
  test_payments: true,
  upload_mode: 'multipart',
  whatsapp: null,
  company: { name: null, cnpj: null, contact_email: null, dpo_email: null },
};

const Ctx = createContext<SiteConfig>(FALLBACK_CONFIG);

export function SiteConfigProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<SiteConfig>(FALLBACK_CONFIG);
  useEffect(() => {
    api.config().then(setConfig).catch(() => undefined);
  }, []);
  return <Ctx.Provider value={config}>{children}</Ctx.Provider>;
}

export const useSiteConfig = () => useContext(Ctx);
