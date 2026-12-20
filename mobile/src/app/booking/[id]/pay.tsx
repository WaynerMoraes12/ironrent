import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Linking, View } from 'react-native';

import { api } from '@/api/client';
import type { Booking } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { useSiteConfig } from '@/components/site/SiteConfig';
import { Button, Choice, DemoBanner, ErrorText, Field, Loading, RequireAuth, Row, Screen, T } from '@/components/ui';
import { dateRange, money } from '@/lib/format';
import { space } from '@/theme';

function useCountdown(expiresAt: string | null) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  if (!expiresAt) return null;
  const ms = Math.max(0, new Date(expiresAt).getTime() - now);
  const m = Math.floor(ms / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  return { expired: ms === 0, text: `${m}:${String(s).padStart(2, '0')}` };
}

export default function Pay() {
  return (
    <RequireAuth why="Entre para pagar a locação.">
      <PayInner />
    </RequireAuth>
  );
}

function PayInner() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [b, setB] = useState<Booking | null>(null);
  const [method, setMethod] = useState<'PIX' | 'CARTAO'>('PIX');
  const [card, setCard] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const countdown = useCountdown(b?.expires_at ?? null);
  const { payments } = useSiteConfig();
  const { user } = useAuth();

  useEffect(() => {
    api.booking(Number(id)).then(setB).catch((e) => setError((e as Error).message));
  }, [id]);

  if (!b) return error ? <Screen><ErrorText error={error} /></Screen> : <Loading />;

  async function pay() {
    setBusy(true);
    setError(null);
    try {
      await api.pay(b!.id, method, method === 'CARTAO' ? card : undefined);
      router.replace(`/booking/${b!.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (b.status !== 'PRE_RESERVADA') {
    return (
      <Screen>
        <Stack.Screen options={{ title: 'Pagamento' }} />
        <T v="title">Esta locação não está aguardando pagamento.</T>
        <Button label="Ver locação" onPress={() => router.replace(`/booking/${b.id}`)} />
      </Screen>
    );
  }

  if (payments === 'asaas') {
    // Gateway: o pagamento acontece na página do Asaas; a confirmação chega pelo webhook.
    const openGateway = async () => {
      setBusy(true);
      setError(null);
      try {
        const nb = await api.pay(b.id, 'PIX');
        setB(nb);
        if (nb.status !== 'PRE_RESERVADA') return router.replace(`/booking/${b.id}`);
        if (nb.payment_url) await Linking.openURL(nb.payment_url);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    };
    const refresh = async () => {
      setBusy(true);
      try {
        const nb = await api.booking(b.id);
        setB(nb);
        if (nb.status !== 'PRE_RESERVADA') router.replace(`/booking/${b.id}`);
        else setError('Ainda não recebemos a confirmação. O Pix costuma confirmar em segundos; o cartão, em até alguns minutos.');
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    };
    return (
      <Screen maxWidth={520}>
        <Stack.Screen options={{ title: 'Pagamento' }} />
        <DemoBanner />
        <T v="title">{b.equipment_name}</T>
        <T v="body">
          {dateRange(b.start_date, b.end_date)}, {b.units} unidade(s).
        </T>
        <Row label="Total" value={money(b.subtotal_cents)} strong />
        {countdown ? (
          <T v="small">{countdown.expired ? 'A pré-reserva expirou. Faça uma nova reserva.' : `A máquina está segura por mais ${countdown.text}.`}</T>
        ) : null}
        {!user?.cpf_cnpj ? (
          <>
            <T v="body">Para emitir a cobrança, precisamos do seu CPF ou CNPJ.</T>
            <Button label="Informar CPF ou CNPJ" onPress={() => router.push('/conta')} />
          </>
        ) : (
          <>
            <T v="small">
              O pagamento abre na página segura do Asaas, o processador de pagamentos do IronRent. Escolha Pix ou cartão. O valor fica retido até a
              devolução da máquina.
            </T>
            <ErrorText error={error} />
            <Button
              label={b.payment_url ? 'Abrir a página de pagamento' : `Pagar ${money(b.subtotal_cents)}`}
              onPress={openGateway}
              loading={busy}
              disabled={countdown?.expired}
            />
            {b.payment_url ? <Button label="Já paguei" variant="secondary" onPress={refresh} disabled={busy} /> : null}
          </>
        )}
      </Screen>
    );
  }

  return (
    <Screen maxWidth={520}>
      <Stack.Screen options={{ title: 'Pagamento' }} />
      <DemoBanner />
      <T v="title">{b.equipment_name}</T>
      <T v="body">
        {dateRange(b.start_date, b.end_date)}, {b.units} unidade(s).
      </T>
      <Row label="Total" value={money(b.subtotal_cents)} strong />
      {countdown ? (
        <T v="small">{countdown.expired ? 'A pré-reserva expirou. Faça uma nova reserva.' : `A máquina está segura por mais ${countdown.text}.`}</T>
      ) : null}

      <Choice
        label="Forma de pagamento"
        value={method}
        onChange={setMethod}
        options={[
          { value: 'PIX', label: 'Pix' },
          { value: 'CARTAO', label: 'Cartão de crédito' },
        ]}
      />
      {method === 'CARTAO' ? (
        <View style={{ gap: space(1) }}>
          <Field
            label="Número do cartão"
            value={card}
            onChangeText={setCard}
            keyboardType="number-pad"
            placeholder="4242 4242 4242 4242"
            hint="Simulado: qualquer número aprova, menos 4000 0000 0000 0002."
          />
        </View>
      ) : (
        <T v="small">No Pix simulado, o pagamento é aprovado na hora.</T>
      )}
      <ErrorText error={error} />
      <Button
        label={`Pagar ${money(b.subtotal_cents)}`}
        onPress={pay}
        loading={busy}
        disabled={countdown?.expired || (method === 'CARTAO' && card.replace(/\D/g, '').length < 12)}
      />
    </Screen>
  );
}
