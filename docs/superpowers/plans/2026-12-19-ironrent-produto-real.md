# IronRent produto real: plano de implementação

> **Para quem executa:** use superpowers:executing-plans (inline, revisor no fim). Cada passo segue TDD: teste vermelho, código, teste verde.

**Objetivo:** levar o IronRent de protótipo a produto publicável na Vercel, com vitrine, captação de contatos, conta, e-mail, pagamento Asaas e infraestrutura de produção.

**Arquitetura:** FastAPI + motor C++ (contêiner) + Expo web (estático) + serviço Node de upload, num projeto Vercel com `services`; Postgres (Neon) e Vercel Blob em produção; SQLite e disco em desenvolvimento e testes.

**Spec:** [docs/superpowers/specs/2026-12-19-ironrent-produto-real-design.md](../specs/2026-12-19-ironrent-produto-real-design.md)

## Restrições globais
- Dinheiro em centavos inteiros; percentual em pontos-base. Ledger soma zero por locação.
- O provedor simulado continua pagando na hora, então os 225 testes atuais seguem verdes sem mudança de expectativa (exceto onde a regra nova muda de propósito, com regra registrada).
- Nada de dado de cartão no servidor.
- Textos para o usuário em português do Brasil, voz ativa, sem jargão.
- Toda mudança de esquema com migração Alembic (`backend/app/migrations/versions/0006+`).
- Segredos só por variável de ambiente; nada de segredo no repositório.
- Backend: `../.venv/Scripts/python -m pytest -q` (motor C++) e com `IRONRENT_FORCE_PY_ENGINE=1`. App: `npx tsc --noEmit`, `npx expo lint`, `npm test`.

## Foco de revisão
1. Webhook repetido ou fora de ordem (o mesmo evento duas vezes; `RECEIVED` antes de `CONFIRMED`) não pode pagar duas vezes nem regredir estado.
2. Pagamento que chega depois de a pré-reserva expirar: confirmar se ainda houver vaga, senão estornar.
3. Saque concorrente (dois pedidos ao mesmo tempo) não pode sacar mais que o saldo.
4. `POST /leads` aberto: robô, consentimento ausente, campos enormes, CSV com fórmula (`=cmd`) precisa sair escapado.
5. Caminho de upload vindo do cliente (`incoming/...`) não pode apontar para arquivo de outro usuário.

---

### Tarefa 1: Conta, e-mail e recuperação de senha
- **Arquivos:** `app/mail.py`, `app/api/account.py`, `app/services/account.py`, `app/br.py` (CPF/CNPJ/PIX), migração 0006, `tests/test_account.py`, `tests/test_br.py`.
- **Produz:**
  - `Mailer.send(to, subject, text)`, com `ConsoleMailer` (guarda `outbox` para os testes) e `ResendMailer`;
  - `get_mailer()`;
  - `User.phone`, `User.cpf_cnpj`, `User.pix_key`, `User.pix_key_type`;
  - `GET/PATCH /me`;
  - `POST /auth/forgot` (sempre 204) e `POST /auth/reset {token, password}`;
  - `valid_cpf`, `valid_cnpj`, `normalize_pix(key, type)`.
- **Testes:**
  - CPF e CNPJ válidos e inválidos;
  - chave PIX por tipo;
  - PATCH de CPF inválido → 422;
  - forgot de e-mail desconhecido → 204 sem e-mail;
  - reset com token usado ou expirado → 400;
  - reset troca a senha;
  - token guardado como hash.

### Tarefa 2: Contatos (leads)
- **Arquivos:** `app/models.py` (`Lead`), `app/api/leads.py`, `app/services/leads.py`, migração 0007, `tests/test_leads.py`.
- **Produz:**
  - `POST /leads` (kind ALERTA|LOCADOR|CONTATO, consent obrigatório, honeypot `website`, limite por IP);
  - `GET /admin/leads?kind&status`, `PATCH /admin/leads/{id}`, `GET /admin/leads.csv`;
  - `notify_alerts(db, equipment)` chamado na aprovação;
  - e-mail à administração a cada contato.
- **Testes:**
  - sem consentimento → 422;
  - honeypot preenchido → 201 sem gravar;
  - CSV escapa `=`, `+`, `-` e `@`;
  - alerta casa por nome normalizado e raio, e avisa uma vez só;
  - não-admin → 403.

