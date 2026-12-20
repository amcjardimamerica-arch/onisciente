# Diagnóstico da coleta histórica (2024-01 a 2026-12)

Rodada de 2026-12-20T08:00:22+00:00. Banco: `dados/onisciente/historico.db`.

Vermelho é falha do sistema (a fonte não respondeu). Roxo é lacuna na fonte (ela respondeu e o dado não estava lá). As duas nunca se misturam.

## Motores

| Motor | Chamadas | Certas | Falhas | 429 | Tempo (s) |
|---|---:|---:|---:|---:|---:|
| Cadastro das empresas na Receita Federal (CNPJ e QSA) | 1355 | 1353 | 2 | 0 | 547.0 |
| Normas federais (ctresb/leis) | 21 | 21 | 0 | 0 | 3.7 |
| Cota-parte do Estado (Secretaria da Economia de Goiás) | 7 | 7 | 0 | 0 | 58.0 |
| Execução item a item no portal de Goiânia (TransWeb) | 656 | 656 | 0 | 0 | 450.0 |
| Repasses federais (FNAS) | 4 | 3 | 1 | 0 | 131.0 |
| FNDE (liberações da educação) | 1231 | 1231 | 0 | 0 | 963.6 |
| Fundo Nacional de Saúde (repasses fundo a fundo) | 53 | 53 | 0 | 0 | 190.0 |
| folha_goiania | 1723 | 1722 | 1 | 0 | 6190.5 |
| Portais e endereços configurados | 25 | 19 | 6 | 0 | 241.0 |
| Impedimentos (CEPIM e inidôneos do TCU) | 6 | 2 | 4 | 0 | 4.5 |
| indicadores | 9 | 6 | 3 | 0 | 269.7 |
| ipca | 2 | 2 | 0 | 0 | 1.6 |
| Matriz de Saldos Contábeis (SICONFI) | 35 | 35 | 0 | 0 | 58.9 |
| Contratações (PNCP) | 3238 | 3146 | 92 | 0 | 61171.4 |
| Documentos dos contratos no PNCP (quem assina pela contratada) | 4071 | 4071 | 0 | 0 | 6559.2 |
| Documentos das contratações no PNCP (edital, termo de referência, estudo técnico) | 6926 | 6926 | 0 | 0 | 7347.6 |
| Detalhe das compras e contratos (PNCP e Compras.gov.br) | 18837 | 18709 | 128 | 0 | 92192.8 |
| Diário Oficial pelo Querido Diário | 190 | 0 | 190 | 0 | 1060.4 |
| Empresas punidas (CEIS e CNEP) | 6 | 6 | 0 | 0 | 2.9 |
| SICONFI (Tesouro Nacional) | 29 | 29 | 0 | 0 | 28.4 |
| SICONFI pelos endereços antigos | 2 | 0 | 2 | 0 | 1.4 |
| Diário Oficial pelo índice do SILEG | 72 | 72 | 0 | 0 | 25.0 |
| Leis de Goiânia baixadas do SILEG | 47 | 47 | 0 | 0 | 23.7 |
| Procura das leis não localizadas no SILEG | 15 | 15 | 0 | 0 | 5.5 |
| Demonstrativo da educação (SIOPE) | 17 | 17 | 0 | 0 | 38.2 |
| Demonstrativo da saúde (SIOPS) | 18 | 18 | 0 | 0 | 27.9 |
| Decisões do TCM-GO | 12 | 6 | 6 | 0 | 23.2 |
| Decisões do TCU | 9 | 9 | 0 | 0 | 104.3 |
| Transferências constitucionais (Tesouro) | 2 | 2 | 0 | 0 | 21.1 |
| Transferegov (transferências especiais e convênios) | 1 | 1 | 0 | 0 | 5.0 |
| Transferências federais (Portal da Transparência) | 35 | 35 | 0 | 0 | 39.4 |

## O que entrou no banco

- **SICONFI:** 41628 itens; períodos por situação: {"entregue": 27}.
- **Diário Oficial:** edições somadas por via: {"querido_diario": 32, "sileg": 730}.
- **Repasses do FNAS:** 464 linhas, R$ 26.680.069,80.
- **PNCP:** 2792 contratações e 2288 contratos de órgãos do Município (62 da pasta da assistência).
- **Endereços configurados:** 19 de 25 abriram.

## Onde o sistema falha

