# IronRent: do protótipo ao produto — design

Data: 19/12/2026. Autor do pedido: dono do projeto. Decisões dele marcadas como **(dono)**; o resto é decisão de quem constrói, marcada **(builder)**.

## Intenção

O dono quer o IronRent (ex-Argila) "o mais verdadeiro possível": um site de venda de verdade, com página inicial, páginas institucionais e operação real, pronto para receber clientes quando ele decidir vender. Hoje é um protótipo de portfólio: pagamento simulado, SQLite, arquivos em disco, sem página de apresentação.

**Sucesso:** um visitante chega pelo Google ou por um link, entende em segundos o que é, busca uma máquina ou deixa o contato; um locador entende quanto ganha e deixa o contato ou anuncia; o dono vê todos os contatos numa lista. Tudo hospedado na Vercel, com pagamento pelo Asaas em modo de teste, pronto para virar produção trocando chaves.

**Anti-objetivos:**
- Site que parece real mas engana: anúncios de demonstração num site público precisam estar marcados como demonstração enquanto o pagamento for de teste.
- Mexer na regra de negócio já decidida (margens, dano, contestação, multa).
- Guardar dado de cartão no nosso servidor.

## Decisões do dono

- Nome **IronRent** (o `.com.br` estava livre em 19/12/2026; registro de marca no INPI fica com o dono). **(dono)**
- Página inicial fala primeiro com **quem quer alugar** (busca no topo, como locadora de carro), com seção **forte** para quem tem máquina; **captar o máximo de contatos dos dois lados**. **(dono)**
- Páginas: como funciona, anuncie sua máquina, perguntas frequentes, contato, termos, privacidade, rodapé. **(dono)**
- **Gateway de pagamento real**, deixado pronto e testado em modo de teste. **(dono)** Escolhido: **Asaas**. **(builder)**
- **Hospedar na Vercel**, por enquanto. **(dono)**

## Abordagens consideradas

**Hospedagem da API**
1. *Runtime Python nativo da Vercel.* Simples, mas o ffmpeg e a compilação do motor C++ não são garantidos, e o recorte de fundo pesa. Descartada como principal.
2. *Runtime de contêiner da Vercel (beta, todos os planos)* com o `Dockerfile` que já existe: ffmpeg, motor C++ e recorte funcionam como hoje. **Escolhida (builder).** Risco: a documentação não mostra contêiner junto de site estático no mesmo projeto. Plano B: API no runtime Python nativo, sem recorte e com motor em Python.
3. *API fora da Vercel (Render, Railway).* Contraria o pedido do dono.

**Página inicial**
1. *Dentro do app Expo, com renderização estática por rota* (`web.output: "static"`): um só código, HTML por página para o Google. **Escolhida (builder).**
2. *Site separado em Next.js:* melhor SEO, mas uma segunda base de código fora da stack do dono.

**Pagamento**
1. *Asaas com cobrança e página de pagamento do Asaas (`invoiceUrl`)*, custódia na conta da plataforma e repasse por PIX. **Escolhida (builder).** O próprio Asaas recomenda transferência, e não split, quando o repasse depende de aprovação posterior.
2. *Split com subcontas:* exige conta Asaas de cada locador e não permite segurar o repasse.
3. *Checkout com expiração em minutos:* expira junto com a pré-reserva, mas os eventos de webhook do checkout não estão documentados com clareza. Fica para depois.

## Fatos levantados (19/12/2026, documentação oficial)

**Vercel**
- `services` no `vercel.json` (beta): cada serviço com `root`, `framework`/`installCommand`/`buildCommand`/`outputDirectory`. Contêiner: `"runtime": "container"`, `"entrypoint": "Dockerfile"`, escuta em `PORT`. Rotas por `rewrites`, primeiro `/api/(.*)` e depois `/(.*)`; o prefixo `/api` **chega** à API.
- Limites de função (o contêiner também): corpo da requisição até **4,5 MB**; Hobby 300 s e 2 GB; `/tmp` até 500 MB e não persistente. **SQLite não persiste.**
- Postgres: Neon pelo Marketplace (`vercel integration add neon`), que injeta `DATABASE_URL` (com pool) e `DATABASE_URL_UNPOOLED`. Plano grátis: 1 GB, dorme após 5 min.
- Blob: o armazenamento é **público ou privado** desde a criação (`vercel blob create-store <nome> --access private|public`). O SDK Python oficial (`vercel`) faz put/get/stream/head/list/delete e multipart. **Upload direto do navegador só pelo SDK JS** (`handleUpload` precisa de `BLOB_READ_WRITE_TOKEN`; autenticar em `onBeforeGenerateToken`). Hobby: 1 GB, 2.000 operações avançadas por mês.
- Agendamentos (Vercel Schedules, beta): no Hobby, a cada 15 min.

