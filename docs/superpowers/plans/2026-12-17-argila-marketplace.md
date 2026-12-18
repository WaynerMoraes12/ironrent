# Argila — Marketplace de Locação de Equipamentos Pesados: Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Marketplace (site + app) onde locadores anunciam máquinas pesadas verificadas e clientes as encontram por proximidade, reservam, pagam (simulado) e respondem por danos.

**Architecture:** API FastAPI (Python) com regras de negócio e ledger; motor de cálculo em C++17 (`argila_engine`, via pybind11) para geo, preço/margem/dano e calendário, com fallback Python idêntico; app Expo (expo-router, TypeScript) que roda em web, Android e iOS.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2, SQLite, PyJWT, argon2-cffi, pytest · C++17, pybind11, scikit-build-core, CMake · Expo SDK (latest), expo-router, expo-location, expo-image-picker, expo-document-picker, AsyncStorage · Docker Compose · GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-17-marketplace-locacao-equipamentos-design.md`

## Global Constraints

- Dinheiro sempre em centavos inteiros (`*_cents: int`); percentuais em basis points inteiros (`*_bps`, 100% = 10000).
- Arredondamento de taxa e dano: meio para cima, `(x * bps + 5000) // 10000`; sempre `fee + payout == subtotal`.
- Faixas: PEQUENO ≤ 15_000_000 cents (R$150.000) → 1600 bps; MEDIO ≤ 60_000_000 → 1850 bps; GRANDE > 60_000_000 → 2100 bps. Ficam em `app/config.py`.
- Datas de locação: inteiras, inclusivas nos dois extremos; no motor, dias são ordinais (`date.toordinal()`).
- Pré-reserva expira em 30 min; raio padrão de busca 300 km.
- Status em português, MAIÚSCULAS, como no spec: equipamento `EM_ANALISE|APROVADO|REPROVADO`; locação `PRE_RESERVADA|PAGA|EM_ANDAMENTO|DEVOLVIDA|EM_DISPUTA|CONCLUIDA|CANCELADA|EXPIRADA`.
- Toda tela de pagamento mostra: "Ambiente de demonstração — nenhum valor é cobrado".
- Paleta: `#9E3B2C` primária, `#5C2018` escura, `#C8693F` destaque, `#F6EFE9` fundo, `#2A1A16` texto, `#5E7A3A` sucesso, `#C99A2E` alerta.
- Textos de interface em português do Brasil.
- O backend deve funcionar sem o módulo C++ compilado (fallback); `/health` diz `"engine": "cpp"|"python"`.

## Review Focus

1. Duas pré-reservas disputando a última unidade → a segunda recebe 409 (Task 6: `test_last_unit_race_second_gets_409`).
2. Datas inválidas (fim < início, início no passado, fora de qualquer janela, unidades > total) → 422 com mensagem clara (Task 6: `test_invalid_dates_rejected`).
3. Cliente sem localização (GPS negado) → busca funciona sem `lat/lon`, ordena por nome e `distance_km` é `null` (Task 5: `test_search_without_location`).
4. Taxa com centavos ímpares → arredonda meio para cima e `fee + payout == subtotal` (Task 1: `test_quote_rounding_invariant`).
5. Laudo de dano com pct fora de 0–100% ou mais itens que unidades, ou feito por quem não é o locador → 422/403 (Task 7: `test_damage_validation`).

---

### Task 1: Repositório + motor em Python (fallback)

**Files:**
- Create: `.gitignore`, `README.md` (esqueleto), `backend/pyproject.toml`, `backend/app/__init__.py`, `backend/app/engine_fallback.py`
- Test: `backend/tests/test_engine_fallback.py`

**Interfaces — Produces (API idêntica em `argila_engine` C++ e `app.engine_fallback`):**
- `haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float` (raio 6371.0088 km)
- `nearest(lat: float, lon: float, lats: list[float], lons: list[float], max_km: float, k: int) -> list[tuple[int, float]]` — (índice, km) ordenado por km, empate por índice; exclui > max_km; `k<=0` = todos.
- `size_class(declared_value_cents: int, small_max: int, medium_max: int) -> str` → `"PEQUENO"|"MEDIO"|"GRANDE"`
- `quote(daily_rate_cents: int, days: int, units: int, fee_bps: int) -> tuple[int, int, int]` → `(subtotal, fee, payout)`
- `damage_amount(declared_value_cents: int, pcts_bps: list[int]) -> int` — soma por unidade com arredondamento por item; erro `ValueError` se pct fora de 0..10000.
- `free_units(total_units: int, windows: list[tuple[int,int]], bookings: list[tuple[int,int,int]], start: int, end: int) -> list[int]` — por dia de `start..end`; dia fora de toda janela = 0; nunca negativo.
- `fits(total_units, windows, bookings, start, end, units) -> bool` — `start<=end`, `units>=1` e `min(free_units) >= units`.

