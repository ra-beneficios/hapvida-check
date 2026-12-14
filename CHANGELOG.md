# CHANGELOG — hapvida-check

Uma entrada por publicação (`infra/deploy/publicar_hapvida_check.sh` no lifetools). Reverter: `--reverter <tag anterior>`.

## hc-2026.12.14-1 (14/12/2026)
- Rota `/mov/reenviar-pedido` (pedido_pendencia.reenviar): o "Enviar" (finish-typing) do pedido Pendente (1) cuja trava
  de origem já saiu (320/141/156), sem mudar dado. Lido antes; ok só com a situação relida fora de 1/21/22; leitura que
  falha = ok None; edition-lock solto se o Enviar não passar. Quem chama: vigia `inclusao.trava_origem` (a cada 2 min).

## hc-2026.12.11-1 — 11/12/2026 — motivo real do Premium pendente + autorização
- André (11/12, aprendizados da Warmroom): `/mov/legado-situacao` lê "Movimentações Pendentes" (pr_BaixaPedidoPendente) quando há pedido 1 sem motivo: 373/201/499/145 por vida, com o pedido (controle) e o início. Casa por nome + CPF da família, só com candidato único.
- `/legado/autorizar`: autoriza o processamento de UM pedido, em nome de quem aprovou (o pós-vendas aprova cada caso na tela do motor novo).
- compose: `init: true` (07/12) registrado.

## hc-2026.11.28-2 — 29/11/2026 — carteirinha de cada vida (Legado)
- André (28/11): "No MOV, todo chamado encerrado deve finalizar com a vida e a carteirinha conferindo certeza que a vida foi incluída no Saúde e no Odonto."
- `/mov/legado-situacao` devolve `cartoes` ({cpf: [carteirinha]}), lido do texto da lista de usuários ativos. No HTML, a regex perdia os dependentes.
- No lifetools (075a7fb, a API ainda precisa ser publicada com `publicar_portal_mov.sh`):
  - O Premium só vale na família do titular.
  - O Odonto Puro vem do Full das 05h30, por `vidas/cartoes_hapvida.py` → `movimentacoes.cartao_hapvida` (027).
  - O chamado não conclui sem carteirinha, e o concluído sem carteirinha reabre.
  - A tela mostra "… · protocolo X - carteirinha Y".

## hc-2026.11.28-1 — 28/11/2026 — Premium no titular certo + copart DEZ26
- Odonto Premium, tela Novos Dependentes: cada família abre a ficha do próprio titular. Numa rodada com 2+ famílias o dependente da 2ª entrava no titular da 1ª (5 ativos + 2 digitados no 2M2DX: MOV-17, 43, 71, 72, 73). Teste `teste_premium_novos_dependentes`.
- `correcao_premium_titular.py`: os 5 foram pré-cancelados na família errada em 28/11; digita no titular certo quando o Legado tirar (Roberta/Murilo: pré-cancela quando processar). Estado em `/dados_motor/odonto_premium/2M2DX/correcao_titular.json`.
- Copart pelo PDF: fatura com letra no número (13TQN/YS5FT DEZ26) e beneficiário no topo da página sem cabeçalho (Z8TUR DEZ26) — a trava da publicação parou nisso.
- No lifetools (0650712 + 396d0db, dentro da imagem): pendência do Legado nunca vira pedido de documento da Cora; dependente que vira titular não sobe inclusão em dobro quando ela foi feita fora do MOV. A API (`movimentacoes.rodar`) ainda precisa ser recriada para usar isso.

## hc-2026.11.25-4 — 25/11/2026 — exclusão conferida no cadastro (Saúde + Odonto Premium)
- André (25/11, MOV-61 l.7 Fabiano: tela "Excluída", Saúde com data e Odonto Premium sem nada): "a data tem que estar registrada no beneficiário na Hapvida. Não pode ser dedução"; "tem que cancelar no Saúde e no Odonto Premium".
- `/mov/cadastro-contrato` com `saida: true` lê a ficha de cada beneficiário (`/beneficiaries/{carteirinha}`) e traz `saida` (cancellationAt) e `situacao`. Ficha que não responde = consulta falhou (não deduz).
- No lifetools (a181d22 + chave curta do pré-cancelamento + retorno.premium_pendente só na inclusão + Premium de quem já saiu da Saúde + nome sem acento): CPF da exclusão pela vida do motor (a planilha modelo não tem CPF: o Premium nunca era pré-cancelado); Premium sai junto com a Saúde pedida; `exclusao.conferir_saidas` na rodada — Programado com a data da ficha, Excluída quando a Saúde e o Premium saíram; chamado "Em andamento".

## hc-2026.11.25-3 — 25/11/2026 — verificador: vida que a Hapvida não tem
- André (25/11): "não podemos deixar de incluir nenhuma vida por dedução de crítica/pendência nossa". Cruzamento ao vivo de 165 vidas abertas: nenhuma presa por dedução nossa.
- No lifetools (c688d95): verificador `vida_que_a_hapvida_nao_tem` avisa a TI (6h) da vida de inclusão enviada há mais de 1 dia sem pedido na Hapvida, sem crítica dela no arquivo e não ativa (fora: espera do titular, regra 1, e transferência em andamento). Jornada J70. Nada mudou no código do hapvida-check.

## hc-2026.11.23-1 — 23/11/2026 — e-mail à Hapvida sempre com cópia ao solicitante
- REGRA do André (23/11): todo e-mail autorizado à Hapvida vai com cópia ao gestor do chamado (o solicitante; chamado do sistema: o dono).
  `/email/cora` aceita `cc` (só @ra-beneficios.com.br) e recusa e-mail para @hapvida.com.br sem cópia. No lifetools: envio.copia + rede de proteção em envio._hapvida + verificador `email_hapvida_sem_copia`.
- Publicados juntos: a janela de 180 dias (22/11) e o download/auditoria de quem já foi enviado (23/11), abaixo.

## (próxima) 22/11/2026 — pedido com mais de 180 dias sumia da conferência e do inventário
- **Leitura dos pedidos do contrato** (varredura, MOV-25 l.1/2, pedido 64250137 de 20/05/2026):
  - a Hapvida recusa intervalo de mais de 180 dias e a Cora lia só os últimos 179; o pedido mais velho virava "sem pedido" na conferência, parava de ser visto no inventário (13/11) e a tela seguia "Pendente, conferido hoje" com o dado congelado;
  - o limite é o tamanho do intervalo, não até quando dá para voltar (testado no XEIJL: maio–junho responde): `pedidos_situacao._pedidos` lê em pedaços de 179 dias até 18 meses (`HORIZONTE`), sem repetir; a conferência só volta no tempo quando falta CPF; `/mov/pedidos-contrato` e o cancelamento de pedido usam o horizonte.
  - Teste: tests/teste_pedidos_janela.py (na trava da publicação). No lifetools, verificador `pedido_que_a_cora_nao_ve`.