**Asaas** (`https://api-sandbox.asaas.com/v3` para teste, `https://api.asaas.com/v3` para produção; cabeçalho `access_token`, sem Bearer; exige `User-Agent`)
- Cliente: `POST /customers` com `name` e **`cpfCnpj` obrigatórios**. A API aceita duplicado, então buscar antes por `cpfCnpj` ou `externalReference`.
- Cobrança: `POST /payments` {customer, billingType `UNDEFINED`, value em reais, dueDate, externalReference, description, callback.successUrl} → `id`, `invoiceUrl`. `DELETE /payments/{id}` cancela uma cobrança pendente.
- Eventos: cartão `CONFIRMED` (pago, dinheiro depois); PIX `RECEIVED`. Tratar os dois como pago. Webhook com cabeçalho `asaas-access-token`; entrega "pelo menos uma vez", então deduplicar pelo `id` do evento.
- Estorno: `POST /payments/{id}/refund` {value?}; vários parciais, até o valor pago. Falha (400) sem saldo.
- Repasse: `POST /transfers` {value, operationType `PIX`, pixAddressKey, pixAddressKeyType CPF|CNPJ|EMAIL|PHONE|EVP, externalReference}. Eventos `TRANSFER_DONE`/`TRANSFER_FAILED`. Webhook de validação de saque (configurado no painel): responde `APPROVED`/`REFUSED`.
- Teste: `POST /sandbox/payment/{id}/confirm`; cartões de teste da documentação; chaves PIX de teste `cliente-a00001@pix.bcb.gov.br`.

## O que se constrói

### 1. Marca e vitrine (web)
- **Cabeçalho no web** (largura ≥ 900): logo IronRent, Buscar, Como funciona, Anuncie sua máquina, e Entrar ou Minha conta. Abas embaixo só no app e no celular.
- **Página inicial** (`/`, só no web):
  - topo com a promessa e a busca (máquina e cidade), que leva a `/buscar`;
  - atalhos por tipo de máquina;
  - como funciona em 3 passos;
  - por que é seguro (vídeo de prova, pagamento retido até a devolução, laudo de dano com contestação);
  - máquinas em destaque;
  - **bloco forte do locador** com simulador (diária × dias → quanto você recebe, pela faixa real) e formulário curto;
  - perguntas frequentes, chamada final e rodapé.
- **No app nativo**, o início continua sendo a busca.
- **Páginas:** `/como-funciona`, `/anuncie` (página do locador, com simulador e formulário), `/perguntas-frequentes`, `/contato`, `/termos`, `/privacidade`.
- **SEO:** título e descrição por página; Open Graph; `sitemap.xml` e `robots.txt`.
- **Botão de WhatsApp** quando `IRONRENT_WHATSAPP` estiver configurado.
- **Faixa de demonstração** enquanto `IRONRENT_DEMO=1`.
- **Dados da empresa** (razão social, CNPJ, e-mail do encarregado de dados) vêm da configuração. Sem eles, o rodapé mostra só a marca e o e-mail de contato. Nada é inventado.

### 2. Contatos (leads)
- **Modelo `Lead`:**
  - tipo: `ALERTA` (quer alugar e não achou), `LOCADOR` (quer anunciar) ou `CONTATO`;
  - dados: nome, e-mail, telefone, cidade, máquina, mensagem, origem (página);
  - consentimento com data e hora;
  - situação: `NOVO`, `EM_CONTATO`, `CONVERTIDO` ou `DESCARTADO`.
- **`POST /leads`:** público, limitado por IP, com campo-isca contra robôs e consentimento obrigatório.
- **Moderação:** aba "Contatos" com filtro, troca de situação e exportação em CSV.
- **Busca sem resultado** oferece "me avise quando aparecer".
- **Aviso automático:** quando uma máquina é aprovada, os `ALERTA` com nome parecido num raio de 300 km recebem e-mail uma única vez.

### 3. Conta e e-mail
- **Perfil:** telefone, CPF/CNPJ (com dígito verificador; obrigatório para pagar) e chave PIX com tipo (obrigatória para sacar e para receber multa). Fica na página "Minha conta".
- **Recuperação de senha:** link por e-mail, uso único, válido por 1 h.
- **Envio de e-mail:** pela interface `Mailer`, com um envio de console (desenvolvimento e testes) e um pelo Resend (`RESEND_API_KEY`). Uma falha de envio nunca derruba a ação.
- **E-mails essenciais:**
  - reserva paga (cliente e locador);
  - laudo de dano para o cliente;
  - decisão de disputa ou contestação;
  - contato novo (para a administração);
  - aviso de máquina disponível;
  - recuperação de senha.

