# Diagnóstico da coleta histórica (2024-01 a 2027-01)

Rodada de 2026-12-31T19:33:37+00:00. Banco: `dados/onisciente/historico.db`.

Vermelho é falha do sistema (a fonte não respondeu). Roxo é lacuna na fonte (ela respondeu e o dado não estava lá). As duas nunca se misturam.

## Motores

| Motor | Chamadas | Certas | Falhas | 429 | Tempo (s) |
|---|---:|---:|---:|---:|---:|
| Cadastro das empresas na Receita Federal (CNPJ e QSA) | 42 | 42 | 0 | 0 | 1.0 |
| Normas federais (ctresb/leis) | 21 | 21 | 0 | 0 | 2.2 |
| Cota-parte do Estado (Secretaria da Economia de Goiás) | 7 | 7 | 0 | 0 | 62.6 |
| Execução item a item no portal de Goiânia (TransWeb) | 378 | 378 | 0 | 0 | 419.6 |
| Repasses federais (FNAS) | 5 | 3 | 2 | 0 | 130.2 |
| FNDE (liberações da educação) | 1231 | 1231 | 0 | 0 | 941.7 |
| Fundo Nacional de Saúde (repasses fundo a fundo) | 56 | 56 | 0 | 0 | 143.7 |
| folha_goiania | 1723 | 1722 | 1 | 0 | 6246.1 |
| Portais e endereços configurados | 25 | 12 | 13 | 0 | 349.0 |
| Impedimentos (CEPIM e inidôneos do TCU) | 5 | 2 | 3 | 0 | 3.5 |
| indicadores | 11 | 9 | 2 | 0 | 279.4 |
| ipca | 2 | 2 | 0 | 0 | 1.4 |
| Matriz de Saldos Contábeis (SICONFI) | 35 | 35 | 0 | 0 | 59.2 |
| Contratações (PNCP) | 4214 | 4214 | 0 | 0 | 71808.6 |
| Documentos dos contratos no PNCP (quem assina pela contratada) | 4109 | 4109 | 0 | 0 | 6602.1 |
| Documentos das contratações no PNCP (edital, termo de referência, estudo técnico) | 6952 | 6952 | 0 | 0 | 7373.8 |
| Detalhe das compras e contratos (PNCP e Compras.gov.br) | 20818 | 20754 | 64 | 0 | 114157.9 |
| Diário Oficial pelo Querido Diário | 76 | 26 | 50 | 0 | 722.3 |
| Empresas punidas (CEIS e CNEP) | 6 | 6 | 0 | 0 | 5.8 |
| SICONFI (Tesouro Nacional) | 29 | 29 | 0 | 0 | 26.2 |
| SICONFI pelos endereços antigos | 2 | 0 | 2 | 0 | 1.1 |
| Diário Oficial pelo índice do SILEG | 72 | 72 | 0 | 0 | 25.6 |
| Leis de Goiânia baixadas do SILEG | 48 | 47 | 1 | 0 | 41.0 |
| Procura das leis não localizadas no SILEG | 15 | 15 | 0 | 0 | 6.1 |
| Demonstrativo da educação (SIOPE) | 18 | 17 | 1 | 0 | 79.5 |
| Demonstrativo da saúde (SIOPS) | 18 | 18 | 0 | 0 | 27.0 |
| Decisões do TCM-GO | 12 | 4 | 8 | 0 | 120.0 |
| Decisões do TCU | 10 | 9 | 1 | 1 | 131.3 |
| Transferências constitucionais (Tesouro) | 2 | 2 | 0 | 0 | 17.6 |
| Transferegov (transferências especiais e convênios) | 1 | 1 | 0 | 0 | 5.9 |
| Transferências federais (Portal da Transparência) | 35 | 35 | 0 | 0 | 36.8 |

## O que entrou no banco

- **SICONFI:** 41628 itens; períodos por situação: {"entregue": 27}.
- **Diário Oficial:** edições somadas por via: {"querido_diario": 289, "sileg": 750}.
- **Repasses do FNAS:** 464 linhas, R$ 26.680.069,80.
- **PNCP:** 2806 contratações e 2317 contratos de órgãos do Município (62 da pasta da assistência).
- **Endereços configurados:** 12 de 25 abriram.

