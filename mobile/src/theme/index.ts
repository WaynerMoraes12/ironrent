import { Platform, TextStyle, ViewStyle } from 'react-native';

/**
 * Paleta do IronRent: vermelho de óxido de ferro sobre concreto, com um ocre de sinalização
 * usado só em detalhes (rebites das plaquetas, foco). Fotos de máquina vêm em fundo branco,
 * por isso cartões e campos são brancos e o fundo das telas é concreto.
 */
export const colors = {
  terracota: '#A3361F', // ferro: ações, marca (6,1:1 sobre branco)
  terracotaEscura: '#7C2413', // ferro pressionado / com o mouse em cima
  barro: '#2A110C', // barro queimado: faixas escuras, cabeçalho, títulos
  barroMedio: '#3D1C15', // superfícies sobre o barro
  cobre: '#E09A3A', // ocre de sinalização: foco, rebites, marcadores sobre escuro
  areia: '#EEEAE5', // concreto: fundo das telas
  concretoEscuro: '#E2DCD5', // faixas alternadas
  carvao: '#1C1411', // texto
  oliva: '#4F6B2E', // sucesso / disponível
  ambar: '#B7841C', // alerta / pendente
  // derivadas
  superficie: '#FFFFFF',
  linha: '#D8CFC8',
  linhaForte: '#BFB2A9',
  apagado: '#5F534D', // texto secundário (AA sobre concreto e branco)
  sobreEscuro: '#E9DDD6', // texto corrido sobre o barro
  sobreEscuroApagado: '#B9A69C',
  terracotaClara: '#F5E1DA',
  olivaClara: '#E2EAD5',
  ambarClara: '#F6EACB',
  erro: '#A12C1F',
  branco: '#FFFFFF',
} as const;

export const fonts = {
  regular: 'Archivo_400Regular',
  medium: 'Archivo_500Medium',
  semibold: 'Archivo_600SemiBold',
  bold: 'Archivo_700Bold',
  black: 'Archivo_800ExtraBold',
  /** Títulos grandes e números de preço: letra estreita de placa de obra. */
  display: 'BigShouldersDisplay_800ExtraBold',
  displayBlack: 'BigShouldersDisplay_900Black',
} as const;

/** Escala tipográfica (razão ~1,25). */
export const type: Record<'display' | 'title' | 'heading' | 'body' | 'small' | 'tiny', TextStyle> = {
  display: { fontFamily: fonts.displayBlack, fontSize: 40, lineHeight: 42, color: colors.barro },
  title: { fontFamily: fonts.bold, fontSize: 22, lineHeight: 28, letterSpacing: -0.3, color: colors.carvao },
  heading: { fontFamily: fonts.semibold, fontSize: 17, lineHeight: 22, color: colors.carvao },
  body: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 22, color: colors.carvao },
  small: { fontFamily: fonts.medium, fontSize: 13, lineHeight: 18, color: colors.apagado },
  tiny: { fontFamily: fonts.medium, fontSize: 11, lineHeight: 14, color: colors.apagado },
};

export const space = (n: number) => n * 4;

/** Controles quase retos; plaquetas de máquina ainda mais retas. */
export const radius = { sm: 3, md: 6, lg: 10 } as const;

/** Sombra curta e quente, só para o que flutua (busca, menus, cartão em destaque). */
export const lift: ViewStyle = {
  shadowColor: '#2A110C',
  shadowOpacity: 0.14,
  shadowRadius: 16,
  shadowOffset: { width: 0, height: 6 },
  elevation: 3,
};

export const focusRing = Platform.select({
  web: { outlineColor: colors.cobre, outlineWidth: 3, outlineStyle: 'solid' as const, outlineOffset: 2 },
  default: {},
});

/** Largura a partir da qual usamos layout de duas colunas (lista + detalhe). */
export const WIDE = 900;
