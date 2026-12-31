# Decisões de arquitetura do Onisciente

Cada decisão tem a data, o que foi decidido, por quê e a trava (o teste que falha se a decisão
deixar de valer). Mudar uma decisão é registrar outra aqui, com a nova trava.

## 2026-11-27: o banco continua em SQLite (requisito 156, DuckDB ou Parquet)

**Decidido.** O banco histórico fica em SQLite (`dados/onisciente/historico.db`). Não migra para
DuckDB nem para Parquet agora.

**Por quê.** Medido em 27/11/2026 no banco real, com os dois anos coletados (2024-11 a 2026-11):

| Medida | Valor |
|---|---|
| Tamanho do arquivo | 69 MB |
| Maior tabela | `precos_referencia`, 176.057 linhas |
| Consulta de referência: preço homologado de cada item de catálogo, mês a mês, contra o preço nacional médio do mesmo catálogo (2.587 grupos) | 0,13 s |
| MSC por fonte e função (61.032 linhas) | 0,04 s |
| Diagnóstico completo do banco | 0,05 s |

O volume é pequeno para um banco colunar fazer diferença; as consultas do parecer e do
diagnóstico respondem em décimos de segundo. O SQLite vem com o Python, não pede pacote no
fluxo do GitHub (o contêiner de trabalho não instala nada), abre com qualquer ferramenta e
a coleta incremental da agenda (`onisciente/agenda.py`) usa `ATTACH` para somar uma janela
ao banco sem refazer nada. Com a série estendida até 2019 o banco deve ficar perto de 3,5
vezes o tamanho de hoje, cerca de 250 MB, ainda folgado.

**Quando rever.** Se o arquivo passar de 500 MB ou a consulta de referência passar de 2 s. (O limite de 500 MB foi revogado pela titular em 07/12/2026; ver a decisão de 07/12 acima.)
As duas medidas são a trava: `testes/test_agenda.py::test_sqlite_atende_o_tamanho_e_a_consulta_de_referencia`.
Se ela falhar, a decisão volta para a mesa (DuckDB lendo o próprio SQLite, ou Parquet por
exercício para as tabelas de itens e preços).

## 2026-12-07: todo dado pessoal das fontes públicas entra integral, sem ocultar nada (regra absoluta)

**Decidido pela titular**, 07/12/2026, 10:43Z (config/decisoes_usuario.yml, P-03): "Quero dados integrais e sem
qualquer alteração. [...] Faça e não em pergunte novamente de dados pessoais. Quero tudo conforme veio." Todo dado
de pessoa que as fontes públicas já lidas pelo sistema publicam (nome, CPF, RG, endereço, CEP, conta bancária e
qualquer outro) entra como a fonte publicou e vai ao parecer e ao site sem ser suprimido, ocultado, mascarado,
trocado por apelido ou hash, nem transformado. O sistema só avalia e interpreta; o rastreio prova que nada mudou.
Nenhuma pergunta antes de publicar nome vindo dessas fontes.

**O que mudou.** O sócio com o mesmo nome de servidor da folha sai com o nome (antes, "um(a) sócio" e a chave por
hash). As fichas da folha dizem quem: o efetivo do vencimento inicial pago abaixo do piso, cada conselheiro do
jeton acima do teto (os 31 pagamentos), os do teto no último mês e os do jeton fora da folha mensal. Os quadros
seguem contando por mês. O achado por nome continua dizendo "mesmo nome", porque a folha não publica CPF.

**Trava.** `testes/test_dado_integral.py` falha se a decisão sair do registro ou se um módulo voltar a ocultar o
nome (marca de anônimo, "um(a)", nome trocado por hash ou a espera de um sim para publicar nome);
`testes/test_folha_conferencias.py` e `testes/test_empresas.py` exigem os nomes no parecer.

## 2026-12-07: o banco não tem limite de tamanho (revoga o limite de 500 MB de 27/11)

**Decidido pela titular**, 07/12/2026, 10:01Z (config/decisoes_usuario.yml, B-01): "O limite do github deve ser
removido. O banco deve ter o tamanho necessário que for." O banco tem o tamanho que os dados completos pedirem,
e nada é cortado para caber. O SQLite continua: com a folha inteira (35 meses, 1.843.474 linhas) o banco chegou
a 815 MB e a consulta de referência segue abaixo de 2 s.

