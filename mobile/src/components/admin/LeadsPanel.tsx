/** Contatos deixados no site: filtro, troca de situação e exportação em CSV. */
import { useCallback, useEffect, useState } from 'react';
import { Linking, Platform, StyleSheet, View } from 'react-native';

import { api } from '@/api/client';
import type { Lead, LeadKind, LeadStatus } from '@/api/types';
import { Badge, Button, Choice, Empty, ErrorText, Loading, T } from '@/components/ui';
import { toBR } from '@/lib/format';
import { colors, radius, space } from '@/theme';

const KIND: Record<LeadKind, string> = { ALERTA: 'Quer alugar', LOCADOR: 'Quer anunciar', CONTATO: 'Mensagem' };
const STATUS: Record<LeadStatus, string> = {
  NOVO: 'Novo',
  EM_CONTATO: 'Em contato',
  CONVERTIDO: 'Virou cliente',
  DESCARTADO: 'Descartado',
};
const STATUS_TONE: Record<LeadStatus, 'brand' | 'warn' | 'ok' | 'neutral'> = {
  NOVO: 'brand',
  EM_CONTATO: 'warn',
  CONVERTIDO: 'ok',
  DESCARTADO: 'neutral',
};

type KindFilter = LeadKind | 'TODOS';
type StatusFilter = LeadStatus | 'TODOS';

/** De onde veio o contato, no nome que a equipe reconhece. */
const SOURCE_LABEL: Record<string, string> = {
  inicio: 'página inicial',
  busca: 'busca sem resultado',
  anuncie: 'página Anuncie',
  contato: 'página Contato',
};
export function LeadsPanel() {
  const [kind, setKind] = useState<KindFilter>('TODOS');
  const [status, setStatus] = useState<StatusFilter>('NOVO');
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const filter = { kind: kind === 'TODOS' ? undefined : kind, status: status === 'TODOS' ? undefined : status };
  const load = useCallback(() => {
    api
      .leads({ kind: kind === 'TODOS' ? undefined : kind, status: status === 'TODOS' ? undefined : status })
      .then(setLeads)
      .catch((e) => setError((e as Error).message));
  }, [kind, status]);
  useEffect(load, [load]);

  async function move(lead: Lead, next: LeadStatus) {
    try {
      await api.setLeadStatus(lead.id, next);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function exportCsv() {
    try {
      const blob = await api.leadsCsv(filter);
      if (Platform.OS === 'web') {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `contatos-ironrent-${new Date().toISOString().slice(0, 10)}.csv`;
        a.click();
        URL.revokeObjectURL(url);
      } else {
        setError('A exportação em CSV está disponível no site.');
      }
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <View style={{ gap: space(4) }}>
      <Choice<KindFilter>
        label="Tipo"
        value={kind}
        onChange={setKind}
        options={[{ value: 'TODOS', label: 'Todos' }, ...(Object.keys(KIND) as LeadKind[]).map((k) => ({ value: k, label: KIND[k] }))]}
      />
      <Choice<StatusFilter>
        label="Situação"
        value={status}
        onChange={setStatus}
        options={[
          { value: 'TODOS', label: 'Todas' },
          ...(Object.keys(STATUS) as LeadStatus[]).map((s) => ({ value: s, label: STATUS[s] })),
        ]}
      />
      {Platform.OS === 'web' ? (
        <Button label="Exportar CSV" variant="secondary" onPress={exportCsv} style={{ alignSelf: 'flex-start' }} />
      ) : null}
      <ErrorText error={error} />
      {leads === null ? (
        <Loading />
      ) : leads.length ? (
        leads.map((l) => (
          <View key={l.id} style={styles.card}>
            <View style={styles.head}>
              <T v="heading" style={{ flex: 1 }}>
                {l.name}
              </T>
              <Badge label={KIND[l.kind]} tone="neutral" />
              <Badge label={STATUS[l.status]} tone={STATUS_TONE[l.status]} />
            </View>
            <T v="small">
              {toBR(l.created_at)} · {SOURCE_LABEL[l.source] ?? (l.source ? `página ${l.source}` : 'origem não informada')}
              {l.notified_at ? ' · já avisado de uma máquina' : ''}
            </T>
            <T v="body" selectable>
              {l.email}
              {l.phone ? `  ·  ${l.phone}` : ''}
            </T>
            {l.machine || l.city ? <T v="body">{[l.machine, l.city].filter(Boolean).join(' — ')}</T> : null}
            {l.message ? <T v="body">{l.message}</T> : null}
            <View style={styles.actions}>
              {l.phone ? (
                <Button label="WhatsApp" variant="ghost" onPress={() => Linking.openURL(`https://wa.me/${l.phone!.replace(/\D/g, '')}`)} />
              ) : null}
              <Button label="E-mail" variant="ghost" onPress={() => Linking.openURL(`mailto:${l.email}`)} />
              {(Object.keys(STATUS) as LeadStatus[])
                .filter((s) => s !== l.status)
                .map((s) => (
                  <Button key={s} label={STATUS[s]} variant="secondary" onPress={() => move(l, s)} />
                ))}
            </View>
          </View>
        ))
      ) : (
        <Empty
          title="Nenhum contato aqui"
          text="Contatos deixados no site (aviso de máquina, locadores e mensagens) aparecem nesta lista."
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: space(2.5),
    padding: space(5),
    borderRadius: radius.lg,
    backgroundColor: colors.superficie,
    borderWidth: 1,
    borderColor: colors.linha,
  },
  head: { flexDirection: 'row', alignItems: 'center', gap: space(2), flexWrap: 'wrap' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2), marginTop: space(2), paddingTop: space(3), borderTopWidth: 1, borderTopColor: colors.linha },
});
