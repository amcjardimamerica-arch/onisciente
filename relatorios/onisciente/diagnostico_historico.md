# Diagnóstico da coleta histórica (2024-01 a 2026-12)

Rodada de 2026-12-29T09:27:17+00:00. Banco: `dados/onisciente/historico.db`.

Vermelho é falha do sistema (a fonte não respondeu). Roxo é lacuna na fonte (ela respondeu e o dado não estava lá). As duas nunca se misturam.

## Motores

| Motor | Chamadas | Certas | Falhas | 429 | Tempo (s) |
|---|---:|---:|---:|---:|---:|
| Cadastro das empresas na Receita Federal (CNPJ e QSA) | 45 | 45 | 0 | 0 | 2.7 |
| Normas federais (ctresb/leis) | 21 | 21 | 0 | 0 | 2.2 |
| Cota-parte do Estado (Secretaria da Economia de Goiás) | 7 | 7 | 0 | 0 | 56.2 |
| Execução item a item no portal de Goiânia (TransWeb) | 435 | 435 | 0 | 0 | 436.2 |
| Repasses federais (FNAS) | 4 | 3 | 1 | 0 | 130.6 |
| FNDE (liberações da educação) | 1231 | 1231 | 0 | 0 | 937.1 |
| Fundo Nacional de Saúde (repasses fundo a fundo) | 53 | 53 | 0 | 0 | 100.0 |
| folha_goiania | 1723 | 1722 | 1 | 0 | 6176.3 |
| Portais e endereços configurados | 25 | 17 | 8 | 0 | 334.7 |
| Impedimentos (CEPIM e inidôneos do TCU) | 5 | 2 | 3 | 0 | 3.5 |
| indicadores | 11 | 9 | 2 | 0 | 177.9 |
| ipca | 2 | 2 | 0 | 0 | 6.6 |
| Matriz de Saldos Contábeis (SICONFI) | 35 | 35 | 0 | 0 | 58.5 |
| Contratações (PNCP) | 3999 | 3998 | 1 | 0 | 68800.0 |
| Documentos dos contratos no PNCP (quem assina pela contratada) | 4096 | 4096 | 0 | 0 | 6584.1 |
| Documentos das contratações no PNCP (edital, termo de referência, estudo técnico) | 6952 | 6952 | 0 | 0 | 7373.8 |
| Detalhe das compras e contratos (PNCP e Compras.gov.br) | 20127 | 20062 | 65 | 0 | 106082.6 |
| Diário Oficial pelo Querido Diário | 190 | 4 | 186 | 0 | 845.9 |
| Empresas punidas (CEIS e CNEP) | 6 | 6 | 0 | 0 | 3.3 |
| SICONFI (Tesouro Nacional) | 29 | 29 | 0 | 0 | 23.4 |
| SICONFI pelos endereços antigos | 2 | 0 | 2 | 0 | 0.9 |
| Diário Oficial pelo índice do SILEG | 72 | 72 | 0 | 0 | 25.1 |
| Leis de Goiânia baixadas do SILEG | 48 | 47 | 1 | 0 | 41.0 |
| Procura das leis não localizadas no SILEG | 15 | 15 | 0 | 0 | 6.1 |
| Demonstrativo da educação (SIOPE) | 17 | 17 | 0 | 0 | 34.2 |
| Demonstrativo da saúde (SIOPS) | 18 | 18 | 0 | 0 | 25.9 |
| Decisões do TCM-GO | 12 | 4 | 8 | 0 | 120.0 |
| Decisões do TCU | 10 | 9 | 1 | 1 | 131.3 |
| Transferências constitucionais (Tesouro) | 2 | 2 | 0 | 0 | 38.2 |
| Transferegov (transferências especiais e convênios) | 1 | 1 | 0 | 0 | 5.5 |
| Transferências federais (Portal da Transparência) | 35 | 35 | 0 | 0 | 36.5 |

## O que entrou no banco

- **SICONFI:** 41628 itens; períodos por situação: {"entregue": 27}.
- **Diário Oficial:** edições somadas por via: {"querido_diario": 37, "sileg": 750}.
- **Repasses do FNAS:** 464 linhas, R$ 26.680.069,80.
- **PNCP:** 2803 contratações e 2309 contratos de órgãos do Município (62 da pasta da assistência).
- **Endereços configurados:** 17 de 25 abriram.

## Onde o sistema falha

