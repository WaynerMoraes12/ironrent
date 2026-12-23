# Casos reais que o backend resolve

Num marketplace de locação, o problema difícil não é o cadastro: é o que acontece quando duas pessoas
fazem a mesma coisa no mesmo segundo, quando o gateway de pagamento manda o mesmo aviso três vezes ou
quando o locador some com o dinheiro. Cada caso abaixo diz o que acontece na vida real, o que o IronRent
faz e qual teste prova isso. Todos os testes rodam no CI a cada commit; os de corrida rodam contra
Postgres de verdade.

## Concorrência

**Dois clientes querem a última retroescavadeira no mesmo segundo.**
- A reserva trava a linha da máquina no banco (`SELECT ... FOR UPDATE`) antes de conferir a vaga e gravar.
- Com várias instâncias da API, só o banco serializa; a trava de processo não alcança outra máquina.
- Prova: [`test_ten_customers_racing_for_the_last_unit`](../backend/tests/test_races.py) dispara 10 clientes em paralelo: 1 reserva, 9 recebem 409.
- [`test_last_unit_holds_across_api_instances`](../backend/tests/test_races.py) tira a trava de processo e alarga a janela da corrida.
- Sem o `FOR UPDATE`, esse teste mostra **8 reservas para 2 máquinas**. Com ele, 2 reservas e 6 recusas.

**O cliente toca em "Pagar", a internet da obra cai e ele toca de novo.**
- Reserva, pagamento e saque aceitam o cabeçalho `Idempotency-Key`, no mesmo padrão do Stripe.
- A mesma chave devolve a resposta da primeira vez, marcada com `Idempotent-Replayed: true`.
- A chave é reservada com `INSERT` + `UNIQUE` antes de executar, então vale também entre instâncias.
- Prova: [`test_pay_twice_with_same_key_charges_once`](../backend/tests/test_idempotency.py) e [`test_double_tap_with_the_same_idempotency_key_books_once`](../backend/tests/test_races.py) (6 toques simultâneos, 1 reserva).
- A mesma chave com outro corpo é recusada: [`test_same_key_with_other_body_is_refused`](../backend/tests/test_idempotency.py).
- Se o pedido já gravou algo e depois quebrou (o saque ficou registrado e o envio do PIX deu erro), a chave guarda o erro: repetir não cria um segundo saque, e a resposta pede para conferir o extrato. Prova: [`test_withdrawal_that_breaks_after_saving_is_not_repeated`](../backend/tests/test_idempotency.py).

**O locador pede o saque cinco vezes seguidas.**
- Uma trava consultiva do Postgres (`pg_advisory_xact_lock`) por usuário serializa as operações de saldo.
- Prova: [`test_parallel_withdrawals_never_overdraw`](../backend/tests/test_races.py) mostra 1 saque e 4 recusas, e o saldo termina em zero.

## Pagamento (gateway Asaas)

**O gateway avisa o mesmo pagamento duas vezes, ou fora de ordem.**
- O webhook é entregue "pelo menos uma vez", então cada evento é processado uma única vez pelo seu id.
- A mudança de status é atômica (`UPDATE ... WHERE status IN (...)`).
- Prova: [`test_repeated_or_out_of_order_events_pay_once`](../backend/tests/test_async_payments.py) e [`test_confirmed_and_received_webhooks_together_charge_once`](../backend/tests/test_races.py), com `PAYMENT_CONFIRMED` e `PAYMENT_RECEIVED` chegando juntos.

**O cliente paga depois que a pré-reserva venceu.**
- Se a máquina ainda está livre, a locação vale. Se outro cliente pegou a vaga, o dinheiro volta sozinho.
- Prova: [`test_late_payment_with_room_still_confirms`](../backend/tests/test_async_payments.py) e [`test_late_payment_without_room_is_refunded`](../backend/tests/test_async_payments.py).

**Alguém manda um webhook falso.**
- O token é comparado em tempo constante (`hmac.compare_digest`).
- O Asaas pergunta antes de cada transferência sair, e só aprovamos as que nós mesmos pedimos, no valor e na chave PIX pedidos.
- Prova: [`test_webhook_rejects_wrong_or_missing_token`](../backend/tests/test_async_payments.py) e [`test_transfer_validation_refuses_another_pix_key`](../backend/tests/test_withdrawals.py).