### Tarefa 3: Pagamento real (Asaas) e saque
- **Arquivos:** `app/payments/provider.py`, `simulated.py` e `asaas.py`; `app/services/booking.py`, `ledger.py` e `payouts.py`; `app/api/webhooks.py`; migração 0008; `tests/test_asaas.py` (com `httpx.MockTransport`), `tests/test_async_payments.py` e `tests/test_withdrawals.py`.
- **Produz:**
  - provedor: `create_charge(...) -> Charge{id,status,url}`, `cancel_charge(id)`, `refund(id, amount)` e `transfer(key, key_type, amount, ref) -> Transfer`;
  - modelos `ChargeRequest`, `Withdrawal` e `WebhookEvent`;
  - `Booking.payment_url`;
  - `POST /me/withdrawals` e `GET /me/withdrawals`;
  - `POST /webhooks/asaas` e `POST /webhooks/asaas/transfer-validation`.
- **Regras:**
  - pago = `CONFIRMED` ou `RECEIVED`;
  - deduplicar pelo id do evento;
  - repasse da locação espera os `ChargeRequest` dela;
  - saldo disponível = ledger disponível − saques não falhos;
  - saque concorrente serializado pela trava do locador;
  - compensação ao cliente por PIX para a chave dele, que fica pendente se ele não tiver chave.
- **Testes:**
  - os 225 atuais verdes;
  - webhook repetido é ignorado;
  - pagamento após expirar → confirma ou estorna;
  - saque acima do saldo → 409;
  - transferência falha devolve ao saldo;
  - validação de transferência desconhecida → REFUSED;
  - token de webhook errado → 401;
  - o Asaas manda `access_token` e `User-Agent`, converte centavos em reais e reaproveita o cliente pelo `cpfCnpj`.

### Tarefa 4: Infraestrutura de produção
- **Arquivos:** `app/db.py`, `app/migrate.py`, `app/ratelimit.py`, `app/locks.py`, `app/storage.py`, `app/main.py`, `app/api/tasks.py`; `.github/workflows/ci.yml` (job Postgres); `tests/test_storage.py`, `tests/test_tick.py`.
- **Produz:**
  - suporte a `postgresql+psycopg`;
  - trava consultiva nas migrações;
  - limite de tentativas no banco;
  - `user_lock(db, user_id)`;
  - `Storage` (disco e Blob) com `put/get/stream/delete/url`;
  - montagem sob `IRONRENT_API_PREFIX`;
  - `POST /tasks/tick` (cabeçalho `Authorization: Bearer $CRON_SECRET`);
  - `POST /uploads/claim`, que move `incoming/{user}/...` para o destino final pelo fluxo atual.
- **Testes:**
  - suíte inteira em Postgres no CI;
  - limite vale entre "instâncias" (duas sessões);
  - claim de caminho de outro usuário → 403;
  - tick sem segredo → 401;
  - tick expira e cancela a cobrança.

### Tarefa 5: Vitrine web e telas novas do app
- **Arquivos:** `mobile/src/app/` (`index` web → landing, `buscar`, `como-funciona`, `anuncie`, `perguntas-frequentes`, `contato`, `termos`, `privacidade`, `conta`, `esqueci-senha`, `redefinir-senha`), `components/site/*`, `lib/simulator.ts`, `lib/br.ts`, `public/robots.txt`, `public/sitemap.xml`; `app.json` (`web.output: "static"`).
- **Produz:**
  - cabeçalho e rodapé no web;
  - landing com busca;
  - simulador do locador;
  - formulários de contato;
  - alerta na busca vazia;
  - Minha conta (perfil, PIX, saque);
  - pagamento pelo link;
  - aba Contatos na moderação;
  - faixa de demonstração;
  - WhatsApp.
- **Testes:**
  - `simulator.test.mjs`: o repasse bate com o motor, com as faixas 2100/1850/1600;
  - `br.test.mjs`: CPF e CNPJ;
  - `tsc`, `lint` e build estático;
  - conferência no navegador em 1280 px e 390 px.

### Tarefa 6: Envio direto ao Blob
- **Arquivos:** `uploads/` (Node: `api/token.js`, `package.json`); `mobile/src/lib/upload.ts`.
- **Produz:** token só com o nosso JWT, caminho `incoming/{userId}/{uuid}.{ext}`, limites por categoria; o app escolhe o caminho por `GET /config`.
- **Testes:** `node --test` do validador de pedido (JWT inválido, caminho de outro usuário, tipo proibido).

### Tarefa 7: Vercel, lojas e documentação
- **Arquivos:** `vercel.json`, `backend/Dockerfile` (PORT), `mobile/eas.json`, `app.json` (identificadores), `README.md`, `docs/publicar.md`.
- **Verificação:**
  - `vercel build` local, se o CLI estiver disponível;
  - senão, conferir o JSON contra a referência de `services`.

### Final
- Revisão de branch inteira por revisor novo.
- Correções com TDD.
- Publicação junto com o dono, pelo `vercel login` dele.
