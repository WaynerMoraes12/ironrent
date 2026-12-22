import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';

import { api, type DamageInput } from '@/api/client';
import type { Booking, PickedFile } from '@/api/types';
import { BackLink } from '@/components/BackLink';
import {
  Button,
  Card,
  Choice,
  ErrorText,
  Field,
  Loading,
  Notice,
  PageTitle,
  Plate,
  PlateValue,
  RequireAuth,
  Screen,
  T,
} from '@/components/ui';
import { dateRange, money, parseBR, parsePct, shortDate, toBR, today } from '@/lib/format';
import { checkReturnDate } from '@/lib/returns';
import { pickPhoto } from '@/lib/pick';
import { formatHours, hourExcess, parseHours } from '@/lib/rentalRules';
import { colors, fonts, radius, space } from '@/theme';

type UnitState = { damaged: 'nao' | 'sim'; pct: string; description: string; photo: PickedFile | null };

const emptyUnit = (): UnitState => ({ damaged: 'nao', pct: '', description: '', photo: null });

export default function ReturnScreen() {
  return (
    <RequireAuth why="Entre para registrar a devolução.">
      <Inner />
    </RequireAuth>
  );
}

function Inner() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [b, setB] = useState<Booking | null>(null);
  const [units, setUnits] = useState<UnitState[]>([]);
  const [when, setWhen] = useState(() => toBR(today()));
  const [meter, setMeter] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [registered, setRegistered] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .booking(Number(id))
      .then((bk) => {
        if (!alive) return;
        setB(bk);
        setUnits(Array.from({ length: bk.units }, emptyUnit));
      })
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [id]);

  if (!b)
    return error ? (
      <Screen>
        <ErrorText error={error} />
      </Screen>
    ) : (
      <Loading />
    );
  if (b.status !== 'EM_ANDAMENTO')
    return (
      <Screen>
        <Notice title="Esta locação não está em andamento">A devolução só pode ser registrada depois da retirada e uma única vez.</Notice>
        <Button label="Ver a locação" onPress={() => router.replace(`/booking/${b.id}`)} />
      </Screen>
    );

  const now = today();
  const returnedDate = parseBR(when) ?? now;
  const dateCheck = checkReturnDate(b, parseBR(when), now);

  const set = (i: number, patch: Partial<UnitState>) => setUnits((u) => u.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  const parsed = units.map((u) => (u.damaged === 'sim' ? parsePct(u.pct) : 0));
  const needsMeter = b.meter_start !== null;
  const meterEnd = parseHours(meter);
  const hoursCheck = needsMeter && meterEnd !== null ? hourExcess(b, meterEnd, returnedDate) : null;
  const invalid =
    parsed.some((p) => p === null) || dateCheck.error !== null || (needsMeter && (meterEnd === null || hoursCheck?.problem != null));
  const damageTotal = parsed.reduce<number>((sum, p) => sum + Math.round((b.declared_value_cents * (p ?? 0)) / 10000), 0);

  async function submit() {
    if (!b || invalid) return;
    setSaving(true);
    setError(null);
    const items: DamageInput[] = units
      .map((u, i) => ({ unit_index: i, pct_bps: parsed[i] ?? 0, description: u.description.trim() }))
      .filter((it) => it.pct_bps > 0);
    try {
      await api.registerReturn(b.id, items, returnedDate, needsMeter ? meterEnd : null);
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
      return;
    }
    setRegistered(true);
    const failed: string[] = [];
    for (const it of items) {
      const photo = units[it.unit_index].photo;
      if (!photo) continue;
      try {
        await api.uploadDamagePhoto(b.id, it.unit_index, photo);
      } catch (e) {
        failed.push(`unidade ${it.unit_index + 1} (${(e as Error).message})`);
      }
    }
    setSaving(false);
    if (failed.length) {
      setError(`A devolução foi registrada, mas estas fotos não foram enviadas: ${failed.join('; ')}.`);
      return;
    }
    router.replace(`/booking/${b.id}`);
  }

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Registrar devolução' }} />
      <BackLink href={`/booking/${b.id}`} label="Voltar para a locação" />
      <PageTitle
        title="Registrar devolução"
        subtitle={`${b.equipment_name}: ${dateRange(b.start_date, b.end_date)}, ${b.units} unidade(s), cliente ${b.customer_name}.`}
      />

      <Card>
        <Field
          label="Quando a máquina voltou?"
          value={when}
          onChangeText={setWhen}
          placeholder="DD/MM/AAAA"
          keyboardType="numbers-and-punctuation"
          error={when ? dateCheck.error : null}
          hint={`Data combinada: ${shortDate(b.end_date)}. Se registrar depois, use o dia em que ela realmente voltou.`}
        />
        {dateCheck.extraDays > 0 ? (
          <Notice tone="warn">
            {`${dateCheck.extraDays} dia(s) depois da data combinada: viram diárias extras para o cliente, que pode contestar em até 72 h. Seu repasse espera esse prazo.`}
          </Notice>
        ) : null}
        {needsMeter ? (
          <Field
            label="Horímetro na devolução"
            value={meter}
            onChangeText={setMeter}
            keyboardType="decimal-pad"
            placeholder="1.234,5"
            error={meter.trim() && meterEnd === null ? 'Use só números, como 1.234,5.' : (hoursCheck?.problem ?? null)}
            hint={`Na retirada: ${formatHours(b.meter_start!)}. Cada diária inclui ${b.hours_per_day} h.`}
          />
        ) : null}
        {hoursCheck && !hoursCheck.problem ? (
          hoursCheck.extra > 0 ? (
            <Notice tone="warn">
              {`${formatHours(hoursCheck.used)} usadas, ${formatHours(hoursCheck.extra)} além da franquia de ${formatHours(hoursCheck.allowance)}: ${money(hoursCheck.cents)} para o cliente, que pode contestar em até 72 h.`}
            </Notice>
          ) : (
            <Notice>{`${formatHours(hoursCheck.used)} usadas, dentro da franquia de ${formatHours(hoursCheck.allowance)}.`}</Notice>
          )
        ) : null}
        {dateCheck.unusedDays > 0 ? (
          <Notice>{`Devolução ${dateCheck.unusedDays} dia(s) antes do combinado: essas diárias são devolvidas ao cliente.`}</Notice>
        ) : null}
      </Card>

      <T v="body">
        Confira cada unidade. Se houver dano, informe o percentual: o cliente paga esse percentual sobre o valor declarado de{' '}
        {money(b.declared_value_cents)} por unidade, e pode aceitar ou contestar.
      </T>

      {units.map((u, i) => {
        const bps = parsed[i];
        return (
          <View key={i} style={[styles.unit, u.damaged === 'sim' && styles.unitDamaged]}>
            <Choice
              label={`Unidade ${i + 1}`}
              value={u.damaged}
              onChange={(v) => set(i, { damaged: v })}
              options={[
                { value: 'nao', label: 'Sem dano' },
                { value: 'sim', label: 'Com dano' },
              ]}
            />
            {u.damaged === 'sim' ? (
              <>
                <Field
                  label="Percentual do dano (%)"
                  value={u.pct}
                  onChangeText={(t) => set(i, { pct: t })}
                  keyboardType="decimal-pad"
                  placeholder="5"
                  error={u.pct && bps === null ? 'Use um número maior que 0 e até 100.' : null}
                  hint={bps ? `Valor: ${money(Math.round((b.declared_value_cents * bps) / 10000))}` : undefined}
                />
                <Field
                  label="O que aconteceu"
                  value={u.description}
                  onChangeText={(t) => set(i, { description: t })}
                  multiline
                  placeholder="Ex.: vidro lateral trincado, mangueira hidráulica rompida"
                />
                {u.photo ? (
                  <Image source={{ uri: u.photo.uri }} style={styles.photo} accessibilityLabel={`Foto do dano na unidade ${i + 1}`} />
                ) : null}
                <Button
                  label={u.photo ? 'Trocar foto' : 'Adicionar foto do dano'}
                  variant="secondary"
                  onPress={async () => {
                    const photo = await pickPhoto();
                    if (photo) set(i, { photo });
                  }}
                />
              </>
            ) : null}
          </View>
        );
      })}

      <Plate>
        <View style={styles.plateRow}>
          <PlateValue value={money(damageTotal)} label="Total de danos" />
          <PlateValue small value={dateCheck.error ? '—' : shortDate(returnedDate)} label="Devolvida em" />
        </View>
        <Text style={styles.plateNote}>
          {damageTotal === 0
            ? dateCheck.extraDays > 0
              ? 'Sem danos, a locação é concluída. Seu repasse fica disponível depois do prazo de 72 h para o cliente contestar as diárias extras.'
              : 'Sem danos, a locação é concluída e seu repasse fica disponível.'
            : 'O cliente recebe o laudo para aceitar ou contestar. Depois de enviado, o laudo e as fotos não podem ser alterados.'}
        </Text>
      </Plate>

      <ErrorText error={error} />
      {registered ? (
        <Button label="Ver a locação" onPress={() => router.replace(`/booking/${b.id}`)} />
      ) : (
        <Button
          label={damageTotal ? 'Registrar devolução com danos' : 'Registrar devolução sem danos'}
          onPress={submit}
          loading={saving}
          disabled={invalid}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  unit: {
    gap: space(3),
    padding: space(5),
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
    backgroundColor: colors.superficie,
  },
  unitDamaged: { borderColor: colors.ambar, borderLeftWidth: 5 },
  photo: { width: 220, height: 150, borderRadius: radius.md, backgroundColor: colors.linha },
  plateRow: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'flex-end', gap: space(5) },
  plateNote: { fontFamily: fonts.regular, fontSize: 14, lineHeight: 20, color: colors.sobreEscuro },
});