**O PIX do saque fica sem resposta.**
- O dinheiro continua fora do saldo até o Asaas confirmar ou recusar; uma recusa devolve o valor ao saldo.
- Prova: [`test_unanswered_transfer_keeps_money_out_until_asaas_says`](../backend/tests/test_withdrawals.py) e [`test_failed_transfer_returns_money_to_balance`](../backend/tests/test_withdrawals.py).

## Dinheiro

**Cada centavo precisa fechar.**
- O extrato usa partidas dobradas: cada operação lança valores que somam zero (cobrança do cliente = taxa + repasse).
- Valores ficam em centavos inteiros e as taxas em pontos-base; o arredondamento é meio para cima.
- Prova: [`test_pix_payment_marks_paid_and_ledger_balances`](../backend/tests/test_bookings.py) e [`test_fee_rounds_exact_half_cent_up`](../backend/tests/test_hardening.py).

**Como saber se o dinheiro fechou em produção.**
- Uma conciliação automática confere o banco inteiro por agregação SQL:
  - a soma de cada locação é zero;
  - pré-reserva não tem dinheiro lançado;
  - locação paga tem a cobrança;
  - taxa + repasse = total;
  - ninguém sacou mais do que recebeu.
- A tarefa periódica registra um erro no log se algo quebrar, e o admin vê o relatório em `GET /admin/reconciliation`.
- Prova: [`test_reconciliation.py`](../backend/tests/test_reconciliation.py) corrompe o banco de cinco jeitos e confere que cada um é apontado. Ele também confere que a carga de demonstração inteira fecha.

**O locador cancela uma locação já paga.**
- O cliente recebe tudo de volta, mais uma multa de 10%. A multa sai do saldo do locador, que pode ficar negativo e virar dívida.
- O cliente recebe na hora o que o saldo cobre e o resto conforme o locador ganha.
- Prova: [`test_penalty_paid_to_customer_only_from_what_the_owner_has`](../backend/tests/test_contests.py) e [`test_pending_penalty_reaches_the_customer_as_the_owner_earns`](../backend/tests/test_contests.py).

## Operação da locação

**O cliente não aparece para retirar a máquina.**
- O locador registra o não comparecimento, o cliente tem 72 h para contestar e o repasse espera o prazo.
- Prova: [`test_no_show_payout_waits_for_the_contest_window`](../backend/tests/test_contests.py) e [`test_customer_contests_no_show_and_admin_reverts_it`](../backend/tests/test_contests.py).

**A máquina volta atrasada ou com dano.**
- As diárias extras e o dano (percentual × valor declarado) são cobrados por link, e o repasse fica retido até o pagamento.
- O cliente pode contestar, e quem participa da locação não decide a disputa.
- Prova: [`test_late_return_charges_extra_days`](../backend/tests/test_lifecycle.py), [`test_damage_is_charged_by_link_and_credited_when_paid`](../backend/tests/test_async_payments.py) e [`test_admin_who_takes_part_cannot_decide_damage_dispute`](../backend/tests/test_contests.py).

**O cliente devolve antes.**
- As diárias não usadas voltam: [`test_early_return_refunds_unused_days`](../backend/tests/test_contests.py).

**O cliente cancela na véspera e o locador fica com a máquina parada.**
- A reserva tira a máquina do mercado: o locador recusou outras obras para aquelas datas. Então, quanto mais perto da retirada, mais fica com ele:
  - com 7 dias ou mais, devolve tudo;
  - de 2 a 6 dias antes, fica metade;
  - menos que isso, não devolve.
