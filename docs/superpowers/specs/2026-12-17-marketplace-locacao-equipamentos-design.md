# Design — Marketplace de locação de equipamentos pesados (codinome "Argila")

Data: 2026-12-17 · Status: rascunho para aprovação

## 1. Intenção e porquê

Um "locadora de carros" para máquinas de construção civil (trator, retroescavadeira,
escavadeira, mini carregadeira, rolo compactador…). Locadores cadastram as máquinas que
têm, provam que elas existem, definem datas disponíveis e preço; clientes buscam pelo
nome, veem primeiro o que está mais perto, pré-reservam e pagam pela plataforma, que
retém uma margem de 16–21% e repassa o resto ao locador.

**Porquê agora:** validar a ideia (mostrar a parceiros/possíveis investidores) e
compor o portfólio do autor, cuja stack de foco é **Python e C++**.

**Sucesso:** um sistema que roda de ponta a ponta (site e app), com os fluxos de locador,
cliente e administrador demonstráveis em poucos minutos com dados de exemplo, código
limpo e testado, CI verde no GitHub e uma pesquisa de mercado que sustenta a ideia.

## 2. Objetivos, não-objetivos, anti-objetivos

**Objetivos**
- Funcionar como **site** (web) e **app** (Android/iOS) a partir do mesmo código.
- Locador: cadastro de equipamento, prova de posse (vídeo padrão + documentos), quantidade
  de unidades, janelas de disponibilidade, preço da diária, valor declarado do bem.
- Cliente: busca por nome ordenada por distância, detalhe, pré-reserva, pagamento
  (simulado), termo de responsabilidade, acompanhamento da locação.
- Plataforma: margem por porte (16–21%), divisão automática do pagamento (registrada em
  extrato), cobrança de danos proporcional ao valor declarado, moderação de cadastros.
- Python no servidor inteiro; C++ como motor de cálculo usado de verdade pelo servidor.
- Paleta vermelho-terroso.
- Repositório novo no GitHub do autor, com commits incrementais.

**Não-objetivos (por ora)**
- Pagamento real, split real, emissão de nota fiscal.
- Publicação nas lojas (Play Store/App Store) e deploy em produção.
- Logística de transporte (prancha), seguro, operador junto com a máquina.
- Chat entre cliente e locador, avaliações/estrelas.

**Anti-objetivos (seria fracasso mesmo "funcionando")**
- C++ decorativo, sem papel real no sistema.
- Projeto que só roda na máquina do autor (precisa de instruções claras e CI).
- Qualquer tela que pareça cobrar dinheiro de verdade: tudo que é pagamento é rotulado
  como **simulado**.

## 3. Restrições

- Ambiente do autor: Windows 11, Python 3.13, Node 24, MSVC Build Tools 2022, Docker.
- Sem conta em gateway de pagamento → pagamento simulado, com a interface do provedor
  isolada para trocar depois por Mercado Pago / Pagar.me.
- Sem API paga de mapas/geocodificação → localização por GPS do dispositivo/navegador,
  ou escolha de cidade numa lista com coordenadas embutidas.
- O projeto precisa rodar mesmo sem compilador C++ (ver 5.3).

## 4. Abordagens consideradas

| | Abordagem | Troca |
|---|---|---|
| **A (escolhida)** | **Expo/React Native (web + app) + FastAPI (Python) + motor C++ via pybind11** | App de verdade e site com o mesmo código; Python e C++ com papel central. Custo: a interface é TypeScript. |
| B | Tudo em Python (FastAPI + páginas HTML/HTMX), PWA instalável + C++ | Mais simples e mais "Python", mas não é app de verdade e a experiência mobile é pior. |
| C | Expo + Supabase | Mais rápido, mas quase sem Python/C++: contraria o foco do autor. Descartada. |

O autor escolheu a **A**. O rascunho antigo (`app_movel_controle_de_emprestimos_expo_react_native.md`)
era um controle interno de empréstimos offline; dele aproveitamos a escolha de Expo e a
ideia de busca/histórico. O arquivo é preservado em `docs/legado/`.

## 5. Arquitetura

```
argila/
├─ backend/            Python 3.12+ · FastAPI · SQLAlchemy 2 · SQLite (Postgres-ready)
│  ├─ app/
│  │  ├─ api/          rotas: auth, equipments, availability, bookings, payments,
│  │  │                damages, admin, media
│  │  ├─ models/       ORM
│  │  ├─ schemas/      Pydantic
│  │  ├─ services/     regras de negócio (pricing, booking, payout, damage, verification)
│  │  ├─ payments/     PaymentProvider (interface) + SimulatedProvider
│  │  └─ engine.py     fachada: usa o módulo C++ se existir, senão o fallback Python
│  ├─ seed.py          dados de exemplo (cidades brasileiras, máquinas, usuários demo)
│  └─ tests/
├─ engine/             C++17 · pybind11 · scikit-build-core/CMake
│  ├─ include/argila/  geo.hpp, pricing.hpp, calendar.hpp
│  ├─ src/             implementações + bindings.cpp
│  ├─ python/argila_engine_py/   fallback em Python puro, mesma API
│  └─ tests/           testes C++ (executável) + testes de paridade C++ × Python
├─ mobile/             Expo (SDK atual) · TypeScript · expo-router · roda em web/Android/iOS
│  ├─ app/             telas (rotas)
│  ├─ src/theme/       paleta e tipografia
│  ├─ src/api/         cliente HTTP tipado
│  └─ src/components/
├─ docs/               pesquisa de mercado, design, legado
├─ docker-compose.yml  backend + web em um comando
└─ .github/workflows/  CI: build C++, pytest, typecheck do app
```

