import { Faq } from '@/components/site/Faq';
import { PageHero, Prose, SitePage } from '@/components/site/SitePage';

export default function PerguntasFrequentes() {
  return (
    <SitePage
      title="Perguntas frequentes"
      description="Como pagar, cancelar, devolver e contestar um dano no IronRent; quanto custa anunciar e quando o locador recebe."
      path="/perguntas-frequentes">
      <PageHero title="Perguntas frequentes" intro="Não achou sua dúvida? Fale com a gente pela página de contato." />
      <Prose>
        <Faq />
      </Prose>
    </SitePage>
  );
}