- A retenção nunca passa de uma semana de diárias, para que cancelar uma locação de seis meses não custe três meses.
- A retenção existe porque a máquina ficaria parada. Se outra obra alugar as mesmas datas usando a vaga que o cancelamento abriu, o valor volta ao cliente, na proporção dos dias e unidades realugados.
- O sistema calcula dia a dia quanto da vaga as outras locações tiraram do cancelamento. Uma unidade que já estava sobrando não conta: o locador continua sem a locação que perdeu.
- A conta é feita quando o período cancelado termina e a data de devolução da locação nova já é definitiva: devolvida, sem disputa e sem prazo de contestação aberto (uma contestação pode trazer a data para antes). O resto vai ao locador nesse momento.
- Quanto da vaga a locação nova tirou de cada cancelamento é registrado dia a dia no pagamento dela (e no da prorrogação), na mesma transação, quando a ordem dos acontecimentos é conhecida. Só locação paga conta como ocupada: uma pré-reserva não paga não desloca a devolução.
- Uma vaga que já sobrava, ou um dia já creditado a uma locação que ainda está com a máquina, não conta duas vezes: passa para o próximo cancelamento da fila. Em cada dia, a frota usada é a menor entre a de agora e a dos cancelamentos daquele dia, então aumentar o anúncio depois não diminui a devolução.
- Só contam os dias em que a locação nova de fato ficou com a máquina. Se ela foi devolvida antes, os dias que voltaram para ela não voltam também para quem cancelou; em disputa sem data de devolução, a conta espera.
- Locação paga e não retirada espera o prazo do não comparecimento (7 dias depois do fim). Passado o prazo, conta como acontecida e o locador não pode mais marcá-la como não comparecimento: uma coisa exclui a outra.
- Se o estorno não for confirmado, ele não se repete sozinho (um "tempo esgotado" pode ter devolvido mesmo assim): a equipe recebe um e-mail para conferir no gateway.
- A revisão de segurança achou o drible da primeira versão, que devolvia na hora do pagamento da nova reserva: um parceiro reservava dias lá na frente, o primeiro recebia a retenção, e o parceiro cancelava de graça.
- Prova: [`test_cancellation_policy.py`](../backend/tests/test_cancellation_policy.py), incluindo [`test_dates_rented_again_give_the_retained_value_back`](../backend/tests/test_cancellation_policy.py), [`test_new_rental_on_a_spare_unit_gives_nothing_back`](../backend/tests/test_cancellation_policy.py) e [`test_rebooking_that_is_cancelled_later_gives_nothing_back`](../backend/tests/test_cancellation_policy.py).

**A máquina trabalhou três turnos numa locação de um turno.**
- Máquina pesada se gasta por hora de motor, não por dia no canteiro. A diária inclui uma franquia de horas (8 h, o padrão do setor, ajustável por anúncio).
- O locador anota o horímetro na retirada e na devolução, e a hora além da franquia é cobrada.
- A franquia conta os dias que a máquina ficou com o cliente: atraso aumenta a franquia, devolução antecipada diminui.
- Leituras impossíveis são recusadas: horímetro andando para trás, ou mais horas do que o período tem.
- O cliente pode contestar a leitura. A administração corrige o valor e a diferença volta, sem nunca cobrar mais que antes.
- Se o cliente informa a devolução e a administração decide a disputa, a leitura do horímetro é obrigatória ali também: as horas não escapam pelo caminho da disputa.
- As leituras ficam em décimos de hora, inteiros, como o dinheiro em centavos.
- Prova: [`test_hour_meter.py`](../backend/tests/test_hour_meter.py), incluindo [`test_customer_contests_the_reading_and_admin_corrects_it`](../backend/tests/test_hour_meter.py).

**A obra atrasou e o cliente precisa da máquina por mais uma semana.**
- O cliente pede a prorrogação pelo app. A vaga é conferida com a mesma trava da reserva (`SELECT ... FOR UPDATE` na máquina), na diária combinada.
- O prazo só muda depois do pagamento, e enquanto ele não chega os dias ficam guardados por 30 minutos.
- Se a próxima obra já reservou, a resposta diz até quando dá para prorrogar.
- Pagamento que chega depois do prazo só vale se os dias ainda estiverem livres; se não, o dinheiro volta.
- Se o cliente devolver antes, as diárias não usadas voltam primeiro do pagamento da prorrogação, e cada estorno sai do pagamento que cobriu aqueles dias.
- Prova: [`test_extension.py`](../backend/tests/test_extension.py) e [`test_extension_and_new_booking_racing_for_the_same_day`](../backend/tests/test_races.py).
- O teste de corrida dispara a prorrogação e cinco reservas para o mesmo dia ao mesmo tempo. Sem a trava, a máquina sai duas vezes para o mesmo dia; com ela, uma.