## (próxima) 23/11/2026 — download e auditoria olham também quem já foi enviado
- André (caso UTC NOV26: "é verificar se há fatura para baixar, o que não é feito hoje"): contrato já enviado era pulado nos downloads (26, último dia, 04) e na auditoria; a copart da UTC entrou na base em 31/10 e ninguém olhou.
  - `fm.faturas_sem_envio`: contrato enviado com fatura do mês que nunca foi ao cliente (portal novo pela base; Saúde do Legado pelo 2º boleto no status);
  - esses contratos voltam ao download e aparecem na auditoria ("emitida depois do envio - vai pelo complemento"); o envio ao cliente continua só pelo complemento.
  - Teste: tests/teste_complemento_copart.py (na trava).

## (próxima) 19/11/2026 — copart do mês não baixava quando a do mês seguinte já existia
- **Download do portal novo** (MID YXF01, UTC DAVJV, THREENG X98VE; André viu o boleto de copart em aberto na MID e fora da pasta):
  - a busca pegava a fatura mais recente de cada tipo e só depois filtrava o mês da mensalidade; com a copart de dezembro (vence 10/12) emitida, a de novembro sumia e nenhum boleto de copart era baixado — nem pelo faturamento, nem pelo complemento;
  - agora: mês = o da mensalidade mais recente; de cada tipo, a mais recente que vence nesse mês (`enviar_documentos.escolher_faturas_do_mes`).
  - Teste: tests/teste_faturas_do_mes.py (na trava da publicação).

## (próxima) 17/11/2026 — copart pelo PDF quando o CSV não saiu
- **Faturamento: relatório de coparticipação sem o CSV da Hapvida** (André, 17/11: "se não tiver o .xlsx do copart disponível, baixar o .pdf e transformar em .xlsx"):
  - a Hapvida gera o CSV da copart em fila; o PDF oficial da mesma fatura costuma já estar pronto (UTC DAVJV NOV26, fatura 300083551409, R$ 21.443,40);
  - sem o CSV na pasta, o PDF vale como fonte: o XLSX sai dele (`pf.copart_pdf_para_linhas` + `fm._pdf_copart_para_xlsx`), uma linha por atendimento, com total;
  - falha segura: linha que não reconhece, ou soma das linhas ≠ valor da fatura impresso no PDF, não gera XLSX; a auditoria confere o total do PDF com o boleto;
  - chegando o CSV depois, o XLSX é refeito por ele.
  - Teste: tests/teste_copart_pdf.py (na trava da publicação, lê o PDF real da pasta de faturas só leitura).
- **Complemento automático da coparticipação** (André, 17/11: "diária do 27 ao 10, complemento automático"):
  - a Hapvida às vezes emite a copart depois do envio do mês (NOV26: DAVJV, X98VE, YXF01 saíram em 27/10 sem ela) e o motor não voltava em grupo já enviado;
  - `complemento_copart.py` (cron 08:30, dias 27–31 e 1–10) acha contrato enviado sem a copart, baixa os documentos e confere como o envio do mês (lista fechada, total = boleto, relatório do mês);
  - a NF que não saiu segura até o dia 4; do dia 5 ao 10 o arquivo vai sem ela, como pendência;
  - manda ao cliente só a copart, para os contatos do grupo, e registra em ENVIOS_<COMP>.json (status "complemento"); o time interno recebe aviso quando sai e, no dia 10, do que ainda não saiu;
  - NOV26: os 3 contratos registrados como complemento manual (André já mandou).
  - Teste: tests/teste_complemento_copart.py (na trava).
- **Copart do Legado, o mesmo** (André, 17/11: "faz o mesmo para a copart do Legado"):
  - leitor do PDF refeito pela posição de cada campo na página (antes era pelo texto corrido): lê o formato do portal novo e o do Legado (Cod.Usuario, Total.:, CPF sem o zero da frente, beneficiário repetido no topo da página, código no pé da página), e separa descrição e prestador grudados (AT2BC);
  - conferido com os 26 pares PDF×CSV oficiais das pastas: 2.299 atendimentos iguais em guia, prestador e valor;
  - Troca de Arquivos sem o CSV da copart do mês: o PDF da mesma remessa diz o boleto da copart e o vencimento; o XLSX sai dele;
  - complemento automático também para a Saúde do Legado (copart = 2º boleto do mês no status diário), baixando por `legado_auto.baixar_contrato`.

## (próxima) 08–09/11/2026 noite — auditoria "olhando tudo"
- **Raspagem dos 37 contratos e do código da tela da Hapvida.** Achados:
  - existem 7 tipos de movimentação e a conferência só lia "Inclusion";
  - as críticas de um pedido iam para todas as vidas dele;
  - "Processado" (9) é a vida incluída: 96% batem com a base;
  - 108 pedidos abertos que ninguém acompanhava.
- **Conferência:**
  - lê Inclusion, DependentInclusion e Transfer;
  - críticas por vida (`dependentControlNumber`), incluindo as de documento (`documentIssues`).
- **Nova rota `/mov/pedidos-contrato`** (só leitura): todos os pedidos de 180 dias, base do inventário diário do lifetools (`movimentacoes.varredura`, 03:10).

## hc-2026.11.08-4 (08/11/2026 tarde) — auditoria MOV, rodada 2 · reverter: hc-2026.11.08-3
- **Odonto Premium, pendência 346 (André: "remova nome da mãe, data de nascimento e aplique o CPF de novo"):**
  - a ficha do dependente é limpa antes de digitar o CPF (antes guardava o dependente anterior);
  - mãe e nascimento que o Legado preenche pela base certificada (Neoway) ficam, sem o cadastro da Saúde por cima. O nosso dado só entra no campo vazio ou na mãe abreviada (017). Teste: tests/teste_premium_neoway_346.py.
- **Portal (lifetools):**
  - envio que falhou com erro definitivo (500) e sem registro no portal é repetido sozinho, até 3x; a falha incerta continua sem repetir (decisão 01/11, A1);
  - o aviso à TI diz quem, se chegou e o que fazer;
  - a falha antiga some quando um envio seguinte dá certo;
  - o município pelo CEP no conversor usa o espelho do ViaCEP.

## hc-2026.11.08-3 (08/11/2026 12:26) — lifetools 7fe9f30 · reverter: hc-2026.11.08-2
- Republicada junto com o portal MOV (publicar_portal_mov.sh): sem mudança de motor em relação à -2.

