import { Platform, TextStyle } from 'react-native';

/** Paleta vermelho-terroso do Argila. */
export const colors = {
  terracota: '#9E3B2C', // primária: ações, marca
  argila: '#5C2018', // escura: títulos fortes, cabeçalho
  cobre: '#C8693F', // destaque: seleção, foco
  areia: '#F6EFE9', // fundo
  carvao: '#2A1A16', // texto
  oliva: '#5E7A3A', // sucesso / disponível
  ambar: '#C99A2E', // alerta / pendente
  // derivadas
  superficie: '#FFFBF8',
  linha: '#E4D3C8',
  apagado: '#6E5A52', // texto secundário (AA sobre areia)
  terracotaClara: '#F1DDD6',
  olivaClara: '#E3EAD6',
  ambarClara: '#F5EAD0',
  erro: '#A12C1F',
  branco: '#FFFFFF',
} as const;

export const fonts = {
  regular: 'Archivo_400Regular',
  medium: 'Archivo_500Medium',
  semibold: 'Archivo_600SemiBold',
  bold: 'Archivo_700Bold',
  black: 'Archivo_800ExtraBold',
} as const;

/** Escala tipográfica (razão ~1,25). */
export const type: Record<'display' | 'title' | 'heading' | 'body' | 'small' | 'tiny', TextStyle> = {
  display: { fontFamily: fonts.black, fontSize: 32, lineHeight: 36, letterSpacing: -0.6, color: colors.argila },
  title: { fontFamily: fonts.bold, fontSize: 22, lineHeight: 28, letterSpacing: -0.3, color: colors.carvao },
  heading: { fontFamily: fonts.semibold, fontSize: 17, lineHeight: 22, color: colors.carvao },
  body: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 22, color: colors.carvao },
  small: { fontFamily: fonts.medium, fontSize: 13, lineHeight: 18, color: colors.apagado },
  tiny: { fontFamily: fonts.medium, fontSize: 11, lineHeight: 14, color: colors.apagado },
};

export const space = (n: number) => n * 4;

export const radius = { sm: 4, md: 8, lg: 14 } as const;

export const focusRing = Platform.select({
  web: { outlineColor: colors.cobre, outlineWidth: 2, outlineStyle: 'solid' as const },
  default: {},
});

/** Largura a partir da qual usamos layout de duas colunas (lista + detalhe). */
export const WIDE = 900;
