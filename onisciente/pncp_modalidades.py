"""A tabela das modalidades de contratação do PNCP, num lugar só.

Fonte: Manual de Integração do PNCP (Portal Nacional de Contratações Públicas), tabela de domínio
"Modalidade de Contratação" (seção de tabelas de domínio), a mesma que o Manual das APIs de Consultas manda
usar no parâmetro ``codigoModalidadeContratacao`` de ``/api/consulta/v1/contratacoes/publicacao``. O PNCP
também a serve em ``https://pncp.gov.br/api/pncp/v1/modalidades`` (tabelas de domínio da API).

Conferência: os códigos 1 a 13 são os da tabela publicada no manual; o 14 ("Inaplicabilidade da
Licitação") entrou em versão posterior do manual e não pôde ser conferido sem rede quando esta lista foi
escrita (03/12/2026, a rede do ambiente recusa pncp.gov.br). Por isso o coletor (``historico``) tolera
código que a fonte recusa (a recusa fica registrada na coleta e no ``meta``) e guarda como a fonte
publica a contratação que vier com código ou nome fora desta tabela.

Convite, tomada de preços e RDC não estão no PNCP (são modalidades das leis revogadas em 30/12/2023):
só o portal da transparência do Município os declara.

Quem usa: ``historico`` (o que pedir ao PNCP e o código de cada nome) e ``conferencias.licitacao`` (a
prova de cada contratação, pela leitura do mês da modalidade).
"""

from __future__ import annotations

# Código → nome, como a tabela de domínio do PNCP publica.
MODALIDADES: dict[int, str] = {
    1: "Leilão - Eletrônico",
    2: "Diálogo Competitivo",
    3: "Concurso",
    4: "Concorrência - Eletrônica",
    5: "Concorrência - Presencial",
    6: "Pregão - Eletrônico",
    7: "Pregão - Presencial",
    8: "Dispensa de Licitação",
    9: "Inexigibilidade",
    10: "Manifestação de Interesse",
    11: "Pré-qualificação",
    12: "Credenciamento",
    13: "Leilão - Presencial",
    14: "Inaplicabilidade da Licitação",     # não conferido sem rede (ver acima)
}
# Os códigos que a rede não confirmou quando a lista foi escrita: pedidos como os outros, e a recusa tolerada.
NAO_CONFERIDOS: frozenset[int] = frozenset({14})

# As quatro modalidades que o coletor lia antes da ampliação (frente M, 03/12/2026). A marca ``pncp_procura``
# do ``meta`` diz os meses em que essas quatro foram lidas por inteiro; as outras têm marca própria.
ORIGINAIS: tuple[int, ...] = (6, 8, 9, 4)
# Todas, na ordem em que o coletor pede: as quatro de antes primeiro, depois as demais pelo código.
TODAS: tuple[int, ...] = ORIGINAIS + tuple(c for c in sorted(MODALIDADES) if c not in ORIGINAIS)
NOVAS: tuple[int, ...] = tuple(c for c in TODAS if c not in ORIGINAIS)

# Nome que a listagem devolve → código. A listagem nem sempre usa o nome do manual ("Dispensa" em vez de
# "Dispensa de Licitação"): os dois ficam.
CODIGO: dict[str, int] = {nome: cod for cod, nome in MODALIDADES.items()}
CODIGO.update({"Dispensa": 8, "Pré-Qualificação": 11, "Diálogo competitivo": 2,
               "Manifestação de interesse": 10, "Inaplicabilidade da licitação": 14})


def codigo(nome: str | None, codigo_publicado=None) -> int | None:
    """O código da modalidade: o que a fonte publicou (``modalidadeId``) ou, sem ele, o do nome."""
    try:
        if codigo_publicado not in (None, ""):
            return int(codigo_publicado)
    except (TypeError, ValueError):
        pass
    return CODIGO.get(str(nome or "").strip())