## hc-2026.11.08-2 (08/11/2026 12:24) — lifetools 7fe9f30 · reverter: hc-2026.11.08-1
- **Motor 0.4.20 (auditoria MOV):**
  - CEP nunca é pergunta, mesmo sem o ViaCEP, que recusa o IP do servidor na AWS: agência dos Correios pela tabela própria por município, mais o espelho opencep (Ivan, MOV-16: Magé 25900-970);
  - o life-data com "pedido DIGITADO" também é consultado por outro contrato (Talita, MOV-18);
  - CPF digitado: mãe idêntica, mesmo primeiro nome e nascimento até 31 dias = a mesma pessoa (Guisila, MOV-17).
- **Portal:** a família volta ao Premium quando a exclusão do titular vale (Wellington, MOV-6); o dependente de titular ativo fica ESPERANDO, com aviso diário à TI.

## hc-2026.11.07-4 (07–08/11/2026 noite) — lifetools 6297aae · reverter: hc-2026.11.07-3
- Auditoria regra × código:
  - **Motor 0.4.19:** com pedido pendente no contrato, o life-data respondia 400 "Existe um pedido pendente" e a Receita sumia no retorno da crítica ("sem fonte pra corrigir"). Agora a consulta vai por outro contrato da conta e a sessão volta ao contrato original (MOV-000013 l.29/42).
  - **Portal:** a regra "linha que não voltou sobe de novo" (0.4.6) passa a valer, com 1 reenvio por vida. Eram 14 vidas dos MOV-15/16 sem pedido, sem crítica e fora da base.
  - **Cobrança:** arquivo que a Hapvida não processa entra na cobrança.
  - **Base de vidas:** todo dia às 05h30. Às 02h o Legado recusava os 18 contratos desde 02/11.
  - **Odonto Premium:** o robô espera o Legado preencher nome, nascimento e mãe pela base da Hapvida (AjaxRetornaDadosCpfNeoway) antes de digitar, como o manual. Antes, com 3,5 s fixos e a consulta lenta, ia o dado do layout (Helloá 2017; a Hapvida tem 2014), e o resultado era a pendência 346.

## hc-2026.11.07-3 (07/11/2026 noite, sábado) — hapvida-check d68cb08 + lifetools 65eef82 · reverter: hc-2026.11.07-2
- Odonto Premium conferido no Legado todo dia pelo robô (`/mov/legado-situacao`, só leitura). O login sem sessão passa; o captcha só barra o formulário de inclusão. Lê Status Movimentação e Usuários Ativos.
  - Vida ativa: a trilha vira ATIVA e sai o pedido de documento. Em 07/11, Julia l.113 e Ana Elisa l.119 do MOV-000014 já estavam ativas e o chamado ainda pedia documento.
  - Pendência (ex.: status 17 "346-DIVERGENCIAS DE DADOS CADASTRAIS - OBRIGATORIO COMPROVACAO") vira pedido de documento com o texto da Hapvida.
- O documento do Premium anexado no chamado vai por e-mail da cora@. Antes, a TI recebia aviso para anexar à mão; o Legado não tem onde anexar depois do cadastro.
- MOV-000004: eSocial do Almir entregue por e-mail em 07/11 21h00 (estava em projeto_ra desde 30/10). Magnolia sem pedido na Hapvida: documentos pedidos no chamado, para entrar como dependente no pedido 68953885 do titular (o documento fica no chamado, não vai por e-mail).
- Motor: "CPF inválido" diz o porquê (o dígito verificador não confere), em vez de só pedir o CPF (MOV-000017 l.22).

## hc-2026.11.07-1 (07/11/2026 19:06, sábado, fila vazia) — hapvida-check b11d990 + lifetools 45c306a · reverter: hc-2026.11.06-3
- Portal MOV, vida "Na operadora" acompanhada pelo robô (MOV-000004: a pendência 710 "eSocial ou CTPS digital" do Almir, pedido 68953885, ficou 8 dias sem ser vista):
  - `/mov/situacao-pedidos` (só leitura): status, pendência, observação, críticas e documentos do pedido. Conferência 1x/dia; fica na vida e no histórico só quando muda.
  - Pendência da Hapvida vira documento pedido no chamado ("Aguardando você").
  - O anexo do chamado é entregue sozinho: no espaço que a Hapvida abriu no pedido (`/mov/anexar-documento`: upload e confirmação com a descrição exata) ou, sem espaço, por e-mail da cora@ com o arquivo (`/email/cora` aceita anexos).
  - Cobrança por e-mail após 3 dias úteis parado do lado da Hapvida.
  - API/tela do lifetools: publicar com `publicar_portal_mov.sh`.

## hc-2026.11.06-3 (06/11/2026 14:08, --forcar-janela pelo André; fila vazia) — hapvida-check 6fd79d0 + lifetools 0e3e7f6 · reverter: hc-2026.11.06-2
- Motor: transferência com cancelamento já marcado na origem vai com a vigência = data do cancelamento (sem pergunta; MOV-000014 l.100/101, MOV-000015 l.95/96).
- Motor: com o ViaCEP fora do ar, a agência dos Correios (faixas XXXXX-97X do CEP, do distrito e da cidade) é achada direto na Hapvida — CEP não vira pergunta.

## hc-2026.11.06-2 (06/11/2026 10:57, --forcar-janela pelo André; fila vazia) — hapvida-check 46f6f91 + lifetools 764b09b · reverter: hc-2026.11.06-1
- Odonto Premium com o cadastro ATIVO da Saúde (André): nome, mãe, nascimento e sexo vêm de lá e sobrescrevem o que o Legado preenche pelo CPF; RG/órgão/UF em branco; a ficha é guardada antes de enviar (`html/ficha_*.json`). Quem ainda não ativou na Saúde vai com o layout. Em 06/11, 75 de 339 vidas do Premium iam diferentes da Saúde (MOV-000014 l.11 HELLOÁ).
- lifetools bcc61ea: life-data/certificado/CEP da Hapvida que estoura o tempo num CPF não derruba mais a consulta ao vivo (2ª tentativa; só esse CPF fica sem consulta).

## hc-2026.11.06-1 (06/11/2026 09:25, --forcar-janela pelo André; fila vazia) — hapvida-check b8940e9 + lifetools 8f1e79b · reverter: hc-2026.11.05-1
- Odonto Premium:
  - Na tela Novos Dependentes, o plano carregado pelo JS é escolhido (erro 094).
  - Dependente "em processo de validação" vira pendência de documento, não recusa.
- lifetools (motor):
  - ViaCEP fora do ar não derruba mais a consulta ao vivo (só deixa de sugerir CEP).
  - CPF digitado errado é aceito pela Receita com nome cortado ou parecido e nascimento igual, com nome e mãe parecidos, ou com nome idêntico e nascimento a até 31 dias. Nome cortado da Receita não substitui o completo.
  - Cônjuge com nascimento de criança pergunta o nascimento; casamento certo não vira provisório.
  - O vigia não acusa nome trocado só por grafia; "D OLIVEIRA" vai junto ao sobrenome; nascimento no futuro é substituído pelo da Receita.
  - Arquivo repetido mostra o motivo na vida e avisa a TI; "Nada a fazer" da Hapvida misturado com crítica real não vira pendência.