- [ ] **Step 1: Testes** — `test_haversine_sp_rj` (São Paulo −23.5505,−46.6333 → Rio −22.9068,−43.1729 ≈ 357.7 km ±1), `test_nearest_orders_and_filters` (3 pontos, max_km exclui o distante, ordem por km), `test_size_class_boundaries` (15_000_000→PEQUENO, 15_000_001→MEDIO, 60_000_000→MEDIO, 60_000_001→GRANDE), `test_quote_values` (diária 150_000 × 3 dias × 2 un, 1850 bps → (900_000, 166_500, 733_500)), `test_quote_rounding_invariant` (diária 333, 1 dia, 1 un, 1850 → fee 62, payout 271; loop aleatório verificando `fee+payout==subtotal`), `test_damage_amount` (valor 20_000_000, [2500, 1000] → 7_000_000; [10001] → ValueError), `test_free_units_windows_and_bookings` (2 unidades, janela 10..20, reservas (12,14,1),(13,13,1) → consulta 9..15 = [0,2,2,1,0,1,2]), `test_fits`.
- [ ] **Step 2:** `cd backend && python -m pytest tests/test_engine_fallback.py -v` → FAIL (módulo inexistente).
- [ ] **Step 3:** Implementar `app/engine_fallback.py` (calendário: array de diferenças sobre `start..end`).
- [ ] **Step 4:** Rodar de novo → PASS.
- [ ] **Step 5:** Commit `feat(engine): motor de cálculo em Python (fallback)`; criar repo público `argila` com `gh repo create argila --public --source . --push`.

### Task 2: Motor C++ (`argila_engine`) + paridade

**Files:**
- Create: `engine/pyproject.toml` (scikit-build-core, pybind11), `engine/CMakeLists.txt`, `engine/include/argila/{geo,pricing,calendar}.hpp`, `engine/src/{geo,pricing,calendar}.cpp`, `engine/src/bindings.cpp`, `engine/tests/test_engine.cpp` (assert-based, alvo `argila_tests`, opção `ARGILA_BUILD_TESTS`)
- Create: `backend/app/engine.py` — `from argila_engine import *` com fallback para `app.engine_fallback`; exporta `ENGINE_NAME: str` (`"cpp"`/`"python"`).
- Test: `backend/tests/test_engine_parity.py` (pula com `pytest.importorskip("argila_engine")`)

**Interfaces:** mesmas assinaturas da Task 1 (pybind11 converte `list`/`tuple`); dinheiro em `int64_t`.

- [ ] **Step 1:** Teste de paridade: para 500 casos aleatórios com seed fixa, cada função C++ == fallback (floats com `pytest.approx(rel=1e-9)`), e `ValueError` nos mesmos casos (pybind11: `throw std::invalid_argument`).
- [ ] **Step 2:** `pip install ./engine` falha / teste pula → confirmar FAIL esperado antes da implementação.
- [ ] **Step 3:** Implementar C++ e bindings; `test_engine.cpp` replica os valores da Task 1.
- [ ] **Step 4:** `pip install ./engine && cd backend && python -m pytest tests/test_engine_parity.py -v` → PASS; `python -c "from app.engine import ENGINE_NAME; print(ENGINE_NAME)"` → `cpp`.
- [ ] **Step 5:** Commit `feat(engine): motor C++ com pybind11 e testes de paridade`; push.

### Task 3: Esqueleto da API, banco e autenticação

**Files:**
- Create: `backend/app/{main.py,config.py,db.py,deps.py,security.py}`, `backend/app/models.py`, `backend/app/schemas.py`, `backend/app/api/{__init__,auth,health}.py`, `backend/tests/conftest.py`
- Test: `backend/tests/test_auth.py`, `backend/tests/test_health.py`

