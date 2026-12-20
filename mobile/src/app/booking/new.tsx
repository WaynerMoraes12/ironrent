import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Equipment, Term } from '@/api/types';
import { Button, Card, ErrorText, Loading, PageTitle, Plate, PlateValue, RequireAuth, Screen, T } from '@/components/ui';
import { dateRange, money, parseISODate } from '@/lib/format';
import { colors, fonts, radius, space } from '@/theme';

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
  const days = Math.round((parseISODate(p.end).getTime() - parseISODate(p.start).getTime()) / 86_400_000) + 1;
  const total = eq.daily_rate_cents * days * units;

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      const b = await api.book(eq!.id, p.start, p.end, units, term!.version);
      router.replace(`/booking/${b.id}/pay`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Pré-reserva' }} />
      <PageTitle title={eq.name} subtitle={`${dateRange(p.start, p.end)}, ${units} unidade(s), retirada em ${eq.city}.`} />
      <Plate>
        <PlateValue value={money(total)} label="Total a pagar" />
        <Text style={styles.plateLine}>{`${days} dia(s) × ${units} unidade(s) × ${money(eq.daily_rate_cents)}`}</Text>
      </Plate>

      <Card title="Termo de Responsabilidade" style={{ gap: space(3) }}>
        <T v="small">
          Valor declarado do equipamento: {money(eq.declared_value_cents)} por unidade. Em caso de dano, você paga o percentual do dano
          sobre esse valor.
        </T>
        <View style={styles.term}>
          <Text style={styles.termText} selectable>
            {term.text}
          </Text>
        </View>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: accepted }}
          onPress={() => setAccepted((a) => !a)}
          style={styles.check}>
          <View style={[styles.box16, accepted && styles.box16On]}>
            {accepted ? (
              <Text aria-hidden style={styles.tick}>
                ✓
              </Text>
            ) : null}
          </View>
          <Text style={styles.checkText}>Li e aceito o Termo de Responsabilidade (versão {term.version}).</Text>
        </Pressable>
      </Card>

      <ErrorText error={error} />
      <Button label="Pré-reservar e ir para o pagamento" onPress={confirm} loading={busy} disabled={!accepted} />
      <T v="small">A máquina fica segura por 30 minutos. Se o pagamento não for feito nesse prazo, a pré-reserva expira.</T>
    </Screen>
  );
}

const styles = StyleSheet.create({
  plateLine: { fontFamily: fonts.medium, fontSize: 14, color: colors.sobreEscuro, fontVariant: ['tabular-nums'] },
  term: {
    maxHeight: 240,
    padding: space(4),
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.linha,
    backgroundColor: colors.areia,
    overflow: 'scroll',
  },
  termText: { fontFamily: fonts.regular, fontSize: 13, lineHeight: 19, color: colors.carvao },
  check: { flexDirection: 'row', alignItems: 'center', gap: space(3), minHeight: 44 },
  box16: {
    width: 26,
    height: 26,
    borderRadius: radius.sm,
    borderWidth: 2,
    borderColor: colors.terracota,
    alignItems: 'center',
    justifyContent: 'center',
  },
  box16On: { backgroundColor: colors.terracota },
  tick: { color: colors.branco, fontFamily: fonts.bold, fontSize: 15 },
  checkText: { flex: 1, fontFamily: fonts.medium, fontSize: 15, color: colors.carvao },
});
