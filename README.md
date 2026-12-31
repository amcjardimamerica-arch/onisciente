# Onisciente e Cadê o Queijo

Fiscalização do dinheiro público de Goiânia, a partir de documentos oficiais.

- **Onisciente** (`onisciente/`) segue o dinheiro de ponta a ponta: de onde
  veio, por onde passou, que contrato o prendeu, a quem foi pago e se a conta
  foi prestada. É uma trilha, não um cartório: funciona sozinho, sem validação
  humana travando, e trata a falta de um documento que a lei manda publicar
  como alerta de descumprimento de transparência.
- **Cadê o Queijo** (`cadeoqueijo/`) é o motor que já roda toda semana sobre a
  Assistência Social e o Conselho Municipal (CMASGyn). O Onisciente lê o que
  ele produz e o aprimora; nada do que ele faz foi desligado.

> **Leia primeiro o arquivo [PERMISSOES.md](PERMISSOES.md).** O sistema não roda
> sem as credenciais e as duas confirmações que só você pode dar.

---

## Como o repositório está organizado

```
onisciente/          o sistema novo, em Python
  nucleo/            níveis de prova, selos, as nove estações, fichas, ausências, índice de integridade
  legal/             leitura do mapa legal (regras/mapa_legal.yml)
  rio/               fontes de recurso da STN, vinculação, receita por espécie e diferença da execução
                     (o nome da pasta é interno; nada do que se mostra usa a metáfora, decisão de 28/11/2026)
  conferencias/      preço, contrato e entrega, prestação de contas, padrões de gasto, verbas devidas
  pisos.py           pisos e tetos (saúde, educação, Fundeb, pessoal, Câmara, IGD) em cálculo próprio
  contas.py          prazos das contas do prefeito, do parecer e do julgamento
  lai.py             a escada da Lei de Acesso e os ofícios prontos
  tempo.py           a máquina do tempo (projeções sempre marcadas como projeção)
  adaptadores/       lê o que o Cadê o Queijo já produz
  coletores/         SICONFI e o acervo de leis (ctresb/leis e SILEG), com cadeia de custódia
  parecer/           o parecer mensal em HTML, com gráficos SVG próprios
cadeoqueijo/         o motor da Assistência Social (antes em src/ e scripts/)
regras/mapa_legal.yml  a régua: 21 regras com número, norma e endereço de cada uma das 70 normas
alvos/goiania.toml   o município fiscalizado (trocar o alvo é trocar este arquivo)
dominios/            o que entra em cada fiscalização: assistência (ativo), saúde e educação (prontos)
testes/              testes do Onisciente e a regressão dos sete erros históricos do Cadê o Queijo
docs/onisciente/     os pareceres publicados no painel
relatorios/onisciente/  o panorama em JSON e os ofícios de cada mês
config/ prompts/ corpus/ acervo/ estado/ dados/ relatorios/   como antes (os robôs gravam aqui)
```

## Como rodar

```
python -m onisciente verificar          # confere o mapa legal, o alvo e os domínios
python -m onisciente parecer            # parecer da última competência
python -m onisciente parecer --todas    # todos os pareceres do exercício
python -m onisciente coletar leis       # confere as normas federais no ctresb/leis (precisa de rede)
python -m onisciente coletar siconfi    # via federal dos pisos (precisa de rede)
python -m onisciente historico --desde 2024-11 --ate 2026-11   # liga os motores de busca no intervalo
python -m onisciente diagnostico        # refaz o diagnóstico a partir do banco, sem rede
python -m pytest                        # todos os testes, sem internet
```

Os robôs do GitHub já fazem isso sozinhos: o domingo gera o parecer do
Onisciente junto com a avaliação do Cadê o Queijo, o dia 1º confere as normas e
o SICONFI, e o fluxo **Qualidade** roda os testes a cada envio.

## Como o Onisciente fala

- **Selo** diz quanto a informação é certa: verde (duas vias oficiais batem),
  azul (uma via, ou vias que divergem), roxo (a lei manda publicar e não está
  publicado), vermelho (a fonte falhou na leitura).
- **Gravidade** diz quanto importa: crítica, alta ou média. O que está em ordem
  é omitido.
- **Verificação** diz o que a prova permite: confirmado só com duas fontes de
  níveis distintos; um nome igual nunca passa de indiciário; documento faltante
  é inconclusivo e vira ofício. O sistema nunca imputa crime.
- Dado de pessoa aparece como a fonte pública o divulgou: aberto quando ela publicou aberto, mascarado quando ela
  mascarou. O sistema não oculta nem altera (decisões P-01, P-03 e P-04).

