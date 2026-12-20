import { useRouter } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { OWNER_STEPS, RENTER_STEPS } from '@/components/site/content';
import { H2, P, PageHero, Prose, SitePage } from '@/components/site/SitePage';
import { Button } from '@/components/ui';
import { colors, fonts, space } from '@/theme';

const RULES = [
  {
    title: 'Pré-reserva e pagamento',
    text: 'Ao escolher as datas, a máquina fica segura por 30 minutos para você pagar por Pix ou cartão. Sem pagamento nesse prazo, a pré-reserva vence e as datas voltam para a agenda.',
  },
  {
    title: 'O dinheiro fica retido',
    text: 'O valor pago fica com o IronRent até a devolução. Só então o locador recebe, já descontada a taxa da plataforma.',
  },
  {
    title: 'Cancelamento',
    text: 'Quem aluga pode cancelar até a véspera do início e recebe tudo de volta. Se o locador cancelar uma locação paga, você recebe o valor de volta e mais uma multa de 10%, paga pelo locador, por Pix.',
  },
  {
    title: 'Devolução antes ou depois',
    text: 'Dias não usados são devolvidos. Dias a mais são cobrados pela mesma diária, por um link de pagamento. Você tem 72 horas para contestar essa cobrança, e a moderação decide.',
  },
  {
    title: 'Dano',
    text: 'Na devolução, o locador registra o laudo: foto e porcentagem de dano por unidade, calculada sobre o valor declarado da máquina. Você aceita ou contesta. Numa contestação, a moderação analisa as fotos e decide.',
  },
  {
    title: 'Não comparecimento',
    text: 'Se você não retirar a máquina, o locador pode registrar o não comparecimento depois de 24 horas, e a primeira diária fica com ele. Você pode contestar em até 72 horas.',
  },
];

export default function ComoFunciona() {
  const router = useRouter();
  return (
    <SitePage
      title="Como funciona o aluguel de máquinas no IronRent"
      description="Pré-reserva, pagamento retido até a devolução, cancelamento, diárias extras e laudo de dano com contestação: as regras do IronRent para quem aluga e para quem anuncia."
      path="/como-funciona">
      <PageHero
        title="Como funciona"
        intro="O IronRent liga quem precisa de uma máquina pesada a quem tem uma parada. O pagamento passa pelo site, e as regras abaixo valem para todos."
      />
      <Prose>

        <H2>Para quem aluga</H2>
        <Steps items={RENTER_STEPS} />

        <View style={styles.gapTop} />
        <H2>As regras</H2>
        {RULES.map((r) => (
          <View key={r.title} style={styles.rule}>
            <Text style={styles.ruleTitle}>{r.title}</Text>
            <P>{r.text}</P>
          </View>
        ))}

        <View style={styles.gapTop} />
        <H2>Para quem anuncia</H2>
        <Steps items={OWNER_STEPS} />

        <View style={styles.cta}>
          <Button label="Buscar máquina" onPress={() => router.push('/buscar')} />
          <Button label="Anunciar minha máquina" variant="secondary" onPress={() => router.push('/anuncie')} />
        </View>
      </Prose>
    </SitePage>
  );
}

function Steps({ items }: { items: { title: string; text: string }[] }) {
  return (
    <View style={{ gap: space(4) }}>
      {items.map((s, i) => (
        <View key={s.title} style={styles.step}>
          <Text style={styles.num}>{i + 1}</Text>
          <View style={{ flex: 1, gap: space(1) }}>
            <Text style={styles.ruleTitle}>{s.title}</Text>
            <P>{s.text}</P>
          </View>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  rule: {
    gap: space(1.5),
    backgroundColor: colors.superficie,
    borderWidth: 1,
    borderColor: colors.linha,
    borderLeftWidth: 5,
    borderLeftColor: colors.terracota,
    borderRadius: 10,
    padding: space(5),
  },
  ruleTitle: { fontFamily: fonts.bold, fontSize: 18, lineHeight: 24, color: colors.carvao },
  step: { flexDirection: 'row', gap: space(5) },
  num: { fontFamily: fonts.displayBlack, fontSize: 52, lineHeight: 52, color: colors.terracota, width: 36 },
  gapTop: { height: space(8) },
  cta: { flexDirection: 'row', flexWrap: 'wrap', gap: space(3), marginTop: space(4) },
});
