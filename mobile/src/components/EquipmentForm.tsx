import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { api, type EquipmentInput } from '@/api/client';
import type { City, Equipment } from '@/api/types';
import { Button, Card, ErrorText, Field, Notice, T } from '@/components/ui';
import { money, parseMoney } from '@/lib/format';
import { normalize } from '@/lib/text';
import { colors, fonts, radius, space } from '@/theme';

const CATEGORIES = [
  'Retroescavadeira',
  'Escavadeira',
  'Mini carregadeira',
  'Trator',
  'Rolo compactador',
  'Caminhão',
  'Betoneira',
  'Guindaste',
];

const centsToText = (cents?: number) => (cents ? (cents / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2 }) : '');

type Place = { city: string; lat: number; lon: number };

export function EquipmentForm({
  initial,
  submitLabel,
  onSubmit,
}: {
  initial?: Equipment;
  submitLabel: string;
  onSubmit: (data: EquipmentInput) => Promise<void>;
}) {
  const [name, setName] = useState(initial?.name ?? '');
  const [category, setCategory] = useState(initial?.category ?? '');
  const [description, setDescription] = useState(initial?.description ?? '');
  const [declared, setDeclared] = useState(centsToText(initial?.declared_value_cents));
  const [daily, setDaily] = useState(centsToText(initial?.daily_rate_cents));
  const [units, setUnits] = useState(String(initial?.units ?? 1));
  const [place, setPlace] = useState<Place | null>(initial ? { city: initial.city, lat: initial.lat, lon: initial.lon } : null);
  const [cities, setCities] = useState<City[]>([]);
  const [cityQuery, setCityQuery] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .cities()
      .then(setCities)
      .catch(() => setCities([]));
  }, []);

  const cityMatches = cityQuery.trim() ? cities.filter((c) => normalize(c.name).includes(normalize(cityQuery))).slice(0, 6) : [];

  const declaredCents = parseMoney(declared);
  const dailyPreview = parseMoney(daily);
  const reviewFieldsChanged =
    !!initial && ((declaredCents !== null && declaredCents !== initial.declared_value_cents) || category.trim() !== initial.category);

  async function submit() {
    const dailyCents = parseMoney(daily);
    const unitCount = Number(units);
    const next: Record<string, string> = {};
    if (name.trim().length < 2) next.name = 'Dê um nome com marca e modelo, por exemplo "Retroescavadeira CASE 580N".';
    if (category.trim().length < 2) next.category = 'Escolha ou escreva o tipo de máquina.';
    if (declaredCents === null) next.declared = 'Informe o valor do equipamento, como no documento. Ex.: 420.000,00';
    if (dailyCents === null) next.daily = 'Informe o valor da diária. Ex.: 1.350,00';
    if (!Number.isInteger(unitCount) || unitCount < 1 || unitCount > 100) next.units = 'Use um número inteiro de 1 a 100.';
    if (!place) next.city = 'Escolha a cidade onde a máquina fica.';
    setErrors(next);
    if (Object.keys(next).length || !place || declaredCents === null || dailyCents === null) return;

    setSaving(true);
    setError(null);
    try {
      await onSubmit({
        name: name.trim(),
        category: category.trim(),
        description: description.trim(),
        declared_value_cents: declaredCents,
        daily_rate_cents: dailyCents,
        units: unitCount,
        city: place.city,
        lat: place.lat,
        lon: place.lon,
      });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <View style={{ gap: space(4) }}>
      <Card title="A máquina">
        <Field label="Nome da máquina" value={name} onChangeText={setName} placeholder="Retroescavadeira CASE 580N" error={errors.name} />

        <View style={{ gap: space(2) }}>
          <Field label="Tipo" value={category} onChangeText={setCategory} placeholder="Retroescavadeira" error={errors.category} />
          <View style={styles.chips}>
            {CATEGORIES.map((c) => (
              <Pressable
                key={c}
                onPress={() => setCategory(c)}
                accessibilityRole="radio"
                accessibilityState={{ checked: category === c }}
                style={[styles.chip, category === c && styles.chipOn]}>
                <Text style={[styles.chipText, category === c && styles.chipTextOn]}>{c}</Text>
              </Pressable>
            ))}
          </View>
        </View>

        <Field
          label="Descrição"
          value={description}
          onChangeText={setDescription}
          multiline
          placeholder="Ano, horas de uso, cabine, implementos que acompanham…"
        />
      </Card>

      <Card title="Preço e unidades">
        <View style={styles.pair}>
          <Field
            style={styles.half}
            label="Valor do equipamento (R$)"
            value={declared}
            onChangeText={setDeclared}
            keyboardType="decimal-pad"
            placeholder="420.000,00"
            error={errors.declared}
            hint={`${declaredCents !== null ? `Entendido: ${money(declaredCents)}. ` : ''}O mesmo valor do documento. Ele define o porte, a taxa e o valor de um eventual dano.`}
          />
          <Field
            style={styles.half}
            label="Diária por unidade (R$)"
            value={daily}
            onChangeText={setDaily}
            keyboardType="decimal-pad"
            placeholder="1.350,00"
            error={errors.daily}
            hint={dailyPreview !== null ? `Entendido: ${money(dailyPreview)}.` : undefined}
          />
        </View>

        <Field
          label="Quantas unidades iguais você tem?"
          value={units}
          onChangeText={setUnits}
          keyboardType="number-pad"
          error={errors.units}
          hint="Cada unidade pode ser alugada separadamente."
        />
      </Card>

      <Card title="Onde ela fica">
        <View style={{ gap: space(2) }}>
          <Field
            label="Cidade onde a máquina fica"
            value={cityQuery}
            onChangeText={setCityQuery}
            placeholder={place ? place.city : 'Digite para procurar'}
            error={errors.city}
          />
          {cityMatches.length ? (
            <View style={styles.chips}>
              {cityMatches.map((c) => (
                <Pressable
                  key={`${c.name}-${c.uf}`}
                  accessibilityRole="button"
                  onPress={() => {
                    setPlace({ city: `${c.name}/${c.uf}`, lat: c.lat, lon: c.lon });
                    setCityQuery('');
                  }}
                  style={styles.chip}>
                  <Text style={styles.chipText}>
                    {c.name}/{c.uf}
                  </Text>
                </Pressable>
              ))}
            </View>
          ) : null}
          {place ? <T v="small">Selecionada: {place.city}</T> : null}
        </View>
      </Card>

      {reviewFieldsChanged ? (
        <Notice tone="warn" title="O anúncio volta para análise">
          Mudar o valor do equipamento ou o tipo exige nova verificação. Enquanto isso, a máquina sai da busca, e você vai gravar um vídeo
          novo com outro código.
        </Notice>
      ) : null}

      <ErrorText error={error} />
      <Button label={submitLabel} onPress={submit} loading={saving} />
    </View>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
  chip: {
    paddingHorizontal: space(3.5),
    minHeight: 40,
    justifyContent: 'center',
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.linhaForte,
    backgroundColor: colors.superficie,
  },
  chipOn: { borderColor: colors.barro, backgroundColor: colors.barro },
  chipText: { fontFamily: fonts.medium, fontSize: 14, color: colors.carvao },
  chipTextOn: { color: colors.branco, fontFamily: fonts.semibold },
  pair: { flexDirection: 'row', flexWrap: 'wrap', gap: space(4) },
  half: { flexGrow: 1, flexBasis: 240 },
});
