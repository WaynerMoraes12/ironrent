# IronRent

[![CI](https://github.com/WaynerMoraes12/ironrent/actions/workflows/ci.yml/badge.svg)](https://github.com/WaynerMoraes12/ironrent/actions/workflows/ci.yml)

Marketplace de locação de máquinas pesadas de construção. Funciona como uma locadora de carros, mas para retroescavadeiras, escavadeiras, rolos e geradores. Funciona no navegador e como app Android/iOS, a partir do mesmo código.

- **Locadores** cadastram as máquinas e provam que elas existem com um vídeo guiado (e documentos, se tiverem). Também liberam períodos de disponibilidade e definem a diária.
- **Clientes** buscam pelo nome da máquina e veem primeiro a mais próxima. Depois escolhem as datas, pré-reservam e pagam pela plataforma.
- **A plataforma** retém de 21% (máquinas pequenas) a 16% (grandes), repassa o resto ao locador e media danos e disputas.

> **Pagamento.** Na Vercel, o pagamento passa pelo [Asaas](https://www.asaas.com) (Pix e cartão, por link), e o locador saca por Pix. Rodando local, o pagamento é simulado: Pix aprova na hora e, no cartão, qualquer número aprova, menos `4000 0000 0000 0002`, que simula recusa.
>
> **Publicar:** veja [docs/publicar.md](docs/publicar.md).

## Destaques de engenharia

**Stack:** Python 3.13 (FastAPI, SQLAlchemy 2, Alembic, pytest), um motor em C++17 ligado ao Python por pybind11, Postgres, e React Native com Expo para web, Android e iOS no mesmo código.

- **Corridas provadas contra Postgres.** Dez clientes disputam a última máquina no mesmo segundo e só um leva. Sem o `SELECT ... FOR UPDATE`, o teste mostra 8 reservas para 2 máquinas.
- **Idempotency-Key**, como no Stripe, em reserva, pagamento e saque. Um toque duplo no 3G da obra não cobra duas vezes.
- **Webhooks "pelo menos uma vez"** do gateway (Asaas) processados uma única vez, mesmo chegando juntos ou fora de ordem.
- **Extrato em partidas dobradas, com conciliação automática.** A cada execução da tarefa periódica, o sistema confere se o dinheiro de cada locação fecha e se ninguém sacou mais do que recebeu.
- **Regras do aluguel de linha amarela.**
  - Franquia de horas por diária conferida pelo horímetro, com a hora excedente cobrada e contestável.
  - Prorrogação com a máquina na obra, que guarda os dias por 30 minutos até o pagamento.
  - Cancelamento com retenção escalonada (7 dias, 2 dias, limite de uma semana) que volta ao cliente se as datas forem alugadas de novo.
- **Motor C++ com fallback em Python** de mesma API e mesmo resultado. É cerca de 20× mais rápido na busca por proximidade e 6× na foto com fundo branco ([benchmark](docs/benchmark.md)).
- **Produção:** `X-Request-ID` em toda resposta e log JSON, erro 500 com código para o suporte, `/health/ready` que confere o banco, limite de requisições no banco e migrações Alembic.
- **Mais de 550 testes de API** e testes nativos do motor (CTest). O CI roda tudo com o motor C++, com o fallback Python e contra Postgres.

**[Casos reais que o backend resolve →](docs/casos-reais.md)** Cada situação da vida real, como o gateway repetindo aviso, o locador sumindo com o dinheiro ou a foto com o GPS de casa, aparece lá com o que o sistema faz e o teste que prova.

![Busca com máquina, obra e datas: só aparecem as máquinas livres no período, já com o total, ordenadas pela distância de Campinas](docs/img/busca.png)

| Fotos com fundo branco, sem retoque | Painel do locador | No celular |
|---|---|---|
| ![Original e tratada lado a lado no painel do locador](docs/img/fotos-antes-depois.png) | ![Saldo a receber, locações em curso e máquinas](docs/img/locador.png) | ![Detalhe da máquina no celular](docs/img/celular-detalhe.png) |

![Moderação: anúncio em análise com o código que precisa aparecer no vídeo](docs/img/moderacao.png)

## O que já funciona

**Site**
- Página inicial com a busca no topo, o simulador de quanto o locador recebe e formulários de contato.
- Páginas Como funciona, Anuncie, Perguntas frequentes, Contato, Termos de uso e Política de privacidade.
- Busca sem resultado oferece aviso por e-mail quando a máquina aparecer perto da obra (com confirmação do e-mail).
- Todos os contatos chegam em **Moderação → Contatos do site**, com situação (novo, em contato, virou cliente) e exportação CSV.
- Cada página sai pronta no build, com título e descrição para o Google, `robots.txt` e `sitemap.xml`.

**Cliente**
- Busca por nome, ordenada pela distância: localização do aparelho ou cidade digitada, raio de 300 km.
- Filtros por tipo de máquina (só os que têm anúncio no ar) e por diária máxima; ordem por distância, menor diária ou nota. Os atalhos de tipo da página inicial abrem a busca já filtrada.
- Régua de 90 dias com as unidades livres em cada dia. O cliente escolhe o período e a quantidade.
- Pré-reserva com aceite do termo de responsabilidade. Ela segura as unidades por 30 minutos; sem pagamento, expira e as unidades voltam.
- Pagamento pelo Asaas (Pix ou cartão) ou simulado no ambiente local. Cobranças extras (diárias a mais, dano) por link. Cancelamento. Laudo de dano: aceitar ou contestar.
- Contestação de cobranças que o locador lança sozinho (não comparecimento, diárias extras): 72 h para contestar, e o locador só recebe depois do prazo ou da decisão.
- Devolução antecipada devolve as diárias não usadas; se o locador cancelar uma locação paga, o cliente recebe tudo de volta mais uma multa.
- Conversa com o locador dentro de cada locação, com aviso por e-mail e contador de mensagens novas. Antes do pagamento, telefone, e-mail, @ de rede social e links de contato ficam escondidos, inclusive por extenso ou divididos em duas mensagens; depois, o telefone de cada lado aparece na locação.
- Avaliação de 1 a 5 estrelas, com comentário, até 60 dias depois da devolução (uma por locação). A nota aparece na busca, no anúncio e na página pública do locador.

**Locador**
- Cadastro e edição da máquina. Mudar o valor declarado ou a categoria devolve o anúncio para análise.
- Vídeo de comprovação com um código de 6 caracteres que precisa aparecer escrito num papel ao lado da máquina, mais documentos privados (só por link assinado e temporário). O vídeo é publicado sem metadados (localização, aparelho).
- Fotos JPG, PNG, WEBP ou HEIC (iPhone).
- Períodos de disponibilidade, painel de saldo (a receber e liberado) e locações recebidas.
- Retirada, não comparecimento e devolução (em qualquer data entre a retirada e hoje) com laudo de dano por unidade (percentual e foto).
- Fotos do anúncio com tratamento honesto (abaixo).
- Página pública com as máquinas, as cidades, as locações concluídas e as avaliações; o locador responde cada avaliação uma vez e pode denunciar a que for ofensiva ou de outra locação.

**Moderação**
- Fila de anúncios: confere o vídeo com o código, aprova ou reprova com motivo.
- Fotos novas de anúncios já aprovados: só vão ao ar depois de aprovadas.
- Avaliações: fila de denúncias dos locadores, as mais recentes e as escondidas. A moderação mantém, esconde com motivo (a média é recalculada) ou mostra de novo.
- Disputas de dano e contestações de cobrança. Quem participa da locação não decide a disputa dela.

### Fotos com fundo branco, sem mentir sobre a máquina

Locador costuma mandar foto escura, com tom azulado e o canteiro de obras ao fundo. O IronRent trata a foto, mas segue regras para não enganar o cliente:

- **Pode:**
  - trocar o fundo por branco;
  - aplicar ajustes que valem para a foto inteira: exposição (ganho de no máximo 2,66×) e balanço de branco (no máximo 15% de correção por canal; uma máquina amarela continua amarela);
  - recortar e redimensionar.
- **Não pode:** retocar partes da máquina, preencher com IA ou mudar a cor dela.
- **A original fica guardada.** O cliente pode tocar em "Ver foto original". O locador vê as duas lado a lado e escolhe qual mostrar. A moderação também vê as duas.
- **Foto ruim demais é recusada** (escura, estourada, borrada, pequena), e o app diz o que refazer.
- **Recorte duvidoso não troca o fundo:** a foto fica só com os ajustes de luz e cor.
- **A original pública não leva metadados.** O GPS do celular revelaria onde a máquina fica guardada.

O recorte usa o modelo `isnet-general-use` via [rembg](https://github.com/danielgatis/rembg). Medir a qualidade, ajustar os níveis, avaliar a máscara e montar a foto sobre o branco ficam no motor C++.

## Regras de negócio

| Porte | Valor declarado da máquina | Margem da plataforma |
|---|---|---|
| Pequeno | até R$ 150.000 | 21% |
| Médio | até R$ 600.000 | 18,5% |
| Grande | acima de R$ 600.000 | 16% |

- **Dinheiro:** valores em centavos (inteiros) e percentuais em pontos-base. A taxa é arredondada meio para cima, e taxa + repasse = subtotal, sempre.
- **Dano:** o percentual de dano de cada unidade é multiplicado pelo valor declarado pelo locador.
- **Disponibilidade:** cai a cada reserva ativa e nunca fica negativa.
- **Contestação:** não comparecimento e diárias extras podem ser contestados em até 72 h; o repasse daquela locação espera.
- **Cancelamento pelo locador:** locação paga cancelada pelo locador gera multa de 10% do valor para o cliente. O cliente recebe na hora o que o saldo do locador cobre; o resto vira dívida do locador.
- **Devolução antecipada:** as diárias não usadas voltam para o cliente.
- **Faixas, prazos, multa e limites de requisição:** ficam em [backend/app/config.py](backend/app/config.py).

## Arquitetura

```
 Expo / React Native  ──HTTP──▶  FastAPI (Python)  ──▶  Postgres (Neon) ou SQLite
 (web + Android + iOS)               │
                                     ├──▶ ironrent_engine (C++17, pybind11)
                                     │      distância e ordenação, porte/margem/dano,
                                     │      calendário de unidades livres, imagem
                                     │      (fallback em Python/numpy, mesmo resultado)
                                     └──▶ rembg (recorte da máquina, opcional)
```

| Pasta | O que tem |
|---|---|
| [engine/](engine/) | Motor em C++17 com testes nativos (CTest) e módulo Python via pybind11 + scikit-build-core |
| [backend/](backend/) | API FastAPI + SQLAlchemy, pagamento pelo Asaas (ou simulado), ledger de cobranças e repasses, testes pytest |
| [mobile/](mobile/) | Site e app Expo (SDK 58, expo-router), paleta vermelho-terrosa, mesma base para web e celular |
| [uploads/](uploads/) | Função Node que libera o envio direto de arquivos ao Vercel Blob |

### Por que C++

A parte de cálculo fica no motor C++:

- distância haversine e ordenação por proximidade;
- porte, margem e dano;
- unidades livres por dia;
- operações sobre os pixels das fotos.

O backend importa o módulo compilado quando ele existe. Se não existe, usa a versão em Python com a mesma API. Testes de paridade comparam as duas, inclusive bit a bit nas imagens, e o CI roda a suíte inteira com cada motor.

O [benchmark](docs/benchmark.md) mede cenários do produto e confere que os dois motores dão o mesmo resultado antes de medir:
- a busca em 50 mil máquinas cai de ~90 ms para ~5 ms;
- a foto de 12 MP com fundo branco cai de ~830 ms para ~130 ms;
- a cotação empata, porque a conta é menor que o custo de chamar o C++, e o documento explica por quê.

## Como rodar

### Docker (mais simples)

```bash
docker compose up --build
```

- **Site:** http://localhost:8081
- **API:** http://localhost:8000/docs
- **Dados:** o compose sobe com dados de demonstração.
- **Primeiro build:** baixa o modelo de recorte (~180 MB).
- **Ao iniciar:** a API leva cerca de 1 minuto para carregar o modelo. Até lá, a primeira foto espera.

### Local

Requer Python 3.12+, um compilador C++17 e Node 24.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install ./engine                    # motor C++ (opcional: sem ele, roda o fallback)
pip install "./backend[dev,recorte]"    # sem "recorte", as fotos saem só ajustadas
cd backend
python seed.py                          # dados de demonstração
uvicorn app.main:app --port 8000
```

```bash
cd mobile
npm install
npx expo start --web    # ou escaneie o QR code com o Expo Go
```

O app procura a API em `http://localhost:8000`. Para usar outro endereço, defina `EXPO_PUBLIC_API_URL`.

### Contas de demonstração

Todas usam a senha `demo1234`.

| Conta | Papel |
|---|---|
| `admin@ironrent.dev` | moderação |
| `locadora1@ironrent.dev`, `locadora2@ironrent.dev`, `locadora3@ironrent.dev` | locadoras |
| `cliente1@ironrent.dev` a `cliente5@ironrent.dev` | clientes |

Com `IRONRENT_ENV=production`, o seed só roda com `IRONRENT_DEMO=1` e uma senha própria de 12+ caracteres em `IRONRENT_DEMO_PASSWORD` (a `demo1234` é pública). Em produção, defina também `IRONRENT_SECRET` com 32 caracteres aleatórios ou mais e `IRONRENT_CORS` com a origem do site (sem `*`). A lista completa está em [docs/publicar.md](docs/publicar.md).

### Testes

```bash
cd backend && python -m pytest -q                              # motor C++
cd backend && IRONRENT_FORCE_PY_ENGINE=1 python -m pytest -q     # fallback Python
cmake -S engine -B engine/build -DIRONRENT_BUILD_PYTHON=OFF -DIRONRENT_BUILD_TESTS=ON \
  && cmake --build engine/build && ctest --test-dir engine/build
cd mobile && npx tsc --noEmit && npx expo lint && npm test
cd uploads && npm test
```

Para rodar a suíte da API também contra Postgres, defina `IRONRENT_TEST_DATABASE_URL` (ex.: `postgresql://postgres:senha@localhost:5432/ironrent_test`). Os testes de corrida ([test_races.py](backend/tests/test_races.py)) só rodam assim: no SQLite em memória não há paralelismo real para provar.

```bash
docker run -d --rm --name ironrent-pg -e POSTGRES_PASSWORD=senha -e POSTGRES_DB=ironrent_test -p 5432:5432 postgres:16-alpine
cd backend && python ../engine/bench/bench.py --write             # benchmark C++ x Python
```

O banco é criado e atualizado por migrações (Alembic, em [backend/app/migrations](backend/app/migrations)) na subida da API; um banco antigo é adotado sem perder dados.

## Mercado

Resumo da [pesquisa de mercado](docs/pesquisa-de-mercado.md), feita em dezembro de 2026, com fontes:

- **Tamanho:** a locação de equipamentos no Brasil movimentou R$ 49,4 bi em 2025, entre cerca de 50 mil empresas.
- **Histórico:** o modelo de pessoa para pessoa puro tem histórico fraco lá fora.
- **Margem:** o mercado cobra percentual menor das máquinas mais caras, e o IronRent segue essa lógica. Ainda assim, 16% a 21% fica no teto da faixa praticada.
- **Caminho mais promissor:** reunir pequenas e médias locadoras regionais, com foco em máquinas compactas e médias.

## Design e decisões

- [Design do produto](docs/superpowers/specs/2026-12-17-marketplace-locacao-equipamentos-design.md) e [das fotos](docs/superpowers/specs/2026-12-18-fotos-anuncio-design.md)
- [Plano de implementação](docs/superpowers/plans/2026-12-17-argila-marketplace.md)

## Créditos

A foto da retroescavadeira nos prints é "Case 580 Super L backhoe loader", de Joedamadman ([Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Case_580_Super_L_backhoe_loader_-_1.jpg)), sob licença [CC BY 2.0](https://creativecommons.org/licenses/by/2.0). Nos prints, ela aparece escurecida de propósito e depois tratada pelo IronRent.

## Licença

[MIT](LICENSE). A foto citada em Créditos não entra nela: segue a licença CC BY 2.0 do autor.