### 5.1 Papéis
Um mesmo usuário pode ser **cliente** e **locador**. **Admin** é um papel separado
(usuário demo semeado). Autenticação por e-mail + senha (hash bcrypt/argon2) e JWT.

### 5.2 Motor C++ (`argila_engine`)
Três responsabilidades, todas chamadas pelo servidor em cada busca/reserva:
1. **Geo:** distância haversine em lote e *top-K* por proximidade com raio máximo, sobre
   o vetor de coordenadas dos equipamentos candidatos (já filtrados por texto no SQL).
2. **Pricing:** classificação de porte, taxa da plataforma, total da locação, repasse ao
   locador, valor de dano. Dinheiro sempre em **centavos inteiros** (sem ponto flutuante).
3. **Calendário:** dado nº de unidades, janelas de disponibilidade e reservas ativas,
   calcula unidades livres por dia e se um intervalo pedido cabe (sem overbooking).

### 5.3 Fallback e paridade
`backend/app/engine.py` tenta `import argila_engine` (C++); se falhar, usa
`argila_engine_py` (Python puro, mesma API). O endpoint `/health` informa qual motor está
ativo. Testes de **paridade** rodam os mesmos casos nos dois e exigem resultados iguais;
o CI compila o C++ e roda tudo. Assim o projeto roda sem compilador, e o C++ é
verificável.

## 6. Regras de negócio

### 6.1 Porte e margem da plataforma (decisão do builder, configurável)
O porte vem do **valor declarado do equipamento** (o que o locador comprova por documento):

| Porte | Valor declarado | Taxa da plataforma |
|---|---|---|
| Pequeno | até R$ 150.000 | 21% |
| Médio | R$ 150.000,01 a R$ 600.000 | 18,5% |
| Grande | acima de R$ 600.000 | 16% |

Em 19/12/2026 a ordem foi invertida (antes, 16% no pequeno e 21% no grande), para seguir o
mercado: quanto mais cara a máquina, menor o percentual.

Taxa aplicada sobre o valor da locação (diária × dias × unidades). Cliente paga o total;
locador recebe total − taxa. Faixas e percentuais ficam numa tabela de configuração.

### 6.2 Disponibilidade
- O locador define **quantidade de unidades** e **janelas** (data início/fim) em que
  disponibiliza o equipamento, e a **diária** (R$).
- Cada reserva ativa (pré-reserva ainda válida, paga, em andamento) consome unidades nos
  dias do intervalo. A disponibilidade exibida (calendário e "X unidades livres") diminui
  conforme as locações acontecem, e volta se uma pré-reserva expira ou é cancelada.
- A checagem de conflito roda dentro de uma transação no servidor ao criar a pré-reserva.

### 6.3 Fluxo da locação (máquina de estados)
`PRE_RESERVADA` (segura as unidades por 30 min) → `PAGA` (pagamento simulado aprovado)
→ `EM_ANDAMENTO` (locador confirma retirada/entrega, com fotos de saída)
→ `DEVOLVIDA` (locador registra devolução e laudo de dano, 0–100%)
→ `CONCLUIDA` (sem dano, ou dano aceito/pago).
Saídas laterais: `EXPIRADA` (não pagou em 30 min), `CANCELADA` (antes da retirada;
reembolso simulado integral), `EM_DISPUTA` (cliente contesta o laudo → admin decide).

### 6.4 Pagamento simulado e repasse
- `PaymentProvider` com `charge`, `refund`, `payout`; `SimulatedProvider` aprova Pix e
  cartão de teste (há um número de cartão que "recusa" para demonstrar erro).
- Cada movimento gera lançamentos num **extrato (ledger)**: cobrança do cliente,
  taxa da plataforma, repasse ao locador, cobrança de dano. O locador vê o saldo a receber.
- Toda tela de pagamento exibe o selo "Ambiente de demonstração — nenhum valor é cobrado".

### 6.5 Responsabilidade e danos
- Ao pré-reservar, o cliente aceita um **Termo de Responsabilidade** (texto versionado;
  guardamos versão, data/hora e usuário). O termo diz que danos são cobrados como
  *percentual do dano × valor declarado do equipamento*.
- Na devolução, o locador registra o percentual de dano com fotos e descrição.
  Valor = `pct × valor_declarado` (por unidade danificada). O cliente **aceita** (cobrança
  simulada; 100% vai ao locador, sem taxa da plataforma) ou **contesta** (admin decide o
  percentual final).

