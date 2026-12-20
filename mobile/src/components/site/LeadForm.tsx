/** Formulário curto de contato: alerta de máquina, locador interessado ou mensagem. */
import { Link } from 'expo-router';
import { useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { api } from '@/api/client';
import type { LeadKind } from '@/api/types';
import { Button, ErrorText, Field, Notice } from '@/components/ui';
import { normalizePhone } from '@/lib/br';
import { colors, focusRing, fonts, radius, space } from '@/theme';

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function LeadForm({
  kind,
  source,
  submitLabel,
  alert,
  dark,
}: {
  kind: LeadKind;
  /** página de origem (aparece na lista de contatos) */
  source: string;
  submitLabel: string;
  /** só no alerta: o que a pessoa buscou e onde */
  alert?: { machine: string; city: string; lat: number; lon: number };
  dark?: boolean;
}) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [city, setCity] = useState('');
  const [machine, setMachine] = useState('');
  const [message, setMessage] = useState('');
  const [consent, setConsent] = useState(false);
  const [website, setWebsite] = useState(''); // campo-isca: pessoa não vê
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  if (done) {
    return (
      <Notice tone="ok" title={kind === 'ALERTA' ? 'Falta confirmar o aviso' : 'Recebemos seu contato'}>
        {kind === 'ALERTA'
          ? 'Mandamos um e-mail para você confirmar. Depois disso, avisamos quando uma máquina parecida for anunciada perto.'
          : 'Respondemos por e-mail ou telefone, em horário comercial.'}
      </Notice>
    );
  }

  async function send() {
    setError(null);
    if (name.trim().length < 2) return setError('Diga seu nome.');
    if (!EMAIL.test(email.trim())) return setError('Confira o e-mail.');
    const phoneOk = phone.trim() ? normalizePhone(phone) : null;
    if (phone.trim() && !phoneOk) return setError('Confira o telefone, com DDD.');
    if (kind === 'CONTATO' && !message.trim()) return setError('Escreva sua mensagem.');
    if (!consent) return setError('Para enviar, autorize o contato.');
    setBusy(true);
    try {
      await api.sendLead({
        kind,
        source,
        name: name.trim(),
        email: email.trim(),
        phone: phoneOk,
        city: alert?.city ?? (city.trim() || null),
        lat: alert?.lat ?? null,
        lon: alert?.lon ?? null,
        machine: alert?.machine ?? (machine.trim() || null),
        message: message.trim(),
        consent,
        website,
      });
      setDone(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const labelStyle = dark ? { color: colors.areia } : undefined;
  return (
    <View style={styles.form}>
      <View style={styles.row}>
        <Field label="Nome" value={name} onChangeText={setName} autoComplete="name" style={styles.cell} labelStyle={labelStyle} />
        <Field
          label="E-mail"
          value={email}
          onChangeText={setEmail}
          autoComplete="email"
          keyboardType="email-address"
          autoCapitalize="none"
          style={styles.cell}
          labelStyle={labelStyle}
        />
      </View>
      <View style={styles.row}>
        <Field
          label={kind === 'LOCADOR' ? 'WhatsApp ou telefone' : 'Telefone (opcional)'}
          value={phone}
          onChangeText={setPhone}
          autoComplete="tel"
          keyboardType="phone-pad"
          placeholder="(11) 98765-4321"
          style={styles.cell}
          labelStyle={labelStyle}
        />
        {kind === 'LOCADOR' ? (
          <Field label="Cidade" value={city} onChangeText={setCity} placeholder="Campinas/SP" style={styles.cell} labelStyle={labelStyle} />
        ) : null}
      </View>
      {kind === 'LOCADOR' ? (
        <Field
          label="Que máquinas você tem?"
          value={machine}
          onChangeText={setMachine}
          placeholder="2 retroescavadeiras, 1 rolo compactador"
          labelStyle={labelStyle}
        />
      ) : null}
      {kind === 'CONTATO' ? <Field label="Mensagem" value={message} onChangeText={setMessage} multiline labelStyle={labelStyle} /> : null}
      {Platform.OS === 'web' ? (
        <View style={styles.trap} aria-hidden>
          <TextInput value={website} onChangeText={setWebsite} tabIndex={-1} autoComplete="off" accessibilityLabel="Não preencha" />
        </View>
      ) : null}
      <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: consent }}
        onPress={() => setConsent(!consent)}
        style={({ pressed, focused }: { pressed: boolean; focused?: boolean }) => [styles.consent, pressed && { opacity: 0.8 }, focused && focusRing]}>
        <View style={[styles.box, consent && styles.boxOn]}>{consent ? <Text style={styles.tick}>✓</Text> : null}</View>
        <Text style={[styles.consentText, dark && { color: '#EBDDD5' }]}>
          Autorizo o IronRent a falar comigo pelo e-mail e telefone informados sobre este pedido. Veja a{' '}
          <Link href="/privacidade" style={[styles.inlineLink, dark && { color: colors.areia }]}>
            política de privacidade
          </Link>
          .
        </Text>
      </Pressable>
      <ErrorText error={error} />
      <Button label={submitLabel} onPress={send} loading={busy} style={{ alignSelf: 'flex-start' }} />
    </View>
  );
}

const styles = StyleSheet.create({
  form: { gap: space(4) },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: space(4) },
  cell: { flexBasis: 240, flexGrow: 1, flexShrink: 1, minWidth: 0 },
  trap: { position: 'absolute', left: -10000, width: 1, height: 1, overflow: 'hidden' },
  consent: { flexDirection: 'row', gap: space(3), alignItems: 'flex-start', borderRadius: radius.sm },
  box: {
    width: 22,
    height: 22,
    marginTop: 1,
    borderRadius: radius.sm,
    borderWidth: 1.5,
    borderColor: colors.apagado,
    backgroundColor: colors.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  boxOn: { backgroundColor: colors.terracota, borderColor: colors.terracota },
  tick: { color: colors.branco, fontFamily: fonts.bold, fontSize: 14, lineHeight: 16 },
  consentText: { flex: 1, fontFamily: fonts.regular, fontSize: 14, lineHeight: 20, color: colors.carvao },
  inlineLink: { color: colors.terracota, textDecorationLine: 'underline' },
});
