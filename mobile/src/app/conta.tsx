import { useRouter } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Balance, Payout, User } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { Seo } from '@/components/site/SitePage';
import {
  Badge,
  Button,
  Card,
  Choice,
  ErrorText,
  Field,
  Notice,
  PageTitle,
  Plate,
  PlateValue,
  RequireAuth,
  Screen,
  T,
} from '@/components/ui';
import { formatCpfCnpj, normalizePhone, normalizePix, PIX_KINDS, validCpfCnpj, type PixKind } from '@/lib/br';
import { money, parseMoney, toBR } from '@/lib/format';
import { idempotencyKey } from '@/lib/period';
import { colors, fonts, radius, space } from '@/theme';

const PAYOUT_LABEL: Record<Payout['status'], [string, 'ok' | 'warn' | 'bad' | 'neutral']> = {
  CONCLUIDO: ['Concluído', 'ok'],
  PENDENTE: ['Em andamento', 'warn'],
  AGUARDANDO_CHAVE: ['Esperando sua chave Pix', 'warn'],
  FILA: ['Em andamento', 'warn'],
  FALHOU: ['Não concluído', 'bad'],
};

export default function Conta() {
  return (
    <>
      <Seo title="Minha conta" path="/conta" noindex />
      <RequireAuth why="Entre para ver seus dados, sua chave Pix e seu saldo.">
        <ContaInner />
      </RequireAuth>
    </>
  );
}

function ContaInner() {
  const { user, signOut } = useAuth();
  const router = useRouter();
  return (
    <Screen maxWidth={640}>
      <PageTitle title="Minha conta" subtitle={user!.email} />
      <ProfileForm user={user!} />
      <Money />
      <Button
        label="Sair da conta"
        variant="ghost"
        onPress={async () => {
          await signOut();
          router.replace('/');
        }}
        style={{ alignSelf: 'flex-start' }}
      />
    </Screen>
  );
}