## hc-2026.11.05-1 (05/11/2026 09:56, dia de faturamento, --forcar-janela pelo André; fila vazia) — hapvida-check d3fcf5e + lifetools daea48b · reverter: hc-2026.11.04-3
- Odonto Premium no Legado com a sessão colada pela TI:
  - `/legado/sessao/conferir` só lê e devolve o código da empresa.
  - `/odonto-premium/incluir` e `/pre-cancelar` aceitam `sessao`.
  - O login sem sessão que esbarra no captcha passa a responder 428 com um erro claro (antes era um 500 sem mensagem).
  - Erro 020: sem o número do RG, o órgão emissor e a UF vão em branco.
- Pedido já digitado: os dependentes do titular entram pelo Alterar Pedido > Novo Dependente. Ficha que não volta é reaberta. O código é lido do menu "Código:" em minúsculas.
- lifetools:
  - Migração 006, tabela `movimentacoes.sessao_legado`, sessão válida por 50 min. A fila espera a sessão sem gastar tentativa e a tela da TI mostra o aviso.
  - Transferência em que um dependente fica na origem segue confirmada pelo sistema, sem perguntar.
  - Nome da mãe grudado é separado pelos nomes frequentes da base.
  - Cônjuge adulto vai como casado. "Cônjuge" criança vira filho só se não houver data de casamento.

## hc-2026.11.04-3 (04/11/2026 19:01, autorizado pelo André) — lifetools 1d0cc86 · reverter: hc-2026.11.04-2
- Motor "esgota antes de voltar":
  - vida ativa confirmada ao vivo não volta;
  - transferência no grupo é pedida sozinha;
  - CPF inválido ou repetido é resolvido pela base de vidas;
  - a agência dos Correios é buscada a partir do próprio CEP.

## hc-2026.11.04-2 (04/11/2026 18:15) — lifetools 5d93798 · reverter: hc-2026.11.04-1
- O nascimento da Receita vale quando o do arquivo é impossível e o nome bate.

## hc-2026.11.04-1 (04/11/2026 18:12, dia de faturamento, --forcar-janela com o André) — lifetools 621f6b3 · reverter: hc-2026.11.03-1
- Motor 0.4.18: CEP que a rua não decide vai para a agência dos Correios do bairro ou do município, em vez de virar pergunta.

## hc-2026.11.03-1 (03/11/2026 10:48, autorizado pelo André; fila vazia, 0 envio em andamento) — hapvida-check sem mudança de código + lifetools f255d25 · reverter: hc-2026.11.02-6
- Portal de movimentações (MOV-000006): o CPF que o motor troca com a Hapvida confirmando nome e nascimento fica gravado na planilha do chamado. Antes, na análise seguinte, com a vida já ativa, o item voltava ao CPF digitado e a vida ativa nunca chegava ao chamado (l.59). Também: dependente recusado por "plano do titular" ou "dependente sem titular", cujo titular está no chamado, espera o titular e sobe de novo sozinho, em vez de virar correção do cliente (l.10). Sem SQL.

## hc-2026.11.02-6 (02/11/2026 17:55, feriado, autorizado pelo André; fila vazia) — hapvida-check sem mudança de código + lifetools 9262e13 · reverter: hc-2026.11.02-5
- NFs, 2ª entrega da sessão Receitas: rotina diária `nf/sync_diario.sh` com vigia, lote Hapvida conferido (pelo arquivo ou pelo valor), abas MedSênior, Bradesco e Nossa Saúde com "Falta fonte", baixa por extrato pronta mas não executada. A API passa a ter 14 operadoras em `receber.py`.

## hc-2026.11.02-5 (02/11/2026 16:37, feriado, autorizado pelo André; fila vazia, 0 envio em andamento) — hapvida-check sem mudança de código + lifetools c539e28 · reverter: hc-2026.11.02-4
- Contas a Receber por operadora (sessão Ct_Receber): rotas /auth/financeiro/receber/op/{op} e /auth/gerencial/receber (só leitura, lista fechada de views; sem a view, "controle em carga"), tela CEO com "NF integrada" e recebido só com extrato, menu "Previsão de comissão", rotas do painel síncronas. Sem SQL.

## hc-2026.11.02-4 (02/11/2026 09:54, feriado, autorizado pelo André) — hapvida-check 3458daf + lifetools c7cf665 · reverter: hc-2026.11.02-3
- Inspeção MOV A14 (API lifetools): rotas do portal, do Contas a Pagar e do financeiro fora do event loop — uma consulta presa não congela mais o /auth/me da intranet inteira (tests/test_event_loop.py). hapvida-check sem mudança de código.

## hc-2026.11.02-3 (02/11/2026 09:48, feriado, autorizado pelo André: "publicar hoje com --forcar-janela, em fila"; fila vazia) — hapvida-check 20acb79 + lifetools d1ff477 · reverter: hc-2026.11.02-2
- Motor 0.4.17: nome "abreviado" (letra solta que para nós é partícula) que a Receita tem igual ao arquivo não reenvia sozinho — vai ao pós-vendas. Em 8DAC9 a mesma linha subiu 2x (1337391 → 1337744) e a trava de duplicidade barrou a 3ª (exec 210).
- Reenvio que a trava barra por ser igual ao já recusado: as linhas voltam ao responsável (antes a execução morria DESCARTADA calada). O acompanhamento do reenvio herda o chamado da origem (o resultado da rodada 2 volta à tela).
- Inspeção MOV: A9 (crítica de exclusão de chamado, inclusive a da origem na transferência, vai pro chamado; evento com o contrato da exclusão), A15 (art. 30/31 "não se aplica" na transferência), A16 (carteirinha pela linha), A17 (crítica da Hapvida na transferência aparece), A18 (um predicado de pendência), A19 (carimbo no log, prova por vida no e-mail, log do container guardado antes de recriar), A21 (planilha > 200 MB descompactados recusada), A25 (fuso na tela), A26–A28.
- Publicador: testes do motor de exclusão e teste_reenvio_repetido.

## hc-2026.11.02-2 (02/11/2026 09:33) — Contas a Pagar #7 (SQL 189 antes do restart), hapvida-check sem mudança · reverter: hc-2026.11.02-1
## hc-2026.11.02-1 (02/11/2026 09:29) — Contas a Pagar #11, #13–#16 (tela + API), hapvida-check sem mudança · reverter: hc-2026.11.01-2

