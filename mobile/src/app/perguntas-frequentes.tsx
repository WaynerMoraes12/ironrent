import { Faq } from '@/components/site/Faq';
import { H1, P, Prose, SitePage } from '@/components/site/SitePage';

export default function PerguntasFrequentes() {
  return (
    <SitePage
      title="Perguntas frequentes"
      description="Como pagar, cancelar, devolver e contestar um dano no IronRent; quanto custa anunciar e quando o locador recebe."
      path="/perguntas-frequentes">
      <Prose>
        <H1>Perguntas frequentes</H1>
        <P>Não achou sua dúvida? Fale com a gente pela página de contato.</P>
        <Faq />
      </Prose>
    </SitePage>
  );
}
