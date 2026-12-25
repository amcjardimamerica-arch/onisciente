# Procurações de administradores e sócios: o que o Onisciente consegue validar

> Superado em parte pela decisão G-01 do titular (24/12/2026): nenhuma consulta paga. As certidões da JUCEG e a busca da CENSEC descritas abaixo não são caminho do Onisciente; vale só o que é gratuito.

Pesquisa de 03/12/2026, em resposta ao pedido de 01/12/2026: "Veja se tem como validar se existem procurações de administrador de alguma destas empresas".

O objetivo é descobrir se alguém, por procuração, age no lugar do administrador ou do sócio de uma empresa que contrata com a Prefeitura de Goiânia. Esse é um sinal clássico de "laranja": o nome registrado não é o de quem de fato manda.

Esta pesquisa não mudou nenhum código. Também não entrou em nenhum sistema com senha, não preencheu formulário e não resolveu verificação anti-robô.

---

## Resposta curta

**Não existe um índice público e gratuito de procurações que o sistema possa consultar sozinho.** Há três caminhos:

1. **Automático e gratuito, que já dá para fazer:**
   - Os campos de "representante legal" do quadro de sócios (QSA) nos dados abertos do CNPJ.
   - O documento do contrato publicado no PNCP. A Lei 14.133/21 obriga o contrato a dizer quem representa cada parte. Se quem assina pela empresa não está no QSA, isso é indício de procurador.
2. **Só por certidão paga, pedida por uma pessoa identificada:**
   - Na JUCEG, a procuração arquivada na Junta.
   - No cartório de notas, pela Central de Escrituras e Procurações (CEP/CENSEC), a procuração pública.
3. **Gratuito, mas por pedido:** um pedido pela Lei de Acesso à Informação (LAI) à Prefeitura, para receber a cópia da procuração que a empresa apresentou no processo da contratação.

---

## 1. JUCEG (Junta Comercial de Goiás) e REDESIM / gov.br

**O que mostra.**
- A procuração pode ser arquivada na Junta como ato próprio da empresa. A Tabela de Preços DARE 2026 da JUCEG traz o item "10.1. Procuração, Emancipação, Nomeação e Destituição de Gerente por Representante…" (código 310), com taxa de R$ 235,00 (normal) ou R$ 231,00 (ME/EPP). Quando arquivada, ela entra no histórico de atos da empresa.
- O Portal de Serviços mostra esse histórico (data, evento, arquivamento e protocolo) quando se pede uma certidão de inteiro teor. O manual da JUCEG diz que, ao escolher a empresa, "o histórico da empresa" aparece para escolher os atos.

**Certidões e preços (Tabela 2026).**

| Certidão | O que traz | Preço (normal / ME e EPP) | Prazo |
|---|---|---|---|
| Simplificada | "resumo com informações atualizadas da empresa, com base nos atos arquivados" | R$ 77,00 / R$ 76,00 | até 1 dia útil |
| Inteiro teor | "cópia fiel dos atos arquivados", cobrada por ato | Sociedade empresária limitada: R$ 77,00 / R$ 76,00; empresário: R$ 41,00 / R$ 39,00; S.A.: R$ 157,00 | até 4 dias úteis |
| Específica | De atos arquivados e de existência de empresas por CPF; certifica até três informações por ato | R$ 157,00 / R$ 154,00 | — |
| Consulta ao prontuário | Busca por ato arquivado | R$ 77,00 / R$ 76,00 | agendada |

**Acesso.**
- Não há consulta gratuita e sem login aos atos arquivados.
- O FAQ 2025 da JUCEG manda pedir certidão pelo Portal do Empreendedor Goiano, com "login com sua conta gov.br". As unidades da Junta "não realizam a emissão de certidões".
- O Portal de Serviços entra pelo gov.br (SSO).
- O pagamento é por DARE.
- Não achei API nem download em massa dos atos arquivados. O portal de dados abertos de Goiás aparece no site da JUCEG, mas nada nele indica que publique atos arquivados.

