# Avaliação: o Onisciente valida o cumprimento da licitação e a modalidade de cada contratação?

Pedido da titular, 01/12/2026: "faça a avaliação se o Onisciente tem validação de cumprimento de licitação e
qual a modalidade da contratação pública" e, faltando, criar a funcionalidade. Avaliação feita em 03/12/2026 sobre
o ramo `onis-l-licitacao` (cabeça de integração `b478867`) e o banco real `dados/onisciente/historico.db`
(escopo 2024 a 2026, decisão R-01).

## 1. O que já era validado antes desta frente

| Conferência | Onde | Base |
|---|---|---|
| Dispensa por valor acima do limite do ano (art. 75, I e II) | `onisciente/conferencias/compras.py`, `_dispensas`, linhas 300 a 322 | PNCP (`contratacoes_pncp` + `pncp_amparos`) |
| Dispensa no teto (98% do limite) | `compras.py`, linha 318 | PNCP |
| Fracionamento das dispensas publicadas (art. 75, § 1º) | `compras.py`, linhas 333 a 351 | PNCP, só dispensas publicadas |
| Emergencial acima de um ano, prorrogado ou recontratado (art. 75, VIII) | `compras.py`, `_emergenciais`, linhas 379 a 403 | PNCP |
| Aditivos acima de 25% / 50% (art. 125) | `compras.py`, `_aditivos`, linhas 406 a 443 | PNCP |
| Concentração em poucos fornecedores | `compras.py`, `_concentracao`, linhas 446 a 469 | PNCP |
| Preço contra a mediana nacional; notas fiscais | `compras.py`, linhas 472 a 605 | PNCP e Compras.gov.br |
| Credor recorrente pago sem contrato no PNCP | `onisciente/conferencias/execucao.py`, `_sem_contrato`, linhas 725 a 748 | portal de Goiânia x PNCP |
| Empresa aberta perto da licitação | `onisciente/conferencias/empresas.py`, linha 530 | Receita x PNCP |
| Limite de dispensa por ano (decretos) | `regras/mapa_legal.yml`, regra `DISPENSA-LIMITE`, linha 206 | mapa legal |

## 2. O que faltava

1. **A modalidade de cada contratação não era classificada nem mostrada.** O banco guarda a modalidade do PNCP
   (`contratacoes_pncp.modalidade`) e o amparo legal (`pncp_amparos.nome`, 2.592 de 2.592 lidos), e o portal de
   Goiânia publica, em cada empenho, a modalidade e o número do processo (`despesa_eventos.modalidade` e
   `licitacao`, coletados por `coletores/goiania_transweb.py`, linhas 1526 a 1531). Nenhuma conferência nem tela
   usava esses campos: o único uso era a lista crua de `painel_banco.py`, linha 45. Não havia quadro por
   modalidade, órgão e ano, nem o regime legal (Lei 14.133/2021 ou as leis revogadas em 30/12/2023).
2. **Despesa sem licitação**: o portal não era cruzado com o PNCP pela modalidade declarada no empenho. O
   `_sem_contrato` da execução (credor recorrente) ignora o limite de dispensa e a modalidade.
3. **Amparo legal fora das hipóteses**: `compras.inciso` (linha 106) só lê o inciso para a dispensa por valor;
   nenhuma conferência confere se o amparo cabe na modalidade (art. 28, 74 e 75), se veio informado, se usa a lei
   de calamidade (Lei 14.981/2024) ou a das estatais (Lei 13.303/2016), nem a inexigibilidade de objeto que o
   Município compra por licitação.
4. **Fracionamento só nas dispensas publicadas no PNCP**: as dispensas que só aparecem no portal ficavam fora.
5. **Publicação**: nenhuma conferência do art. 94 (o contrato só tem eficácia depois de publicado no PNCP, em 20
   dias úteis na licitação e 10 na contratação direta) nem da licitação ou do contrato citados no empenho e
   ausentes do PNCP.
6. **Modalidade incompatível**: nada conferia convite, tomada de preços ou RDC em processo de 2024 em diante
   (modalidades extintas pela revogação da Lei 8.666/1993 e da Lei 12.462/2011 em 30/12/2023) nem pregão para obra
   (art. 29, parágrafo único).
7. **Coleta**: a descoberta das contratações no PNCP lê só quatro modalidades (`historico.py`, linhas 72 a 77:
   pregão eletrônico, dispensa, inexigibilidade e concorrência eletrônica). Concurso, leilão, diálogo competitivo,
   credenciamento, pregão e concorrência presenciais não entram no banco; 70 contratos apontam para uma
   contratação que o banco não tem.

## 3. O que esta frente construiu

Ver a seção final, preenchida ao fim do trabalho.
