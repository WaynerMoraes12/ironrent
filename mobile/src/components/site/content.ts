/** Textos do site, num lugar só (a página inicial e as páginas internas usam os mesmos). */

export const CATEGORIES = [
  'Retroescavadeira',
  'Escavadeira',
  'Mini carregadeira',
  'Rolo compactador',
  'Plataforma elevatória',
  'Manipulador telescópico',
  'Caminhão munck',
  'Trator',
];

export const RENTER_STEPS = [
  { title: 'Busque perto da obra', text: 'Digite a máquina e a cidade. A lista começa pela mais próxima e mostra a agenda de cada uma.' },
  { title: 'Pré-reserve e pague no site', text: 'Escolha as datas e as unidades. A máquina fica segura enquanto você paga por Pix ou cartão.' },
  { title: 'Use e devolva', text: 'O locador entrega, você usa e devolve. Ele registra a devolução e o pagamento dele só sai depois disso.' },
];

export const OWNER_STEPS = [
  { title: 'Anuncie com prova', text: 'Cadastre a máquina, o valor da diária e a agenda. Grave um vídeo curto mostrando um código que geramos e envie um documento de posse.' },
  { title: 'Receba pedidos pagos', text: 'O cliente paga no site antes de você entregar. A locação e as datas aparecem na sua área de locador.' },
  { title: 'Receba por Pix', text: 'Depois da devolução, o valor vai para o seu saldo e você saca por Pix na chave que cadastrou.' },
];

export const SAFETY = [
  {
    title: 'Toda máquina passa por moderação',
    text: 'O locador grava um vídeo com um código que muda a cada anúncio e envia um documento de posse. A equipe confere antes de o anúncio aparecer.',
  },
  {
    title: 'O pagamento fica retido até a devolução',
    text: 'O cliente paga no site. O locador só recebe depois que a máquina volta, descontada a taxa do IronRent.',
  },
  {
    title: 'Dano tem laudo e pode ser contestado',
    text: 'Se a máquina voltar com dano, o locador registra um laudo com foto por unidade. O cliente aceita ou contesta, e a moderação decide.',
  },
  {
    title: 'Fotos tratadas, sem disfarçar a máquina',
    text: 'As fotos ganham fundo branco e luz corrigida. Riscos, ferrugem e desgaste continuam lá, e a foto original fica disponível para comparar.',
  },
];

export const FAQ: { q: string; a: string; owner?: boolean }[] = [
  {
    q: 'Quanto custa usar o IronRent para alugar?',
    a: 'Para quem aluga, nada além da diária anunciada. O preço que aparece é o total que você paga.',
  },
  {
    q: 'Como o pagamento funciona?',
    a: 'Você pré-reserva as datas e paga no site por Pix ou cartão. O valor fica retido e só é repassado ao locador depois da devolução.',
  },
  {
    q: 'E se o locador cancelar?',
    a: 'Você recebe o valor de volta. Se ele cancelar uma locação já paga, ainda paga uma multa que vai para você por Pix.',
  },
  {
    q: 'O que acontece se a máquina voltar com dano?',
    a: 'O locador registra um laudo com fotos e a porcentagem de dano de cada unidade, calculada sobre o valor declarado da máquina. Você pode aceitar ou contestar; numa contestação, a moderação decide.',
  },
  {
    q: 'Posso devolver antes ou depois da data?',
    a: 'Sim. Dias não usados voltam para você. Dias a mais são cobrados pela mesma diária, e você pode contestar se não concordar.',
  },
  {
    q: 'Quanto o IronRent cobra do locador?',
    a: 'Uma taxa sobre cada locação, pelo porte da máquina: 21% para pequeno porte (até R$ 150 mil), 18,5% para médio (até R$ 600 mil) e 16% para grande. Não há mensalidade nem custo para anunciar.',
    owner: true,
  },
  {
    q: 'Quando o locador recebe?',
    a: 'Depois da devolução e do prazo de contestação, o valor fica disponível no saldo. O saque sai por Pix para a chave cadastrada em Minha conta.',
    owner: true,
  },
  {
    q: 'Por que pedem vídeo e documento da máquina?',
    a: 'Para o cliente ter certeza de que a máquina existe e é de quem anuncia. O vídeo e o documento só são vistos pela moderação.',
    owner: true,
  },
  {
    q: 'Atendem a minha cidade?',
    a: 'A busca mostra máquinas num raio de 300 km da cidade escolhida. Se ainda não houver nenhuma, deixe seu contato e avisamos quando aparecer.',
  },
];