## hc-2026.11.01-2 (01/11/2026 23:25, autorizado pelo André: onda "esta semana" A4/A6/A12/A13 + Contas a Pagar #5–#10; --forcar-janela por ser dia 1, fila vazia) — hapvida-check fd12a58 + lifetools 1d89a42 · reverter: hc-2026.11.01-1
- A6: vez única na conta Cora — vigia #154, ciclo_inclusao, pedidos_digitacao (por contrato) e as rotinas da manhã (copart, boletos, documentos, DAVJV) esperam o lock 727003, o mesmo do lifetools. **Desligar (volta a só registrar em portal.uso):** (1) crons — pôr `-e PORTAL_VEZ=observar` no `docker exec` das linhas do vigia, ciclo_inclusao e pedidos_digitacao no crontab (vale na rodada seguinte, sem publicar); (2) rotas da manhã (processo do app) — o docker-compose ainda não repassa a variável: acrescentar `PORTAL_VEZ: ${PORTAL_VEZ:-}` em `environment`, `PORTAL_VEZ=observar` no `.env` e `docker compose up -d --no-build`; ou, para tirar o A6 inteiro, `publicar_hapvida_check.sh --reverter hc-2026.11.01-1` (o lifetools segue com A4/A12/A13).
- A4: Saúde que vira ATIVA pela reanálise põe o Odonto Premium na fila. A12: transferência retoma de onde parou (não exclui de novo; e-mail de exclusão imediata com chave). A13: tempo limite por rota no hapvida-check; estourou = falha "incerta" que não volta pra fila.
- Ferramenta regularizar_envio_exclusao.py (A2/A22) dentro da imagem.
- Contas a Pagar (API lifetools): histórico das receitas (SQL 188), registro de abertura de anexo pessoal, datas impossíveis e futuras recusadas, nome de anexo com acento. Tela do Contas a Receber: "NF integrada" e CSV sem fórmula. API lifetools reconstruída junto.

## hc-2026.11.01-1 (01/11/2026 18:01, autorizado pelo André: onda "hoje" da inspeção MOV, decisões 1 e 2; --forcar-janela por ser dia 1, fora das 8h–18h e com a fila vazia) — hapvida-check 2aedd01 + lifetools 307cc3f · reverter: hc-2026.10.30-6
- Trava de envio repetido (decisão 1): o mesmo arquivo no mesmo contrato não sobe de novo em 7 dias, agora também na inclusão e na exclusão (antes só no reenvio do motor; em 30/10 o 1337279 subiu duas vezes e a trava deixou passar em "modo sombra"). /run-inclusao devolve 409 com o envio anterior; o "repetir" da TI no portal recusa o que já chegou ao portal.
- Exclusão: erro na lista de movimentações depois do upload não vira mais "não enviado" (31/10: onda 2 da 4DFEV, 1337619).
- Motor 0.4.16: CPF cujo nascimento na Receita difere mais de 1 ano do arquivo é de outra pessoa (pergunta o CPF; a filha com o CPF da mãe e o mesmo primeiro nome não vira a mãe). Também entram no ar e470dfb (planilha WP64K com 1 milhão de linhas vazias) e e0cc4ee (CPF repetido cita a 1ª linha), que estavam na main e fora do ar.
- Portal de Movimentações: reanálise de transferência só seg–sex, 8h–18h, 1x/dia; "Nada a fazer" da Hapvida vai para a espera.
- Comissão (auditoria do Contas a Receber, achado 2, sessão Ct_Receber): página inválida do portal (HTTP ≠ 200, pedido ilegível, coluna faltando, tabela ausente com lote aberto) vira erro e nenhuma baixa.
- nginx do host e da intranet: client_max_body_size 26m (antes 1 MB → 413). API lifetools reconstruída junto.

## hc-2026.10.30-6 (30/10/2026 16:45, com o André) — hapvida-check ef07f95 + lifetools fec3b9d · reverter: hc-2026.10.30-5
- Motor: "titular tinha X anos quando o filho nasceu" mostra as datas que estão na planilha; titular nascido depois do filho manda corrigir no cartão do titular (MOV-000006 l.46: o André leu "-2 anos" com o titular de 1982 na cabeça, mas a planilha tinha 2009). API lifetools reconstruída junto.

## hc-2026.10.30-5 (30/10/2026 16:20, com o André) — hapvida-check 6d0fcc5 + lifetools efcdc22 · reverter: hc-2026.10.30-4
- Portal de Movimentações (REGRA do André): e-mail de exclusão imediata à Hapvida leva NOME COMPLETO, CARTEIRINHA (código do beneficiário na origem) e CPF de cada vida; faltou um, não manda e avisa a TI. Os 3 e-mails já enviados (MOV-000006 4DFEV e 2XP6W, MOV-000003 FHMWR) foram reenviados com "[Reenvio]" e registrados no histórico. API lifetools reconstruída junto.

## hc-2026.10.30-4 (30/10/2026 16:06, com o André) — hapvida-check 7e30fb6 + lifetools 95b5f39 · reverter: hc-2026.10.30-3
- Motor: (1) mais de um "filho" com idade impossível, ou titular com menos de 18 anos, não vira cônjuge — a data errada é a do titular (MOV-000006 l.44-46: KAUANY tinha virado esposa do titular MARCELO "2009"); (2) CEP de rua só com número ("RUA 33", Itaboraí): pesquisa "Rua 33" no ViaCEP, compara o número por extenso ("TRINTA E TRES") e o bairro desempata — antes nem pesquisava e ia ao pós-vendas (André achou no Google o 24866-696). API lifetools reconstruída junto.

## hc-2026.10.30-3 (30/10/2026 15:58, com o André) — hapvida-check c143b5e + lifetools a9e018f · reverter: hc-2026.10.30-2
- Portal de Movimentações: VIGIA DO MOTOR — o sistema desconfia de si mesmo e avisa a TI (Teams do André, uma vez por suspeita) e grava no chamado: mesma pergunta que volta depois de o solicitante responder, "Corrigir" sem mudar nada (agora pergunta "o dado está certo?" e registra MANTEVE), nome trocado pelo da Receita por um bem diferente, mesma crítica da Hapvida depois da correção. Página "Aprendizados do motor" (gestor/Diretoria/TI): suspeitas dos últimos 30 dias + os registros datados lidos do próprio código (101 no dia). Transferência em andamento (PEDIDA/EXCLUSAO_ENVIADA, sem mais campo a corrigir) não é pendência do solicitante: sai do "Aguardando você", do sino e da contagem; bloco "nada a fazer". API lifetools reconstruída junto.