1. **Repasses federais (FNAS): 1 de 4 chamadas falharam.** Erro mais comum: planilha do ano não publicada na página do FNAS (1 vezes). *Proposta:* Ver a tabela coletas do banco para os endereços exatos.
2. **Contratações (PNCP): 92 de 3238 chamadas falharam.** Erro mais comum: não tentado: 6 falhas de rede seguidas nesta fonte (86 vezes). *Proposta:* Ver a tabela coletas do banco para os endereços exatos.
3. **O Querido Diário não respondeu em 34 de 36 meses.** Meses: 2024-01 a 2026-10. Erro: HTTP 503. *Proposta:* Conferir o endereço da API e manter a outra via como reserva.
4. **Contratos do PNCP não lidos por inteiro em 2 meses.** Meses sem todos os órgãos lidos: 2026-11 a 2026-12. Órgãos sem nenhum mês lido: 0 de 32. *Proposta:* A API do PNCP leva cerca de 20 segundos por chamada: rodar de novo só o motor pncp, que continua dos órgãos já conhecidos.
5. **3 de 25 endereços configurados não abriram.** Painel de preenchimento de prestação de contas (HTTP 404); CNAS — Resoluções (Participa + Brasil) (TimeoutError: The read operation timed out); MDS — Índice de Gestão Descentralizada (HTTP 404) *Proposta:* Marcar cada um como morto em config/portais.yml com o substituto, ou corrigir o endereço.
6. **O coletor antigo do PNCP consulta o Brasil inteiro.** cadeoqueijo/coleta_pncp.py tira os CNPJs do Município de dados/destinatarios_2026.json, que não tem nenhum; sem CNPJ, pede todos os contratos do país e filtra por “GOIANIA” só nas 20 primeiras páginas. Por isso recebeu 429 e achou zero contratos. *Proposta:* Usar os órgãos descobertos pela coleta histórica (código IBGE) e consultar por CNPJ, mês a mês.

## Onde a fonte respondeu sem o dado

1. **O FNAS ainda não publicou a planilha 2026.** A página de extração de repasses não tem a planilha do ano. *Proposta:* Os repasses do ano ficam sem a via federal até a publicação; a coleta mensal confere de novo.
2. **Nenhum contrato do Município no PNCP em 3 meses.** Meses: 2024-01 a 2024-03. Órgãos procurados: 32. *Proposta:* A Lei 14.133/2021 (art. 94) manda divulgar o contrato no PNCP; confirmar no portal municipal antes de tratar como ausência.

## Onde o sistema pode melhorar

1. **O domínio educacao procura o anexo “RREO-Anexo 8”, que não veio do SICONFI.** Nenhum período coletado traz um anexo com esse número; a consulta volta vazia e a segunda via do piso fica sem dado. Provavelmente porque esse anexo nasce no SIOPE (educação, FNDE) e não chega à base de dados abertos do SICONFI (a conferir). *Proposta:* Ler o piso direto do SIOPE (educação, FNDE) e manter o SICONFI como conferência.
2. **O domínio saude procura o anexo “RREO-Anexo 12”, que não veio do SICONFI.** Nenhum período coletado traz um anexo com esse número; a consulta volta vazia e a segunda via do piso fica sem dado. Provavelmente porque esse anexo nasce no SIOPS (saúde, Ministério da Saúde) e não chega à base de dados abertos do SICONFI (a conferir). *Proposta:* Ler o piso direto do SIOPS (saúde, Ministério da Saúde) e manter o SICONFI como conferência.
3. **O índice do SILEG não tem edição em 1 meses.** Meses sem nenhuma edição: 2026-12. *Proposta:* Completar esses meses pela outra via do Diário Oficial.
4. **As duas vias do Diário Oficial contam edições diferentes em 36 meses.** Querido Diário × SILEG: 2024-01 (0 × 25); 2024-02 (0 × 20); 2024-03 (0 × 21); 2024-04 (0 × 25); 2024-05 (0 × 21); 2024-06 (0 × 21); 2024-07 (0 × 27); 2024-08 (0 × 22); 2024-09 (0 × 22); 2024-10 (0 × 22); 2024-11 (0 × 20); 2024-12 (0 × 20)… *Proposta:* Conferir edição a edição: a que falta numa via é lida pela outra, e a diferença persistente vira alerta de publicação incompleta.
5. **Sem repasse federal registrado em 12 meses.** Meses sem nenhuma linha de repasse para o município: 2026-01 a 2026-12. *Proposta:* Para os meses do ano corrente, usar o Portal da Transparência da União (transferências) como segunda via enquanto a planilha anual não sai.
6. **Matriz de saldos contábeis ainda não enviada: 2026-11.** O prazo (último dia do mês seguinte) ainda corre. *Proposta:* A coleta mensal confere de novo; passado o prazo, vira lacuna.
7. **O Tesouro ainda não publicou 2026-11 a 2026-12.** A planilha mensal das transferências constitucionais sai depois do mês. *Proposta:* A coleta mensal confere de novo.
8. **Não há verificação mensal em 25 dos 36 meses.** Meses sem verificação do Cadê o Queijo: 2024-01 a 2025-12, 2026-12. *Proposta:* Com o banco histórico, refazer as verificações retroativas desses meses (o motor antigo só roda o exercício corrente).
9. **O coletor antigo do FNAS só conhece as planilhas até 2025.** cadeoqueijo/coleta_federal.py tem os endereços escritos à mão e roda com anos=(2024, 2025) fixos. *Proposta:* Achar as planilhas na própria página do FNAS, como faz a coleta histórica.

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
| 2026-12 | ✓ | · |  |  |  | · | ✓ |