## Confiança e privacidade

**O locador anuncia uma máquina que não tem.**
- O anúncio só vai ao ar depois de um vídeo em que aparece, escrito num papel, um código de 6 caracteres gerado para aquele anúncio.

**A foto do celular revela onde a máquina fica guardada.**
- O GPS e os outros metadados são removidos das fotos e do vídeo publicados.
- Prova: [`test_public_files_carry_no_metadata`](../backend/tests/test_photos.py) e [`test_verification_video_is_published_without_location`](../backend/tests/test_privacy.py).

**A foto tratada não pode enganar o cliente.**
- Só são permitidos ajustes globais e limitados (exposição, balanço de branco) e a troca do fundo por branco.
- A original fica disponível e o recorte duvidoso é descartado.
- Prova: [`test_doubtful_cutout_falls_back_to_adjusted`](../backend/tests/test_photos.py) e [`test_original_keeps_pixels`](../backend/tests/test_photos.py).

**Um cliente irritado ofende o locador na avaliação, ou avalia a máquina errada.**
- O locador não apaga avaliação (ninguém confiaria nas notas): ele denuncia, com o motivo, uma vez.
- A equipe recebe um e-mail e decide na moderação: manter no ar ou esconder com um motivo que as partes veem. Escondida, a nota sai da média; se a moderação errou, ela volta e a nota volta a contar.
- Prova: [`test_review_moderation.py`](../backend/tests/test_review_moderation.py).

**Cliente e locador tentam fechar o negócio por fora.**
- Antes do pagamento, telefone, e-mail, @ de rede social e links de WhatsApp, Instagram e Telegram somem das mensagens.
- Os dribles comuns também: "arroba" e "ponto", número com barras ou pontos, número por extenso ("onze nove oito..."), misturado ("11 nove oito 7 6...") e o número dividido em duas mensagens seguidas.
- Horário, quantidade, data, CEP e valor continuam aparecendo ("duas e meia", "três unidades", "R$ 850").
- CPF e CNPJ também esperam o pagamento: não são contato, mas são dado pessoal, e um telefone cabe num CNPJ com dígito verificador válido.
- Prova: [`test_messages.py`](../backend/tests/test_messages.py), incluindo [`test_phone_split_across_two_messages_is_hidden`](../backend/tests/test_messages.py).
- Continua sendo um freio, não uma barreira: quem quer muito sair do site acha um jeito. O objetivo é tirar os atalhos fáceis.

**Um vídeo disfarçado tenta ler arquivos do servidor.**
- O ffmpeg recebe o formato fixado pela extensão e nunca "adivinha". Assim, uma playlist HLS disfarçada de vídeo não consegue ler arquivos do servidor.
- Prova: [`test_playlist_disguised_as_video_cannot_read_server_files`](../backend/tests/test_privacy.py).

## Produção

**Um cliente diz "deu erro".**
- Toda resposta traz um `X-Request-ID`, e erro inesperado responde 500 com esse código.
- O mesmo id aparece em cada linha de log JSON daquela requisição, então o suporte acha o caso na hora.
- Prova: [`test_observability.py`](../backend/tests/test_observability.py).

**O banco cai.**
- `/health` diz que o processo vive. `/health/ready` responde 503 quando o banco não responde, e o balanceador tira a instância do tráfego.
- Prova: [`test_not_ready_when_the_database_is_down`](../backend/tests/test_observability.py).

**Robôs tentando senha ou cadastro em massa.**
- O limite de requisições fica no banco, para valer entre instâncias, e guarda só um hash da chave, nunca o IP ou o e-mail.
- Prova: [`test_ratelimit.py`](../backend/tests/test_ratelimit.py).