## hc-2026.10.30-2 (30/10/2026 15:38, com o André) — hapvida-check 540438c + lifetools 001434b · reverter: hc-2026.10.30-1
- Motor + Portal de Movimentações (MOV-2026-000006 8DAC9): (1) nome da mãe abreviado na Receita ("SEBASTIANA ROCHA F D OLIVEIRA", "EUNICE DE MELO DE O PAULO") não substitui mais o completo da planilha — a pergunta "sem abreviação" voltava mesmo com o pós-vendas confirmando; linhas 18/22 sobem de novo; (2) filha com o CPF da mãe (HELOISA 2019 × NATALIA 1992, mesmo sobrenome) era tratada como grafia e renomeada; primeiro nome e nascimento diferentes = outra pessoa → pergunta o CPF; (3) cartão de transferência em andamento mostra "nada a fazer" em vez do "peça a exclusão"; (4) "Corrigir" sem alterar nada avisa. Também 30/10: documentos do Almir (PEG8N, pedido 68953885) anexados pela API — a tela da Hapvida grava todo anexo como "carta ANS" e a confirmação recusa. API lifetools reconstruída junto.

## hc-2026.10.30-1 (30/10/2026 10:34, com o André) — hapvida-check 0d5471f + lifetools 44d05d3 · reverter: hc-2026.10.29-11
- Ciclo de críticas + Portal de Movimentações: movimentação que volta "com críticas" e o motor deixa ESPERANDO não fica mais em silêncio. Pedido ANTERIOR da vida ainda aberto esperando documento (205/206: vínculo, CPF, declaração de saúde, carta ANS) vira ação no portal do pós-vendas ("anexe na movimentação X"), inclusive no aviso do Teams; o motivo de quem espera vai pra vida; dependente que espera o titular sobe de novo sozinho quando ele fica ativo; histórico do chamado mostra as observações em texto. Caso real: MOV-2026-000004 PEG8N, Almir (pedido 1329698 de 30/09 parado) e Magnolia — chamado estava "Na operadora" sem aviso; aplicado, virou "Aguardando você". API lifetools reconstruída junto.

## hc-2026.10.29-11 (29/10/2026 22:40, com o André) — hapvida-check bba0040 + lifetools 0398550 · reverter: hc-2026.10.29-10
- Portal de Movimentações: lista de chamados com fonte menor (13px) e numa linha só (protocolo+etiqueta, situação, vidas e data não quebram). Só tela; API lifetools reconstruída junto.

## hc-2026.10.29-10 (29/10/2026 22:27, com o André) — hapvida-check dcf2c77 + lifetools 51f6ee2 · reverter: hc-2026.10.29-9
- Portal de Movimentações, pontas soltas: Odonto Premium "em validação de documentos" no Legado é reconferido pela base de vidas (seg/qua/sex 02h), sem entrar no portal — CPF ativo no contrato Premium vira ATIVA, o pedido de documento sai da tela e do sininho (fica registrado que foi pedido). TI (só RA-TI) vê o erro do envio que FALHOU no chamado e repete pela tela ("Nada subiu: enviar de novo"), escrevendo o que conferiu no portal; vai pro histórico. Anexar o documento do Premium no Legado: ainda não (aguarda caso real + OK do André). API lifetools reconstruída junto.

## hc-2026.10.29-9 (29/10/2026 19:41, com o André) — hapvida-check c8b5ff3 + lifetools dcc96f6 · reverter: hc-2026.10.29-8
- Portal de Movimentações, Tela 4: CARTEIRA do pós-vendas (contratos Saúde + Premium par, chamados abertos e aguardando, por dono; gestor e Diretoria veem todas) e DELEGAÇÃO DE FÉRIAS pela tela (só a própria carteira, salvo gestor/Diretoria; só para colega da equipe; sem retroativo; até 90 dias; sem sobreposição nem cadeia; encerrar/cancelar grava quem e quando). Quem cobre vê o aviso "cobrindo a carteira de X até dd/mm" e recebe o sininho dela. Migração 005 (revogada_por). API lifetools reconstruída junto.

## hc-2026.10.29-8 (29/10/2026 14:27, com o André) — hapvida-check 6db3630 + lifetools 7e9a733 · reverter: hc-2026.10.29-7
- Portal de Movimentações: crítica "dados cadastrais divergem" sem fonte (consulta do CPF em branco / cadastro antigo da Hapvida) vira cartão de conferir com o documento — CPF, nome, mãe e nascimento abertos; corrigiu, reenvia; "os dados conferem" tira do bloqueio e avisa a TI. Antes pedia ao pós-vendas "abrir chamado na Hapvida para liberar o cadastro" de quem nem entrou (MOV-2026-000002 linha 40). Cartões já abertos convertidos. API lifetools reconstruída junto.

