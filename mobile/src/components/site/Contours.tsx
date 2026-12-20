/** Curvas de nível, como numa planta de terraplenagem: textura do topo das páginas do site. */
import { memo } from 'react';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import Svg, { Path } from 'react-native-svg';

/** Contorno fechado em volta de (cx, cy), com raio ondulado por três harmônicos fixos. */
function ring(cx: number, cy: number, r: number, seed: number) {
  const pts: string[] = [];
  const n = 72;
  for (let i = 0; i <= n; i++) {
    const a = (i / n) * Math.PI * 2;
    const k = 1 + 0.12 * Math.sin(3 * a + seed) + 0.07 * Math.sin(5 * a - seed * 1.7) + 0.04 * Math.cos(2 * a + seed * 0.6);
    const x = cx + r * k * Math.cos(a) * 1.35;
    const y = cy + r * k * Math.sin(a);
    pts.push(`${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`);
  }
  return pts.join(' ') + 'Z';
}

const PATHS = [
  ...Array.from({ length: 11 }, (_, i) => ring(640, 260, 34 + i * 30, 0.4 + i * 0.22)),
  ...Array.from({ length: 6 }, (_, i) => ring(170, 520, 30 + i * 32, 2.1 + i * 0.3)),
];

export const Contours = memo(function Contours({ color, style }: { color: string; style?: StyleProp<ViewStyle> }) {
  return (
    <View pointerEvents="none" style={[StyleSheet.absoluteFill, style]} aria-hidden accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Svg width="100%" height="100%" viewBox="0 0 900 600" preserveAspectRatio="xMidYMid slice">
        {PATHS.map((d, i) => (
          <Path key={i} d={d} stroke={color} strokeWidth={i % 5 === 0 ? 1.6 : 0.9} fill="none" />
        ))}
      </Svg>
    </View>
  );
});