function ProfileForm({ user }: { user: User }) {
  const { replaceUser } = useAuth();
  const [name, setName] = useState(user.name);
  const [phone, setPhone] = useState(user.phone ?? '');
  const [doc, setDoc] = useState(formatCpfCnpj(user.cpf_cnpj ?? ''));
  const [pixKind, setPixKind] = useState<PixKind>(user.pix_key_type ?? 'CPF');
  const [pix, setPix] = useState(user.pix_key ?? '');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const pixCheck = pix.trim() ? normalizePix(pix, pixKind) : null;
  const pixKey = pixCheck && !pixCheck.error ? pixCheck.key : null;
  const pixChanged = pix.trim() ? !pixCheck?.error && (pixKey !== user.pix_key || pixKind !== user.pix_key_type) : user.pix_key != null;

  async function save() {
    setError(null);
    setSaved(false);
    if (name.trim().length < 2) return setError('Diga seu nome.');
    const phoneNorm = phone.trim() ? normalizePhone(phone) : null;
    if (phone.trim() && !phoneNorm) return setError('Confira o telefone, com DDD.');
    if (doc.trim() && !validCpfCnpj(doc)) return setError('CPF ou CNPJ inválido. Confira os números.');
    if (pixCheck?.error) return setError(`Chave Pix: ${pixCheck.error}`);
    if (pixChanged && !password) return setError('Digite sua senha atual para trocar a chave Pix.');
    setBusy(true);
    try {
      const u = await api.updateProfile({
        name: name.trim(),
        phone: phoneNorm,
        cpf_cnpj: doc.trim() ? doc : null,
        ...(pixChanged ? { pix_key: pixKey, pix_key_type: pixKey ? pixKind : null, current_password: password } : {}),
      });
      replaceUser(u);
      setPassword('');
      setSaved(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Seus dados">
      <Field label="Nome" value={name} onChangeText={setName} autoComplete="name" />
      <Field
        label="Telefone"
        value={phone}
        onChangeText={setPhone}
        keyboardType="phone-pad"
        placeholder="(11) 98765-4321"
        autoComplete="tel"
      />
      <Field
        label="CPF ou CNPJ"
        value={doc}
        onChangeText={(t) => setDoc(formatCpfCnpj(t))}
        keyboardType="number-pad"
        hint="Obrigatório para pagar uma locação."
      />
      <Choice label="Tipo da chave Pix" value={pixKind} onChange={setPixKind} options={PIX_KINDS} />
      <Field
        label="Chave Pix"
        value={pix}
        onChangeText={setPix}
        autoCapitalize="none"
        hint="Para receber saques e valores a devolver. Use uma chave em seu nome."
      />
      {pixChanged ? (
        <Field
          label="Sua senha atual"
          value={password}
          onChangeText={setPassword}
          secureTextEntry
          autoComplete="current-password"
          hint="Pedimos a senha para trocar a chave Pix, que decide para onde vai o seu dinheiro. Avisamos por e-mail."
        />
      ) : null}
      <ErrorText error={error} />
      {saved ? <Notice tone="ok">Dados salvos.</Notice> : null}
      <Button label="Salvar dados" onPress={save} loading={busy} style={{ alignSelf: 'flex-start' }} />
    </Card>
  );
}

function Money() {
  const { user } = useAuth();
  const [balance, setBalance] = useState<Balance | null>(null);
  const [payouts, setPayouts] = useState<Payout[]>([]);
  const [amount, setAmount] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .balance()
      .then(setBalance)
      .catch(() => setBalance(null));
    api
      .withdrawals()
      .then(setPayouts)
      .catch(() => setPayouts([]));
  }, []);
  useEffect(load, [load]);

  // Uma chave por pedido de saque: se a rede cair e o locador tocar de novo, o PIX não sai duas vezes.
  const keys = useRef<Record<number, string>>({});

  async function withdraw() {
    setError(null);
    const cents = parseMoney(amount);
    if (!cents) return setError('Digite o valor do saque.');
    setBusy(true);
    try {
      await api.withdraw(cents, (keys.current[cents] ??= idempotencyKey()));
      delete keys.current[cents];
      setAmount('');
      load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const available = balance?.available_cents ?? 0;
  return (
    <Card title="Saldo e saques">
      {balance ? (
        <Plate style={styles.plate}>
          <PlateValue value={money(available)} label="Disponível para saque" />
          <PlateValue small value={money(balance.pending_cents)} label="A liberar (locações em andamento ou em prazo de contestação)" />
        </Plate>
      ) : null}
      {available > 0 ? (
        user?.pix_key ? (
          <View style={styles.withdraw}>
            <Field
              label="Valor do saque (R$)"
              value={amount}
              onChangeText={setAmount}
              keyboardType="decimal-pad"
              style={{ flexBasis: 200, flexGrow: 1 }}
            />
            <Button label="Sacar por Pix" onPress={withdraw} loading={busy} />
            <Button label="Tudo" variant="ghost" onPress={() => setAmount((available / 100).toFixed(2).replace('.', ','))} />
          </View>
        ) : (
          <Notice tone="warn">Cadastre sua chave Pix acima para sacar.</Notice>
        )
      ) : null}
      <ErrorText error={error} />
      {payouts.length ? (
        <View style={{ gap: space(2.5) }}>
          <Text style={styles.subhead}>Transferências</Text>
          {payouts.map((p) => {
            const [label, tone] = PAYOUT_LABEL[p.status];
            return (
              <View key={p.id} style={styles.payout}>
                <View style={{ flex: 1, gap: 2 }}>
                  <T v="body">
                    {p.kind === 'SAQUE' ? 'Saque' : 'Multa por cancelamento do locador'} de {money(p.amount_cents)}
                  </T>
                  <T v="small">
                    {toBR(p.created_at)}
                    {p.pix_key ? `, para ${p.pix_key}` : ''}
                    {p.fail_reason ? `. ${p.fail_reason}` : ''}
                  </T>
                </View>
                <Badge label={label} tone={tone} />
              </View>
            );
          })}
        </View>
      ) : (
        <T v="small">Nenhuma transferência ainda.</T>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  plate: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'flex-end',
    rowGap: space(4),
    columnGap: space(8),
  },
  withdraw: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', gap: space(3) },
  subhead: { fontFamily: fonts.bold, fontSize: 16, color: colors.carvao },
  payout: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space(3),
    padding: space(3.5),
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.linha,
    backgroundColor: colors.areia,
  },
});