## hc-2026.10.29-7 (29/10/2026 14:04, com o André) — hapvida-check 51c4899 + lifetools 4d8a362 · reverter: hc-2026.10.29-6
- Sininho: rota /auth/notificacoes (chamados "Aguardando você" de quem pediu, do responsável do contrato ou de quem recebeu a delegação; some ao resolver) no sino da intranet e no do portal de movimentações. Portal: botão Atualizar, atualização a cada 30 s com a aba visível (não recarrega formulário aberto), contagem no título da aba, link direto ao chamado (#id). API lifetools reconstruída junto.

## hc-2026.10.29-6 (29/10/2026 13:56, com o André) — hapvida-check 4049b01 + lifetools ac6c853 · reverter: hc-2026.10.29-5
- Portal de Movimentações: etiqueta do tipo do chamado (Inclusão azul / Exclusão âmbar) na lista de abertos e concluídos e no título do chamado. Só tela; API lifetools reconstruída junto.

## hc-2026.10.29-5 (29/10/2026 13:41, com o André) — hapvida-check 5404349 + lifetools 17a4165 · reverter: hc-2026.10.29-4
- Portal de Movimentações: EXCLUSÃO habilitada. Chamado com a planilha modelo da Hapvida (contrato pela 709A/708) roda o Motor de Exclusão; sem aprovação — só pede decisão para dependente de lá (titular saindo, ele fora da planilha), art. 30/31 e volume >80%; ação manual com "já excluí no portal"/"não vai sair". Titulares primeiro, onda 2 sozinha pelo vigia (herda o chamado, sem cartão no Teams); Premium pré-cancelado no Legado (titular = contrato da família). Vigia: avisos, processada/recusas e falha de exclusão de chamado vão pro histórico do chamado. Junto: exclusão da transferência passa a ter acompanhamento (a do FHMWR 1336553 de 28/10 registrada à mão, acompanhamento 130); chamado fecha depois da última tarefa da fila; falha latente na transferência sem "por". API lifetools reconstruída junto.

## hc-2026.10.29-4 (29/10/2026 12:31, com o André) — hapvida-check 3c14856 + lifetools 961d607 · reverter: hc-2026.10.29-3
- Portal de movimentações: arquivo da Saúde manda titulares antes dos dependentes (a Hapvida processa o dependente pelo titular; titular incluído depois na planilha ficava abaixo dele). 1º uso: MOV-2026-000004 PEG8N, MAGNOLIA (linha 8) reenviada com o titular ALMIR (linha 17, dados da inclusão de 30/09, adesão 30/09/2026), protocolo 1336740. API lifetools reconstruída junto.

## hc-2026.10.29-3 (29/10/2026 12:18, com o André) — hapvida-check 3cfbdb8 + lifetools 4a868f8 · reverter: hc-2026.10.29-2
- Motor 0.4.15: município se autorresolve — ignora apóstrofo/hífen/acento ("Dias d'Ávila" = DIAS D AVILA, travou a linha 8 do MOV-2026-000004 PEG8N), expande abreviação (S., STA, N., GOV...), aceita nome claramente parecido, nome repetido em outro estado fica com a UF do CEP, e sai pelo CEP quando o nome não bate; busca de CEP no ViaCEP acha cidade com D'. API lifetools reconstruída junto.

## hc-2026.10.29-2 (29/10/2026 10:50, com o André) — hapvida-check 3cfbdb8 + lifetools aefdda4 · reverter: hc-2026.10.29-1
- Portal de movimentações: vida que subiu pendenciada e ficou ativa na Saúde vai para o Odonto Premium (o acompanhamento enfileira; antes ficava parada em "espera o titular subir limpo"). MOV-2026-000003 linha 4 (Rosangela) cadastrada no 2M2DX; chamado CONCLUÍDO. API lifetools reconstruída junto.

## hc-2026.10.29-1 (29/10/2026 10:40, com o André) — hapvida-check 7e2e573 + lifetools 9c47b38 · reverter: hc-2026.10.28-3
- Transferência no grupo pelo Portal de Movimentações (MOV-2026-000003): botão "É transferência" exclui a Saúde na origem pelo motor de exclusão (Odonto Puro sai junto), pré-cancela o Odonto Premium da origem e manda da cora@ o pedido de exclusão imediata à Hapvida (rota nova /email/cora, só domínios hapvida/ra); dependente da origem fora da planilha pede confirmação; vigia reanalisa a cada 2h até a origem cancelar. API lifetools reconstruída junto.

## hc-2026.10.28-3 (28/10/2026 17:16, com o André) — hapvida-check 6384ab5 + lifetools cf6343a · reverter: hc-2026.10.28-2
- Motor 0.4.14: município com código de estado (UF+0000, ex. 310000 MINAS GERAIS) vai pelo CEP (Legado recusou a família no Odonto Premium, HC2 4DFEV MOV-2026-000003). Portal de movimentações: análise e envio da Saúde um de cada vez no portal (MOV-000003 caiu com a sessão trocada pela análise do 000004); todos os contratos Saúde ativos do moderno liberados (MOV_CONTRATOS_PILOTO=*); contrato identificado pelo arquivo (132a); documento pedido deixa o chamado "Aguardando você" com o CPF; vida que subiu e voltou aparece como pendenciada (prova). API lifetools reconstruída junto.

## hc-2026.10.28-2 (28/10/2026 13:53, com o André) — hapvida-check 720c6eb + lifetools f02ebac · reverter: hc-2026.10.28-1
- Acertos do 1º teste guiado do Portal de Movimentações (UTC DAVJV/SY8MI, MOV-2026-000002). Motor 0.4.13: CEP geral recusado usa a agência dos Correios do bairro (ViaCEP passou a devolver agências na busca por cidade). Odonto Premium: controle do Legado guardado também quando o titular fica "pendente de documento". Lifetools: 132a preenchido com o contrato do chamado, planilha corrigida no mesmo chamado, cancelar chamado (migração 004 em prod, backup 20261028_1352), um pedido só por endereço da família/CEP, etapas da análise, protocolo por operadora e documento pedido na tela. Envio ao portal LIGADO (piloto 4DFEV, DAVJV).

## hc-2026.10.28-1 (28/10/2026 07:34, com o André) — hapvida-check df133b6 + lifetools 9a0e7fb · reverter: hc-2026.10.27-4
- Portal de Movimentações no ar (piloto Carol/HC2 4DFEV, só inclusão), envio ao portal DESLIGADO (MOV_ENVIO_PORTAL). Rotas /odonto-premium/incluir e /pre-cancelar; crítica de movimentação de chamado volta pra tela (sem arquivo no Teams); inclusão de chamado sem cartão. Banco: migrações movimentacoes 001–003 em prod (backup 20261028_0715). API lifetools reconstruída; tela em intranet /movimentacoes/; cron */5 movimentacoes.rodar.

## hc-2026.10.27-4 (27/10/2026 20:31, com o André) — hapvida-check cd9778e + lifetools f6a94a4 · reverter: hc-2026.10.27-3
- Motor 0.4.12 / catálogo 1.6.1 — obra 5 (um motor só): "titular vizinho" (dependente sem vínculo logo abaixo do titular de mesmo sobrenome) passa do lote.py para a porta e o reenvio; lote.py, lote_executar.py e lote_relatorio.py removidos. Base de vidas: importação grava sexo M/F (1/3 do layout), 146 registros corrigidos. API lifetools reconstruída junto.

## hc-2026.10.27-3 (27/10/2026 20:07, dia de faturamento com o André) — hapvida-check 114fbd7 + lifetools 24e8456 · reverter: hc-2026.10.27-2
- Motor 0.4.11 / catálogo 1.6.0 — bateria do histórico do portal (04–10/2026, 2.482 críticas): pós-vendas recebe menos. Decisões do André: estado civil vazio sem casamento = solteiro; filho com idade de cônjuge = cônjuge. Porta: estado civil, titular com cônjuge = casado, filho↔cônjuge, cônjuge sem data ganha a provisória, 132c do titular. Reenvio: titular <14 e nascimento pela Receita sem humano, mãe vazia pela Receita, cancelada sem mensagem reenvia, "FEITO INCLUSAO SACCAD" não reenvia, 6 textos novos. 115 críticas reais viraram teste. API lifetools reconstruída junto.

## hc-2026.10.27-2 (27/10/2026, com o André) — hapvida-check 4f152b6 + lifetools 0fb74ce · reverter: hc-2026.10.27-1
- Motor 0.4.10 (só o número: a regra de município/CPF da YYUQ8 tinha subido na -1 como 0.4.9). Scripts avulsos do OUT26 guardados em `historico/out26/` (não usar).

## hc-2026.10.27-1 (27/10/2026, dia de faturamento com o André) — hapvida-check e03780b + lifetools 55d0c4a · reverter: hc-pre-processo-202610271503
- Faturamento: Relatório de Envios no formato aprovado em OUT26 (`montar_relatorio`: tabela azul, enviados e pendentes, linguagem de negócio, sem CSV); zip único acima de 3MB e teto de 10MB (Graph aceitou 8MB; UTC 4,8MB ficou bloqueada à toa na 1ª rodada NOV26); sessão trocada por outra rodada da mesma conta reseleciona o contrato (KGBQY × YYUQ8); lista de ativos pelo "Contrato atual" por contrato (29 contratos em ~1,5 min, antes horas pelo Full da mãe).
- Linha de base travada: `tests/teste_faturamento_linha_base.py` roda na publicação e bloqueia se quebrar.
- Motor (lifetools fix/motor-municipio-cpf-1026, aprovado): município pelo CEP e CPF de outra pessoa vira pergunta (YYUQ8 26/10). API lifetools reconstruída junto. SQL 184 (Odonto Puro sem fatura) commitado.

## hc-2026.10.23-4 (23/10/2026) — hapvida-check (compose consertado) + lifetools 57f1ba8 · reverter: hc-2026.10.23-3
- Segredos: Bitwarden é o cofre único. A cópia que o container lê é gerada de hora em hora por `infra/secrets/bitwarden_para_cofre.py` (lifetools); saem `sync_bitwarden_legado/portal.py` e o backend GCP do `secrets_store` (biblioteca do Google fora da imagem). Tentativa anterior se reverteu sozinha (YAML do compose quebrado por um sed meu).

## hc-2026.10.23-3 (23/10/2026) — hapvida-check dde5d48 + lifetools effb430 · reverter: hc-2026.10.23-2
- Cadastro único (sessão C, SQL 183): lista do Legado, contratos sem faturamento e mães saem do banco (`cadastro.py`), não mais de `empresas_hapvida.xlsx` nem de listas no código; e-mails do envio só de `contatos_faturamento` (menu Empresas da intranet), a planilha `empresas_contato_email.xlsx` deixou de ser copiada por cima. Escopo conferido igual ao anterior (17 Legado, 34 grupos OUT26).

## hc-2026.10.23-2 (23/10/2026) — hapvida-check 44178fb + lifetools 7931fed · reverter: hc-2026.10.23-1
- pedidos_digitacao (cron 04:00): todos os contratos Saúde ativos do cadastro (antes só com fatura em 60 dias; G5LXS e mais 6 ficavam fora); código fora do login da Cora (9WLZU, ERQ43, ICBJY, Z8TUR) é ignorado sem alerta.

## hc-2026.10.23-1 (23/10/2026) — hapvida-check 2f6a8e5 + lifetools 7931fed · reverter: hc-2026.10.22-1
- fechar_contrato: pedidos de inclusão digitados na TELA do portal entram na coleta e no relatório (movements-list só tem arquivos; 43 na 4DFEV ficavam fora — Fernanda, Ana Lara). Ativo pela tela não vai pro TXT do Odonto (sem linha de 829). Conversor da API: estado civil por texto (Divorciado→5 etc.), API reconstruída antes (3f24685).

## hc-2026.10.22-1 (22/10/2026) — hapvida-check 1766132 + lifetools 78f90a8 · reverter: hc-2026.10.21-5
- Motor 0.4.8 (estado civil inválido com data de casamento vira casado, FHMWR) + 0.4.9 (críticas do Legado no catálogo: 499, 372/373, 017/119, 020/022 RG sem órgão/UF, pedido pendente/digitado, 156f outra empresa do grupo). API lifetools reconstruída junto (porta de entrada).

## hc-2026.10.21-5 (21/10/2026) — hapvida-check 2a7c27b + lifetools 3c3b85e · reverter: hc-2026.10.21-4
- Ciclo de inclusão: relatório final um por vez e refeito se sair vazio (8DAC9 inclusão 2 saiu com 0 vidas porque duas finalizações simultâneas trocaram o contrato da sessão).

## hc-2026.10.21-4 (21/10/2026) — hapvida-check 4c081c5 + lifetools 3c3b85e · reverter: hc-2026.10.21-3
- Motor 0.4.7: cidade de CEP único (Tanguá) usa o CEP da agência dos Correios XXXXX-970 que a Hapvida aceita, na consulta ao vivo da porta de entrada e na correção de crítica.

## hc-2026.10.21-3 (21/10/2026) — hapvida-check c60b9df + lifetools d141ff8 · reverter: hc-2026.10.21-2
- TXT do Odonto Premium: linha aceita no Saúde (não a última tentativa), uma por CPF, sem data impossível (ORA-01843 de 19/10, MIGUEL 4DFEV).

## hc-2026.10.21-2 (21/10/2026) — hapvida-check ced6842 + lifetools e6debdd · reverter: hc-2026.10.21-1
- fechar_contrato: coleta incompleta nunca vira relatório — completa só os CPFs que falharam em até 3 sessões novas; se ainda faltar, o entregar recusa (cron 05:15 mantém o contrato na lista).

## hc-2026.10.21-1 (21/10/2026) — hapvida-check 50ed6cd + lifetools 2bf9c11 · reverter: hc-2026.10.20-2
- Retenção do pós-vendas (abaixo) e detalhe de comissão diário.
- 21/10 (André): `comissoes_detalhe` volta a ser coletada todo dia no /run das 08h (mês atual e anterior, 4 códigos,
  relatório sintético sem PII). Estava parada em 11/09 (só tinha rodado à mão em 17/09). Recarga 09–10/2026 feita e
  conferida: soma por lote = valor do pedido, ao centavo. Lotes pequenos do 05FK sem relatório sintético ficam sem detalhe.
- 21/10 (André): toda mensagem que o vigia/ciclo mandaria ao pós-vendas ou gestor vai para o André, com "retida — era para X".
  Liberar com POS_VENDAS_RETIDO=0 no ambiente do hapvida-check.

## hc-2026.10.20-2 (20/10/2026) — hapvida-check b6b54a4 + lifetools 8d9782f · reverter: hc-2026.10.20-1
- Relatório de fechamento/inclusão: crítica de transferência ainda aberta na Hapvida conta como pendenciada (com o protocolo).

## hc-2026.10.20-1 (20/10/2026) — hapvida-check cc8ad17 + lifetools 55c6432 · reverter: hc-2026.10.19-2
- Motor 0.4.6: pedido cancelado pela Hapvida só com 205/206 e linha que não voltou da Hapvida sobem de novo no reenvio.
- Reenvio automático nunca para calado: qualquer falha da conferência vira retentativa (30 min); carga AUTOMATICO sem
  desfecho há 1h entra sozinha na retentativa (criadas a partir de 20/10); recusa definitiva vira evento REENVIO_RECUSADO.
- Vigia da inclusão: pedido cancelado pela Hapvida roda o motor de novo; no fim manda o relatório de 49 colunas
  (Status + Problema) só com as vidas da inclusão.