**O que continua.** O GitHub recusa qualquer arquivo acima de 100 MiB, e esse limite não é do sistema: cada
arquivo versionado fica abaixo de 95 MB, e as tabelas grandes vão em partes. A folha e o rastreio vão em gzip,
que é compressão sem perda (o dado volta inteiro); o SQLite de trabalho é remontado das partes a cada rodada.

**Trava.** `testes/test_agenda.py::test_sqlite_atende_o_tamanho_e_a_consulta_de_referencia` mede só a consulta
de referência (abaixo de 2 s); `testes/test_agenda.py::test_banco_sem_limite_de_tamanho_pela_decisao_b01`
falha se um limite de tamanho do banco voltar sem nova decisão; `testes/test_tamanho_dos_arquivos.py` guarda o
limite do GitHub por arquivo.

## 2026-11-27: as leis vêm do ctresb/leis e do Sileg direto, sem o leis-mcp (requisito 95)

**Decidido.** O leis-mcp (o servidor MCP do repositório ctresb/leis) não é usado e não é
preciso.

**Por quê.** O que o leis-mcp serve é o mesmo arquivo Markdown do repositório ctresb/leis, com
o cabeçalho que diz se a norma está revogada. O motor `normas` (`onisciente/historico.py`,
com `onisciente/coletores/leis.py`) já lê esse arquivo direto do endereço público
(`raw.githubusercontent.com/ctresb/leis/main/`) e confere o campo `revogada` de cada norma
citada no mapa legal, toda semana, no fluxo `onisciente-agenda-leis.yml`. As leis de Goiânia,
que o ctresb/leis não tem por inteiro, vêm do Sileg da Prefeitura, pelo endereço oficial de
cada norma e pelo índice do Sileg. Um servidor MCP exigiria um cliente MCP rodando no fluxo do
GitHub, uma dependência a mais sem nenhum dado a mais, e o sistema precisa rodar sozinho.

**Trava.** `testes/test_leis.py::test_leis_vem_do_ctresb_e_do_sileg_sem_leis_mcp`: o motor de
normas busca cada lei federal no endereço público do ctresb/leis e cada lei municipal no Sileg,
e nenhum código do Onisciente depende de MCP.

## 2026-11-28: sem a metáfora do rio; o painel se organiza pelas etapas do gasto (requisito 225)

**Decidido pelo dono.** "Remova essa merda de premissa de rio. Eu dei de exemplo como se fosse um fluxo
para a imagem visual e não para ser usado no sistema inteiro. O sistema deve ter uma premissa mais
organizada e fácil de entender, com poucos cliques. Não quero premissas literais, mas imagens para etapas
ou condições."

**O que mudou.**

* Nada do que se mostra (telas, menus, parecer, fichas, selos, documentação) usa a metáfora: rio,
  afluentes, nascente, foz, margens, leito, correnteza, "água vinculada/livre/parada", sangria. Cada coisa
  tem o nome técnico: origem do dinheiro, recurso vinculado ou livre, finalidade da lei, receita por
  espécie, diferença da execução, dedução do FUNDEB. `rio.html` virou `origem.html`.
* O painel se organiza pelas seis etapas do gasto público (origem do dinheiro, orçamento, contratação,
  liquidação, pagamento, prestação de contas). A página inicial abre com o diagrama das etapas; cada
  etapa mostra as três condições (conforme, alerta com a gravidade, sem dado) e leva à lista das suas
  desconformidades. Qualquer desconformidade fica a dois cliques da página inicial.
* Cada etapa e cada condição tem um ícone SVG próprio, desenhado uma vez em cada página e igual em todas.
* As treze páginas ficam (revisão no estudo de UX, seção 2).
* Os textos guardados antes da decisão (fichas dos panoramas, pareceres publicados) passam por
  `onisciente/linguagem.py::direto`, que troca só as expressões e não toca em número.