**Interfaces — Produces:**
- Models (todos em `models.py`): `User(id, email unique, name, password_hash, is_admin, created_at)`, `Equipment(id, owner_id, name, category, description, declared_value_cents, daily_rate_cents, units, lat, lon, city, status, rejection_reason, verification_code, created_at)`, `EquipmentMedia(id, equipment_id, kind: VIDEO|DOCUMENTO|FOTO, original_name, path, created_at)`, `AvailabilityWindow(id, equipment_id, start_date, end_date)`, `Booking(id, equipment_id, customer_id, start_date, end_date, units, status, daily_rate_cents, declared_value_cents, size_class, fee_bps, subtotal_cents, fee_cents, payout_cents, term_version, term_accepted_at, expires_at, started_at, returned_at, extra_days, cancelled_by, damage_status: NENHUM|PENDENTE|ACEITO|CONTESTADO|DECIDIDO, damage_amount_cents, created_at)`, `DamageItem(id, booking_id, unit_index, pct_bps, description, photo_path)`, `LedgerEntry(id, booking_id, user_id nullable (None = plataforma), kind: CHARGE|FEE|PAYOUT|REFUND|DAMAGE_CHARGE|DAMAGE_CREDIT, amount_cents signed, available bool, created_at)`.
- `deps.get_db`, `deps.current_user`, `deps.require_admin`, `deps.get_now() -> datetime` (UTC; sobrescrevível em testes).
- `POST /auth/register {email,name,password}` → 201 `{token, user}`; `POST /auth/login` → `{token, user}`; `GET /auth/me`.
- `GET /health` → `{"status":"ok","engine":ENGINE_NAME}`.
- conftest: SQLite em memória (StaticPool), `client`, fixtures `customer`, `owner`, `admin` (headers prontos), `freeze_now`.

- [ ] **Step 1:** Testes: registro, e-mail duplicado → 409, senha < 8 → 422, login errado → 401, `/auth/me` sem token → 401, health retorna engine.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar (argon2-cffi, PyJWT HS256, expiração 7 dias, segredo via env `ARGILA_SECRET`, CORS liberado em dev, `Base.metadata.create_all` no startup).
- [ ] **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat(api): esqueleto FastAPI, modelos e autenticação`.

### Task 4: Equipamentos, prova de posse e moderação

**Files:**
- Create: `backend/app/api/equipments.py`, `backend/app/api/admin.py`, `backend/app/services/verification.py`, `backend/app/cities.py` (~30 cidades BR `{name, uf, lat, lon}`)
- Test: `backend/tests/test_equipments.py`

**Interfaces — Produces:**
- `POST /equipments` (locador) → 201 com `status=EM_ANALISE`, `verification_code` (6 caracteres A-Z0-9 sem ambíguos), `size_class`, `fee_bps`.
- `POST /equipments/{id}/media` multipart `kind` + `file` (VIDEO ≤ 200 MB, mp4/mov/webm; DOCUMENTO pdf/jpg/png ≤ 20 MB; FOTO jpg/png ≤ 10 MB) → salva em `backend/media/<uuid>.<ext>`, servido em `/media`.
- `PATCH /equipments/{id}` — mudar `declared_value_cents`, `category` ou enviar nova mídia VIDEO/DOCUMENTO volta para `EM_ANALISE` (novo código); `name`, `description`, `daily_rate_cents`, `units`, `lat/lon/city` não.
- `GET /equipments/mine`, `GET /equipments/{id}` (público só se APROVADO; dono e admin sempre).
- `GET /admin/equipments?status=EM_ANALISE`, `POST /admin/equipments/{id}/approve` (exige ≥1 VIDEO, senão 422), `POST /admin/equipments/{id}/reject {reason}`.
- `GET /cities`.
- `services.verification.classify(declared_value_cents) -> tuple[str, int]` (porte, bps) usando o motor + config.

- [ ] **Step 1:** Testes: criação retorna porte/taxa corretos nas 3 faixas; aprovar sem vídeo → 422; aprovar com vídeo → APROVADO; editar valor declarado volta para EM_ANALISE e troca o código; editar diária mantém APROVADO; não dono → 403; não admin em `/admin` → 403; extensão inválida → 422.
- [ ] **Step 2:** Rodar → FAIL. **Step 3:** Implementar. **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat(api): cadastro de equipamentos, prova de posse e moderação`.

### Task 5: Disponibilidade e busca por proximidade