**Base legal da publicidade.**
- O Artigo 29 da Lei 8.934/94 diz: "Qualquer pessoa, sem necessidade de provar interesse, poderá consultar os assentamentos existentes nas juntas comerciais" e obter certidões, mediante pagamento do preço devido.
- O Artigo 32, inciso II, alínea "e", da mesma lei permite arquivar atos ou documentos "que possam interessar ao empresário e às empresas mercantis". A procuração entra aqui.

**Dá para rodar sozinho no GitHub Actions?** Não. Exige conta gov.br de uma pessoa e pagamento por DARE. A Junta valida documentos de graça (servicos.juceg.go.gov.br/validardocumento), mas só a partir do protocolo e do código de segurança de uma certidão que alguém já tenha.

**Limite importante.** Só aparece aqui a procuração que a empresa decidiu arquivar na Junta. A procuração passada só em cartório, ou só por documento particular, não aparece.

---

## 2. Receita Federal: dados abertos do CNPJ (QSA)

**O que mostra.** Segundo o dicionário oficial (cnpj-metadados.pdf), o arquivo `Socios*.zip` é um CSV sem cabeçalho, separado por `;`, com 11 colunas nesta ordem:

1. CNPJ básico
2. Identificador de sócio (1 = pessoa jurídica, 2 = pessoa física, 3 = estrangeiro)
3. Nome do sócio ou razão social
4. CNPJ ou CPF do sócio, com o CPF mascarado
5. Qualificação do sócio ("código da qualificação do sócio")
6. Data de entrada na sociedade
7. País
8. **Representante legal**: "número do CPF do representante legal", mascarado
9. **Nome do representante**: "nome do representante legal"
10. **Qualificação do representante legal**: "código da qualificação do representante legal"
11. Faixa etária

O arquivo `Empresas*.zip` tem a coluna "Qualificação do responsável" ("qualificação da pessoa física responsável pela empresa"). As descrições dos códigos estão em `Qualificacoes.zip`.

**O código 17 é "Procurador".** Isso está confirmado no Anexo VIII do ADE CORAT 54/2006 (tabela de natureza jurídica e qualificação do responsável). O 17 aparece como responsável obrigatório em:
- 212-7: sociedade em conta de participação (17 ou 31)
- 217-8: estabelecimento no Brasil de sociedade estrangeira
- 219-4: empresa binacional
- 221-6: empresa domiciliada no exterior
- 320-4 e 321-2: fundação ou associação estrangeira

Para a sociedade limitada (206-2), o responsável é só Administrador (05) ou Sócio-Administrador (49).

**O que isso quer dizer.**
- O "representante legal" do QSA não é o procurador comum do administrador. É a representação obrigatória de:
  - sócio residente ou domiciliado no exterior, por procurador no Brasil (código 17);
  - sócio menor ou incapaz, por pai, mãe, tutor ou curador.
- Mesmo assim, há dois sinais fortes de laranja que o sistema pode tirar daqui:
  - **sócio menor ou incapaz representado por um adulto**: a criança figura como sócia e quem age é o representante;
  - **sócio "estrangeiro" com procurador no Brasil** numa empresa local de serviço comum.
- As outras descrições de códigos (09 Curador, 14 Mãe, 15 Pai, 35 Tutor, 30 Sócio menor, 29 Sócio incapaz, 37/38 sócio no exterior) devem ser conferidas no `Qualificacoes.zip` que o coletor já baixa. Não consegui abrir o arquivo nesta sessão, porque o servidor de arquivos da Receita foi recusado pela rede daqui.
- A procuração eletrônica do e-CAC (quem representa a empresa perante a Receita) **não** está nos dados abertos. A página da Receita sobre sigilo fiscal libera como cadastral só "composição societária" e dados "que permitam sua identificação e individualização".

**Acesso.**
- O arquivo mensal é gratuito, sem login e sem verificação anti-robô. É servido pelo compartilhamento público da Receita (WebDAV), que já é a fonte principal do coletor `onisciente/coletores/cnpj.py`.
- A BrasilAPI espelha a mesma base, com estes campos:
  - `cpf_representante_legal`
  - `nome_representante_legal`
  - `codigo_qualificacao_representante_legal`
  - `qualificacao_representante_legal`
  - `qualificacao_do_responsavel`
