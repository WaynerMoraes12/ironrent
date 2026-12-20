import { useSiteConfig } from '@/components/site/SiteConfig';
import { H2, P, PageHero, Prose, SitePage } from '@/components/site/SitePage';

export default function Privacidade() {
  const { company } = useSiteConfig();
  const who = company.name ?? 'IronRent';
  const contact = company.dpo_email ?? company.contact_email;
  return (
    <SitePage
      title="Política de privacidade"
      description="Quais dados o IronRent coleta, para quê, com quem compartilha e como você exerce seus direitos pela LGPD."
      path="/privacidade">
      <PageHero title="Política de privacidade" />
      <Prose>
        <P>
          Esta política explica como {who}
          {company.cnpj ? ` (CNPJ ${company.cnpj})` : ''} trata seus dados pessoais no site e no app IronRent, de acordo com a Lei Geral de Proteção de
          Dados (Lei 13.709/2018).
        </P>

        <H2 small>Dados que coletamos e para quê</H2>
        <P>Conta: nome, e-mail e senha (guardada só como código irreversível), para você entrar e acompanhar suas locações.</P>
        <P>Telefone, CPF ou CNPJ: para emitir a cobrança e identificar quem paga. Chave Pix: para enviar saques e valores a receber.</P>
        <P>
          Anúncios: dados da máquina, fotos, vídeo de prova e documento de posse. As fotos tratadas e o vídeo (sem localização nem dados do aparelho)
          aparecem no anúncio; o documento só é visto pela moderação.
        </P>
        <P>Locações: datas, valores, laudos de dano e mensagens de contestação, para cumprir o combinado e resolver divergências.</P>
        <P>
          Contatos deixados no site (nome, e-mail, telefone, cidade e o que você procura ou oferece): só com a sua autorização, para responder e, no
          caso do aviso de máquina, avisar quando surgir uma perto. O aviso só começa depois que você confirma pelo e-mail, e cada aviso traz um link
          para cancelar.
        </P>
        <P>Localização: usada na hora para ordenar a busca pela distância. Não guardamos o seu trajeto nem a sua posição.</P>

        <H2 small>Com quem compartilhamos</H2>
        <P>
          Com o processador de pagamentos (para cobrar e transferir), com o serviço de envio de e-mail e com os serviços de hospedagem e banco de dados
          que mantêm o site no ar. Com a outra parte da locação, só o necessário para ela acontecer (por exemplo, o nome do cliente para o locador).
          Não vendemos dados.
        </P>

        <H2 small>Cookies e armazenamento</H2>
        <P>Guardamos no seu navegador apenas o necessário para manter você conectado. Não usamos cookies de publicidade.</P>

        <H2 small>Por quanto tempo</H2>
        <P>
          Enquanto a conta existir e pelo tempo que a lei exigir para registros de pagamentos e locações. Contatos do site que não viram cliente são
          apagados quando você pede ou quando deixam de ser úteis.
        </P>

        <H2 small>Seus direitos</H2>
        <P>
          Você pode pedir acesso, correção, portabilidade ou exclusão dos seus dados e revogar autorizações a qualquer momento
          {contact ? `, escrevendo para ${contact}` : ', pela página de contato'}.
        </P>
      </Prose>
    </SitePage>
  );
}
