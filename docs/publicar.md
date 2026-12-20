# Publicar o IronRent na Vercel

Este guia põe o site no ar num endereço da Vercel, com banco, arquivos, e-mail e pagamento em modo de teste. Tudo roda na sua conta; nenhuma chave fica no repositório.

Um projeto da Vercel, três serviços (veja [vercel.json](../vercel.json)):

| Serviço | Pasta | O que faz | Endereço |
|---|---|---|---|
| `web` | `mobile/` | Site gerado no build (Expo, uma página HTML por rota) | `/` |
| `api` | raiz, com [backend/Dockerfile](../backend/Dockerfile) | API FastAPI em contêiner (motor C++, ffmpeg, recorte de fundo) | `/api/...` |
| `uploads` | `uploads/` | Gera o token para o navegador mandar vídeo, documento e foto direto ao Blob | `/uploads/api/token` |

Um agendamento chama `/api/tasks/tick` a cada 15 minutos. Ele expira pré-reservas não pagas e libera os prazos de contestação.

> **Beta.** Os serviços múltiplos e o contêiner estão em beta na Vercel. Se o contêiner não subir, veja [Plano B](#plano-b-api-sem-contêiner) no fim.

## 1. Preparar

```bash
npm i -g vercel
vercel login
cd caminho/do/repositório
vercel link          # cria (ou liga) o projeto; aceite a raiz do repositório
```

## 2. Banco de dados (Neon)

```bash
vercel integration add neon
```

A integração cria o banco e coloca `DATABASE_URL` no projeto. A API cria as tabelas sozinha na primeira subida.

No plano grátis o banco dorme depois de 5 minutos parado; a primeira consulta depois disso leva alguns segundos.

## 3. Arquivos (Vercel Blob)

São duas lojas: uma pública (fotos e vídeos dos anúncios) e uma privada (documentos de posse e arquivos recém-enviados).

```bash
vercel blob create-store ironrent-publico --access public
vercel blob create-store ironrent-privado --access private
```

No painel da Vercel, em **Storage**, abra cada loja e copie o token de leitura e escrita (começa com `vercel_blob_rw_`). Ele vai nas variáveis `IRONRENT_BLOB_PUBLIC_TOKEN` e `IRONRENT_BLOB_PRIVATE_TOKEN` do passo 5. Se a Vercel criar sozinha uma `BLOB_READ_WRITE_TOKEN`, ela não é usada.

## 4. Pagamento (Asaas, modo de teste)

1. Crie uma conta em [sandbox.asaas.com](https://sandbox.asaas.com). É o ambiente de teste: nada é cobrado de verdade.
2. Na área de integrações do painel, gere a chave de API. Ela vai em `ASAAS_API_KEY`.
3. Invente um token aleatório de 32 caracteres ou mais para `ASAAS_WEBHOOK_TOKEN` (por exemplo, `openssl rand -hex 32`).
4. Na área de webhooks do painel, crie um webhook de cobranças e transferências:
   - URL: `https://SEU-ENDEREÇO/api/webhooks/asaas`
   - Token de autenticação: o mesmo de `ASAAS_WEBHOOK_TOKEN`
5. Nos mecanismos de segurança do painel, ative a validação de saques (transferências) por webhook:
   - URL: `https://SEU-ENDEREÇO/api/webhooks/asaas/transfer-validation`
   - Mesmo token.

   Sem esse passo, os saques por Pix ficam parados esperando aprovação manual no painel do Asaas.

`SEU-ENDEREÇO` só existe depois do primeiro deploy (passo 6). Faça os passos 4 e 5 depois dele e rode `vercel deploy --prod` de novo.

## 5. Variáveis de ambiente

Adicione cada uma com `vercel env add NOME production` (o CLI pede o valor). Para o ambiente de prévia, repita com `preview`.

### Obrigatórias

| Variável | Valor |
|---|---|
| `IRONRENT_ENV` | `production` |
| `IRONRENT_SECRET` | 32+ caracteres aleatórios (`openssl rand -hex 32`). Assina os logins: se mudar, todo mundo sai. |
| `IRONRENT_CORS` | o endereço do site, ex.: `https://ironrent.vercel.app` (sem `*`) |
| `IRONRENT_PUBLIC_URL` | o mesmo endereço (vai nos links dos e-mails) |
| `IRONRENT_API_PREFIX` | `/api` |
| `IRONRENT_TRUSTED_PROXIES` | `*` (o contêiner só recebe tráfego pela Vercel; assim o limite de tentativas vê o IP de cada pessoa) |
| `CRON_SECRET` | 16+ caracteres aleatórios. A Vercel manda no agendamento; a API recusa o tick sem ele. |
| `DATABASE_URL` | já colocada pelo Neon (passo 2) |
| `IRONRENT_STORAGE` | `blob` |
| `IRONRENT_BLOB_PUBLIC_TOKEN` | token da loja pública (passo 3) |
| `IRONRENT_BLOB_PRIVATE_TOKEN` | token da loja privada (passo 3) |
| `EXPO_PUBLIC_API_URL` | `/api` (usada no build do site) |
| `EXPO_PUBLIC_SITE_URL` | o endereço do site (para o `sitemap.xml` e os links de compartilhamento) |

### Pagamento

| Variável | Valor |
|---|---|
| `IRONRENT_PAYMENTS` | `asaas` (sem ela, o pagamento é simulado) |
| `ASAAS_API_KEY` | chave do passo 4 |
| `ASAAS_ENV` | `sandbox` (troque para `production` só com a conta de produção aprovada) |
| `ASAAS_WEBHOOK_TOKEN` | token do passo 4 |

### E-mail (Resend)

Sem estas, os e-mails (confirmação de aviso, troca de senha, contatos novos) só aparecem no log.

| Variável | Valor |
|---|---|
| `RESEND_API_KEY` | chave da sua conta no [Resend](https://resend.com), com o domínio verificado |
| `IRONRENT_MAIL_FROM` | ex.: `IronRent <nao-responda@seudominio.com.br>` (domínio verificado no Resend) |
| `IRONRENT_ADMIN_EMAIL` | seu e-mail: recebe cada contato novo do site |

### Empresa e atendimento (rodapé, termos e privacidade)

| Variável | Valor |
|---|---|
| `IRONRENT_COMPANY_NAME` | razão social |
| `IRONRENT_COMPANY_CNPJ` | CNPJ |
| `IRONRENT_CONTACT_EMAIL` | e-mail de atendimento |
| `IRONRENT_DPO_EMAIL` | e-mail do encarregado de dados (LGPD) |
| `IRONRENT_WHATSAPP` | número com DDI e DDD, ex.: `5511987654321` (mostra o botão de WhatsApp) |

### Demonstração com máquinas de exemplo

Para o site abrir com anúncios, locações e contas de exemplo e a faixa "Demonstração" no topo:

| Variável | Valor |
|---|---|
| `IRONRENT_DEMO` | `1` |
| `IRONRENT_SEED_DEMO` | `1` (cria os dados de exemplo uma vez; nas subidas seguintes não faz nada) |
| `IRONRENT_DEMO_PASSWORD` | senha sua, 12+ caracteres. Vale para todas as contas de exemplo, inclusive `admin@ironrent.dev`, que vê os contatos recebidos pelo site. Sem ela, a API não sobe. |

Para tirar a demonstração, apague `IRONRENT_DEMO` e `IRONRENT_SEED_DEMO`. Os dados de exemplo continuam no banco até você apagá-los.

### Opcionais

| Variável | Valor |
|---|---|
| `IRONRENT_RECORTE` | `0` desliga a troca de fundo das fotos. O contêiner sobe mais rápido, e as fotos saem só com luz e cor ajustadas. |

## 6. Publicar

```bash
vercel deploy --prod
```

Confira:

- `https://SEU-ENDEREÇO/` abre a página inicial;
- `https://SEU-ENDEREÇO/api/health` responde;
- `https://SEU-ENDEREÇO/robots.txt` mostra a linha `Sitemap:`;
- entre como admin, abra **Moderação → Contatos do site** e mande um contato pela página inicial;
- crie uma locação com outra conta e pague pelo link do Asaas (cartão de teste do sandbox: veja a documentação do Asaas).

Depois, ligue seu domínio em **Settings → Domains** e atualize `IRONRENT_CORS`, `IRONRENT_PUBLIC_URL`, `EXPO_PUBLIC_SITE_URL` e as URLs dos webhooks do Asaas.

## Cuidados

- **Plano Hobby é só para uso pessoal.** Os termos da Vercel não permitem uso comercial no plano grátis. Para vender de verdade, passe o projeto para o plano Pro.
- **Primeiro acesso depois de um tempo parado é lento.** O contêiner desliga depois de 5 minutos sem visitas e leva alguns segundos para voltar; o recorte de fundo carrega o modelo em segundo plano (cerca de 1 minuto) antes da primeira foto tratada.
- **Limite de 4,5 MB por pedido à API.** Por isso o site manda os arquivos direto ao Blob. O app de celular ainda manda junto do formulário: antes de publicar nas lojas, ele precisa do mesmo envio direto (vídeos passam de 4,5 MB).
- **Textos legais.** Os termos de uso e a política de privacidade são um ponto de partida. Peça a um advogado para revisar antes de receber clientes de verdade.

## Plano B: API sem contêiner

Se o contêiner não subir (recurso em beta), a API roda no runtime Python da Vercel. Perde-se o recorte de fundo (as fotos saem só ajustadas) e o motor C++ (entra a versão em Python, com o mesmo resultado). Troque o serviço `api` no `vercel.json` por:

```json
"api": { "root": "backend/", "framework": "fastapi", "entrypoint": "app.main:app" }
```

e adicione `IRONRENT_RECORTE=0` e `IRONRENT_FORCE_PY_ENGINE=1`. O vídeo de comprovação depende do ffmpeg, que esse runtime não garante.

## App de celular (lojas)

O app usa os identificadores `com.ironrent.app` (Android e iOS) e os perfis de build de [mobile/eas.json](../mobile/eas.json).

```bash
npm i -g eas-cli
cd mobile
eas login
eas init
eas env:create --name EXPO_PUBLIC_API_URL --value https://SEU-ENDEREÇO/api --environment production
eas build --profile preview --platform android   # APK para testar no celular
eas build --profile production --platform all    # para as lojas
```

Publicar nas lojas pede conta de desenvolvedor no Google Play (taxa única) e na Apple (anual).
