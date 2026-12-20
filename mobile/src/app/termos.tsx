import { useEffect, useState } from 'react';
import { Text } from 'react-native';

import { api } from '@/api/client';
import type { Term } from '@/api/types';
import { useSiteConfig } from '@/components/site/SiteConfig';
import { H2, P, PageHero, Prose, SitePage } from '@/components/site/SitePage';
import { colors, fonts } from '@/theme';

const SECTIONS: [string, string[]][] = [
  [
    'O que é o IronRent',
    [
      'O IronRent é uma plataforma que aproxima quem quer alugar máquinas pesadas (cliente) de quem as oferece (locador). O IronRent não é dono das máquinas: o contrato de locação é entre cliente e locador, e a plataforma intermedeia o pagamento e a resolução de divergências nos termos abaixo.',
    ],
  ],
  [
    'Conta',
    [
      'Para reservar ou anunciar é preciso ter uma conta com dados verdadeiros. Para pagar, informe seu CPF ou CNPJ; para receber valores, uma chave Pix em seu nome. Você é responsável por manter sua senha em segredo.',
    ],
  ],
  [
    'Anúncios',
    [
      'O locador declara que a máquina existe, que tem direito de alugá-la e que as informações do anúncio (descrição, valor, diária e agenda) são verdadeiras. O valor declarado deve ser comprovado por documento e é a base do cálculo de dano.',
      'Todo anúncio passa por moderação, com vídeo de prova e documento de posse, e pode ser recusado ou retirado se as informações não se confirmarem.',
      'As fotos podem receber fundo branco e correção de luz. O tratamento não remove marcas de uso, e a foto original fica disponível.',
    ],
  ],
  [
    'Pagamento e taxa',
    [
      'O cliente paga a locação no site, por Pix ou cartão, por meio de um processador de pagamentos. O IronRent não guarda dados de cartão.',
      'O valor fica retido até a devolução e o fim dos prazos de contestação. Então é liberado ao locador, descontada a taxa do IronRent, que depende do porte da máquina pelo seu valor declarado: 21% até R$ 150 mil, 18,5% até R$ 600 mil e 16% acima disso.',
      'O locador saca o saldo disponível por Pix, para a chave cadastrada.',
    ],
  ],
  [
    'Cancelamento',
    [
      'O cliente pode cancelar uma locação paga até a véspera do início e recebe o valor integral de volta.',
      'Se o locador cancelar uma locação paga, o cliente recebe o valor de volta e o locador paga uma multa de 10% do valor da locação, repassada ao cliente por Pix.',
      'Pré-reserva não paga no prazo vence sozinha, sem custo.',
    ],
  ],
  [
    'Devolução, cobranças e dano',
    [
      'Dias não usados por devolução antecipada são devolvidos ao cliente. Dias a mais são cobrados pela mesma diária.',
      'Cobranças lançadas pelo locador (diárias extras e não comparecimento) podem ser contestadas pelo cliente em até 72 horas; a moderação decide.',
      'O dano é registrado pelo locador na devolução, com foto e porcentagem por unidade, e calculado como porcentagem × valor declarado. O cliente aceita ou contesta, e a moderação decide o percentual final.',
    ],
  ],
  [
    'Responsabilidades',
    [
      'O cliente responde pelo uso correto e pela guarda da máquina entre a retirada e a devolução. O locador responde pelas condições da máquina entregue e pelas informações do anúncio.',
      'O IronRent pode suspender contas que descumpram estes termos ou que tentem fraudar a plataforma.',
    ],
  ],
  ['Alterações', ['Estes termos podem mudar. Locações já pagas seguem a versão aceita no momento da reserva.']],
];

export default function Termos() {
  const { company } = useSiteConfig();
  const [term, setTerm] = useState<Term | null>(null);
  useEffect(() => {
    api.terms().then(setTerm).catch(() => setTerm(null));
  }, []);
  return (
    <SitePage title="Termos de uso" description="As regras do IronRent para quem aluga e para quem anuncia máquinas pesadas." path="/termos">
      <PageHero title="Termos de uso" />
      <Prose>
        <P>
          Estes termos valem para o uso do site e do app IronRent{company.name ? `, operados por ${company.name}` : ''}
          {company.cnpj ? `, CNPJ ${company.cnpj}` : ''}.
        </P>
        {SECTIONS.map(([title, paragraphs]) => (
          <Section key={title} title={title} paragraphs={paragraphs} />
        ))}
        {term ? (
          <>
            <H2 small>Termo de responsabilidade do locatário</H2>
            <P>Aceito pelo cliente em cada reserva (versão {term.version}):</P>
            <Text style={{ fontFamily: fonts.regular, fontSize: 15, lineHeight: 23, color: colors.carvao }}>{term.text}</Text>
          </>
        ) : null}
      </Prose>
    </SitePage>
  );
}

function Section({ title, paragraphs }: { title: string; paragraphs: string[] }) {
  return (
    <>
      <H2 small>{title}</H2>
      {paragraphs.map((p) => (
        <P key={p}>{p}</P>
      ))}
    </>
  );
}