- O comprovante de CNPJ no site da Receita não serve para robô, porque tem verificação humana.

**Base legal.**
- Portaria RFB 2.344/2011, Artigo 2º, § 1º, inciso I: os dados cadastrais, inclusive a "composição societária", não são protegidos por sigilo fiscal.
- Política de dados abertos do Governo Federal.

**Dá para rodar sozinho no GitHub Actions?** Sim. Já roda. O coletor lê em fluxo e só guarda os CNPJs contratados.

**O que já existe no código.** O coletor já grava `representante`, `representante_cpf` e `qualificacao_representante`. A conferência `onisciente/conferencias/empresas.py` já põe o representante legal na lista de pessoas da empresa como "gestão". **Falta o alerta próprio**, descrito na recomendação.

---

## 3. PNCP e Portal da Transparência de Goiânia

**O registro do contrato no PNCP não traz o nome de quem assinou pela empresa.** Os campos de `GET /api/consulta/v1/contratos` e de `GET /api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{sequencial}` incluem:
- `niFornecedor`
- `nomeRazaoSocialFornecedor`
- `dataAssinatura`
- `usuarioNome`, que o manual descreve como "Sistema que enviou o contrato", não como uma pessoa
- `niFornecedorSubContratado` e `nomeFornecedorSubContratado`

Não há campo de signatário, representante ou preposto.

**Mas o documento do contrato é publicado e baixa sem login.**
- Lista de documentos: `GET https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{sequencial}/arquivos`. Devolve, para cada arquivo, `sequencialDocumento`, `tipoDocumentoNome`, `titulo`, `url` e `dataPublicacaoPncp`.
- Arquivo: `GET …/arquivos/{sequencialDocumento}`.
- Testei a lista de documentos de um contrato de 2024 já usado na sondagem do projeto, e ela respondeu sem credencial. Vieram três arquivos: "Contrato" (Contratoassinadoextrato.pdf) e dois "Outros Documentos" (termo aditivo e extrato).
- Os termos de contrato (aditivos) têm endpoints próprios: seções 13.21 a 13.24 do manual.
- As atas de registro de preço têm endpoints de documentos na seção 12 do manual.

**Base legal.**
- Artigo 89, § 1º, da Lei 14.133/21: "Todo contrato deverá mencionar os nomes das partes e os de seus representantes…". Por isso o termo de contrato **tem de** trazer quem representa a contratada e com que qualidade (sócio, administrador ou procurador). Quando é procurador, os contratos costumam citar a procuração.
- Artigo 94 da Lei 14.133/21: a divulgação no PNCP é condição de eficácia do contrato e dos aditivos.
- Artigo 8º, § 1º, inciso IV, da Lei 12.527/11: transparência ativa dos contratos.

**Documentos de habilitação.** O PNCP publica o que o órgão sobe (edital, termo de referência, ata, contrato). A documentação de habilitação, onde fica a procuração do credenciamento, em regra não sobe. Ela fica no processo (SEI/Compras). Não achei a procuração de habilitação em nenhum endpoint público.

**Limites práticos.**
- Parte dos PDFs é digitalizada ou assinada como imagem e pede OCR (tesseract no runner).
- Quando a assinatura é eletrônica (gov.br ou ICP-Brasil), o certificado embutido no PDF traz o nome do signatário. Isso pode ser lido sem OCR, com uma biblioteca de assinaturas de PDF.
- O PDF de contrato pode trazer CPF e RG do representante por extenso. Pela regra da titular, o dado fica como a fonte publica.

**Portal de Goiânia.** O coletor do TransWeb e do portal novo lê empenho, liquidação e pagamento por credor. Não achei, nas consultas configuradas (`alvos/portais/goiania.toml`), uma categoria de contratos com o termo assinado. Para o termo, o PNCP é a fonte.

**Dá para rodar sozinho no GitHub Actions?** Sim. É gratuito, sem login e sem verificação anti-robô. Nesta sessão a rede bloqueou o `curl` direto ao pncp.gov.br, mas a leitura pela ferramenta web funcionou. No runner do GitHub o acesso é direto.

---