### 4. Pagamento real (Asaas)
- **Interface nova do provedor** (o simulado continua igual por fora, para a demonstração e os testes):
  - `create_charge(booking, customer, amount, description, kind)` → `Charge{id, status, url}`; o simulado devolve já pago;
  - `cancel_charge(id)`;
  - `refund(id, amount)`;
  - `transfer(pix_key, key_type, amount, ref)` → `Transfer{id, status}`.
- **Pagar a pré-reserva:** cria a cobrança (`UNDEFINED`, vence hoje) e o app abre o `invoiceUrl`. A reserva fica "aguardando pagamento" até o webhook. Quando a pré-reserva expira, cancela a cobrança pendente. Pagamento que chega depois de expirar: confirma se a máquina ainda estiver livre, senão estorna na hora.
- **Cobranças posteriores** (diárias extras, dano): viram `ChargeRequest` (motivo, valor, cobrança, link, situação) com link para o cliente pagar. O repasse daquela locação espera elas serem pagas. O simulado paga na hora, então o comportamento atual se mantém.
- **Saque:** o locador pede o saque do saldo disponível; sai um PIX para a chave dele. A transferência é registrada (`Withdrawal`: valor, situação, motivo de falha). Se falhar, o valor volta ao saldo. A multa e outras compensações ao cliente também saem por PIX para a chave do cliente; sem chave, ficam pendentes e ele é avisado.
- **Webhook:** `POST /api/webhooks/asaas` confere o token em tempo constante, deduplica por id do evento e atualiza cobranças e transferências. `POST /api/webhooks/asaas/transfer-validation` aprova só as transferências que nós criamos.
- **Configuração:** `IRONRENT_PAYMENTS=simulated|asaas`, `ASAAS_API_KEY`, `ASAAS_ENV=sandbox|production`, `ASAAS_WEBHOOK_TOKEN`.

### 5. Infraestrutura de produção
- **Postgres** pela `DATABASE_URL` (psycopg 3). As migrações rodam na subida, sob uma trava consultiva do Postgres. O CI ganha um job da API contra Postgres.
- **Limites de tentativas no banco**, numa tabela com janela deslizante, para valer entre instâncias.
- **Travas:** trava consultiva do Postgres por locador; no SQLite, continua a trava de processo.
- **Armazenamento:** a interface `Storage` tem a versão em disco (atual) e a Vercel Blob.
  - Armazenamento público para fotos tratadas e vídeos sem metadados.
  - Armazenamento privado para documentos, originais com metadados e uploads recém-chegados.
  - Documentos são entregues em streaming pela API, com o link assinado que já existe.
- **Envios grandes no web:**
  - o app pede um token a um serviço Node pequeno (`uploads/`, `handleUpload`, valida nosso JWT, caminho `incoming/{user}/{uuid}`, tipo e tamanho por categoria);
  - envia direto ao Blob;
  - avisa a API com o caminho;
  - a API baixa, trata como hoje e apaga o arquivo recebido.
  - No disco local, o envio continua multipart.
- **Prefixo `/api`:** a API é montada sob `/api` quando `IRONRENT_API_PREFIX=/api`.
- **Tarefas periódicas:** `POST /api/tasks/tick`, protegido por segredo e chamado pelo agendamento a cada 15 min, expira pré-reservas, cancela cobranças, fecha prazos e tenta de novo repasses pendentes.

### 6. Vercel e entrega
- **`vercel.json` com três serviços:** `web` (export estático do Expo), `api` (contêiner) e `uploads` (Node). Inclui cabeçalhos de segurança.
- **A publicação precisa do dono:** `vercel login`, Neon e Blob pelo CLI, e as chaves do Asaas sandbox e do Resend em `vercel env`. A demonstração sobe com `IRONRENT_DEMO=1` e os dados de exemplo.
- **`eas.json`** e identificadores `com.ironrent.app` ficam prontos para gerar o app nas lojas, sem publicar.
- **README:** como publicar, variáveis de ambiente e o que é de teste.

## Fora do escopo
- Seguro.
- Verificação de identidade por terceiros.
- Cobrança judicial de dívida.
- Nota fiscal.
- Publicação nas lojas.
- Revisão jurídica dos textos (termos e privacidade são rascunhos realistas; o dono precisa passar por um advogado).

## Riscos
- **Contêiner com site estático no mesmo projeto não está documentado.** Plano B: API no runtime Python nativo.
- **Recorte de fundo pesado no contêiner:** a partida a frio fica mais lenta e a primeira foto demora.
- **Asaas em produção** pode exigir autorização por token em cada transferência, o que é resolvido pelo webhook de validação.
- **Cobrança posterior por link** depende de o cliente pagar. Sem caução, a dívida fica registrada e a administração resolve.
