import { useRouter } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { useAuth } from '@/auth/AuthContext';
import { OWNER_STEPS } from '@/components/site/content';
import { Faq } from '@/components/site/Faq';
import { LeadForm } from '@/components/site/LeadForm';
import { Simulator } from '@/components/site/Simulator';
import { Band, H1, H2, P, SitePage } from '@/components/site/SitePage';
import { Button } from '@/components/ui';
import { colors, fonts, space } from '@/theme';

const NEEDS = [
  'Nome, tipo e descrição da máquina, com o valor dela (é a base do cálculo de dano).',
  'Diária, quantidade de unidades e as datas em que ela está livre.',
  'Um vídeo curto mostrando a máquina e um código que o IronRent gera para o anúncio.',
  'Um documento de posse (nota fiscal, contrato ou documento do bem). Só a moderação vê.',
  'Fotos: o site coloca fundo branco e corrige a luz, sem esconder marcas de uso.',
  'Uma chave Pix em Minha conta, para receber.',
];

export default function Anuncie() {
  const router = useRouter();
  const { user } = useAuth();
  const start = () => router.push(user ? '/owner/equipment/new' : '/register');
  return (
    <SitePage
      title="Anuncie sua máquina pesada para alugar"
      description="Ganhe com a máquina parada: anuncie retroescavadeira, escavadeira e outras máquinas sem mensalidade. O cliente paga no site e você recebe por Pix depois da devolução."
      path="/anuncie">
      <Band>
        <H1>Sua máquina parada pode estar rendendo.</H1>
        <P>
          Anuncie no IronRent sem mensalidade. Quem precisa de máquina perto da obra encontra a sua, paga no site, e você recebe por Pix depois da
          devolução.
        </P>
        <View style={styles.row}>
          <Button label="Cadastrar minha máquina" onPress={start} />
        </View>
      </Band>
      <Band tone="barro">
        <H2 light>Quanto você recebe</H2>
        <Simulator />
      </Band>
      <Band tone="superficie">
        <H2>Como funciona para o locador</H2>
        <View style={styles.grid}>
          {OWNER_STEPS.map((s, i) => (
            <View key={s.title} style={styles.step}>
              <Text style={styles.num}>{i + 1}</Text>
              <Text style={styles.title}>{s.title}</Text>
              <Text style={styles.text}>{s.text}</Text>
            </View>
          ))}
        </View>
        <H2>O que você precisa ter em mãos</H2>
        <View style={{ gap: space(2) }}>
          {NEEDS.map((n) => (
            <Text key={n} style={styles.item}>
              <Text style={{ color: colors.terracota }}>■ </Text>
              {n}
            </Text>
          ))}
        </View>
      </Band>
      <Band>
        <H2>Prefere que a gente ligue?</H2>
        <P>Deixe seu contato e ajudamos a cadastrar a primeira máquina.</P>
        <LeadForm kind="LOCADOR" source="anuncie" submitLabel="Quero anunciar" />
      </Band>
      <Band tone="superficie">
        <H2>Dúvidas de quem anuncia</H2>
        <Faq only="owner" />
      </Band>
    </SitePage>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3) },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: space(8) },
  step: { flexBasis: 260, flexGrow: 1, gap: space(2) },
  num: { fontFamily: fonts.black, fontSize: 44, lineHeight: 48, color: colors.terracota },
  title: { fontFamily: fonts.bold, fontSize: 18, lineHeight: 24, color: colors.carvao },
  text: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 23, color: colors.apagado },
  item: { fontFamily: fonts.regular, fontSize: 16, lineHeight: 25, color: colors.carvao, maxWidth: 760 },
});