**Files:**
- Create: `backend/app/services/availability.py`, `backend/app/api/search.py`; Modify: `backend/app/api/equipments.py`
- Test: `backend/tests/test_availability.py`, `backend/tests/test_search.py`

**Interfaces — Produces:**
- `POST /equipments/{id}/windows {start_date,end_date}`, `DELETE /equipments/{id}/windows/{wid}` (recusa 409 se houver locação ativa dentro).
- `services.availability.expire_stale(db, now) -> int` — PRE_RESERVADA com `expires_at < now` → EXPIRADA.
- `services.availability.occupying(db, equipment_id, today) -> list[tuple[int,int,int]]` — locações PRE_RESERVADA/PAGA/EM_ANDAMENTO; EM_ANDAMENTO ocupa até `max(end, today)`.
- `services.availability.check(db, equipment, start, end, units, today) -> bool` via `engine.fits`.
- `GET /equipments/{id}/calendar?from=&to=` → `[{date, free_units}]` (máx. 180 dias).
- `GET /search?q=&lat=&lon=&radius_km=300&start=&end=&size=` → `[{equipment..., distance_km|null, free_units_in_range|null}]`; filtro de texto em SQL (`ILIKE` em nome/categoria, sem acento via `unicodedata` em coluna normalizada `search_text`), proximidade via `engine.nearest`; sem lat/lon → ordem por nome; com `start/end` → só os que cabem.

- [ ] **Step 1:** Testes: `test_search_orders_by_distance` (máquinas em SP, Campinas, Curitiba; cliente em Jundiaí → Campinas, SP, Curitiba), `test_search_radius_excludes`, `test_search_accent_insensitive` ("retroescavadeira" acha "Retroescavadeira"; "maquina" acha "Máquina"), `test_search_without_location`, `test_search_hides_unapproved`, `test_calendar_decreases_with_bookings`, `test_expired_prereservation_frees_units`.
- [ ] **Step 2–4:** FAIL → implementar → PASS.
- [ ] **Step 5:** Commit `feat(api): disponibilidade e busca por proximidade`.

### Task 6: Pré-reserva, termo, pagamento simulado e ledger

**Files:**
- Create: `backend/app/services/booking.py`, `backend/app/services/ledger.py`, `backend/app/payments/{__init__,provider,simulated}.py`, `backend/app/api/bookings.py`, `backend/app/terms.py` (`TERM_VERSION = "2026-12-v1"`, `TERM_TEXT`)
- Test: `backend/tests/test_bookings.py`, `backend/tests/test_payments.py`

**Interfaces — Produces:**
- `PaymentProvider` (Protocol): `charge(amount_cents, method: "PIX"|"CARTAO", card_number: str|None) -> PaymentResult(ok: bool, id: str, message: str)`, `refund(payment_id, amount_cents)`, `payout(user_id, amount_cents)`. `SimulatedProvider`: cartão `4000000000000002` recusa; demais aprovam.
- `GET /terms` → `{version, text}`.
- `POST /bookings {equipment_id, start_date, end_date, units, accept_terms: true, term_version}` → 201 PRE_RESERVADA com snapshot (diária, valor declarado, porte, bps, subtotal/fee/payout) e `expires_at = now + 30 min`. Checagem dentro de transação com `SELECT ... FOR UPDATE`-equivalente (lock por equipamento: `with_for_update` + em SQLite um `threading.Lock` por processo em `services.booking`).
- `POST /bookings/{id}/pay {method, card_number?}` → PAGA; ledger: CHARGE(cliente, −total), FEE(plataforma, +fee), PAYOUT(locador, +payout, available=False). Pagamento expirado → 410.
- `POST /bookings/{id}/cancel` — cliente até a véspera do início, locador até a retirada: CANCELADA + REFUND(cliente, +total) + FEE(−fee) + PAYOUT(−payout); `cancelled_by`.
- `GET /bookings/mine` (cliente), `GET /bookings/received` (locador), `GET /bookings/{id}`.
- `services.ledger.balance(db, user_id) -> {pending_cents, available_cents}`; `GET /me/balance`.

