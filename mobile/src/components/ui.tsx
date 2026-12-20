import { useRouter } from 'expo-router';
import { useState, type ReactNode } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useAuth } from '@/auth/AuthContext';
import { useSiteConfig } from '@/components/site/SiteConfig';
import { colors, focusRing, fonts, lift, radius, space, type } from '@/theme';

/* ---------- Texto ---------- */

export function T({
  v = 'body',
  style,
  children,
  ...rest
}: { v?: keyof typeof type; style?: StyleProp<TextStyle>; children: ReactNode; numberOfLines?: number; selectable?: boolean }) {
  return (
    <Text style={[type[v], style]} {...rest}>
      {children}
    </Text>
  );
}

/* ---------- Tela ---------- */

export function Screen({
  children,
  scroll = true,
  maxWidth = 720,
  padded = true,
}: {
  children: ReactNode;
  scroll?: boolean;
  maxWidth?: number;
  padded?: boolean;
}) {
  const inner = <View style={[styles.inner, { maxWidth }, padded && styles.padded]}>{children}</View>;
  return (
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      {scroll ? (
        <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
          {inner}
        </ScrollView>
      ) : (
        inner
      )}
    </SafeAreaView>
  );
}

/* ---------- Botão ---------- */

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';

export function Button({
  label,
  onPress,
  variant = 'primary',
  loading = false,
  disabled = false,
  style,
  accessibilityHint,
}: {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  loading?: boolean;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
  accessibilityHint?: string;
}) {
  const off = disabled || loading;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: off, busy: loading }}
      accessibilityHint={accessibilityHint}
      onPress={off ? undefined : onPress}
      style={({ pressed, focused, hovered }: { pressed: boolean; focused?: boolean; hovered?: boolean }) => [
        styles.button,
        buttonStyles[variant],
        (hovered || pressed) && !off && buttonHover[variant],
        pressed && !off && styles.pressed,
        off && styles.disabled,
        focused && focusRing,
        style,
      ]}>
      {loading ? (
        <ActivityIndicator color={variant === 'primary' || variant === 'danger' ? colors.branco : colors.terracota} />
      ) : (
        <Text style={[styles.buttonText, buttonText[variant]]}>{label}</Text>
      )}
    </Pressable>
  );
}

/* ---------- Campo ---------- */

export function Field({
  label,
  error,
  hint,
  style,
  labelStyle,
  ...input
}: TextInputProps & { label: string; error?: string | null; hint?: string; style?: StyleProp<ViewStyle>; labelStyle?: StyleProp<TextStyle> }) {
  const [focused, setFocused] = useState(false);
  return (
    <View style={[styles.field, style]}>
      <Text style={[styles.label, labelStyle]}>{label}</Text>
      <TextInput
        placeholderTextColor="#998A82"
        style={[styles.input, focused && styles.inputFocused, !!error && styles.inputError, input.multiline && styles.multiline]}
        accessibilityLabel={label}
        {...input}
        onFocus={(e) => {
          setFocused(true);
          input.onFocus?.(e);
        }}
        onBlur={(e) => {
          setFocused(false);
          input.onBlur?.(e);
        }}
      />
      {error ? <Text style={styles.errorText}>{error}</Text> : hint ? <Text style={styles.hint}>{hint}</Text> : null}
    </View>
  );
}

/* ---------- Seletor de opções ---------- */