**O que fica interno com "rio".** O pacote `onisciente/rio/` e os seus nomes (`Rio`, `Afluente`,
`Margens`, `RioMunicipal`, `somarRio`), as chaves do panorama em JSON (`rio`, `afluentes`, `margens`), o
motivo `leito` dos desvios em `onisciente/rio/municipio.py`, o código da família `RIO` e o prefixo `RIO-`
dos códigos de ficha. São identificadores, não texto: trocá-los mudaria o formato dos panoramas já
publicados e os códigos das fichas, sem nada a ganhar para quem lê. A família `RIO` aparece para quem lê
como "Origem e fonte".

**Travas.** `testes/test_linguagem_direta.py` (a régua, a troca sem mexer em número, o parecer gerado e os
pareceres publicados sem metáfora) e, em `testes/test_telas.py`,
`test_nenhuma_metafora_nas_telas_nem_no_app`, `test_inicio_tem_o_diagrama_das_etapas_e_toda_ficha_a_dois_cliques`,
`test_cada_condicao_tem_o_seu_icone_igual_em_todas_as_paginas` e `test_selos_e_fichas_usam_o_icone_da_condicao`.

## 2026-12-06: o rastreio vai ao ramo comprimido em partes (decisão do titular)

**Decidido pelo titular** em 06/12/2026, 20:59Z, respondendo à pergunta "Troco a regra travada para o
rastreio ir comprimido em partes e refaço a coleta?": "Faça a divisão e implante remontando os dados.
Troque a regra e faça a coleta da folha".

**O que revoga.** A regra da guarda de 26/11/2026 (`testes/test_fluxos_banco_guarda.py`) de que o
`dados/onisciente/rastreio.db` vai ao ramo inteiro, no mesmo commit do banco.

**O que vale agora.**

* O rastreio por hash vai ao ramo em `dados/onisciente/rastreio/`: `esquema.json`, os selos em 16
  arquivos `rastreio_selos_<0-f>.jsonl.gz` (pelo primeiro dígito do hash) e um `.jsonl.gz` por tabela
  (`onisciente/rastreio_partes.py`).
* O `rastreio.db` é o SQLite de trabalho, fora do git: é remontado das partes antes de cada coleta e de
  cada leitura (`rastreio.anexar`, `partes.copiar_banco`), e a remontagem é conferida linha por linha.
* Todo fluxo do grupo `onisciente-banco` exporta as partes antes da guarda de tamanho, tira o
  `rastreio.db` do índice e envia a pasta inteira.
* Nenhum arquivo versionado pode passar de 95 MB. A guarda dos fluxos confere cada parte do rastreio, e
  uma trava nova confere todo arquivo do repositório.

**Por quê.** A coleta de 03/12/2026 (execução 47162831494) trouxe a folha por servidor de fevereiro de
2024 a novembro de 2026 e o rastreio chegou a 160 MB, acima da guarda de 95 MB: nada foi publicado. Sem
a folha, o rastreio do ramo principal já estava em 79 MB em 06/12/2026, crescendo de 0,2 a 4 MB por dia.
Em partes, o mesmo rastreio ocupa cerca de 48 MB em arquivos de cerca de 3 MB.

**Travas.** `testes/test_fluxos_banco_guarda.py` (cada fluxo exporta as partes antes da guarda, a guarda
confere as partes e pula o `rastreio.db`, o envio tira o `rastreio.db` do índice e adiciona a pasta,
o artefato leva a pasta), `testes/test_tamanho_dos_arquivos.py` (nenhum arquivo versionado acima de 95
MB e o `rastreio.db` fora do git) e `testes/test_rastreio_partes.py` (ida e volta linha por linha).

## 24/12/2026, 21:01Z: nenhuma consulta paga (G-01)

**O titular escreveu.** "Remova as consultas que são pagas / Todas informações devem ser gratuitas e deve ser
pesquisado na internet estas informações / Cartórios e juceg não vão ser pagos e geram custo"

**O que muda.**

* A tela JUCEG e procurações passa a se chamar Procurações e representantes. Sai a tabela das certidões pagas
  da JUCEG; cada empresa leva a fonte gratuita onde o motivo se confere (documentos do contrato no PNCP, quadro
  de sócios da Receita, folha e despesa publicadas, pedido gratuito pela Lei de Acesso).