- [ ] **Step 1:** Testes: sem aceitar termo → 422; versão de termo antiga → 422; `test_invalid_dates_rejected`; `test_last_unit_race_second_gets_409` (unidades=1, duas reservas sobrepostas, segunda 409; não sobrepostas OK); snapshot não muda quando o locador edita a diária depois; pagamento Pix → PAGA e ledger soma zero; cartão recusado → 402 e segue PRE_RESERVADA; pagar após 30 min → 410; cancelamento estorna e saldo pendente do locador volta a 0; cliente não pode reservar o próprio equipamento → 422.
- [ ] **Step 2–4:** FAIL → implementar → PASS.
- [ ] **Step 5:** Commit `feat(api): pré-reserva, termo de responsabilidade, pagamento simulado e extrato`.

### Task 7: Retirada, devolução, danos, disputa, não comparecimento

**Files:**
- Modify: `backend/app/services/booking.py`, `backend/app/api/bookings.py`, `backend/app/api/admin.py`
- Create: `backend/app/services/damage.py`
- Test: `backend/tests/test_lifecycle.py`, `backend/tests/test_damage.py`

**Interfaces — Produces:**
- `POST /bookings/{id}/start` (locador, PAGA, a partir de `start_date`) → EM_ANDAMENTO.
- `POST /bookings/{id}/no-show` (locador, PAGA, `now >= start_date + 24h`) → CANCELADA; reembolsa total − 1 diária×unidades; essa diária é dividida (fee/payout disponível).
- `POST /bookings/{id}/return {items: [{unit_index, pct_bps, description}], returned_date}` (locador, EM_ANDAMENTO) → `extra_days = max(0, returned_date - end_date)`; se >0, novo CHARGE/FEE/PAYOUT via `quote`; sem itens com pct>0 → CONCLUIDA e PAYOUT liberado (`available=True`); com dano → DEVOLVIDA, `damage_status=PENDENTE`, `damage_amount_cents = engine.damage_amount(snapshot_declared, pcts)`. Fotos do laudo: `POST /bookings/{id}/damage-photos` multipart.
- `POST /bookings/{id}/damage/accept` (cliente) → DAMAGE_CHARGE(cliente, −valor), DAMAGE_CREDIT(locador, +valor, available=True), PAYOUT liberado, CONCLUIDA.
- `POST /bookings/{id}/damage/contest {reason}` (cliente) → EM_DISPUTA, CONTESTADO.
- `POST /bookings/{id}/report-return` (cliente, EM_ANDAMENTO após `end_date`) → EM_DISPUTA.
- `GET /admin/disputes`, `POST /admin/bookings/{id}/resolve {items: [{unit_index, pct_bps}]}` → recalcula, DECIDIDO, lançamentos como no accept, CONCLUIDA.

- [ ] **Step 1:** Testes: fluxo feliz até CONCLUIDA com saldo disponível do locador = payout; `test_damage_validation` (pct 10001 → 422, unit_index ≥ unidades → 422, cliente tentando registrar → 403); dano 2 unidades (25% e 10% de R$200k → R$70.000); aceitar gera ledger certo e dano sem taxa; contestar + resolver pelo admin com novos pcts; atraso de 2 dias cobra 2 diárias extras; EM_ANDAMENTO atrasada continua ocupando unidades (nova reserva no dia seguinte ao fim → 409); no-show antes de 24h → 409, depois → reembolso parcial correto.
- [ ] **Step 2–4:** FAIL → implementar → PASS.
- [ ] **Step 5:** Commit `feat(api): ciclo da locação, laudo de danos, disputas e não comparecimento`.

### Task 8: Seed, Docker e CI

**Files:**
- Create: `backend/seed.py` (3 locadores, 2 clientes, 1 admin — senhas `demo1234`; ~20 máquinas APROVADAS em cidades de `cities.py`, janelas cobrindo os próximos 120 dias; algumas locações em estados variados), `backend/Dockerfile` (python:3.13-slim + build-essential, instala `./engine` e backend), `docker-compose.yml` (api:8000, web:8081), `.github/workflows/ci.yml` (jobs: `engine-cpp` cmake+`argila_tests`; `backend` instala engine C++ e roda pytest — deve reportar engine cpp; `backend-fallback` sem engine; `mobile` `npm ci` + `npx tsc --noEmit` + `npx expo lint`).
- Test: `backend/tests/test_seed.py` (seed em banco vazio não falha e é idempotente).

- [ ] **Step 1–4:** Teste do seed FAIL → implementar → PASS; `docker compose build api` conclui; `python seed.py && uvicorn app.main:app` e `GET /search?q=trator&lat=-23.55&lon=-46.63` retorna itens ordenados.
- [ ] **Step 5:** Commit `chore: seed de demonstração, Docker e CI`; push e confirmar CI verde com `gh run watch`.

