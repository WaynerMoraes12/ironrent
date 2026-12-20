import { Linking } from 'react-native';

import { LeadForm } from '@/components/site/LeadForm';
import { useSiteConfig } from '@/components/site/SiteConfig';
import { PageHero, P, Prose, SitePage } from '@/components/site/SitePage';
import { Button } from '@/components/ui';

export default function Contato() {
  const { whatsapp, company } = useSiteConfig();
  return (
    <SitePage title="Contato" description="Fale com o IronRent: dúvidas sobre aluguel de máquinas, anúncios, pagamentos e parcerias." path="/contato">
      <PageHero title="Fale com a gente" intro="Escreva sua dúvida, sugestão ou pedido de parceria. Respondemos por e-mail ou telefone em horário comercial." />
      <Prose>
        {company.contact_email ? <P>Se preferir, escreva para {company.contact_email}.</P> : null}
        {whatsapp ? (
          <Button label="Conversar pelo WhatsApp" variant="secondary" onPress={() => Linking.openURL(`https://wa.me/${whatsapp}`)} style={{ alignSelf: 'flex-start' }} />
        ) : null}
        <LeadForm kind="CONTATO" source="contato" submitLabel="Enviar mensagem" />
      </Prose>
    </SitePage>
  );
}