## 4. Diário Oficial do Município de Goiânia e Diário Oficial do Estado

**Diário do Município.** Li quatro edições (23/09/2024, 29/11/2024, 13/06/2023 e 25/09/2025). Os extratos e despachos de aditivo identificam a contratada só pela razão social, às vezes pelo CNPJ, e citam como signatário só o secretário municipal. Exemplo: dois despachos de 25/09/2025 que autorizam aditivos a contratos de uma empresa de geoprocessamento. **Nenhum nomeou quem representa a empresa.**

O Diário é gratuito e lido pelo sistema (SILEG e Querido Diário), mas **não é fonte útil para procuradores**. Serve só para achar o número do contrato e depois ir ao PNCP.

**Diário do Estado.** Publica atos do Estado, não os contratos da Prefeitura. A relevância é baixa para este pedido. O que interessa do Estado é a JUCEG (item 1).

---

## 5. Cartórios de notas: CEP/CENSEC

**Norma.**
- O Provimento CNJ 194, de 26/05/2025, mudou o Artigo 273 do Código Nacional de Normas da Corregedoria Nacional. Ele manda o Colégio Notarial do Brasil informar "a existência ou não de escrituras e procurações" a qualquer interessado.
- A consulta pública abriu em 14/07/2025, pelo Busca CEP (buscacep.org.br).

**O que mostra.**
- "Somente" o nome do cartório, o número do livro e das folhas, e se o ato é escritura ou procuração pública.
- Fica "vedado o detalhamento da modalidade de negócio entabulado e demais informações relativas ao objeto ou partes" (Artigo 273, § 1º).
- **Não diz quem é o procurador.** Para saber, é preciso pedir certidão ao cartório e pagar emolumentos pela tabela de Goiás.

**Acesso.**
- Exige "Certificado Digital ICP-Brasil ou Certificado Digital Notarizado".
- A busca é feita com o nome completo e o **CPF completo** (ou CNPJ) da pessoa procurada.
- É cobrada por nome pesquisado: o Artigo 273, § 2º, permite cobrar 1/4 da média das certidões notariais do país. Cada consulta gasta um crédito, pago por cartão, boleto ou PIX.
- A consulta é identificada e auditável. O artigo do ConJur diz que a identificação barra a coleta automatizada.
- Quem consulta vira controlador de dados pela LGPD e precisa de base legal (Artigo 7º da Lei 13.709/18).

**Dá para rodar sozinho no GitHub Actions?** Não. Precisa de certificado digital de uma pessoa, pagamento por consulta e CPF completo. Os dados abertos do CNPJ só dão o miolo do CPF. É uma ferramenta para a titular usar caso a caso, como advogada, sobre um alvo já apontado pelo sistema.

---

## 6. Tribunais de Contas e Portal da Transparência federal

- **TCM-GO.** O sistema já lê a jurisprudência (API de acórdãos) e a lista de contas irregulares. Os acórdãos às vezes discutem sócios e administradores de licitantes de Goiânia. Exemplo: o Acórdão 4133/2024, sobre o Pregão Eletrônico 20/2023 da SEMAD, trata de um sócio administrador comum a duas empresas. Mas não há índice de procurações.
- **Colare (TCM-GO).** É o sistema em que o Município manda licitações e contratos ao TCM-GO. Não achei consulta pública nem dados abertos dele. Não confirmei se ele guarda o representante da contratada.
- **TCE-GO.** Fiscaliza o Estado, não a Prefeitura.
- **CEIS e CNEP (CGU).** Registram sanções da empresa e, às vezes, do sócio pessoa física. Não registram procuradores. O sistema já os baixa em massa (`onisciente/coletores/sancoes.py`). A API do Portal da Transparência pede uma chave gratuita cadastrada por e-mail. O download em massa não pede. Serve para uma checagem cruzada: o nome do procurador achado no contrato também é sancionado?

---

## Recomendação

### A. O que o sistema pode validar sozinho agora (gratuito, GitHub Actions)