## Onde o sistema falha

1. **Repasses federais (FNAS): 2 de 5 chamadas falharam.** Erro mais comum: a fonte devolveu uma página de 247 bytes, não a página do FNAS (provável bloqueio do servidor a robôs) (1 vezes). *Proposta:* Ver a tabela coletas do banco para os endereços exatos.
2. **O Querido Diário não respondeu em 24 de 37 meses.** Meses: 2024-12 a 2026-10, 2027-01. Erro: não tentado: tempo do motor nesta rodada esgotado. *Proposta:* A rodada parou de chamar a fonte depois de falhas seguidas; rodar de novo só este motor.
3. **O índice do SILEG não respondeu em 1 de 37 meses.** Meses: 2027-01. Erro: não coletado. *Proposta:* Conferir o endereço da API e manter a outra via como reserva.
4. **O site do FNAS devolveu uma página curta no lugar do conteúdo.** pagina (conteúdo): a fonte devolveu uma página de 247 bytes, não a página do FNAS (provável bloqueio do servidor a robôs). *Proposta:* O servidor provavelmente barra robôs de nuvem. Pedir ao MDS a planilha por dados abertos, ou baixá-la pelo coletor diário que já guarda dados/repasses_federais.json.
5. **Saúde: 6º bimestre de 2026 não foi lido.** sem_periodo: o SIOPS não oferece o bimestre *Proposta:* Rodar de novo só o motor siops; se repetir, conferir a página de consulta do SIOPS.
6. **Contratos do PNCP não lidos por inteiro em 1 meses.** Meses sem todos os órgãos lidos: 2027-01. Órgãos sem nenhum mês lido: 0 de 32. *Proposta:* A API do PNCP leva cerca de 20 segundos por chamada: rodar de novo só o motor pncp, que continua dos órgãos já conhecidos.
7. **10 de 25 endereços configurados não abriram.** Painel de preenchimento de prestação de contas (HTTP 404); Tribunal de Contas dos Municípios do Estado de Goiás (URLError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1011)); Conselho Municipal de Assistência Social (URLError: [Errno -5] No address associated with hostname); CMASGyn — Plenárias e atas (URLError: [Errno -5] No address associated with hostname); CMASGyn — Entidades inscritas (URLError: [Errno -5] No address associated with hostname); CMASGyn — Conselheiros (URLError: [Errno -5] No address associated with hostname); CMASGyn — Legislação e regimento (URLError: [Errno -5] No address associated with hostname); TCM-GO — Diário Oficial de Contas (URLError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1011)); CNAS — Resoluções (Participa + Brasil) (TimeoutError: The read operation timed out); MDS — Índice de Gestão Descentralizada (HTTP 404) *Proposta:* Marcar cada um como morto em config/portais.yml com o substituto, ou corrigir o endereço.
8. **O coletor antigo do PNCP consulta o Brasil inteiro.** cadeoqueijo/coleta_pncp.py tira os CNPJs do Município de dados/destinatarios_2026.json, que não tem nenhum; sem CNPJ, pede todos os contratos do país e filtra por “GOIANIA” só nas 20 primeiras páginas. Por isso recebeu 429 e achou zero contratos. *Proposta:* Usar os órgãos descobertos pela coleta histórica (código IBGE) e consultar por CNPJ, mês a mês.

## Onde a fonte respondeu sem o dado

1. **Nenhum contrato do Município no PNCP em 3 meses.** Meses: 2024-01 a 2024-03. Órgãos procurados: 32. *Proposta:* A Lei 14.133/2021 (art. 94) manda divulgar o contrato no PNCP; confirmar no portal municipal antes de tratar como ausência.

## Onde o sistema pode melhorar