### Task 9: App Expo — base, tema, API e autenticação

**Files:**
- Create via `npx create-expo-app@latest mobile` (template padrão com expo-router + TS); limpar exemplos.
- Create: `mobile/src/theme/{colors,typography}.ts`, `mobile/src/api/{client,types}.ts`, `mobile/src/auth/AuthContext.tsx`, `mobile/src/components/{Button,Input,Card,Badge,Money,DemoBanner,Screen}.tsx`, `mobile/app/(auth)/{login,register}.tsx`, `mobile/app/_layout.tsx`, `mobile/app/(tabs)/_layout.tsx` (abas: Buscar, Locações, Locador, Admin só se `is_admin`).
- `src/api/client.ts`: base `process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000"`; token em AsyncStorage; erros da API viram `ApiError(status, message)`.
- `src/api/types.ts`: tipos espelhando os schemas da API (Equipment, Booking, SearchResult, Balance, City, Term).

- [ ] **Step 1:** `npx tsc --noEmit` limpo; `npx expo start --web` abre; login com `cliente1@argila.dev / demo1234` (seed) navega para a aba Buscar (verificar no navegador).
- [ ] **Step 2:** Commit `feat(app): base do app Expo, tema terroso e autenticação`.

### Task 10: App — busca, detalhe, reserva, pagamento, minhas locações

**Files:** `mobile/app/(tabs)/index.tsx` (busca: campo, botão "usar minha localização" via expo-location, ou seletor de cidade de `/cities`; lista com distância, diária, porte, unidades), `mobile/app/equipment/[id].tsx` (detalhe + vídeo de verificação + calendário de disponibilidade), `mobile/app/booking/new.tsx` (datas, unidades, resumo do preço com taxa, termo com checkbox), `mobile/app/booking/[id]/pay.tsx` (Pix/cartão simulados + `DemoBanner`), `mobile/app/(tabs)/bookings.tsx` e `mobile/app/booking/[id].tsx` (status, cancelar, aceitar/contestar dano, informar devolução). Layout largo (≥ 900 px): lista + detalhe lado a lado.

- [ ] **Step 1:** `npx tsc --noEmit` limpo; no navegador: buscar "retro" com cidade Campinas → ordem por distância; reservar 2 dias; pagar com Pix → status PAGA; cartão `4000000000000002` mostra recusa.
- [ ] **Step 2:** Commit `feat(app): busca por proximidade, reserva e pagamento simulado`.

### Task 11: App — painel do locador

**Files:** `mobile/app/(tabs)/owner.tsx` (meus equipamentos + saldo pendente/disponível), `mobile/app/owner/equipment/new.tsx` e `[id]/edit.tsx` (formulário; tela de vídeo guiado com checklist e o `verification_code` em destaque; upload de vídeo via expo-image-picker e documentos via expo-document-picker), `mobile/app/owner/equipment/[id]/availability.tsx` (janelas + calendário de unidades livres), `mobile/app/owner/bookings.tsx` (recebidas: iniciar, não compareceu, registrar devolução com itens de dano por unidade e fotos).

- [ ] **Step 1:** `tsc` limpo; no navegador: cadastrar máquina → EM_ANALISE com código; enviar vídeo; editar diária mantém status; registrar devolução com dano em 1 unidade → cliente vê valor.
- [ ] **Step 2:** Commit `feat(app): painel do locador com prova de posse e devolução`.

### Task 12: App — painel admin

**Files:** `mobile/app/(tabs)/admin.tsx` (fila EM_ANALISE com vídeo/documentos, aprovar/reprovar com motivo; disputas com ajuste de pct por unidade).

- [ ] **Step 1:** `tsc` limpo; no navegador: aprovar a máquina da Task 11 → aparece na busca; resolver uma disputa do seed.
- [ ] **Step 2:** Commit `feat(app): painel de moderação e disputas`.

### Task 13: Documentação e verificação final

**Files:** `README.md` (pitch, prints da versão web em `docs/img/`, arquitetura, papel do C++, como rodar local/Docker, contas demo, aviso de pagamento simulado), `docs/pesquisa-de-mercado.md` (relatório da pesquisa, com fontes).

