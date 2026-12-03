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

**Módulo** `onisciente/conferencias/licitacao.py`, ligado a `compras.conferir` (os achados entram na mesma lista,
nas mesmas fichas e no selo, dimensões 8 e 9). Classifica cada contratação do PNCP e cada empenho do portal pela
modalidade que a própria fonte declara (pregão, concorrência, concurso, leilão, diálogo competitivo, dispensa,
inexigibilidade, credenciamento, e as extintas convite, tomada de preços e RDC) e pelo regime legal: no PNCP pelo
amparo; no portal pelo ano do processo (até 2020, Lei 8.666/1993 ou Lei 10.520/2002; de 2021 a 2023, transição; de
2024 em diante, Lei 14.133/2021). O contrato herda a modalidade da contratação de que nasceu. Escopo: de 2024 em
diante (decisão R-01; o módulo `escopo` é lido quando existir).

**Tela** `licitacao.html` ("Licitação e modalidade", grupo Contratação do menu, um clique do início; tema da etapa
Contratação na página inicial): quadro por modalidade e regime (PNCP e portal), por órgão, por regime legal, amparos,
alertas por tipo e contratos publicados fora do prazo, com seletor de ano. Cada valor abre a leitura de origem
(coleta do PNCP ou linha do portal) com o hash.

**Mapa legal**: regras `PUBLICACAO-PNCP` (prazo de 20 e 10 dias úteis, lido pela conferência), `MODALIDADE-REGIME`
e `AMPARO-DIRETA`.

**Alertas** (indício, nunca acusação; ficha com como deveria ser, norma, providência e prova), no banco real de
03/12/2026, 2024 a 2026:

| Código | Alerta | 2024 | 2025 | 2026 | Total | Valor |
|---|---|---:|---:|---:|---:|---:|
| PRC-LIC01 | Despesa sem licitação nem contratação direta publicada | 4 | 34 | 36 | 74 | R$ 60.949.953,58 |
| PRC-LIC02 | Licitação declarada no portal e não publicada no PNCP | 8 | 9 | 38 | 55 | R$ 148.598.840,34 |
| PRC-LIC03 | Contrato pago e não publicado no PNCP | 0 | 4 | 33 | 37 | R$ 42.640.589,26 pagos |
| PRC-LIC04 | Contratos publicados no PNCP depois do prazo (por órgão e mês; 1.156 contratos) | 14 | 17 | 52 | 83 | R$ 1.504.554.406,21 |
| PRC-LIC05 | Amparo fora das hipóteses (Lei 13.303/2016 no IMAS) | 0 | 0 | 1 | 1 | R$ 2.049.543,36 |
| PRC-LIC06 | Amparo da contratação direta não publicado | 0 | 0 | 0 | 0 | |
| PRC-LIC07 | Contratação pela lei de calamidade (Lei 14.981/2024) | 0 | 0 | 3 | 3 | R$ 113.286,92 |
| PRC-LIC08 | Dispensa por licitação deserta sem a licitação anterior | 0 | 1 | 29 | 30 | R$ 112.180.345,05 |
| PRC-LIC09 | Inexigibilidade de objeto que o Município licita | 3 | 0 | 6 | 9 | R$ 17.811.486,80 |
| PRC-FRAC02 | Fracionamento nas dispensas do portal | 0 | 5 | 12 | 17 | R$ 1.873.103,26 |
| PRC-LIC10 | Modalidade extinta em processo de 2024 em diante | 0 | 0 | 1 | 1 | R$ 5.000,00 |
| PRC-LIC11 | Pregão para obra | 0 | 0 | 0 | 0 | |
| PRC-LIC12 | Indenização a fornecedor sem contrato vigente | 0 | 2 | 11 | 13 | R$ 40.081.029,98 |

**Travas**: `testes/test_licitacao.py` (19 testes: fixtures para cada alerta, a classificação, o calendário, o quadro,
a tela a dois cliques, o mapa legal, a proposta de requisitos e um teste no banco real, pulado sem ele).
**Requisitos**: `config/requisitos_propostas/l-licitacao.yml` (itens 250 a 262).

**O que os dados ainda não sustentam**

* Atualização da frente M (03/12/2026): o coletor do PNCP passou a pedir todas as modalidades da tabela de domínio
  do PNCP (`onisciente/pncp_modalidades.py`, códigos 1 a 14), com marca própria no meta
  (`pncp_procura_modalidades`), e a guardar a data exata da publicação do contrato (`pncp_contratos_datas`) e as
  datas da contratação com o instrumento convocatório (`pncp_contratacoes_datas`). O banco ganha esses dados nas
  rodadas com rede depois da implantação, continuando de onde parar: até lá, os 65 contratos de 2024 em diante que
  apontam para contratação fora do banco continuam sem o prazo do art. 94, e o atraso dos contratos lidos antes
  segue medido pelo mês (o menor possível). A cobertura da tela diz quantos meses já foram procurados em todas as
  modalidades e quantos contratos já têm a data exata.
* A "contratação sem edital" ainda não vira alerta: pede a procura completa de todas as modalidades (para que a
  ausência da contratação no PNCP seja ausência e não falta de coleta), e os documentos do edital não são baixados.
* O portal não diz o inciso da dispensa: a dispensa que sozinha passa do limite não entra no fracionamento.
* 12 dos 29 órgãos do portal não casam com um CNPJ do PNCP (a Educação paga pelo fundo, a Assistência por outra
  pasta): para eles o cruzamento procura o fornecedor em qualquer órgão, e o recorte por secretaria não os mostra.
* Ficam fora da conferência e contados na cobertura: processo anterior a 2024 (4.131 empenhos), energia, água e
  esgoto (400), convênios e repasses (1.200), dispensas sem o ramo do objeto (508).
* Valores como a fonte publica (decisão P-01): uma inexigibilidade de postagem da Secretaria de Finanças aparece no
  PNCP homologada em R$ 6.286.800.000,00, e uma dispensa de limpeza urbana da Infraestrutura em R$ 7,26 bilhões; o
  quadro mostra os valores sem corrigi-los.