1. **Representação no QSA (Receita).** Para cada CNPJ contratado, no arquivo `Socios` (colunas 8, 9 e 10) e no `Empresas` (qualificação do responsável), alertar quando:
   - a qualificação do representante legal é **17 (Procurador)**;
   - o sócio é **menor ou incapaz** e quem age é o representante (pai, mãe, tutor ou curador);
   - o sócio está **no exterior** com procurador no Brasil;
   - a qualificação do responsável da empresa é 17.

   Os códigos devem vir do `Qualificacoes.zip` do mesmo mês, nunca escritos à mão. Na BrasilAPI, os campos são `codigo_qualificacao_representante_legal`, `nome_representante_legal`, `cpf_representante_legal` e `qualificacao_do_responsavel`.

2. **Signatário do contrato fora do QSA (PNCP).** Este é o indício principal de procurador. Para cada contrato e ata de 2024 a 2026:
   - listar os documentos em `GET /api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{sequencial}/arquivos`;
   - baixar os de tipo "Contrato" e os termos aditivos em `…/arquivos/{sequencialDocumento}`;
   - guardar o hash de cada arquivo;
   - extrair o texto (camada de texto ou OCR) e o nome dos certificados de assinatura do PDF;
   - localizar o trecho da contratada ("representada por…", "por seu procurador…", "sócio-administrador…").

   Depois, comparar o nome do signatário com a chave que o sistema já usa (nome normalizado mais o miolo do CPF) contra sócios, administradores e representantes do QSA. Os alertas, do mais forte para o mais fraco:
   - **"assinante fora do QSA"**: indício de procurador;
   - **"contrato cita procuração"**;
   - **"mesmo assinante por CNPJs diferentes"**: indício de controlador oculto ou grupo. Isso se liga à tarefa de sobrenomes e parentesco já registrada.

   Ausência de PDF do contrato no PNCP vira alerta de transparência (Artigo 94 da Lei 14.133/21). Contrato sem nome do representante da contratada vira alerta de forma (Artigo 89, § 1º, da Lei 14.133/21).

3. **Checagem cruzada.** Rodar o nome do signatário contra CEIS e CNEP, e contra os QSAs das outras contratadas: procurador que é sócio de concorrente.

### B. O que só vem por pedido ou certidão

- **Pedido pela LAI à Prefeitura (gratuito).** Pedir a cópia da procuração e dos atos constitutivos apresentados na habilitação e na assinatura de cada contrato marcado no item A.2. O sistema já gera ofícios (`onisciente/oficios.py` e `onisciente/lai.py`). Não ter a resposta no prazo é alerta de transparência.
- **JUCEG (pago, com conta gov.br).**
  - Certidão específica de atos arquivados: R$ 157,00 ou R$ 154,00. Mostra se há procuração arquivada.
  - Certidão de inteiro teor do ato de procuração: R$ 77,00 ou R$ 76,00 por ato, para limitada.
  - É uma ação da titular, caso a caso. Não é robô.
- **Cartório (CEP/Busca CEP).** Precisa de certificado digital, de um crédito por nome e de CPF completo. Diz só se existe procuração pública, em que cartório, livro e folhas. O conteúdo exige certidão do cartório, com emolumentos. Também é caso a caso, sobre o sócio que o sistema já apontou.

### C. O que não serve para este fim

- Os extratos do Diário Oficial de Goiânia: não nomeiam o representante da contratada.
- O Diário Oficial do Estado.
- O comprovante de CNPJ no site da Receita: tem verificação humana. Use os dados abertos.
- O e-CAC: a procuração eletrônica é sigilosa.

---

## Fontes lidas nesta pesquisa

