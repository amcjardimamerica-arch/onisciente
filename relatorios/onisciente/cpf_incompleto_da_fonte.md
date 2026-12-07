# CPF: o que a fonte publica incompleto (decisão P-02)

Nenhum CPF é mascarado pelo sistema. O que segue é o que a própria fonte publica mascarado, e onde buscar o CPF inteiro.

## Ainda mascarado pelo sistema (a reler da fonte)

- contratos_pncp.fornecedor: 1 linha(s)
- contratos_pncp.fornecedor_ni: 2 linha(s)

## Incompleto na fonte

- **cnpj_empresas.razao**: 5 linha(s), forma ***38708***. Fonte: Receita Federal, razão social do MEI (o CPF do titular no fim do nome vem mascarado). Publica inteiro: Despesa de Goiânia (Portal da Transparência): o favorecido MEI vem como NOME e CPF inteiro; PNCP, quando o MEI contrata como pessoa física (a_conferir).
- **cnpj_historico.valor**: 5 linha(s), forma ***38708***. Fonte: Receita Federal, razão social do MEI guardada no histórico da empresa. Publica inteiro: Os mesmos da razão social do MEI.
- **cnpj_socios.cpf_cnpj**: 2179 linha(s), forma ***820201**. Fonte: Receita Federal, quadro de sócios do CNPJ (dados abertos e as APIs que o repetem). Publica inteiro: Cruzamento no próprio banco: a mesma pessoa (nome e seis do meio) com o CPF inteiro no PNCP, na despesa de Goiânia, nas sanções ou no FNS; JUCEG: contrato social e alterações arquivados trazem o CPF inteiro do sócio (cópia de ato pode ser paga; só com o sim do usuário).
- **cnpj_socios.representante_cpf**: 2420 linha(s), forma ***000000**. Fonte: Receita Federal, quadro de sócios do CNPJ (representante legal do sócio). Publica inteiro: Cruzamento no próprio banco, como no sócio; JUCEG: o ato arquivado que nomeia o representante (pode ser pago; só com o sim do usuário).
- **contas_irregulares_tcm.cpf_parcial**: 94 linha(s), forma 07***.***-***. Fonte: TCM-GO, lista de responsáveis com contas julgadas irregulares. Publica inteiro: O acórdão do TCM-GO (inteiro teor) que julgou as contas (a_conferir); Pedido por LAI ao TCM-GO (texto preparado; só sai com o sim do usuário).
- **contas_irregulares_tcm.json**: 94 linha(s), forma 07***.***-***. Fonte: TCM-GO, a resposta da lista de contas irregulares guardada como veio. Publica inteiro: Os mesmos do cpf_parcial.

## Completáveis pelo cruzamento com outra fonte do banco

- cnpj_socios.cpf_cnpj: 27 de 2108 pessoas
- cnpj_socios.representante_cpf: 1 de 201 pessoas

Páginas e relatórios publicados com máscara do sistema: 47.