---

# O motor do Cadê o Queijo

## O que ele faz

**Diariamente**, de segunda a sexta:

1. Baixa a edição do Diário Oficial do Município, preservando o PDF assinado.
2. Varre o acervo do CMASGyn — resoluções, plenárias, atas — versionando cada
   arquivo por SHA-256.
3. Recorta apenas os trechos que casam no léxico de gatilho. No texto do Diário,
   este motor antigo ainda troca NIS, RG, telefone e e-mail por uma marca
   (`config/termos.yml`); CPF e nome ficam como publicados.
4. Roda quinze verificações determinísticas sem custo de token.
5. Separa os trechos novos para a avaliação externa. Nenhum modelo é chamado
   (decisão A-01, `config/decisoes_usuario.yml`).
6. Expurga o que não referencia o conselho após trinta dias.
7. Emite boletim e abre issue quando há achado de severidade alta.

**Mensalmente**, no dia 1º: reconsolida o corpus normativo e abre um pull
request para a sua revisão.

---

## O que ele verifica

| Eixo | Regras |
|---|---|
| Publicidade das atas | Prazo regimental, acesso sem autenticação, formato legível por máquina, conteúdo mínimo com quórum e votação |
| Resoluções | Continuidade da numeração, publicação no Diário Oficial, **alteração silenciosa de ato já publicado**, pertinência temática, respaldo jurídico, padronização com norma federal |
| Entidades inscritas | Motivação do deferimento ou indeferimento, coerência entre inscrição e repasse do Fundo |
| IGD | Piso destinado ao controle social, dotação orçamentária específica, prestação de contas quadrimestral, transparência ativa, saldo sem reprogramação |
| Fundo e parcerias | Execução sem deliberação prévia, convocação da conferência no biênio |

A detecção de **alteração silenciosa** é o achado que nenhum acompanhamento
humano produz: comparação de hash entre versões do mesmo arquivo, com
arquivamento da versão anterior. A partir do dia em que o sistema entra em
operação, toda reedição retroativa de resolução ou ata fica documentada.

### Sobre o percentual do IGD

Regra aplicada, com a antinomia registrada:

- **Até 2025** — piso de 3%, conforme a Portaria MDS 1.041/2024, artigo 11,
  § 1º, e a Resolução CNAS 33/2012, artigo 121, inciso VII.
- **Desde janeiro de 2026** — piso de **10%** do valor repassado mensalmente
  pelo IGD/SUAS e pelo IGD/PBF, conforme o artigo 6º da Resolução CNAS/MDS
  202/2025, que revogou a Resolução CNAS 15/2014. O descumprimento sujeita o
  ente ao bloqueio dos repasses.

A Portaria MDS 1.041/2024 ainda enuncia 3%. A resolução do CNAS é posterior e
específica. A antinomia está anotada em `config/regras.yml` e pode ser arguida
conforme o interesse do caso.

---

## Avaliação

O sistema não avalia com inteligência artificial (decisão A-01, 31/12/2026). As
regras de economia de token, o roteamento de modelos e a fila de retomada estão
desligados. O dossiê de domingo e os trechos da semana saem prontos para a
avaliação feita fora daqui.

---

## Custo estimado

Regime estacionário, após a primeira semana de calibragem:

| Item | Volume diário | Observação |
|---|---|---|
| Edição do Diário Oficial | 1 | 40 a 80 páginas |
| Trechos após o filtro | 5 a 30 | O portão descarta acima de 95% |
| Chamadas de triagem | 5 a 30 | Batch, modelo mais barato |
| Chamadas de extração | 1 a 5 | Batch |
| Chamadas de validação | 0 a 3 | Síncronas, com corpus cacheado |
| Minutos de execução | 8 a 15 | Dentro dos 66 minutos diários do plano gratuito |

O item caro não é o token: é o reconhecimento óptico de edições escaneadas, que
consome processamento. Daí a regra R11.

---

## Fixação probatória

Cada documento é guardado como veio, íntegro. O PDF assinado do Diário Oficial
carrega a assinatura ICP-Brasil e a presunção do artigo 10, § 1º, da Medida
Provisória 2.200-2/2001 — presunção que só sobrevive no arquivo original. O
texto extraído por reconhecimento óptico é conveniência de busca, jamais o
documento que instrui a inicial.

O registro de estado guarda, para cada arquivo: URL de origem, instante da
coleta, SHA-256 e o histórico de versões. Mesmo o que é expurgado pela regra de
retenção deixa lápide — data, endereço e hash —, de modo que se possa provar
que naquela edição nada havia de relevante.

---