- Receita Federal, dicionário dos dados abertos do CNPJ: https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf
- ADE CORAT 54/2006, Anexo VIII (código 17 = Procurador): https://www.normasbrasil.com.br/norma/ato-declaratorio-executivo-54-2006_4426.html
- Receita Federal, informações não protegidas por sigilo fiscal: https://www.gov.br/receitafederal/pt-br/assuntos/orientacao-tributaria/sigilo-fiscal/informacoes-nao-protegidas-por-sigilo-fiscal-mas-protegidas-por-sigilo-funcional
- Manual da API de Consultas do PNCP 1.0: https://www.gov.br/pncp/pt-br/pncp/manuais/ManualPNCPAPIConsultasVerso1.0.pdf
- Manual de Integração do PNCP, consultar contrato: https://pncp.gov.br/manual/pt-br/latest/contrato_empenho/consultar_contrato_ou_empenho.html
- Manual de Integração do PNCP, documentos do contrato: https://pncp.gov.br/manual/pt-br/latest/contrato_empenho/consultar_todos_os_documentos_de_um_contrato_ou_empenho.html e https://pncp.gov.br/manual/pt-br/latest/contrato_empenho/consultar_documento_de_um_contrato_ou_empenho.html
- Teste real da lista de documentos de um contrato no PNCP: https://pncp.gov.br/api/pncp/v1/orgaos/04973965000111/contratos/2024/47/arquivos
- Lei 14.133/21, Artigo 89 comentado (TCE-SP): https://www.tce.sp.gov.br/legislacao-comentada/lei-14133-1o-abril-2021/89
- Lei 8.934/94 (Artigos 29 e 32): https://www.planalto.gov.br/ccivil_03/leis/l8934compilado.htm
- JUCEG, perguntas frequentes 2025: https://goias.gov.br/juceg/wp-content/uploads/sites/42/2025/07/Perguntas-frequentes-2025.pdf
- JUCEG, manual da certidão de inteiro teor: https://goias.gov.br/juceg/wp-content/uploads/sites/42/2021/09/manualCertidaoInteiroTeor-b7b.pdf
- JUCEG, Tabela de Preços DARE 2026: https://goias.gov.br/juceg/wp-content/uploads/sites/42/2025/12/tabela_de_precos_2026.pdf
- JUCEG, página inicial e Certidão WEB: https://goias.gov.br/juceg e https://goias.gov.br/juceg/certidaoweb/
- gov.br, serviços estaduais da JUCEG (inteiro teor e simplificada): https://www.gov.br/en/state-services/servico_estadual?id=17935 e https://www.gov.br/en/state-services/servico_estadual?id=17937
- Provimento CNJ 194/2025 (DJe CNJ, via TSE): https://sintse.tse.jus.br/documentos/2025/Mai/27/diario-da-justica-eletronico-cnj/provimento-no-194-de-26-de-maio-de-2025-altera-o-codigo-nacional-de-normas-da-corregedoria-nacional-de-justica
- Colégio Notarial, abertura da CEP: https://www.notariado.org.br/cep-sera-aberta-para-consulta-publica-a-partir-de-14-de-julho/
- IRIB, consulta pública da CEP: https://www.irib.org.br/noticias/detalhes/cnb-abre-consulta-publica-para-informacoes-de-milhoes-de-escrituras-e-procuracoes
- ConJur, CEP e LGPD: https://www.conjur.com.br/2025-jul-23/central-de-escrituras-e-procuracoes-e-lgpd-entre-publicidade-e-privacidade/
- Diário Oficial de Goiânia, edições lidas:
  - https://www.goiania.go.gov.br/Download/legislacao/diariooficial/2024/do_20241129_000008427.pdf
  - https://www.goiania.go.gov.br/Download/legislacao/diariooficial/2024/do_20240923_000008382.pdf
  - https://www.goiania.go.gov.br/Download/legislacao/diariooficial/2023/do_20230613_000008064.pdf
  - https://www.goiania.go.gov.br/Download/legislacao/diariooficial/2025/do_20250925_000008630.pdf
- TCM-GO, Acórdão 4133/2024 (Pregão Eletrônico 20/2023 da SEMAD): https://www10.goiania.go.gov.br/DadosINTER/PUBLIC/PREG%c3%83OELETR%c3%94NICO-SEMAD/2023/arq_5723352.pdf

**Não consegui ler:**
- A página de notícia do CNJ sobre a CEP (erro do site).
- A página da Legisweb (limite de acesso).
- As fichas de serviço no go.gov.br (a página só carrega com script).
- O servidor de arquivos da Receita, a BrasilAPI e a minhareceita (recusados pela rede desta sessão).
- O texto do PDF do contrato no PNCP: veio como binário, então não confirmei como ele nomeia o signatário.