* A conferência das procurações e o registro do CPF incompleto da fonte não indicam mais certidão da Junta,
  busca da CENSEC, cartório nem registro civil.
* Os requisitos 277 e 315 passam ao alcance gratuito e deixam de depender do titular.

**Trava.** `testes/test_gratuidade.py` falha se uma consulta paga voltar a uma tela, requisito, ofício ou
configuração.

## 31/12/2026: 2027 continua, dado público fica como a fonte divulgou, avaliação fora do sistema (R-02, P-04, A-01)

**O titular escreveu.** "1 continua / 2 se o dado é público e não mascarou mantenha como está. O critério de mascarar é
na divulgação e não na coleta, pois tratam-se de dados públicos / 3 não. avaliação deve ser feita de forma externa no
duet / Atualize os demais dados"

**O que muda.**

* **2027 (R-02).** O escopo começa em 2024 e não tem fim. Os anos lidos, os feriados de Goiânia e o último mês do
  intervalo saem do calendário. Antes, a verificação mensal de janeiro de 2027 parava com erro.
* **Dado de pessoa (P-04).** Confirma P-01 e P-03. Saem as frases do README, do PERMISSOES e da tela Contratos que
  prometiam ocultar o que a fonte divulgou.
* **Dado integral (P-05).** Dado encontrado é dado coletado, inteiro e sem alteração, também no motor do Cadê o Queijo.
  Saíram a troca de NIS, RG, telefone, e-mail e nome por marcas, a redução do servidor ao primeiro nome, o apagamento em
  30 dias e a pessoa física deixada de fora das emendas da União. Só um requerimento do interessado leva a anonimizar.
* **Avaliação (A-01).** O domingo publica o dossiê e o roteiro da avaliação; nenhum modelo é chamado em lugar nenhum, a
  retomada de hora em hora parou, e o dossiê deixa de aparecer como pendência.
* **Fotos de agosto.** O parecer repetia, como fato do dia, duas fotos do motor antigo de 26 e 27/08/2026 ("Diário
  Oficial sem edição desde 29/07/2026", "empenhos não publicados", "folha invisível"). Agora o banco desmente a foto: o
  que ele já leu não entra como achado nem como ausência, com a contagem e a data do que foi lido
  (`onisciente/adaptadores/atualidade.py`). A cobertura da trilha, que era zero fixo, é medida item a item pela mesma
  conta das outras secretarias.

**Trava.** `testes/test_decisoes_31_12.py`.

## 31/12/2026: o topo com a marca no painel branco e os botões sem rolagem (L-03)

**O titular escreveu.** "Quero as opções sem a barra de rolagem horizontal e não ocupe mais espaço do que ja está.
Coloque a logomarca do onisciente em um fundo branco (...) A logomarca deve ocupar a parte esquerda da barra superior de
navegação, componto verticalmente toda a extensão dela"

**O que muda.**

* A marca fica num painel branco à esquerda, da altura inteira da barra, com o escudo de 70 px no computador (eram 22 px sobre o azul).
* As seis etapas do gasto viram setas encaixadas, numeradas, cada uma com a cor que já tem na Constelação. As
  ferramentas vêm depois. Todo botão tem ícone, nome e o total de alertas; o da tela atual fica branco.
* A linha de alertas mostra os temas que cabem. Todos os 14, por etapa, abrem em "Todos os temas".
* A entrada ganhou o botão dos Portais, que só existia no detalhe.
* Abaixo de 1.260 px as ferramentas mostram só o ícone e a contagem; abaixo de 1.020 px, ficam no Menu.

| Largura | Entrada, antes | Entrada, agora | Contratos, antes | Contratos, agora |
|---|---|---|---|---|
| 1440 px | 105 px | 101 px | 162 px | 101 px |
| 1280 px | 138 px | 101 px | 162 px | 101 px |
| 1100 px | 138 px | 98 px | 196 px | 98 px |
| 390 px | 500 px | 96 px | 537 px | 174 px |

**Trava.** `testes/test_telas.py` e `testes/test_constelacao.py`.