### 6.6 Prova de posse e moderação
- Cadastro exige **vídeo padrão** guiado pelo app: o app gera um **código de verificação**
  que o locador deve mostrar escrito em papel no vídeo, junto com: volta completa na
  máquina, placa/número de série/chassi, horímetro e motor ligado. Limite de tamanho/duração.
- **Documentos** opcionais mas recomendados (nota fiscal, CRLV quando houver, documento
  de propriedade). O valor declarado deve ser coerente com o documento.
- Status do anúncio: `EM_ANALISE` → `APROVADO` / `REPROVADO` (com motivo). Só aprovados
  aparecem na busca. Admin revisa num painel dentro do próprio app.

### 6.7 Busca
Texto livre no nome/categoria (ex.: "retroescavadeira"), filtros opcionais de datas e
porte; resultados **ordenados por distância** do cliente (GPS ou cidade escolhida), com
raio padrão de 300 km, mostrando distância, diária, porte e disponibilidade.

### 6.8 Decisões do builder (após revisão)
- **Momento do repasse:** o pagamento do cliente fica **retido** pela plataforma. O
  repasse ao locador entra como *pendente* em `PAGA` e vira *disponível* só em
  `CONCLUIDA`. Cancelamento antes da retirada estorna o pendente; não há repasse a desfazer.
  O valor do dano não é compensado na locação: é uma cobrança separada ao cliente, e só é
  creditada ao locador quando for aceita ou decidida pelo admin.
- **Quem cancela:** o cliente, até o início da locação (reembolso integral simulado). O
  locador também pode cancelar até a retirada (reembolso integral ao cliente e registro
  do cancelamento no perfil do locador).
- **Não comparecimento:** se a locação continua `PAGA` 24 h depois da data de início, o
  locador pode marcar "não compareceu". Isso leva a `CANCELADA` sem reembolso da primeira
  diária e libera as unidades.
- **Atraso na devolução:** enquanto não houver devolução, as unidades **continuam ocupadas**.
  O calendário considera ocupado até `max(data_fim, hoje)` se a locação ainda estiver
  `EM_ANDAMENTO`. Uma nova reserva que conflite é recusada. Dias extras são cobrados à
  diária no registro da devolução, com a mesma taxa da plataforma.
- **Locador não registra a devolução:** sem fechamento automático. O cliente pode
  "informar devolução", o que abre `EM_DISPUTA` para o admin resolver.
- **Dano com várias unidades:** o laudo é **por unidade**: uma lista de itens, cada um com
  percentual, fotos e descrição. A API de preço do motor recebe uma lista de percentuais.
  A contestação vale para o laudo inteiro, e o admin ajusta item a item.
- **Editar anúncio aprovado:** mudar valor declarado, vídeo/documentos ou categoria volta
  o anúncio para `EM_ANALISE`, e ele sai da busca. Preço, janelas e quantidade podem ser
  editados livremente. Toda reserva guarda uma **cópia** (snapshot) da diária, do valor
  declarado, do porte e da taxa vigentes quando foi feita.
- **Contagem de dias:** datas inteiras, de início a fim, com os dois dias incluídos (aluguel por diária).

## 7. Interface

- **Paleta (vermelho terroso):** terracota `#9E3B2C` (primária), argila escura
  `#5C2018`, cobre `#C8693F` (destaque), areia `#F6EFE9` (fundo), carvão `#2A1A16`
  (texto), oliva `#5E7A3A` (sucesso), âmbar `#C99A2E` (alerta). Validar contraste AA.
- **Telas:** entrar/criar conta · busca (início) · detalhe do equipamento · reservar
  (datas + termo) · pagar (simulado) · minhas locações · painel do locador (meus
  equipamentos, cadastro com vídeo guiado, disponibilidade, reservas recebidas, extrato)
  · painel admin (fila de verificação, disputas).
- Layout responsivo: no navegador largo, lista + detalhe lado a lado.

## 8. Qualidade

- Backend: pytest cobrindo regras (margem, disponibilidade, estados, danos, ledger) e API.
- Motor: testes C++ + paridade C++ × Python.
- App: `tsc --noEmit` e lint no CI; verificação manual da versão web no navegador.
- Seed de demonstração: 3 locadores, ~20 máquinas em cidades brasileiras, 2 clientes, 1 admin.

## 9. Repositório e entrega

- Repositório **público** novo no GitHub do autor (portfólio), nome `argila`
  (trocável quando houver nome definitivo), commits incrementais por etapa.
- `docs/pesquisa-de-mercado.md` com a pesquisa de mercado e fontes.
- README com pitch, prints, arquitetura e como rodar (local e `docker compose up`).

## 10. Deixado para o builder

Biblioteca de componentes/ícones, estrutura interna de pastas do app, formato exato das
rotas, limites de upload, textos das telas, escolha argon2 vs bcrypt, uso de Alembic.
