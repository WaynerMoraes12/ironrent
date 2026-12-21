import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Booking } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { Checkout } from '@/components/booking/Checkout';
import { ReservationSummary } from '@/components/booking/ReservationSummary';
import { useSiteConfig } from '@/components/site/SiteConfig';
import { Button, Card, DemoBanner, ErrorText, Field, Loading, PageTitle, RequireAuth, Screen, T } from '@/components/ui';
import { money } from '@/lib/format';
import { idempotencyKey } from '@/lib/period';
import { colors, focusRing, fonts, radius, space } from '@/theme';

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
  const [photo, setPhoto] = useState<string | null>(null);
  // Uma chave por pedido de pagamento (forma + cartão): repetir depois de a rede cair não cobra duas vezes.
  const keys = useRef<Record<string, string>>({});
  const keyFor = (body: string) => (keys.current[body] ??= idempotencyKey());
  const [method, setMethod] = useState<'PIX' | 'CARTAO'>('PIX');
  const [card, setCard] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const countdown = useCountdown(b?.expires_at ?? null);
  const { payments } = useSiteConfig();
  const { user } = useAuth();

  useEffect(() => {
    api
      .booking(Number(id))
      .then((nb) => {
        setB(nb);
        api
          .equipment(nb.equipment_id)
          .then((e) => setPhoto(e.photos[0]?.url ?? null))
          .catch(() => undefined);
      })
      .catch((e) => setError((e as Error).message));
  }, [id]);

  if (!b)
    return error ? (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    ) : (
      <Loading />
    );

  async function pay() {
    setBusy(true);
    setError(null);
    try {
      const number = method === 'CARTAO' ? card : undefined;
      await api.pay(b!.id, method, number, keyFor(`${method}:${number ?? ''}`));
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
        <PageTitle title="Esta locação não está aguardando pagamento." />
        <Button label="Ver locação" onPress={() => router.replace(`/booking/${b.id}`)} />
      </Screen>
    );
  }

  const summary = (
    <ReservationSummary
      name={b.equipment_name}
      city={b.equipment_city}
      photo={photo}
      start={b.start_date}
      end={b.end_date}
      units={b.units}
      dailyRateCents={b.daily_rate_cents}
      totalCents={b.subtotal_cents}
      footer={countdown ? <Countdown {...countdown} /> : null}
    />
  );

  if (payments === 'asaas') {
    // Gateway: o pagamento acontece na página do Asaas; a confirmação chega pelo webhook.
    const openGateway = async () => {
      setBusy(true);
      setError(null);
      try {
        const nb = await api.pay(b.id, 'PIX', undefined, keyFor('gateway'));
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
      <Screen maxWidth={1100}>
        <Stack.Screen options={{ title: 'Pagamento' }} />
        <Checkout step="pagamento" title="Pagamento" summary={summary}>
          <DemoBanner />
          {!user?.cpf_cnpj ? (
            <>
              <T v="body">Para emitir a cobrança, precisamos do seu CPF ou CNPJ.</T>
              <Button label="Informar CPF ou CNPJ" onPress={() => router.push('/conta')} />
            </>
          ) : (
            <>
              <T v="small">
                O pagamento abre na página segura do Asaas, o processador de pagamentos do IronRent. Escolha Pix ou cartão. O valor fica
                retido até a devolução da máquina.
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
        </Checkout>
      </Screen>
    );
  }

  return (
    <Screen maxWidth={1100}>
      <Stack.Screen options={{ title: 'Pagamento' }} />
      <Checkout step="pagamento" title="Pagamento" summary={summary}>
        <DemoBanner />
        <Card title="Como você quer pagar?" style={{ gap: space(4) }}>
          <View accessibilityRole="radiogroup" accessibilityLabel="Forma de pagamento" style={styles.methods}>
            <Method
              on={method === 'PIX'}
              onPress={() => setMethod('PIX')}
              title="Pix"
              text="Aprovado na hora. A máquina fica confirmada assim que o pagamento cai."
            />
            <Method
              on={method === 'CARTAO'}
              onPress={() => setMethod('CARTAO')}
              title="Cartão de crédito"
              text="Aprovação em segundos. O valor fica retido até a devolução."
            />
          </View>
          {method === 'CARTAO' ? (
            <Field
              label="Número do cartão"
              value={card}
              onChangeText={setCard}
              keyboardType="number-pad"
              placeholder="4242 4242 4242 4242"
              hint="Simulado: qualquer número aprova, menos 4000 0000 0000 0002."
            />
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
          <T v="small">O dinheiro fica com o IronRent e só vai para o locador depois que a máquina volta, sem dano em aberto.</T>
        </Card>
      </Checkout>
    </Screen>
  );
}

function Method({ on, onPress, title, text }: { on: boolean; onPress: () => void; title: string; text: string }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ checked: on }}
      onPress={onPress}
      style={({ focused }: { pressed: boolean; focused?: boolean }) => [styles.method, on && styles.methodOn, focused && focusRing]}>
      <View style={[styles.radio, on && styles.radioOn]}>{on ? <View style={styles.radioDot} /> : null}</View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={styles.methodTitle}>{title}</Text>
        <Text style={styles.methodText}>{text}</Text>
      </View>
    </Pressable>
  );
}

/** Quanto tempo a máquina ainda fica segura para o cliente. */
function Countdown({ expired, text }: { expired: boolean; text: string }) {
  return (
    <View style={[styles.clock, expired && styles.clockOver]} accessibilityLiveRegion="polite">
      <Text style={styles.clockText}>
        {expired ? 'A pré-reserva expirou. Faça uma nova reserva.' : `Máquina segura para você por mais ${text}.`}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  methods: { gap: space(3) },
  method: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space(3),
    padding: space(4),
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.linha,
    backgroundColor: colors.superficie,
  },
  methodOn: { borderColor: colors.terracota, backgroundColor: colors.terracotaClara },
  methodTitle: { fontFamily: fonts.bold, fontSize: 16, color: colors.carvao },
  methodText: { fontFamily: fonts.regular, fontSize: 13, lineHeight: 18, color: colors.apagado },
  radio: {
    width: 20,
    height: 20,
    borderRadius: 10,
    borderWidth: 2,
    borderColor: colors.linhaForte,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioOn: { borderColor: colors.terracota },
  radioDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: colors.terracota },
  clock: { padding: space(3), borderRadius: radius.md, backgroundColor: colors.ambarClara },
  clockOver: { backgroundColor: colors.terracotaClara },
  clockText: { fontFamily: fonts.semibold, fontSize: 14, color: colors.carvao, fontVariant: ['tabular-nums'] },
});