1. **Decisões do TCU pediu para ir mais devagar.** 1 respostas 429 (muitas requisições). *Proposta:* Aumentar a pausa entre chamadas e coletar em janelas menores, todo dia, em vez de tudo de uma vez.
2. **O domínio educacao procura o anexo “RREO-Anexo 8”, que não veio do SICONFI.** Nenhum período coletado traz um anexo com esse número; a consulta volta vazia e a segunda via do piso fica sem dado. Provavelmente porque esse anexo nasce no SIOPE (educação, FNDE) e não chega à base de dados abertos do SICONFI (a conferir). *Proposta:* Ler o piso direto do SIOPE (educação, FNDE) e manter o SICONFI como conferência.
3. **O domínio saude procura o anexo “RREO-Anexo 12”, que não veio do SICONFI.** Nenhum período coletado traz um anexo com esse número; a consulta volta vazia e a segunda via do piso fica sem dado. Provavelmente porque esse anexo nasce no SIOPS (saúde, Ministério da Saúde) e não chega à base de dados abertos do SICONFI (a conferir). *Proposta:* Ler o piso direto do SIOPS (saúde, Ministério da Saúde) e manter o SICONFI como conferência.
4. **As duas vias do Diário Oficial contam edições diferentes em 30 meses.** Querido Diário × SILEG: 2024-03 (22 × 21); 2024-05 (22 × 21); 2024-06 (23 × 21); 2024-07 (25 × 27); 2024-10 (25 × 22); 2024-12 (0 × 20); 2025-01 (0 × 24); 2025-02 (0 × 21); 2025-03 (0 × 20); 2025-04 (0 × 19); 2025-05 (0 × 20); 2025-06 (0 × 20)… *Proposta:* Conferir edição a edição: a que falta numa via é lida pela outra, e a diferença persistente vira alerta de publicação incompleta.
5. **Sem repasse federal registrado em 13 meses.** Meses sem nenhuma linha de repasse para o município: 2026-01 a 2027-01. *Proposta:* Para os meses do ano corrente, usar o Portal da Transparência da União (transferências) como segunda via enquanto a planilha anual não sai.
6. **Educação: 6º bimestre de 2026 ainda não publicado no SIOPE.** O prazo de 30 dias depois do bimestre ainda corre. *Proposta:* A próxima coleta confere de novo; passado o prazo, vira lacuna.
7. **O Tesouro ainda não publicou 2026-11 a 2026-12.** A planilha mensal das transferências constitucionais sai depois do mês. *Proposta:* A coleta mensal confere de novo.
8. **Não há verificação mensal em 2 dos 37 meses.** Meses sem verificação do Cadê o Queijo: 2026-12 a 2027-01. *Proposta:* Com o banco histórico, refazer as verificações retroativas desses meses (o motor antigo só roda o exercício corrente).
9. **O coletor antigo do FNAS só conhece as planilhas até 2025.** cadeoqueijo/coleta_federal.py tem os endereços escritos à mão e roda com anos=(2024, 2025) fixos. *Proposta:* Achar as planilhas na própria página do FNAS, como faz a coleta histórica.

## Cobertura mês a mês

✓ coletado com dado · · coletado sem dado · ✗ falhou · … ainda no prazo

| Mês | Diário (QD) | Diário (SILEG) | RREO | RGF | DCA | FNAS | PNCP |
|---|---|---|---|---|---|---|---|
| 2024-01 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
| 2024-02 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
| 2024-03 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
| 2024-04 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-05 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-06 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-07 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-08 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-09 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-10 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-11 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-12 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-01 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-02 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-03 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-04 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-05 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-06 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-07 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-08 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-09 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-10 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-11 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2025-12 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2026-01 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-02 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-03 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-04 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-05 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-06 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-07 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-08 | ✗ | ✓ | ✓ | ✓ |  | · | ✓ |
| 2026-09 | ✗ | ✓ | ✓ |  |  | · | ✓ |
| 2026-10 | ✗ | ✓ | ✓ |  |  | · | ✓ |
| 2026-11 | ✓ | ✓ |  |  |  | · | ✓ |
| 2026-12 | ✓ | ✓ |  |  |  | · | ✓ |
| 2027-01 |  |  |  |  |  | · | ✗ |