export function Choice<V extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: V; label: string }[];
  value: V | null;
  onChange: (v: V) => void;
  label?: string;
}) {
  return (
    <View style={styles.field}>
      {label ? <Text style={styles.label}>{label}</Text> : null}
      <View style={styles.choiceRow} accessibilityRole="radiogroup">
        {options.map((o) => {
          const active = o.value === value;
          return (
            <Pressable
              key={o.value}
              accessibilityRole="radio"
              accessibilityState={{ checked: active }}
              onPress={() => onChange(o.value)}
              style={[styles.choice, active && styles.choiceActive]}>
              <Text style={[styles.choiceText, active && styles.choiceTextActive]}>{o.label}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

/* ---------- Selo de status ---------- */

type Tone = 'neutral' | 'ok' | 'warn' | 'bad' | 'brand';
const toneColors: Record<Tone, [string, string]> = {
  neutral: [colors.linha, colors.carvao],
  ok: [colors.olivaClara, '#3F5426'],
  warn: [colors.ambarClara, '#6B4F0E'],
  bad: ['#F4D5CF', colors.erro],
  brand: [colors.terracotaClara, colors.barro],
};

export function Badge({ label, tone = 'neutral' }: { label: string; tone?: Tone }) {
  const [bg, fg] = toneColors[tone];
  return (
    <View style={[styles.badge, { backgroundColor: bg }]}>
      <Text style={[styles.badgeText, { color: fg }]}>{label}</Text>
    </View>
  );
}

/* ---------- Avisos ---------- */

export function Notice({ tone = 'neutral', title, children }: { tone?: Tone; title?: string; children?: ReactNode }) {
  const [bg, fg] = toneColors[tone];
  return (
    <View style={[styles.notice, { backgroundColor: bg, borderLeftColor: fg }]} accessibilityRole="alert">
      {title ? <Text style={[type.heading, { color: fg }]}>{title}</Text> : null}
      {typeof children === 'string' ? <Text style={[type.body, { color: fg }]}>{children}</Text> : children}
    </View>
  );
}

export function DemoBanner() {
  const { payments, test_payments } = useSiteConfig();
  if (!test_payments) return null;
  if (payments === 'asaas')
    return (
      <Notice tone="warn" title="Pagamento em modo de teste: nada é cobrado">
        A página de pagamento é a de testes do Asaas. Use os cartões e o Pix de teste indicados por ele.
      </Notice>
    );
  return (
    <Notice tone="warn" title="Ambiente de demonstração: nenhum valor é cobrado">
      Pix e cartão aqui são simulados. Use o cartão 4000 0000 0000 0002 para ver uma recusa.
    </Notice>
  );
}

export function ErrorText({ error }: { error: string | null }) {
  if (!error) return null;
  return <Notice tone="bad">{error}</Notice>;
}

export function Loading() {
  return (
    <View style={styles.center}>
      <ActivityIndicator color={colors.terracota} size="large" />
    </View>
  );
}

export function Empty({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return (
    <View style={styles.empty}>
      <View style={styles.emptyMark} />
      <Text style={styles.emptyTitle}>{title}</Text>
      {text ? <T v="body" style={{ textAlign: 'center', color: colors.apagado, maxWidth: 420 }}>{text}</T> : null}
      {action}
    </View>
  );
}

export function Divider() {
  return <View style={styles.divider} />;
}

/* ---------- Estrutura das telas ---------- */

/** Título da tela, na letra de placa de obra, com uma linha de apoio opcional. */
export function PageTitle({ title, subtitle, children }: { title: string; subtitle?: string; children?: ReactNode }) {
  return (
    <View style={styles.pageTitle}>
      <Text accessibilityRole="header" aria-level={1} style={styles.pageTitleText}>
        {title}
      </Text>
      {subtitle ? <Text style={styles.pageSubtitle}>{subtitle}</Text> : null}
      {children}
    </View>
  );
}

/** Bloco branco sobre o concreto: agrupa um assunto da tela. */
export function Card({ children, style, title, action }: { children: ReactNode; style?: StyleProp<ViewStyle>; title?: string; action?: ReactNode }) {
  return (
    <View style={[styles.card, style]}>
      {title || action ? (
        <View style={styles.cardHead}>
          {title ? (
            <Text accessibilityRole="header" aria-level={2} style={styles.cardTitle}>
              {title}
            </Text>
          ) : null}
          {action}
        </View>
      ) : null}
      {children}
    </View>
  );
}

/**
 * Plaqueta escura com rebites nos cantos, como a placa de identificação presa na máquina.
 * Usada onde o número importa: preço, saldo, dados da máquina.
 */
export function Plate({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[styles.plate, style]}>
      <View style={[styles.rivet, { top: 7, left: 7 }]} />
      <View style={[styles.rivet, { top: 7, right: 7 }]} />
      <View style={[styles.rivet, { bottom: 7, left: 7 }]} />
      <View style={[styles.rivet, { bottom: 7, right: 7 }]} />
      {children}
    </View>
  );
}

/** Valor grande dentro da plaqueta, com o rótulo embaixo. */
export function PlateValue({ value, label, small }: { value: string; label: string; small?: boolean }) {
  return (
    <View style={{ gap: 2 }}>
      <Text style={[styles.plateValue, small && { fontSize: 26, lineHeight: 28 }]}>{value}</Text>
      <Text style={styles.plateLabel}>{label}</Text>
    </View>
  );
}

/** Linha "rótulo .......... valor", usada em resumos de preço. */
export function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <View style={styles.row}>
      <Text style={[type.body, strong && { fontFamily: fonts.bold }]}>{label}</Text>
      <Text style={[type.body, { fontVariant: ['tabular-nums'] }, strong && { fontFamily: fonts.bold }]}>{value}</Text>
    </View>
  );
}

/** Mostra o conteúdo só para quem entrou; senão, convida a entrar. */
export function RequireAuth({ children, why }: { children: ReactNode; why: string }) {
  const { user, ready } = useAuth();
  const router = useRouter();
  if (!ready) return <Loading />;
  if (!user)
    return (
      <Screen>
        <Empty
          title="Entre na sua conta"
          text={why}
          action={<Button label="Entrar" onPress={() => router.push('/login')} style={{ alignSelf: 'stretch' }} />}
        />
      </Screen>
    );
  return <>{children}</>;
}

/** Quem está conectado, com a saída da conta. */
export function AccountBar() {
  const { user, signOut } = useAuth();
  if (!user) return null;
  return (
    <View style={styles.account}>
      <T v="small" style={{ flex: 1 }}>
        Conectado como {user.name} ({user.email})
      </T>
      <Button label="Sair" variant="ghost" onPress={signOut} />
    </View>
  );
}

const buttonStyles: Record<ButtonVariant, ViewStyle> = {
  primary: { backgroundColor: colors.terracota, borderColor: colors.terracota },
  secondary: { backgroundColor: colors.superficie, borderColor: colors.carvao },
  ghost: { backgroundColor: 'transparent', borderColor: 'transparent', paddingHorizontal: space(3) },
  danger: { backgroundColor: colors.erro, borderColor: colors.erro },
};
const buttonHover: Record<ButtonVariant, ViewStyle> = {
  primary: { backgroundColor: colors.terracotaEscura, borderColor: colors.terracotaEscura },
  secondary: { backgroundColor: colors.areia },
  ghost: { backgroundColor: colors.terracotaClara },
  danger: { backgroundColor: '#7F1F15', borderColor: '#7F1F15' },
};
const buttonText: Record<ButtonVariant, TextStyle> = {
  primary: { color: colors.branco },
  secondary: { color: colors.carvao },
  ghost: { color: colors.terracota },
  danger: { color: colors.branco },
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.areia },
  scroll: { flexGrow: 1 },
  inner: { width: '100%', alignSelf: 'center', flexGrow: 1, gap: space(4) },
  padded: { paddingHorizontal: space(5), paddingTop: space(6), paddingBottom: space(10) },
  button: {
    minHeight: 50,
    paddingHorizontal: space(6),
    borderRadius: radius.md,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonText: { fontFamily: fonts.bold, fontSize: 16, letterSpacing: 0.1 },
  pressed: { transform: [{ scale: 0.985 }] },
  disabled: { opacity: 0.45 },
  field: { gap: space(1.5) },
  label: { fontFamily: fonts.semibold, fontSize: 14, color: colors.carvao },
  hint: { fontFamily: fonts.regular, fontSize: 13, lineHeight: 18, color: colors.apagado },
  input: {
    minHeight: 50,
    borderWidth: 1.5,
    borderColor: colors.linhaForte,
    borderRadius: radius.md,
    backgroundColor: colors.superficie,
    paddingHorizontal: space(3.5),
    fontFamily: fonts.regular,
    fontSize: 16,
    color: colors.carvao,
  },
  inputFocused: { borderColor: colors.terracota, ...(focusRing ? { outlineWidth: 0 } : null) },
  multiline: { minHeight: 104, paddingTop: space(3), textAlignVertical: 'top' },
  inputError: { borderColor: colors.erro },
  errorText: { fontFamily: fonts.semibold, fontSize: 13, color: colors.erro },
  choiceRow: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
  choice: {
    paddingHorizontal: space(4),
    minHeight: 42,
    justifyContent: 'center',
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.linhaForte,
    backgroundColor: colors.superficie,
  },
  choiceActive: { borderColor: colors.barro, backgroundColor: colors.barro },
  choiceText: { fontFamily: fonts.medium, fontSize: 14, color: colors.carvao },
  choiceTextActive: { color: colors.branco, fontFamily: fonts.semibold },
  badge: { alignSelf: 'flex-start', paddingHorizontal: space(2), paddingVertical: 3, borderRadius: radius.sm },
  badgeText: { fontFamily: fonts.semibold, fontSize: 12 },
  notice: { padding: space(4), borderRadius: radius.md, borderLeftWidth: 4, gap: space(1) },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: space(8) },
  empty: { alignItems: 'center', gap: space(2.5), paddingVertical: space(12), paddingHorizontal: space(4) },
  emptyMark: { width: 40, height: 6, backgroundColor: colors.terracota, borderRadius: 1, marginBottom: space(2) },
  emptyTitle: { fontFamily: fonts.display, fontSize: 28, lineHeight: 30, color: colors.barro, textAlign: 'center' },
  divider: { height: 1, backgroundColor: colors.linha },
  row: { flexDirection: 'row', justifyContent: 'space-between', gap: space(3) },
  account: { flexDirection: 'row', alignItems: 'center', gap: space(3), marginTop: 'auto', paddingTop: space(4), borderTopWidth: 1, borderTopColor: colors.linha },
  pageTitle: { gap: space(1.5), paddingBottom: space(2) },
  pageTitleText: { fontFamily: fonts.displayBlack, fontSize: 44, lineHeight: 46, color: colors.barro },
  pageSubtitle: { fontFamily: fonts.regular, fontSize: 16, lineHeight: 24, color: colors.apagado, maxWidth: 560 },
  card: {
    backgroundColor: colors.superficie,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.linha,
    padding: space(5),
    gap: space(4),
  },
  cardHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: space(3) },
  cardTitle: { fontFamily: fonts.bold, fontSize: 19, lineHeight: 24, letterSpacing: -0.2, color: colors.carvao, flexShrink: 1 },
  plate: {
    backgroundColor: colors.barro,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: '#5A2C21',
    paddingVertical: space(5),
    paddingHorizontal: space(6),
    gap: space(3),
    ...lift,
  },
  rivet: { position: 'absolute', width: 6, height: 6, borderRadius: 3, backgroundColor: colors.cobre, opacity: 0.85 },
  plateValue: { fontFamily: fonts.displayBlack, fontSize: 38, lineHeight: 40, color: colors.branco, fontVariant: ['tabular-nums'] },
  plateLabel: { fontFamily: fonts.medium, fontSize: 13, lineHeight: 18, color: colors.sobreEscuroApagado },
});
