import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Equipment, Term } from '@/api/types';
import { Checkout } from '@/components/booking/Checkout';
import { ReservationSummary } from '@/components/booking/ReservationSummary';
import { Button, Card, ErrorText, Loading, RequireAuth, Screen, T } from '@/components/ui';
import { money } from '@/lib/format';
import { idempotencyKey, periodDays } from '@/lib/period';
import { colors, focusRing, fonts, radius, space } from '@/theme';

export default function NewBooking() {
  return (
    <RequireAuth why="Entre para pré-reservar a máquina.">
      <NewBookingInner />
    </RequireAuth>
  );
}

function NewBookingInner() {
  const router = useRouter();
  const p = useLocalSearchParams<{ equipment: string; start: string; end: string; units: string }>();
  const [eq, setEq] = useState<Equipment | null>(null);
  const [term, setTerm] = useState<Term | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Uma chave por pré-reserva: tocar de novo depois de a rede cair não cria outra.
  const key = useRef(idempotencyKey());

  useEffect(() => {
    Promise.all([api.equipment(Number(p.equipment)), api.terms()])
      .then(([e, t]) => {
        setEq(e);
        setTerm(t);
      })
      .catch((e) => setError((e as Error).message));
  }, [p.equipment]);

  if (error && !eq)
    return (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    );
  if (!eq || !term) return <Loading />;

  const units = Number(p.units);
  const total = eq.daily_rate_cents * periodDays(p.start, p.end) * units;

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      const b = await api.book(eq!.id, p.start, p.end, units, term!.version, key.current);
      router.replace(`/booking/${b.id}/pay`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen maxWidth={1100}>
      <Stack.Screen options={{ title: 'Pré-reserva' }} />
      <Checkout
        step="revisao"
        title="Revise e aceite o termo"
        summary={
          <ReservationSummary
            name={eq.name}
            city={eq.city}
            photo={eq.photos[0]?.url}
            start={p.start}
            end={p.end}
            units={units}
            dailyRateCents={eq.daily_rate_cents}
            totalCents={total}
          />
        }>
        <Card title="Responsabilidade pela máquina" style={{ gap: space(3) }}>
          <T v="body">
            Valor declarado pelo locador: <Text style={styles.strong}>{money(eq.declared_value_cents)}</Text> por unidade. Se houver dano, a
            cobrança é o percentual do dano sobre esse valor, com laudo e foto, e você pode contestar.
          </T>
          <ScrollView style={styles.term} contentContainerStyle={{ padding: space(4) }} nestedScrollEnabled>
            <Text style={styles.termText} selectable>
              {term.text}
            </Text>
          </ScrollView>
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: accepted }}
            onPress={() => setAccepted((a) => !a)}
            style={({ focused }: { pressed: boolean; focused?: boolean }) => [styles.check, focused && focusRing]}>
            <View style={[styles.box, accepted && styles.boxOn]}>
              {accepted ? (
                <Text aria-hidden style={styles.tick}>
                  ✓
                </Text>
              ) : null}
            </View>
            <Text style={styles.checkText}>Li e aceito o Termo de Responsabilidade (versão {term.version}).</Text>
          </Pressable>
        </Card>

        <View style={styles.next}>
          <Text style={styles.nextTitle}>O que acontece agora</Text>
          <T v="small">A máquina fica segura para você por 30 minutos enquanto você paga por Pix ou cartão.</T>
          <T v="small">Sem pagamento nesse prazo, a pré-reserva expira e nada é cobrado.</T>
        </View>

        <ErrorText error={error} />
        <View style={styles.actions}>
          <Button label="Voltar" variant="ghost" onPress={() => router.back()} />
          <Button label="Pré-reservar e ir ao pagamento" onPress={confirm} loading={busy} disabled={!accepted} style={{ flexGrow: 1 }} />
        </View>
      </Checkout>
    </Screen>
  );
}

const styles = StyleSheet.create({
  strong: { fontFamily: fonts.bold },
  term: {
    maxHeight: 260,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.linha,
    backgroundColor: colors.areia,
  },
  termText: { fontFamily: fonts.regular, fontSize: 13, lineHeight: 19, color: colors.carvao },
  check: { flexDirection: 'row', alignItems: 'center', gap: space(3), minHeight: 44, borderRadius: radius.sm },
  box: {
    width: 26,
    height: 26,
    borderRadius: radius.sm,
    borderWidth: 2,
    borderColor: colors.terracota,
    alignItems: 'center',
    justifyContent: 'center',
  },
  boxOn: { backgroundColor: colors.terracota },
  tick: { color: colors.branco, fontFamily: fonts.bold, fontSize: 15 },
  checkText: { flex: 1, fontFamily: fonts.medium, fontSize: 15, color: colors.carvao },
  next: {
    gap: space(1.5),
    padding: space(4),
    borderRadius: radius.md,
    borderLeftWidth: 4,
    borderLeftColor: colors.oliva,
    backgroundColor: colors.olivaClara,
  },
  nextTitle: { fontFamily: fonts.bold, fontSize: 15, color: colors.carvao },
  actions: { flexDirection: 'row', gap: space(3), alignItems: 'center', flexWrap: 'wrap' },
});
