# Fotos do anúncio com tratamento honesto — design

Adendo ao spec `2026-12-17-marketplace-locacao-equipamentos-design.md`. Aprovado pelo usuário em 2026-12-18 ("pode seguir").

## Intenção

Locadores mandam fotos ruins (escuras, tortas de cor, fundo de canteiro). O site trata a foto e põe a máquina num fundo branco, **sem mentir sobre a aparência real**: o cliente precisa ver riscos, ferrugem e amassados como eles são.

## Regras de honestidade (requisitos)

- **Permitido:** trocar o fundo por branco; ajustes globais que valem para a imagem inteira (níveis/contraste e balanço de branco, com limites); recorte e redimensionamento.
- **Proibido:** retoque localizado na máquina, preenchimento/geração por IA, mudança de cor da máquina além do balanço de branco global limitado.
- **Original sempre guardada.** O cliente pode ver a original ("ver foto original"); a moderação vê original e tratada lado a lado.
- **Foto ruim demais é recusada** (muito escura, estourada, borrada ou pequena) com mensagem dizendo o que refazer.
- **Recorte duvidoso** (máscara muito pequena/grande ou com muita borda incerta): a foto fica só com os ajustes, sem trocar o fundo, e isso é dito ao locador.
- **O locador escolhe** entre tratada e original para cada foto (padrão: tratada).

## Abordagem escolhida

1. **IA de recorte (rembg, modelo `isnet-general-use`) + motor C++ (escolhida).** rembg gera a máscara; o motor C++ mede qualidade, aplica os ajustes limitados, avalia a máscara e compõe sobre o branco; fallback em Python/numpy com resultado idêntico (bit a bit), como no resto do motor.
2. GrabCut só em C++ — descartada: erra muito com fundo de canteiro.

## Decisões

- Até 8 fotos por anúncio; a primeira é a capa (busca e detalhe).
- Fotos não devolvem o anúncio para análise (como antes); a moderação vê as fotos na fila.
- rembg é dependência opcional (`argila-backend[recorte]`); sem ela, ou se o recorte falhar, a foto sai só ajustada. Docker instala e baixa o modelo no build. Testes usam um segmentador falso injetado.
- Tratada gravada em JPEG, máquina centralizada em tela 4:3 branca com margem.
- Limites e limiares ficam em `config.py`.

## Fica com o builder

Valores exatos dos limiares de qualidade e da máscara, layout das telas.