- [ ] **Step 1:** Suite completa `cd backend && python -m pytest -q` PASS (engine cpp e fallback); `cd mobile && npx tsc --noEmit` limpo; CI verde.
- [ ] **Step 2:** Commit `docs: README, prints e pesquisa de mercado`; push.

---

## Adendo 2026-12-18 — Fotos do anúncio com tratamento honesto

**Spec:** `docs/superpowers/specs/2026-12-18-fotos-anuncio-design.md`. Executado **antes** da Task 13 (o README cobre as fotos).

### Task 14: Motor — operações de imagem (C++ + fallback numpy)

**Files:** `engine/include/argila/image.hpp`, `engine/src/image.cpp`, `engine/src/bindings.cpp`, `engine/CMakeLists.txt`, `engine/tests/test_engine.cpp`, `backend/app/engine_fallback.py`, `backend/app/engine.py`, `backend/tests/test_image_engine.py`, `backend/tests/test_engine_parity.py`, `backend/pyproject.toml` (+ `numpy`, `pillow`).

**Interfaces (Produces)** — buffers `bytes` RGB intercalado (3·w·h) ou alfa (w·h):
- `image_stats(rgb, w, h) -> (mean_luma: float, sharpness: float)` — luma `(77R+150G+29B)>>8`; nitidez = variância do Laplaciano 4-vizinhos no interior.
- `honest_adjust(rgb, w, h) -> bytes` — por canal: lo = percentil 0,5%, hi = percentil 99,5%; lo = min(lo, 24), hi = max(hi, 206); LUT `clamp(((v-lo)*255 + (hi-lo)//2)//(hi-lo))`, v<lo→0. Ganho máx. 255/182 ≈ 1,40.
- `mask_stats(alpha, w, h) -> (coverage_bps, uncertain_bps, x0, y0, x1, y1)` — cobertura = a≥128; incerta = 32≤a<224 sobre a≥32; bbox de a≥128 (−1s se vazio).
- `composite_white(rgb, alpha, w, h) -> bytes` — `(c*a + 255*(255-a) + 127)//255`.
- Tamanho de buffer errado → `ValueError` (C++: `std::invalid_argument`).

- [ ] Testes em Python (`test_image_engine.py`, contra o fallback) e nativos em C++ primeiro; ver falhar; implementar; paridade bit a bit C++×Python em imagens aleatórias.

### Task 15: API — fotos do anúncio

**Files:** `backend/app/models.py` (`EquipmentPhoto`), `backend/app/services/photos.py`, `backend/app/services/segment.py`, `backend/app/api/equipments.py`, `backend/app/schemas.py`, `backend/app/presenters.py`, `backend/app/api/search.py`, `backend/app/config.py`, `backend/Dockerfile`, `backend/tests/test_photos.py`.

**Interfaces:**
- `POST /equipments/{id}/photos` (multipart `file`) → 201 `PhotoOut{id, url, original_url, treated_url, treatment: "FUNDO_BRANCO"|"AJUSTADA", use_treated}`; 422 foto ruim/formato; 409 com 8 fotos; 403 não dono.
- `PATCH /equipments/{id}/photos/{pid}` `{use_treated: bool}` → `PhotoOut`. `DELETE` → 204 (apaga arquivos).
- `EquipmentOut.photos: list[PhotoOut]`; resultado de busca ganha `cover_url: str | None`.
- `POST /equipments/{id}/media` com `kind=FOTO` → 422 (fotos vão por `/photos`).
- Segmentador injetável: `get_segmenter()` (dependência FastAPI) → `Callable[[PIL.Image], PIL.Image("L")] | None`.

- [ ] Testes: foto boa com segmentador falso → FUNDO_BRANCO, cantos brancos, máquina preservada; sem segmentador → AJUSTADA; máscara ruim → AJUSTADA; escura/estourada/borrada/pequena → 422 com motivo; 9ª foto → 409; trocar escolha; apagar; capa na busca; FOTO via /media → 422.

### Task 16: App — fotos no painel, no detalhe, na busca e na moderação

**Files:** `mobile/src/api/*`, `mobile/src/app/owner/equipment/[id]/index.tsx` (+ componente `OwnerPhotos`), `mobile/src/components/EquipmentDetail.tsx` (galeria com "ver foto original"), cartão de resultado da busca (capa), `mobile/src/components/admin/ReviewCard.tsx` (original × tratada).

- [ ] `npx tsc --noEmit && npx expo lint` limpos; fluxo verificado no navegador com foto real.