1. **Repasses federais (FNAS): 1 de 4 chamadas falharam.** Erro mais comum: planilha do ano não publicada na página do FNAS (1 vezes). *Proposta:* Ver a tabela coletas do banco para os endereços exatos.
2. **Contratações (PNCP): 1 de 3999 chamadas falharam.** Erro mais comum: RemoteDisconnected: Remote end closed connection without response (1 vezes). *Proposta:* Ver a tabela coletas do banco para os endereços exatos.
3. **O Querido Diário não respondeu em 34 de 36 meses.** Meses: 2024-01 a 2026-10. Erro: HTTP 503. *Proposta:* Conferir o endereço da API e manter a outra via como reserva.
4. **5 de 25 endereços configurados não abriram.** Painel de preenchimento de prestação de contas (HTTP 404); Tribunal de Contas dos Municípios do Estado de Goiás (URLError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1011)); TCM-GO — Diário Oficial de Contas (URLError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1011)); CNAS — Resoluções (Participa + Brasil) (TimeoutError: The read operation timed out); MDS — Índice de Gestão Descentralizada (HTTP 404) *Proposta:* Marcar cada um como morto em config/portais.yml com o substituto, ou corrigir o endereço.
5. **O coletor antigo do PNCP consulta o Brasil inteiro.** cadeoqueijo/coleta_pncp.py tira os CNPJs do Município de dados/destinatarios_2026.json, que não tem nenhum; sem CNPJ, pede todos os contratos do país e filtra por “GOIANIA” só nas 20 primeiras páginas. Por isso recebeu 429 e achou zero contratos. *Proposta:* Usar os órgãos descobertos pela coleta histórica (código IBGE) e consultar por CNPJ, mês a mês.

## Onde a fonte respondeu sem o dado

1. **O FNAS ainda não publicou a planilha 2026.** A página de extração de repasses não tem a planilha do ano. *Proposta:* Os repasses do ano ficam sem a via federal até a publicação; a coleta mensal confere de novo.
2. **Nenhum contrato do Município no PNCP em 3 meses.** Meses: 2024-01 a 2024-03. Órgãos procurados: 32. *Proposta:* A Lei 14.133/2021 (art. 94) manda divulgar o contrato no PNCP; confirmar no portal municipal antes de tratar como ausência.

## Onde o sistema pode melhorar

1. **Decisões do TCU pediu para ir mais devagar.** 1 respostas 429 (muitas requisições). *Proposta:* Aumentar a pausa entre chamadas e coletar em janelas menores, todo dia, em vez de tudo de uma vez.
2. **O domínio educacao procura o anexo “RREO-Anexo 8”, que não veio do SICONFI.** Nenhum período coletado traz um anexo com esse número; a consulta volta vazia e a segunda via do piso fica sem dado. Provavelmente porque esse anexo nasce no SIOPE (educação, FNDE) e não chega à base de dados abertos do SICONFI (a conferir). *Proposta:* Ler o piso direto do SIOPE (educação, FNDE) e manter o SICONFI como conferência.
3. **O domínio saude procura o anexo “RREO-Anexo 12”, que não veio do SICONFI.** Nenhum período coletado traz um anexo com esse número; a consulta volta vazia e a segunda via do piso fica sem dado. Provavelmente porque esse anexo nasce no SIOPS (saúde, Ministério da Saúde) e não chega à base de dados abertos do SICONFI (a conferir). *Proposta:* Ler o piso direto do SIOPS (saúde, Ministério da Saúde) e manter o SICONFI como conferência.
4. **As duas vias do Diário Oficial contam edições diferentes em 36 meses.** Querido Diário × SILEG: 2024-01 (0 × 25); 2024-02 (0 × 20); 2024-03 (0 × 21); 2024-04 (0 × 25); 2024-05 (0 × 21); 2024-06 (0 × 21); 2024-07 (0 × 27); 2024-08 (0 × 22); 2024-09 (0 × 22); 2024-10 (0 × 22); 2024-11 (0 × 20); 2024-12 (0 × 20)… *Proposta:* Conferir edição a edição: a que falta numa via é lida pela outra, e a diferença persistente vira alerta de publicação incompleta.
5. **Sem repasse federal registrado em 12 meses.** Meses sem nenhuma linha de repasse para o município: 2026-01 a 2026-12. *Proposta:* Para os meses do ano corrente, usar o Portal da Transparência da União (transferências) como segunda via enquanto a planilha anual não sai.
6. **O Tesouro ainda não publicou 2026-11 a 2026-12.** A planilha mensal das transferências constitucionais sai depois do mês. *Proposta:* A coleta mensal confere de novo.
7. **Não há verificação mensal em 1 dos 36 meses.** Meses sem verificação do Cadê o Queijo: 2026-12. *Proposta:* Com o banco histórico, refazer as verificações retroativas desses meses (o motor antigo só roda o exercício corrente).
8. **O coletor antigo do FNAS só conhece as planilhas até 2025.** cadeoqueijo/coleta_federal.py tem os endereços escritos à mão e roda com anos=(2024, 2025) fixos. *Proposta:* Achar as planilhas na própria página do FNAS, como faz a coleta histórica.

## Cobertura mês a mês

✓ coletado com dado · · coletado sem dado · ✗ falhou · … ainda no prazo

| Mês | Diário (QD) | Diário (SILEG) | RREO | RGF | DCA | FNAS | PNCP |
|---|---|---|---|---|---|---|---|
| 2024-01 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
| 2024-02 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
| 2024-03 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
| 2024-04 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-05 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-06 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-07 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-08 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-09 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-10 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2024-11 | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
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
