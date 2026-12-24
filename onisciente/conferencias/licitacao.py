"""A licitação e a modalidade de cada contratação do Município (família PRC).

Pedido da titular de 01/12/2026: "faça a avaliação se o Onisciente tem validação de cumprimento de licitação e
qual a modalidade da contratação pública". A avaliação está em ``relatorios/onisciente/avaliacao_licitacao.md``.

Duas fontes dizem a modalidade, e as duas ficam como publicadas (decisão P-01: o sistema só cruza e valida):

* o PNCP: a modalidade de cada contratação (``contratacoes_pncp.modalidade``), em todas as modalidades da tabela
  do PNCP desde 03/12/2026 (``onisciente/pncp_modalidades.py``), e o amparo legal (``pncp_amparos.nome``); o
  contrato chega à modalidade pela contratação de que nasceu (``pncp_contratos_detalhe.compra_id`` ou, sem o
  detalhe, ``pncp_contratos_datas.compra_id``, da listagem de contratos);
* o portal da transparência de Goiânia: cada empenho declara a modalidade e o número do processo
  (``despesa_eventos.modalidade`` e ``licitacao``, cujos quatro últimos dígitos são o ano do processo).

Cada contratação é classificada pela modalidade e pelo regime legal: Lei 14.133/2021 (pregão, concorrência,
concurso, leilão, diálogo competitivo, dispensa do art. 75, inexigibilidade do art. 74, credenciamento do art. 79)
ou as leis revogadas em 30/12/2023 (Lei 8.666/1993, Lei 10.520/2002 e Lei 12.462/2011), cujos contratos continuam.

As conferências que não fecham viram achados (``compras.Achado``) e fichas de indício, nunca acusação:

* ``sem_licitacao``: o portal empenha a uma empresa, por dispensa, inexigibilidade ou "outros", acima do limite
  de dispensa do ano, e nenhuma contratação nem contrato dela com o órgão está no PNCP;
* ``licitacao_sem_pncp``: o empenho declara pregão, concorrência ou outra licitação de processo de 2024 em diante
  e nem a licitação nem o contrato da empresa estão no PNCP;
* ``contrato_sem_pncp``: o empenho cita um contrato de 2024 em diante, já pago, que o PNCP não tem;
* ``publicacao_atrasada``: o contrato saiu no PNCP depois do prazo do art. 94 (20 dias úteis na licitação, 10 na
  contratação direta), medido pela data exata da publicação quando o banco a tem (``pncp_contratos_datas``) e,
  sem ela, pelo menor atraso possível (o primeiro dia do mês da publicação);
* ``amparo_fora`` e ``amparo_ausente``: o amparo legal não cabe na modalidade (art. 28, 74 e 75) ou não veio;
* ``calamidade``: a contratação usa a lei de calamidade pública (Lei 14.981/2024);
* ``deserta_sem_licitacao``: dispensa pelo art. 75, III sem licitação deserta ou fracassada do órgão no ano anterior;
* ``inexigivel_com_concorrencia``: inexigibilidade de um objeto que o Município compra por licitação;
* ``fracionamento_despesa``: dispensas do portal do mesmo ramo, no mesmo órgão e exercício, acima do limite;
* ``modalidade_extinta``: convite, tomada de preços ou RDC em processo de 2024 em diante;
* ``pregao_obra``: pregão para obra (art. 29, parágrafo único);
* ``indenizacao``: o empenho paga indenização a empresa por serviço prestado sem contrato vigente.

O escopo é 2024 a 2026 (decisão R-01): os achados e o quadro começam no ano de ``escopo`` quando o módulo
existe, e em 2024 sem ele.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache

from .. import pncp_modalidades
from ..legal.mapa import MapaLegal, Regra
from ..nucleo.custodia import Original
from ..nucleo.indicios import Familia, Ficha, emitir
from ..nucleo.provas import Nivel

ANO_INICIAL_PADRAO = 2024     # decisão R-01 (só 2024, 2025 e 2026)
REVOGACAO = date(2023, 12, 30)  # Lei 14.133/2021, art. 193, II: Lei 8.666/1993, Lei 10.520/2002 e RDC revogados
PRAZO_LICITACAO = 20           # dias úteis (Lei 14.133/2021, art. 94, I)
PRAZO_DIRETA = 10              # dias úteis (art. 94, II)
JANELA_DESERTA = 365           # dias (art. 75, III: licitação realizada há menos de um ano)

# Elementos de despesa de compra de bem ou serviço: só eles contam na modalidade "Outros (Convênios...)",
# porque convênio e termo de parceria não se licitam, mas compra de empresa sim.
ELEMENTOS_DE_COMPRA = ("339030", "339032", "339033", "339037", "339039", "339040", "449039", "449040",
                       "449051", "449052")

# Natureza da empresa pelo nome, quando o banco não tem o cartão do CNPJ.
_EMPRESARIA = re.compile(r"\b(LTDA|EIRELI|S\.?\s?A\.?|S/A|EPP|ME|MEI|CONSORCIO|COMERCIO|INDUSTRIA)\b")
_SEM_FINS = re.compile(r"\b(ASSOCIACAO|FUNDACAO|IRMANDADE|SANTA CASA|CONGREGACAO|OBRAS SOCIAIS|SOCIEDADE "
                       r"BENEFICENTE|INSTITUTO|CENTRO ESPIRITA|CAIXA ESCOLAR|CONSELHO|SINDICATO|COOPERATIVA)\b")

# O que a modalidade "Outros" paga e não se licita: repasse, convênio, termo de parceria (o banco aparece como
# credor quando só intermedeia o repasse).
_REPASSE = re.compile(r"REPASSE|CONVENIO|SUBSIDIO|TERMO DE (COOPERACAO|FOMENTO|COLABORACAO)|PNAE|PISO SALARIAL")
# Serviço público concedido (energia elétrica, água e esgoto): a concessionária é única na área e o contrato é
# de adesão; não entra na conferência da licitação e fica contado na cobertura.
_CONCESSIONARIA = re.compile(r"ENERGIA ELETRICA|ILUMINACAO PUBLICA|COSIP|AGUA ?POTAVEL|ESGOTO|SANEAGO|EQUATORIAL")
# Inexigibilidade cuja exclusividade é da natureza do objeto (licença, subscrição ou assinatura do fabricante) ou
# que é a rede complementar do SUS (credenciamento): fora da conferência de competição.
_EXCLUSIVO = re.compile(r"LICENC|SUBSCRI|ASSINATURA|SOFTWARE|MAINFRAME|DIREITO DE USO|JORNAL|PERIODICO")
_SAUDE_COMPLEMENTAR = re.compile(r"ASSISTENCIA A SAUDE|SERVICOS MEDICOS|SERVICOS HOSPITALARES|QUALQUER INDIVIDUO|"
                                 r"COMPLEMENTAR DO SUS|REDE COMPLEMENTAR")
_EMERGENCIA = re.compile(r"EMERGEN|CALAMIDAD")
_CONTRATO_NO_HISTORICO = re.compile(r"CONTRATO\s*(?:N[º°O.]*\s*)?(\d{1,5})\s*/\s*(\d{4})")
_INDENIZACAO = re.compile(r"INDENIZ|SEM COBERTURA CONTRATUAL|RECONHECIMENTO DE DIVIDA|TERMO DE PAGAMENTO")
_PAGA_PESSOAL = re.compile(r"\b(FERIAS|RESCIS|SERVIDOR(ES)? (EXONERAD|APOSENTAD)|LICENCA[ -]PREMIO|FOLHA)\b")
_OBRA = re.compile(r"\b(EXECUCAO D[EA] OBRAS?|CONSTRUCAO D[EOA]S?|OBRAS? DE (ENGENHARIA|CONSTRUCAO|PAVIMENTA|"
                   r"REFORMA|AMPLIACAO|INFRAESTRUTURA|DRENAGEM|URBANIZACAO)|PAVIMENTACAO ASFALTICA|EDIFICACAO D)")
_COMPRA_DE_BEM = re.compile(r"\b(MATERIA[LI]S?|AQUISICAO|FORNECIMENTO|COMPRA|LOCACAO|REGISTRO DE PRECOS)\b")
_CREDENCIAMENTO = re.compile(r"CREDENCIA|CHAMAMENTO PUBLICO")
_ADESAO = re.compile(r"ADESAO|ATA DE REGISTRO|CARONA")
# Ramos em que a inexigibilidade é da natureza do objeto (inscrição em evento ou curso, o artista, o imóvel):
# não se confere a competição neles.
RAMOS_SEM_COMPETICAO = {"eventos", "capacitação", "passagens e viagens"}

# --- Modalidades -------------------------------------------------------------------------------

PREGAO, CONCORRENCIA, CONCURSO, LEILAO, DIALOGO = "Pregão", "Concorrência", "Concurso", "Leilão", "Diálogo competitivo"
DISPENSA, INEXIGIBILIDADE, CREDENCIAMENTO = "Dispensa", "Inexigibilidade", "Credenciamento"
# Lidas no PNCP desde a ampliação de 03/12/2026 (todas as modalidades da tabela do PNCP): os procedimentos
# auxiliares que o PNCP publica como modalidade (manifestação de interesse e pré-qualificação, art. 78) e a
# inaplicabilidade da licitação. Não são licitação nem contratação direta: o prazo do art. 94 medido para o
# contrato delas é o maior (20 dias úteis), o que só pode subestimar o atraso.
AUXILIAR, INAPLICAVEL = "Procedimento auxiliar", "Inaplicabilidade da licitação"
TOMADA, CONVITE, RDC = "Tomada de preços", "Convite", "RDC"
CONVENIOS, NAO_SE_APLICA, OUTRA = "Convênios e ajustes", "Não se aplica (pessoal, dívida, transferências)", "Outra"

LICITACOES = (PREGAO, CONCORRENCIA, CONCURSO, LEILAO, DIALOGO, TOMADA, CONVITE, RDC)
DIRETAS = (DISPENSA, INEXIGIBILIDADE, CREDENCIAMENTO)
EXTINTAS = (TOMADA, CONVITE, RDC)
ORDEM = (PREGAO, CONCORRENCIA, CONCURSO, LEILAO, DIALOGO, DISPENSA, INEXIGIBILIDADE, CREDENCIAMENTO, AUXILIAR,
         INAPLICAVEL, TOMADA, CONVITE, RDC, CONVENIOS, NAO_SE_APLICA, OUTRA)

# O que cada modalidade é na lei (a régua da tela).
NA_LEI = {
    PREGAO: "Lei 14.133/2021, art. 28, I, e art. 29 (bens e serviços comuns; não serve para obra)",
    CONCORRENCIA: "Lei 14.133/2021, art. 28, II (obras, serviços especiais e de engenharia, bens e serviços)",
    CONCURSO: "Lei 14.133/2021, art. 28, III (trabalho técnico, científico ou artístico)",
    LEILAO: "Lei 14.133/2021, art. 28, IV (alienação de bens)",
    DIALOGO: "Lei 14.133/2021, art. 28, V, e art. 32",
    DISPENSA: "Lei 14.133/2021, art. 75 (rol fechado de hipóteses)",
    INEXIGIBILIDADE: "Lei 14.133/2021, art. 74 (inviabilidade de competição)",
    CREDENCIAMENTO: "Lei 14.133/2021, art. 79 (procedimento auxiliar; contratação pelo art. 74, IV)",
    AUXILIAR: "Lei 14.133/2021, arts. 78, 80 e 81 (pré-qualificação e manifestação de interesse; não contratam)",
    INAPLICAVEL: "Contratação a que a licitação não se aplica, como o PNCP a publica (ex.: Lei 14.133/2021, art. 3º)",
    TOMADA: "Lei 8.666/1993, art. 22, II (revogada em 30/12/2023)",
    CONVITE: "Lei 8.666/1993, art. 22, III (revogada em 30/12/2023)",
    RDC: "Lei 12.462/2011 (revogada em 30/12/2023)",
    CONVENIOS: "Lei 13.019/2014 e Lei 14.133/2021, art. 184 (convênios, termos e ajustes)",
    NAO_SE_APLICA: "Despesa que não nasce de contratação (pessoal, dívida, transferências)",
    OUTRA: "Modalidade não reconhecida, ou contrato cuja contratação de origem o banco ainda não tem",
}

R14133 = "Lei 14.133/2021"
R8666 = "Lei 8.666/1993 (revogada; contrato anterior continua)"
R10520 = "Lei 10.520/2002 (revogada; contrato anterior continua)"
R12462 = "Lei 12.462/2011, RDC (revogada; contrato anterior continua)"
RTRANSICAO = "Transição: Lei 8.666/1993 ou Lei 14.133/2021 (processo de 2021 a 2023)"
REXTINTA = "Modalidade extinta em processo de 2024 em diante"
R13303 = "Lei 13.303/2016 (estatais)"
R14981 = "Lei 14.981/2024 (calamidade pública)"
RCONVENIO = "Convênios e parcerias (Lei 13.019/2014)"
RNATUREZA = "Sem contratação por natureza"
RNAOID = "Regime não identificado (sem o número do processo)"


def _norm(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.upper()).strip()


def modalidade_canonica(nome: str, objeto: str = "") -> str:
    """A modalidade pelo nome que a fonte publica (PNCP ou portal), na régua da Lei 14.133/2021."""
    n = _norm(nome)
    if not n:
        return OUTRA
    if n.startswith("PREGAO"):
        return PREGAO
    if n.startswith("CONCORRENCIA"):
        return CONCORRENCIA
    if n.startswith("CONCURSO"):
        return CONCURSO
    if n.startswith("LEILAO"):
        return LEILAO
    if n.startswith("DIALOGO"):
        return DIALOGO
    if n.startswith("DISPENSA"):
        return DISPENSA
    if n.startswith("CREDENCIAMENTO"):
        return CREDENCIAMENTO
    if n.startswith(("MANIFESTACAO DE INTERESSE", "PRE-QUALIFICACAO", "PRE QUALIFICACAO", "PREQUALIFICACAO")):
        return AUXILIAR
    if n.startswith("INAPLICABILIDADE"):
        return INAPLICAVEL
    if n.startswith("INEXIGIBILIDADE"):
        return CREDENCIAMENTO if _CREDENCIAMENTO.search(_norm(objeto)) else INEXIGIBILIDADE
    if n.startswith("TOMADA"):
        return TOMADA
    if n.startswith("CONVITE"):
        return CONVITE
    if n.startswith("REGIME DIFERENCIADO") or n == "RDC":
        return RDC
    if n.startswith("OUTROS") or "CONVENIO" in n:
        return CONVENIOS
    if n.startswith("NAO SE APLICA"):
        return NAO_SE_APLICA
    return OUTRA


def ano_do_processo(numero: str | None) -> int | None:
    """Os quatro últimos dígitos do número do processo no portal (``000900542025`` é o 90054/2025)."""
    d = re.sub(r"\D", "", str(numero or ""))
    if len(d) < 5:
        return None
    ano = int(d[-4:])
    return ano if 1990 <= ano <= 2035 else None


def regime(modalidade: str, *, ano_processo: int | None = None, amparo: str = "", fonte: str = "pncp") -> str:
    """O regime legal da contratação. No PNCP, o amparo diz a lei; no portal, o ano do processo."""
    if modalidade == NAO_SE_APLICA:
        return RNATUREZA
    if modalidade == CONVENIOS:
        return RCONVENIO
    a = _norm(amparo)
    if "13.303" in a:
        return R13303
    if "14.981" in a:
        return R14981
    if fonte == "pncp":
        return REXTINTA if modalidade in EXTINTAS else R14133
    if ano_processo is None:
        return RNAOID
    if ano_processo >= 2024:
        return REXTINTA if modalidade in EXTINTAS else R14133
    if ano_processo <= 2020:
        return {PREGAO: R10520, RDC: R12462}.get(modalidade, R8666)
    return R12462 if modalidade == RDC else RTRANSICAO


# --- Amparo legal --------------------------------------------------------------------------------

_ARTIGO = re.compile(r"ART\.?\s*(\d+)\s*(?:,\s*([IVXL]+)\b)?(?:\s*,\s*([A-Z])\b)?")


def artigo_do_amparo(nome: str | None) -> tuple[str, int | None, str]:
    """(lei, artigo, inciso) do amparo do PNCP: ``Lei 14.133/2021, Art. 74, III, f`` vira
    ('14.133', 74, 'III'). A lei vazia quando o amparo não diz."""
    n = _norm(nome)
    lei = next((x for x in ("14.133", "13.303", "14.981", "8.666", "10.520", "12.462", "13.019") if x in n), "")
    m = _ARTIGO.search(n)
    if not m:
        return lei, None, ""
    return lei, int(m.group(1)), (m.group(2) or "")


def amparo_cabe(modalidade: str, nome: str | None) -> tuple[bool, str]:
    """Se o amparo cabe na modalidade: (cabe, por quê). Calamidade e estatais têm conferência própria."""
    lei, art, inc = artigo_do_amparo(nome)
    if lei == "14.981":
        return True, "lei de calamidade"
    if modalidade == DISPENSA:
        if lei == "14.133" and art == 75:
            return True, ""
        return False, "a dispensa só cabe nas hipóteses do art. 75 da Lei 14.133/2021"
    if modalidade in (INEXIGIBILIDADE, CREDENCIAMENTO):
        if lei == "14.133" and art in (74, 79):
            return True, ""
        return False, "a inexigibilidade só cabe no art. 74 da Lei 14.133/2021"
    if modalidade == PREGAO:
        if lei == "14.133" and art == 28 and inc == "I":
            return True, ""
        return False, "o pregão é o art. 28, I, da Lei 14.133/2021"
    if modalidade == CONCORRENCIA:
        if lei == "14.133" and art == 28 and inc == "II":
            return True, ""
        return False, "a concorrência é o art. 28, II, da Lei 14.133/2021"
    return True, ""


# --- Calendário dos dias úteis --------------------------------------------------------------------

def _pascoa(ano: int) -> date:
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mes = (h + m - 7 * n + 114) // 31
    dia = (h + m - 7 * n + 114) % 31 + 1
    return date(ano, mes, dia)


@lru_cache(maxsize=None)
def feriados(ano: int) -> frozenset[date]:
    """Os feriados nacionais, os pontos facultativos de carnaval e Corpus Christi e os de Goiânia (24/5 e
    24/10). Contar dia demais como não útil só encurta o atraso medido: o alerta fica do lado do Município."""
    fixos = [(1, 1), (4, 21), (5, 1), (5, 24), (9, 7), (10, 12), (10, 24), (11, 2), (11, 15), (11, 20), (12, 25)]
    p = _pascoa(ano)
    moveis = [p - timedelta(days=48), p - timedelta(days=47), p - timedelta(days=46), p - timedelta(days=2),
              p + timedelta(days=60)]
    return frozenset([date(ano, m, d) for m, d in fixos] + moveis)


def dias_uteis(de: date, ate: date) -> int:
    """Dias úteis depois de ``de`` até ``ate`` (inclusive): o prazo do art. 94 conta da assinatura."""
    n, d = 0, de + timedelta(days=1)
    while d <= ate:
        if d.weekday() < 5 and d not in feriados(d.year):
            n += 1
        d += timedelta(days=1)
    return n


# --- Leitura ----------------------------------------------------------------------------------------

def ano_inicial() -> int:
    """O primeiro ano do escopo: ``escopo.PISO`` (decisão R-01), 2024 sem o módulo."""
    try:
        from .. import escopo  # type: ignore[attr-defined]
    except ImportError:
        return ANO_INICIAL_PADRAO
    for nome in ("PISO", "ANO_INICIAL", "PRIMEIRO_ANO", "ANO_MINIMO", "DESDE", "INICIO"):
        v = getattr(escopo, nome, None)
        if isinstance(v, int):
            return v
        if isinstance(v, str) and v[:4].isdigit():
            return int(v[:4])
        if isinstance(v, date):
            return v.year
    return ANO_INICIAL_PADRAO


def _tabela(con, nome: str) -> bool:
    from .. import partes
    return partes.tem_tabela(con, nome)


def _data(texto) -> date | None:
    try:
        return date.fromisoformat(str(texto)[:10]) if texto else None
    except ValueError:
        return None


def _raiz(documento) -> str:
    d = re.sub(r"\D", "", str(documento or ""))
    return d[:8] if len(d) == 14 else d


def _slug(t: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", _norm(t)).strip("-")[:48]


def _trecho(texto: str, n: int) -> str:
    """O começo do texto da fonte numa linha só (a quebra de linha da fonte não cabe na frase do achado)."""
    t = " ".join(str(texto or "").split())
    return t if len(t) <= n else t[:n].rstrip() + "…"


def _moeda(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@dataclass
class Compra:
    id: str
    mes: str
    modalidade_fonte: str
    modalidade: str
    orgao_cnpj: str
    orgao: str
    objeto: str
    valor: float
    amparo: str | None        # None: o amparo não foi lido; "": a publicação veio sem amparo
    publicacao: str = ""
    situacao: str = ""

    @property
    def ano(self) -> int:
        return int(self.mes[:4]) if self.mes[:4].isdigit() else 0


def ler_compras(con) -> list[Compra]:
    if not _tabela(con, "contratacoes_pncp"):
        return []
    amparos: dict[str, tuple] = {}
    if _tabela(con, "pncp_amparos"):
        amparos = {cid: (nome, pub) for cid, nome, pub in con.execute(
            "select compra_id, nome, data_publicacao from pncp_amparos")}
    # A data da publicação da contratação como a listagem do PNCP publica (ampliação de 03/12/2026): vale
    # quando o amparo não a trouxe.
    datas: dict[str, str] = {}
    if _tabela(con, "pncp_contratacoes_datas"):
        datas = {cid: str(pub or "")[:10] for cid, pub in con.execute(
            "select compra_id, data_publicacao from pncp_contratacoes_datas")}
    out = []
    for pid, mes, mod, cnpj, orgao, objeto, est, hom, sit in con.execute(
            "select pncp_id, mes, modalidade, orgao_cnpj, orgao, objeto, valor_estimado, valor_homologado, "
            "situacao from contratacoes_pncp"):
        nome, pub = amparos.get(pid, (None, ""))
        if pid in amparos and nome is None:
            nome = ""
        pub = pub or datas.get(pid, "")
        valor = hom if hom and hom > 0 else (est or 0.0)
        out.append(Compra(pid, mes or "", mod or "", modalidade_canonica(mod, objeto), cnpj or "", orgao or "",
                          objeto or "", float(valor or 0.0), nome, pub or "", sit or ""))
    return out


@dataclass
class Empenho:
    orgao: str
    numero: str
    data: date
    credor: str
    documento: str
    valor: float
    elemento: str
    historico: str
    modalidade_fonte: str
    licitacao: str
    url: str
    sha256: str
    coletado_em: str
    anulado: float = 0.0
    pago: float = 0.0

    @property
    def liquido(self) -> float:
        return round(self.valor - self.anulado, 2)

    @property
    def modalidade(self) -> str:
        return modalidade_canonica(self.modalidade_fonte, self.historico)

    @property
    def ano_processo(self) -> int | None:
        return ano_do_processo(self.licitacao)

    @property
    def custodia(self) -> dict:
        return {"url": self.url, "sha256": self.sha256, "coletado_em": self.coletado_em,
                "fonte": "Portal da Transparência de Goiânia: despesas por favorecido"}


def ler_empenhos(con, desde: int) -> list[Empenho]:
    """Os empenhos do portal no escopo, com as anulações e os pagamentos de cada um somados."""
    if not _tabela(con, "despesa_eventos"):
        return []
    colunas = {r[1] for r in con.execute("PRAGMA table_info(despesa_eventos)")}
    if not {"modalidade", "licitacao"} <= colunas:
        return []
    empenhos: dict[tuple[str, str], Empenho] = {}
    anulado: dict[tuple[str, str], float] = defaultdict(float)
    pago: dict[tuple[str, str], float] = defaultdict(float)
    for tipo, num, dia, orgao, credor, doc, valor, elem, hist, mod, lic, url, sha, quando in con.execute(
            "select tipo, empenho, data, orgao, credor, documento, valor, elemento, historico, modalidade, "
            "licitacao, url, sha256, coletado_em from despesa_eventos where tipo in ('empenho', 'anulacao', "
            "'pagamento') and data >= ?", (f"{desde}-01-01",)):
        k = (orgao or "", num or "")
        if tipo == "empenho":
            d = _data(dia)
            if d is None:
                continue
            empenhos[k] = Empenho(orgao or "", num or "", d, credor or "", str(doc or ""), float(valor or 0.0),
                                  re.sub(r"\D", "", elem or ""), hist or "", mod or "", lic or "", url or "",
                                  sha or "", quando or "")
        elif tipo == "anulacao":
            anulado[k] += float(valor or 0.0)
        else:
            pago[k] += float(valor or 0.0)
    for k, e in empenhos.items():
        e.anulado, e.pago = anulado.get(k, 0.0), pago.get(k, 0.0)
    return list(empenhos.values())


@dataclass
class Publicados:
    """O que o PNCP tem de cada fornecedor, pela raiz do CNPJ (matriz e filiais)."""

    por_raiz: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))       # raiz -> órgãos
    contratos_por_raiz: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    orgaos: dict[str, set[str]] = field(default_factory=dict)                            # nome -> CNPJs
    _cnpj: dict[str, str] = field(default_factory=dict)

    def cnpj(self, orgao: str) -> str:
        if orgao not in self._cnpj:
            from .execucao import cnpj_do_orgao
            self._cnpj[orgao] = cnpj_do_orgao(orgao, self.orgaos) if self.orgaos else ""
        return self._cnpj[orgao]

    def tem(self, documento: str, orgao: str = "", *, so_contrato: bool = False) -> bool:
        """O fornecedor tem contratação ou contrato no PNCP com o órgão (em qualquer órgão quando o nome do
        portal não casa com um CNPJ do PNCP, como a Educação, que paga pelo fundo)."""
        r = _raiz(documento)
        base = self.contratos_por_raiz if so_contrato else self.por_raiz
        if not r or r not in base:
            return False
        cnpj = self.cnpj(orgao) if orgao else ""
        return cnpj in base[r] if cnpj else True


def ler_publicados(con) -> Publicados:
    from .execucao import orgaos_do_pncp
    p = Publicados()
    if _tabela(con, "contratos_pncp"):
        for ni, orgao in con.execute("select fornecedor_ni, orgao_cnpj from contratos_pncp"):
            if ni:
                p.por_raiz[_raiz(ni)].add(orgao or "")
                p.contratos_por_raiz[_raiz(ni)].add(orgao or "")
    if _tabela(con, "pncp_itens"):
        for ni, orgao in con.execute("select fornecedor_ni, orgao_cnpj from pncp_itens where fornecedor_ni is not null"):
            if ni:
                p.por_raiz[_raiz(ni)].add(orgao or "")
    p.orgaos = orgaos_do_pncp(con)
    return p


def _coletas_pncp(con) -> dict:
    """As leituras do PNCP guardadas em ``coletas`` (endereço, hash e data), pela chave ``alvo`` e pela chave
    (``alvo``, mês): a prova de cada achado. A mais recente de cada chave fica."""
    if not _tabela(con, "coletas"):
        return {}
    out: dict = {}
    try:
        linhas = con.execute("select alvo, mes, url, sha256, quando from coletas where motor in ('pncp', "
                             "'pncp_detalhe') and ok = 1 order by quando").fetchall()
    except sqlite3.OperationalError:
        return {}
    for alvo, mes, url, sha, quando in linhas:
        o = {"url": url or "", "sha256": sha or "", "coletado_em": quando or "", "fonte": "PNCP: " + (alvo or "leitura")}
        out[alvo or ""] = o
        out[(alvo or "", mes or "")] = o
    return out


# Nome que o PNCP publica → código da modalidade: a tabela de domínio do PNCP, num lugar só (pncp_modalidades).
CODIGO_DA_MODALIDADE = dict(pncp_modalidades.CODIGO)


def custodia_da_compra(c: Compra, coletas: dict) -> list[dict]:
    """A leitura da própria contratação no PNCP; sem ela, a página do mês da modalidade que a trouxe."""
    o = coletas.get(f"compra {c.id}")
    if o and o["url"]:
        return [o]
    cod = CODIGO_DA_MODALIDADE.get(c.modalidade_fonte)
    for alvo in (f"contratacoes m{cod}", f"amparos m{cod}"):
        o = coletas.get((alvo, c.mes))
        if o and o["url"]:
            return [o]
    return []


def custodia_do_contrato(contrato_id: str, coletas: dict, mes: str = "") -> list[dict]:
    """A leitura do próprio contrato no PNCP; sem ela (contrato recém-publicado, cujo detalhe ainda não foi
    lido), a página do mês do órgão que trouxe o contrato (03/12/2026: os contratos de dezembro ficavam sem prova)."""
    o = coletas.get(f"contrato {contrato_id}")
    if o and o["url"]:
        return [o]
    orgao = contrato_id.split("-", 1)[0]
    o = coletas.get((f"contratos {orgao} {mes}", mes)) if mes else None
    return [o] if o and o["url"] else []


# --- O quadro das modalidades -------------------------------------------------------------------------

def quadro_pncp(compras: list[Compra], contratos: list[dict], desde: int) -> list[dict]:
    """Por ano, órgão e modalidade: as contratações do PNCP (quantas e quanto) e os contratos assinados
    delas (quantos e quanto), com o regime legal e o último mês lido (a prova do número)."""
    linhas: dict[tuple, dict] = {}
    por_compra = {c.id: c for c in compras}

    def linha(ano, cnpj, orgao, mod, reg, fonte_mod):
        k = (ano, cnpj, mod, reg)
        if k not in linhas:
            linhas[k] = {"ano": ano, "orgao_cnpj": cnpj, "orgao": orgao, "modalidade": mod, "regime": reg,
                         "fontes": set(), "contratacoes": 0, "valor": 0.0, "contratos": 0, "valor_contratos": 0.0,
                         "mes": "", "mes_contratos": ""}
        linhas[k]["fontes"].add(fonte_mod)
        return linhas[k]

    for c in compras:
        if c.ano < desde:
            continue
        x = linha(c.ano, c.orgao_cnpj, c.orgao, c.modalidade, regime(c.modalidade, amparo=c.amparo or ""),
                  c.modalidade_fonte)
        x["contratacoes"] += 1
        x["valor"] += c.valor
        x["mes"] = max(x["mes"], c.mes)
    for k in contratos:
        mes = k.get("mes") or ""
        if not mes[:4].isdigit() or int(mes[:4]) < desde:
            continue
        c = por_compra.get(k.get("compra_id") or "")
        mod = c.modalidade if c else OUTRA
        reg = regime(mod, amparo=(c.amparo or "") if c else "") if c else "Contratação de origem fora do banco"
        x = linha(int(mes[:4]), k["cnpj"], k["orgao"], mod, reg, c.modalidade_fonte if c else "")
        x["contratos"] += 1
        x["valor_contratos"] += float(k.get("valor") or 0.0)
        x["mes_contratos"] = max(x["mes_contratos"], mes)
    out = []
    for x in linhas.values():
        x["fontes"] = sorted(f for f in x["fontes"] if f)
        x["valor"] = round(x["valor"], 2)
        x["valor_contratos"] = round(x["valor_contratos"], 2)
        out.append(x)
    out.sort(key=lambda x: (x["ano"], x["orgao"], ORDEM.index(x["modalidade"])))
    return out


def quadro_portal(empenhos: list[Empenho], publicados: Publicados) -> list[dict]:
    """Por ano, órgão e modalidade declarada no portal: os empenhos (quantos e quanto, já sem as anulações)."""
    linhas: dict[tuple, dict] = {}
    for e in empenhos:
        mod = e.modalidade
        reg = regime(mod, ano_processo=e.ano_processo, fonte="portal")
        k = (e.data.year, e.orgao, mod, reg)
        x = linhas.setdefault(k, {"ano": e.data.year, "orgao": e.orgao, "orgao_cnpj": publicados.cnpj(e.orgao),
                                  "modalidade": mod, "regime": reg, "fontes": set(), "empenhos": 0, "valor": 0.0,
                                  "pago": 0.0, "url": "", "sha256": "", "coletado_em": "", "data": ""})
        x["fontes"].add(e.modalidade_fonte)
        x["empenhos"] += 1
        x["valor"] += e.liquido
        x["pago"] += e.pago
        if e.data.isoformat() >= x["data"]:
            x.update(url=e.url, sha256=e.sha256, coletado_em=e.coletado_em, data=e.data.isoformat())
    out = []
    for x in linhas.values():
        x["fontes"] = sorted(f for f in x["fontes"] if f)
        x["valor"], x["pago"] = round(x["valor"], 2), round(x["pago"], 2)
        out.append(x)
    out.sort(key=lambda x: (x["ano"], x["orgao"], ORDEM.index(x["modalidade"]), x["regime"]))
    return out


def quadro_amparos(compras: list[Compra], desde: int) -> list[dict]:
    linhas: dict[tuple, dict] = {}
    for c in compras:
        if c.ano < desde:
            continue
        nome = " ".join(str(c.amparo).split()) if c.amparo else ("não lido" if c.amparo is None else "não informado")
        k = (c.ano, c.modalidade, nome)
        x = linhas.setdefault(k, {"ano": c.ano, "modalidade": c.modalidade, "amparo": nome, "contratacoes": 0,
                                  "valor": 0.0, "mes": "", "cabe": amparo_cabe(c.modalidade, c.amparo)[0]})
        x["contratacoes"] += 1
        x["valor"] = round(x["valor"] + c.valor, 2)
        x["mes"] = max(x["mes"], c.mes)
    return sorted(linhas.values(), key=lambda x: (x["ano"], ORDEM.index(x["modalidade"]), -x["contratacoes"]))


# --- As conferências -----------------------------------------------------------------------------------

@dataclass
class Licitacao:
    """O que esta conferência entrega: os achados (no formato de ``compras``), os quadros e a cobertura."""

    achados: list = field(default_factory=list)
    quadro_pncp: list[dict] = field(default_factory=list)
    quadro_portal: list[dict] = field(default_factory=list)
    quadro_amparos: list[dict] = field(default_factory=list)
    cobertura: dict = field(default_factory=dict)
    atrasos: list[dict] = field(default_factory=list)       # cada contrato publicado depois do prazo
    desde: int = ANO_INICIAL_PADRAO


def _achado(tipo, orgao_cnpj, orgao, chave, mes, descricao, valor=0.0, limite=0.0, **dados):
    from .compras import Achado
    return Achado(tipo, orgao_cnpj or "", orgao or "", chave, mes, descricao, round(float(valor or 0.0), 2),
                  round(float(limite or 0.0), 2), dados)


def _empresaria(nome: str, natureza: str | None) -> bool:
    if natureza:
        n = _norm(natureza)
        return "EMPRES" in n or "SOCIEDADE ANONIMA" in n or "LIMITADA" in n and "SIMPLES" not in n
    n = _norm(nome)
    return bool(_EMPRESARIA.search(n)) and not _SEM_FINS.search(n)


def _naturezas(con) -> dict[str, str]:
    if not _tabela(con, "cnpj_empresas"):
        return {}
    return {_raiz(c): n or "" for c, n in con.execute("select cnpj, natureza from cnpj_empresas")}


def _limite(regra: Regra, ano: int, obra: bool) -> tuple[float, str]:
    from .compras import limite_de_dispensa
    return limite_de_dispensa(regra, ano, obra)


def _obra_do_empenho(e: Empenho) -> bool:
    from .compras import RAMOS_DE_OBRA, ramo
    return e.elemento.startswith("449051") or ramo(e.historico) in RAMOS_DE_OBRA


def _despesa(empenhos: list[Empenho], pub: Publicados, regra: Regra, elementos_fora: list, naturezas: dict,
             out: Licitacao) -> None:
    """As conferências da despesa do portal contra o PNCP: sem licitação, licitação e contrato não publicados,
    fracionamento, modalidade extinta e indenização."""
    from .compras import ramo
    from .execucao import _sem_contrato_por_natureza
    cob = out.cobertura
    sem_lic: dict[tuple, list[Empenho]] = defaultdict(list)
    lic_sem: dict[tuple, list[Empenho]] = defaultdict(list)
    contrato_sem: dict[tuple, list[Empenho]] = defaultdict(list)
    frac: dict[tuple, list[Empenho]] = defaultdict(list)
    extinta: dict[tuple, list[Empenho]] = defaultdict(list)
    indeniz: dict[tuple, list[Empenho]] = defaultdict(list)
    cont = Counter()
    for e in empenhos:
        if e.liquido <= 0.005:
            continue
        mod, ap = e.modalidade, e.ano_processo
        pj = len(re.sub(r"\D", "", e.documento)) == 14
        hist = _norm(e.historico)
        if mod in EXTINTAS and ap is not None and ap >= 2024:
            extinta[(e.orgao, mod, e.licitacao)].append(e)
            continue                       # o alerta é a modalidade; não se repete como licitação sem PNCP
        if (pj and mod != NAO_SE_APLICA and e.elemento.startswith("339093") and _INDENIZACAO.search(hist)
                and not _PAGA_PESSOAL.search(hist)):
            indeniz[(e.orgao, e.data.year, _raiz(e.documento))].append(e)
            continue
        if mod == NAO_SE_APLICA or _sem_contrato_por_natureza(e.elemento, elementos_fora):
            cont["fora_por_natureza"] += 1
            continue
        if _CONCESSIONARIA.search(hist) or _CONCESSIONARIA.search(_norm(e.credor)):
            cont["servico_publico_concedido"] += 1
            continue
        if ap is not None and ap < 2024:
            cont["processo_anterior_a_2024"] += 1
            continue                       # o PNCP não era obrigatório para o processo do regime antigo
        if mod == DISPENSA and not _EMERGENCIA.search(hist):
            natureza = ramo(e.historico)
            if natureza is None:
                cont["dispensas_sem_ramo"] += 1
            else:
                frac[(e.orgao, e.data.year, natureza, _obra_do_empenho(e))].append(e)
        if not pj:
            cont["credor_pessoa_fisica"] += 1
            continue
        m = _CONTRATO_NO_HISTORICO.search(hist)
        if m and int(m.group(2)) >= 2024 and e.pago > 0 and not pub.tem(e.documento, so_contrato=True):
            contrato_sem[(e.orgao, _raiz(e.documento), f"{int(m.group(1)):03d}/{m.group(2)}")].append(e)
        if mod in LICITACOES:
            if ap is not None and not pub.tem(e.documento):
                lic_sem[(e.orgao, e.data.year, _raiz(e.documento))].append(e)
            continue
        if mod == CONVENIOS and (_REPASSE.search(hist) or not (
                e.elemento[:6] in ELEMENTOS_DE_COMPRA and _empresaria(e.credor, naturezas.get(_raiz(e.documento))))):
            cont["convenios_sem_compra_de_empresa"] += 1
            continue
        if mod in DIRETAS + (CONVENIOS, OUTRA) and not pub.tem(e.documento, e.orgao):
            sem_lic[(e.orgao, e.data.year, _raiz(e.documento))].append(e)
    cob.update({f"despesa_{k}": v for k, v in cont.items()})

    def base(lista: list[Empenho]) -> dict:
        lista = sorted(lista, key=lambda x: (x.data, x.numero))
        ultimo = lista[-1]
        return {"custodia": [ultimo.custodia], "empenhos": [x.numero for x in lista][:40],
                "processos": sorted({x.licitacao for x in lista if x.licitacao})[:20],
                "modalidades": sorted({x.modalidade_fonte for x in lista if x.modalidade_fonte}),
                "credor": ultimo.credor, "documento": ultimo.documento, "pago": round(sum(x.pago for x in lista), 2)}

    for (orgao, ano, raiz), lista in sem_lic.items():
        obra = any(_obra_do_empenho(x) for x in lista)
        limite, decreto = _limite(regra, ano, obra)
        total = sum(x.liquido for x in lista)
        if total <= limite + 0.005:
            continue
        b = base(lista)
        cnpj = pub.cnpj(orgao)
        out.achados.append(_achado(
            "sem_licitacao", cnpj, orgao, f"{_slug(orgao)}-{ano}-{b['documento']}", max(x.data for x in lista).isoformat()[:7],
            f"{b['credor']} ({b['documento']}) teve {len(lista)} empenho(s) de {_moeda(total)} em {ano} por "
            f"{', '.join(b['modalidades']).lower()}"
            + (f" (processo(s) {', '.join(b['processos'][:4])})" if b["processos"] else " (sem número de processo)")
            + f", acima do limite de dispensa de {_moeda(limite)} ({decreto}), e nenhuma contratação nem contrato "
              f"dessa empresa com o órgão está publicado no PNCP; pago {_moeda(b['pago'])}",
            total, limite, ano=ano, obra=obra, **b))
    for (orgao, ano, raiz), lista in lic_sem.items():
        b = base(lista)
        total = sum(x.liquido for x in lista)
        consorcio = "CONSORCIO" in _norm(b["credor"])
        out.achados.append(_achado(
            "licitacao_sem_pncp", pub.cnpj(orgao), orgao, f"{_slug(orgao)}-{ano}-{b['documento']}",
            max(x.data for x in lista).isoformat()[:7],
            f"{b['credor']} ({b['documento']}) teve {len(lista)} empenho(s) de {_moeda(total)} em {ano} por "
            f"{', '.join(b['modalidades']).lower()} (processo(s) {', '.join(b['processos'][:4])}), e nem a licitação "
            f"nem o contrato dessa empresa estão publicados no PNCP"
            + ("; consórcio: conferir se o PNCP publicou o contrato no CNPJ da empresa líder" if consorcio else ""),
            total, 0.0, ano=ano, consorcio=consorcio, **b))
    for (orgao, raiz, numero), lista in contrato_sem.items():
        b = base(lista)
        consorcio = "CONSORCIO" in _norm(b["credor"])
        out.achados.append(_achado(
            "contrato_sem_pncp", pub.cnpj(orgao), orgao, f"{_slug(orgao)}-{b['documento']}-{numero.replace('/', '-')}",
            max(x.data for x in lista).isoformat()[:7],
            f"os empenhos citam o contrato {numero} com {b['credor']} ({b['documento']}), já pago em "
            f"{_moeda(b['pago'])}, e o PNCP não tem nenhum contrato dessa empresa com o Município"
            + ("; consórcio: conferir se o PNCP publicou o contrato no CNPJ da empresa líder" if consorcio else ""),
            b["pago"], 0.0, contrato=numero, consorcio=consorcio, **b))
    for (orgao, ano, natureza, obra), todos in frac.items():
        limite, decreto = _limite(regra, ano, obra)
        por_processo: dict[str, list[Empenho]] = defaultdict(list)
        for x in todos:
            por_processo[x.licitacao or f"empenho {x.numero}"].append(x)
        # A dispensa que sozinha passa do limite é de outro inciso do art. 75 (o portal não diz qual): o
        # fracionamento é a soma das que, cada uma, cabem no limite por valor.
        dentro = {p: l for p, l in por_processo.items() if sum(x.liquido for x in l) <= limite + 0.005}
        processos = set(dentro)
        lista = [x for l in dentro.values() for x in l]
        if len(processos) < 2:
            continue
        total = sum(x.liquido for x in lista)
        if total <= limite + 0.005:
            continue
        b = base(lista)
        out.achados.append(_achado(
            "fracionamento_despesa", pub.cnpj(orgao), orgao, f"{_slug(orgao)}-{ano}-{_slug(natureza)}",
            max(x.data for x in lista).isoformat()[:7],
            f"{len(processos)} processos de dispensa de {natureza} em {ano} no portal somam {_moeda(total)}, acima "
            f"do limite de {_moeda(limite)} ({decreto}), com {len({x.documento for x in lista})} credor(es)",
            total, limite, ano=ano, natureza=natureza, obra=obra, **b))
    for (orgao, mod, processo), lista in extinta.items():
        b = base(lista)
        total = sum(x.liquido for x in lista)
        out.achados.append(_achado(
            "modalidade_extinta", pub.cnpj(orgao), orgao, f"{_slug(orgao)}-{_slug(mod)}-{processo}",
            max(x.data for x in lista).isoformat()[:7],
            f"{len(lista)} empenho(s) de {_moeda(total)} a {b['credor']} declaram {b['modalidades'][0].lower()}, "
            f"processo {processo} de {ano_do_processo(processo)}, modalidade que deixou de existir com a revogação "
            f"de 30/12/2023", total, 0.0, processo=processo, **b))
    for (orgao, ano, raiz), lista in indeniz.items():
        b = base(lista)
        total = sum(x.liquido for x in lista)
        out.achados.append(_achado(
            "indenizacao", pub.cnpj(orgao), orgao, f"{_slug(orgao)}-{ano}-{b['documento']}",
            max(x.data for x in lista).isoformat()[:7],
            f"{b['credor']} ({b['documento']}) recebeu {len(lista)} empenho(s) de indenização de {_moeda(total)} em "
            f"{ano} (elemento 3.3.90.93) por serviço ou fornecimento sem contrato vigente",
            total, 0.0, ano=ano, **b))


JUSTIFICATIVAS_DA_DIRETA = {"exclusividade": "exclusividade do fornecedor",
                             "notoria_especializacao": "notória especialização",
                             "inviabilidade": "inviabilidade de competição"}


# O tema só conta quando o trecho afirma, sobre o próprio objeto, o que o tema diz: a palavra negada perto dela
# ("não se trata de serviço especial de engenharia", "não há exclusividade") ou a citação da lei que a define
# ("art. 6º, XXI", "Lei 14.133") não contam (revisão de 23/12/2026).
_MARCAS_DO_TEMA = {
    "exclusividade": re.compile(r"EXCLUSIVIDADE|FORNECEDOR EXCLUSIVO|REPRESENTANTE EXCLUSIVO|COMERCIALIZACAO EXCLUSIVA"),
    "inviabilidade": re.compile(r"INVIABILIDADE DE COMPETI"),
    "notoria_especializacao": re.compile(r"NOTORIA ESPECIALIZACAO"),
    "engenharia_comum": re.compile(r"SERVICOS? COMU(?:M|NS) DE ENGENHARIA"),
    "engenharia_especial": re.compile(r"SERVICOS? ESPECIA(?:L|IS) DE ENGENHARIA"),
    "obra": re.compile(r"\bOBRAS? DE ENGENHARIA\b|\bEXECUCAO DE OBRAS?\b"),
}
_NEGACAO = re.compile(r"\b(NAO|NEM|SEM|INEXISTE\w*|AUSENCIA)\b")
# A explicação das modalidades ("é proibida a utilização do pregão para ... serviços especiais de engenharia")
# descreve a regra e nunca conta. A citação da lei só tira o tema quando nada perto dele o afirma sobre o objeto:
# "nos termos da Lei 14.133/2021, o objeto é serviço especial de engenharia" e "a ECT, constituída pelo Decreto-Lei
# 509/1969, detém a exclusividade" afirmam; "conforme o art. 6º, XXI, serviço especial de engenharia é" define.
_EXPLICACAO_DA_REGRA = re.compile(r"\bPROIBID\w*|\bVEDAD\w*|\bVEDAC\w*|\bMODALIDADE\b|\bUTILIZACAO DO PREGAO\b")
_CITACAO_DA_LEI = re.compile(r"\bART(IGO)?S?\b\.?|\bINCISO\b|\bALINEA\b|\bLEI\b|\bDECRETO\b|\bPARAGRAFO\b|§")
_AFIRMA_DO_OBJETO = re.compile(r"\bOBJETO\b|\bDETEM\b|\bPOSSUI\b|\bTRATA-?\s?SE\b|\bCARACTERIZ\w*|\bCONSISTE\b"
                               r"|\bCONFIGUR\w*|\bENQUADR\w*")


def _ocorrencia_afirmada(tema: str, trecho: str) -> int | None:
    """Onde, no trecho como a fonte o escreveu, está a primeira ocorrência do tema sem negação nos 60 caracteres antes,
    nem citação de lei ou explicação das modalidades nos 160 antes; None quando nenhuma afirma."""
    rx = _MARCAS_DO_TEMA.get(tema)
    if rx is None:
        return 0 if trecho else None
    # cada caractere do texto normalizado aponta para o caractere do trecho de onde veio
    texto, origem = [], []
    for i, ch in enumerate(trecho):
        for c in unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode().upper():
            texto.append(c)
            origem.append(i)
    texto = "".join(texto)
    for m in rx.finditer(texto):
        perto, longe = texto[max(0, m.start() - 60):m.start()], texto[max(0, m.start() - 160):m.start()]
        if _NEGACAO.search(perto) or _EXPLICACAO_DA_REGRA.search(longe):
            continue
        if _CITACAO_DA_LEI.search(longe) and not _AFIRMA_DO_OBJETO.search(texto[max(0, m.start() - 80):m.start()]):
            continue
        return origem[m.start()] if origem else 0
    return None


def afirma(tema: str, trecho: str) -> bool:
    """O trecho afirma o tema (``_ocorrencia_afirmada``)."""
    return _ocorrencia_afirmada(tema, " ".join(str(trecho).split())) is not None


def _centrado(trecho: str, pos: int, n: int = 220) -> str:
    """Até ``n`` caracteres do trecho em torno da ocorrência aceita (um terço antes, o resto depois), cortados em
    espaço, com reticências onde houve corte: a ficha cita a frase que sustenta a conclusão."""
    if len(trecho) <= n:
        return trecho
    ini = max(0, pos - n // 3)
    fim = min(len(trecho), ini + n)
    ini = max(0, fim - n)
    if ini > 0:
        ini = trecho.find(" ", ini) + 1 or ini
    if fim < len(trecho):
        fim = trecho.rfind(" ", ini, fim) if trecho.rfind(" ", ini, fim) > pos else fim
    return ("…" if ini > 0 else "") + trecho[ini:fim].strip() + ("…" if fim < len(trecho) else "")


def documentos_por_tema(con) -> dict[str, dict]:
    """Os documentos lidos de cada contratação no PNCP (motor ``pncp_compras_arquivos``): quantos foram lidos e, por
    tema (exclusividade, notória especialização, inviabilidade de competição, engenharia comum ou especial, obra), o
    primeiro trecho que a fonte publicou, como está no documento. Requisitos 255 e 260 (23/12/2026)."""
    import json
    saida: dict[str, dict] = {}
    if not _tabela(con, "pncp_compras_arquivos"):
        return saida
    for cid, situacao, tipo, temas, trechos, url, sha in con.execute(
            "select compra_id, situacao, tipo, temas, trechos, url, sha256 from pncp_compras_arquivos "
            "where situacao = 'lido' order by compra_id, sequencial_documento"):
        d = saida.setdefault(cid, {"lidos": 0, "temas": {}, "temas_do_termo": {}, "provas": [], "prova_do_tema": {},
                                   "prova_do_termo": {}})
        do_termo = bool(re.search(r"TERMO DE REFER|PROJETO BASICO|ESTUDO TECNICO", _norm(tipo)))
        d["lidos"] += 1
        doc_prova = {"url": url, "sha256": sha, "coletado_em": "", "fonte": "PNCP"} if url and sha else None
        if doc_prova:
            d["provas"].append(doc_prova)
        try:
            por_tema = json.loads(trechos) if trechos else {}
        except ValueError:
            por_tema = {}
        for tema in [x for x in (temas or "").split(",") if x]:
            # Os temas gerais e os do termo de referência se contam à parte: um edital anterior que afirma o tema
            # não pode esconder o mesmo tema no termo que vem depois.
            if tema in d["temas"] and (not do_termo or tema in d["temas_do_termo"]):
                continue
            for trecho in por_tema.get(tema) or []:
                trecho = " ".join(str(trecho).split())
                pos = _ocorrencia_afirmada(tema, trecho)
                if pos is not None:
                    trecho = _centrado(trecho, pos)
                    if tema not in d["temas"]:
                        d["temas"][tema] = trecho
                        if doc_prova:
                            d["prova_do_tema"][tema] = doc_prova
                    if do_termo and tema not in d["temas_do_termo"]:
                        d["temas_do_termo"][tema] = trecho
                        if doc_prova:
                            d["prova_do_termo"][tema] = doc_prova
                    break
    return saida


def _justificativa(doc: dict | None) -> tuple[str, dict]:
    """O que os documentos da inexigibilidade dizem sobre a falta de competição: a justificativa declarada (com o
    trecho da fonte) ou a falta dela entre os documentos lidos."""
    if not doc or not doc.get("lidos"):
        return "; os documentos da contratação no PNCP não foram lidos", {"documentos_lidos": 0}
    alegadas = [t for t in JUSTIFICATIVAS_DA_DIRETA if t in doc["temas"]]
    if not alegadas:
        return (f"; nenhum dos {doc['lidos']} documento(s) lidos da contratação no PNCP traz carta de exclusividade, "
                f"notória especialização ou inviabilidade de competição",
                {"documentos_lidos": doc["lidos"], "justificativa": []})
    t = alegadas[0]
    # O documento citado vai na custódia da ficha, para o trecho poder ser conferido na fonte.
    provas = [doc["prova_do_tema"][x] for x in alegadas if doc.get("prova_do_tema", {}).get(x)]
    return (f"; os documentos da contratação no PNCP alegam {', '.join(JUSTIFICATIVAS_DA_DIRETA[x] for x in alegadas)}"
            f" (\"{_trecho(doc['temas'][t], 220)}\"), o que precisa ser confrontado com as licitações do mesmo ramo",
            {"documentos_lidos": doc["lidos"], "justificativa": alegadas, "provas_dos_documentos": provas})


def _pncp(compras: list[Compra], contratos: list[dict], itens: dict, coletas: dict, desde: int,
          out: Licitacao, prazos: tuple[int, int] = (PRAZO_LICITACAO, PRAZO_DIRETA),
          documentos: dict[str, dict] | None = None) -> None:
    """As conferências da contratação no PNCP: amparo, calamidade, deserta, inexigibilidade, pregão para obra e
    o prazo de publicação do contrato. ``documentos`` são os documentos lidos de cada contratação
    (``documentos_por_tema``): a inexigibilidade leva a justificativa que eles declaram e o pregão cujo termo de
    referência declara serviço especial de engenharia vira alerta de concorrência obrigatória."""
    from .compras import ramo
    documentos = documentos or {}
    no_escopo = [c for c in compras if c.ano >= desde]
    cob = out.cobertura
    cob["contratacoes_no_escopo"] = len(no_escopo)
    cob["amparo_nao_lido"] = sum(1 for c in no_escopo if c.amparo is None)
    competitivas: dict[str, set[str]] = defaultdict(set)
    vencedores: dict[str, set[str]] = defaultdict(set)      # raiz -> ramos que venceu em licitação
    deserta: dict[str, list[date]] = defaultdict(list)       # órgão -> datas de licitação deserta ou fracassada
    for c in compras:
        if c.modalidade in LICITACOES:
            r = ramo(c.objeto)
            if r:
                competitivas[r].add(c.id)
            for ni, situacao in itens.get(c.id, []):
                if ni and r:
                    vencedores[_raiz(ni)].add(r)
                if situacao and _norm(situacao).startswith(("DESERT", "FRACASS")):
                    d = _data(c.publicacao) or _data(c.mes + "-01")
                    if d:
                        deserta[c.orgao_cnpj].append(d)
    fornecedores: dict[str, set[str]] = defaultdict(set)
    for k in contratos:
        if k.get("compra_id") and k.get("fornecedor_ni"):
            fornecedores[k["compra_id"]].add(k["fornecedor_ni"])
    for c in no_escopo:
        prova = custodia_da_compra(c, coletas)
        obj = _norm(c.objeto)
        comum = dict(custodia=prova, modalidade=c.modalidade_fonte, amparo=c.amparo or "", compra=c.id)
        if c.modalidade in DIRETAS and c.amparo == "":
            out.achados.append(_achado(
                "amparo_ausente", c.orgao_cnpj, c.orgao, c.id, c.mes,
                f"{c.modalidade_fonte} {c.id} ({_trecho(c.objeto, 140)}), de {_moeda(c.valor)}, publicada sem o amparo legal",
                c.valor, **comum))
        if c.amparo is None or c.amparo == "":
            continue
        lei, art, inc = artigo_do_amparo(c.amparo)
        if lei == "14.981":
            out.achados.append(_achado(
                "calamidade", c.orgao_cnpj, c.orgao, c.id, c.mes,
                f"{c.modalidade_fonte} {c.id} ({_trecho(c.objeto, 160)}), de {_moeda(c.valor)}, amparada na lei de calamidade "
                f"pública ({' '.join(c.amparo.split())})"
                + ("; a lei de calamidade só prevê dispensa, não inexigibilidade" if c.modalidade != DISPENSA else ""),
                c.valor, **comum))
            continue
        cabe, porque = amparo_cabe(c.modalidade, c.amparo)
        if lei == "13.303":
            cabe, porque = False, "a Lei 13.303/2016 é a das empresas estatais, não a de órgão da administração direta"
        if not cabe:
            out.achados.append(_achado(
                "amparo_fora", c.orgao_cnpj, c.orgao, c.id, c.mes,
                f"{c.modalidade_fonte} {c.id} ({_trecho(c.objeto, 140)}), de {_moeda(c.valor)}, com o amparo "
                f"\"{' '.join(c.amparo.split())}\": {porque}", c.valor, **comum))
            continue
        if c.modalidade == DISPENSA and art == 75 and inc == "III":
            d = _data(c.publicacao) or _data(c.mes + "-01")
            antes = [x for x in deserta.get(c.orgao_cnpj, []) if d and timedelta(0) <= d - x <= timedelta(days=JANELA_DESERTA)]
            if not antes:
                adesao = bool(_ADESAO.search(obj))
                out.achados.append(_achado(
                    "deserta_sem_licitacao", c.orgao_cnpj, c.orgao, c.id, c.mes,
                    f"dispensa {c.id} ({_trecho(c.objeto, 140)}), de {_moeda(c.valor)}, pelo art. 75, III (licitação deserta "
                    f"ou fracassada), e o órgão não tem no PNCP licitação deserta ou fracassada no ano anterior"
                    + ("; o objeto fala em ata de registro de preços ou adesão, que não é hipótese do art. 75, III"
                       if adesao else ""), c.valor, adesao=adesao, **comum))
        if c.modalidade == INEXIGIBILIDADE and (art is None or (art == 74 and inc in ("", "I"))):
            r = ramo(c.objeto)
            if _EXCLUSIVO.search(obj) or _SAUDE_COMPLEMENTAR.search(obj) or _ADESAO.search(obj):
                r = None
            if r and r not in RAMOS_SEM_COMPETICAO and competitivas.get(r):
                vence = sorted(f for f in fornecedores.get(c.id, set()) if r in vencedores.get(_raiz(f), set()))
                nota, sobre_docs = _justificativa(documentos.get(c.id))
                docs_citados = sobre_docs.pop("provas_dos_documentos", [])
                out.achados.append(_achado(
                    "inexigivel_com_concorrencia", c.orgao_cnpj, c.orgao, c.id, c.mes,
                    f"inexigibilidade {c.id} ({_trecho(c.objeto, 140)}), de {_moeda(c.valor)}, pelo amparo "
                    f"\"{' '.join(c.amparo.split())}\", para {r}, que o Município comprou em {len(competitivas[r])} "
                    f"licitação(ões) no PNCP"
                    + (f"; o próprio fornecedor ({', '.join(vence)}) venceu licitação desse ramo" if vence else "")
                    + nota,
                    c.valor, ramo=r, licitacoes=sorted(competitivas[r])[:10], fornecedor_competiu=vence,
                    **sobre_docs, **{**comum, "custodia": prova + docs_citados}))
        if c.modalidade == PREGAO and _OBRA.search(obj) and not _COMPRA_DE_BEM.search(obj):
            out.achados.append(_achado(
                "pregao_obra", c.orgao_cnpj, c.orgao, c.id, c.mes,
                f"pregão {c.id} para \"{_trecho(c.objeto, 160)}\", de {_moeda(c.valor)}: o objeto descreve obra, para a "
                f"qual o pregão não cabe", c.valor, **comum))
        elif c.modalidade == PREGAO and "engenharia_especial" in (documentos.get(c.id) or {}).get("temas_do_termo", {}):
            # Lei 14.133/2021, art. 29, parágrafo único: o pregão não cabe para serviço especial de engenharia, que
            # pede concorrência; quem diz que o serviço é especial é o próprio termo de referência (requisito 260).
            doc = documentos[c.id]
            out.achados.append(_achado(
                "pregao_obra", c.orgao_cnpj, c.orgao, c.id, c.mes,
                f"pregão {c.id} para \"{_trecho(c.objeto, 160)}\", de {_moeda(c.valor)}: o termo de referência no PNCP "
                f"declara serviço especial de engenharia (\"{_trecho(doc['temas_do_termo']['engenharia_especial'], 200)}\"), "
                f"para o qual a lei pede concorrência", c.valor, pelo_termo=True,
                **{**comum, "custodia": prova + ([doc["prova_do_termo"]["engenharia_especial"]]
                                                  if doc.get("prova_do_termo", {}).get("engenharia_especial") else [])}))
    _publicacao(compras, contratos, coletas, desde, out, prazos)


def _publicacao(compras: list[Compra], contratos: list[dict], coletas: dict, desde: int, out: Licitacao,
                prazos: tuple[int, int] = (PRAZO_LICITACAO, PRAZO_DIRETA)) -> None:
    """Art. 94: o contrato no PNCP em até 20 dias úteis (licitação) ou 10 (contratação direta) da assinatura.

    Com a data exata da publicação (``publicacao``, da listagem de contratos do PNCP, guardada desde a ampliação de
    03/12/2026), o atraso é o dos dias úteis da assinatura até ela. Sem ela, vale o mês da publicação, e o atraso
    medido é o menor possível (até o primeiro dia do mês em que saiu). Os contratos atrasados de um órgão
    publicados no mesmo mês formam um achado (a publicação em lote é um ato só); cada contrato fica em
    ``out.atrasos`` para a tela, com a marca de qual medida valeu (``exata``)."""
    por_compra = {c.id: c for c in compras}
    sem_contratacao = anterior = exatas = 0
    grupos: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for k in contratos:
        assin = _data(k.get("assinatura"))
        mes = k.get("mes") or ""
        if not assin or assin.year < desde or not re.fullmatch(r"\d{4}-\d{2}", mes):
            continue
        c = por_compra.get(k.get("compra_id") or "")
        if c is None:
            # sem a contratação, não se sabe o prazo (nem se o regime é o da Lei 14.133); a de ano anterior ao
            # escopo fica fora do banco por decisão (R-01) e é contada à parte
            if _anterior_ao_escopo(k.get("compra_id") or "", desde):
                anterior += 1
            else:
                sem_contratacao += 1
            continue
        direta = c.modalidade in DIRETAS
        prazo = prazos[1] if direta else prazos[0]
        publicado = _data(k.get("publicacao"))
        if publicado is not None:
            exatas += 1
            inicio = publicado
        else:
            inicio = date(int(mes[:4]), int(mes[5:7]), 1)
        if inicio <= assin:
            continue
        atraso = dias_uteis(assin, inicio)
        if atraso <= prazo:
            continue
        linha = {"contrato": k["id"], "orgao_cnpj": k["cnpj"], "orgao": k["orgao"], "fornecedor": k["fornecedor"],
                 "fornecedor_ni": k["fornecedor_ni"], "valor": round(k["valor"], 2), "assinatura": assin.isoformat(),
                 "mes": mes, "atraso": atraso, "prazo": prazo, "direta": direta, "modalidade": c.modalidade_fonte,
                 "publicacao": publicado.isoformat() if publicado else "", "exata": publicado is not None,
                 "custodia": custodia_do_contrato(k["id"], coletas, mes)}
        out.atrasos.append(linha)
        grupos[(k["cnpj"], mes)].append(linha)
    out.cobertura["contratos_sem_a_contratacao_no_banco"] = sem_contratacao
    out.cobertura["contratos_de_contratacao_anterior_ao_escopo"] = anterior
    out.cobertura["contratos_com_publicacao_exata"] = exatas
    for (cnpj, mes), lista in grupos.items():
        lista.sort(key=lambda x: (-x["atraso"], -x["valor"]))
        pior = lista[0]
        total = sum(x["valor"] for x in lista)
        diretas = sum(1 for x in lista if x["direta"])
        quando = (f" e publicado em {date.fromisoformat(pior['publicacao']).strftime('%d/%m/%Y')}: {pior['atraso']} "
                  f"dias úteis" if pior["exata"] else f": ao menos {pior['atraso']} dias úteis")
        out.achados.append(_achado(
            "publicacao_atrasada", cnpj, pior["orgao"], f"{cnpj}-{mes}", mes,
            f"{len(lista)} contrato(s) de {_moeda(total)} publicados no PNCP em {mes[5:7]}/{mes[:4]} depois do prazo "
            f"de {prazos[0]} dias úteis (licitação) ou {prazos[1]} (contratação direta, {diretas} deles); o maior atraso é o do "
            f"contrato {pior['contrato']} com {pior['fornecedor']}, assinado em "
            f"{date.fromisoformat(pior['assinatura']).strftime('%d/%m/%Y')}{quando}",
            total, 0.0, contratos=[x["contrato"] for x in lista][:60], maior_atraso=pior["atraso"],
            diretas=diretas, exatos=sum(1 for x in lista if x["exata"]),
            custodia=[o for x in lista[:5] for o in x["custodia"]]))


def _documentos_da_compra(con, compras: list[Compra], contratos: list[dict], desde: int, out: Licitacao) -> None:
    """Edital ou aviso publicado (lacuna L7, requisito 258): pela lista de documentos de cada contratação no PNCP
    (motor ``pncp_compras_arquivos``). Só conta a compra cuja lista a fonte respondeu; a que não foi lida fica fora,
    nunca vira ausência.

    * licitação (pregão, concorrência...) sem nenhum edital entre os documentos: Lei 14.133/2021, art. 54;
    * contratação direta sem o ato que a autoriza, sem aviso e sem nenhum contrato dela no PNCP (o art. 72,
      parágrafo único, aceita o extrato do contrato no lugar do ato): fica sem nenhuma das duas publicações."""
    if not _tabela(con, "pncp_compras_arquivos_listas"):
        out.cobertura["compras_com_documentos_lidos"] = 0
        return
    listas = {cid: (docs, edital, primeira, url, sha, quando) for cid, docs, edital, primeira, url, sha, quando
              in con.execute("select compra_id, documentos, edital_ou_aviso, primeira_publicacao, url, sha256, quando "
                             "from pncp_compras_arquivos_listas")}
    tipos: dict[str, set[str]] = defaultdict(set)
    if _tabela(con, "pncp_compras_arquivos"):
        for cid, tipo in con.execute("select compra_id, tipo from pncp_compras_arquivos where situacao != 'inativo'"):
            tipos[cid].add(_norm(tipo))
    com_contrato = {k.get("compra_id") for k in contratos if k.get("compra_id")}
    out.cobertura["compras_com_documentos_lidos"] = len(listas)
    for c in compras:
        if c.id not in listas or c.ano < desde:
            continue
        docs, _edital, primeira, url, sha, quando = listas[c.id]
        t = tipos.get(c.id, set())
        # A prova é a própria lista de documentos que o PNCP respondeu (endereço e SHA-256 da resposta).
        prova = [{"url": url, "sha256": sha, "coletado_em": quando or "", "fonte": "PNCP"}] if url and sha else []
        if c.modalidade in LICITACOES:
            if any("EDITAL" in x for x in t):
                continue
            out.achados.append(_achado(
                "sem_edital", c.orgao_cnpj, c.orgao, c.id, c.mes,
                f"{c.modalidade_fonte.lower()} {c.id} ({_trecho(c.objeto, 140)}), de {_moeda(c.valor)}: entre os "
                f"{docs} documento(s) da contratação no PNCP não há edital", c.valor, documentos=docs,
                tipos=sorted(t), primeira_publicacao=primeira or "",
                custodia=prova))
        elif c.modalidade in DIRETAS:
            if any(("AUTORIZA" in x or "AVISO" in x) for x in t) or c.id in com_contrato:
                continue
            out.achados.append(_achado(
                "sem_edital", c.orgao_cnpj, c.orgao, c.id, c.mes,
                f"{c.modalidade_fonte.lower()} {c.id} ({_trecho(c.objeto, 140)}), de {_moeda(c.valor)}: entre os "
                f"{docs} documento(s) da contratação no PNCP não há o ato que a autoriza nem aviso, e nenhum contrato "
                f"dela está no PNCP", c.valor, documentos=docs, tipos=sorted(t), primeira_publicacao=primeira or "",
                custodia=prova))


def _datas_dos_contratos(con, contratos: list[dict]) -> None:
    """A data exata da publicação de cada contrato e a contratação de que nasceu, como a listagem de contratos do
    PNCP publica (``pncp_contratos_datas``, desde a ampliação de 03/12/2026). A contratação do detalhe do contrato
    (``pncp_contratos_detalhe``) vem primeiro; a da listagem só preenche a que falta."""
    if not _tabela(con, "pncp_contratos_datas"):
        return
    datas = {cid: (compra, pub) for cid, compra, pub in con.execute(
        "select contrato_id, compra_id, data_publicacao from pncp_contratos_datas")}
    for k in contratos:
        compra, pub = datas.get(k.get("id"), (None, None))
        if compra and not k.get("compra_id"):
            k["compra_id"] = compra
        if pub:
            k["publicacao"] = str(pub)


def _anterior_ao_escopo(compra_id: str, desde: int) -> bool:
    """A contratação de origem é de ano anterior ao escopo (o ano está no número de controle do PNCP,
    ``CNPJ-1-SEQUENCIAL/ANO``): o banco não a tem por decisão (R-01), não por falha da coleta."""
    m = re.search(r"/(\d{4})$", str(compra_id or ""))
    return bool(m) and int(m.group(1)) < desde


def prazos_do_mapa(mapa: MapaLegal) -> tuple[int, int]:
    """(licitação, contratação direta) em dias úteis, da regra PUBLICACAO-PNCP do mapa legal."""
    try:
        r = mapa.regra("PUBLICACAO-PNCP")
    except KeyError:
        return PRAZO_LICITACAO, PRAZO_DIRETA
    return int(r.extras.get("licitacao", r.valor or PRAZO_LICITACAO)), int(r.extras.get("direta", PRAZO_DIRETA))


def conferir(con, *, mapa: MapaLegal, desde: int | None = None) -> Licitacao:
    """Classifica as contratações por modalidade e regime e roda as conferências da licitação."""
    from .compras import _contratos as contratos_do_banco
    from .execucao import carregar_limiares
    desde = desde if desde is not None else ano_inicial()
    out = Licitacao(desde=desde)
    compras = ler_compras(con)
    contratos = list(contratos_do_banco(con).values()) if _tabela(con, "contratos_pncp") else []
    _datas_dos_contratos(con, contratos)
    itens: dict[str, list[tuple]] = defaultdict(list)
    if _tabela(con, "pncp_itens"):
        for cid, ni, sit in con.execute("select compra_id, fornecedor_ni, situacao from pncp_itens"):
            itens[cid].append((ni, sit))
    coletas = _coletas_pncp(con)
    publicados = ler_publicados(con)
    empenhos = ler_empenhos(con, desde)
    regra = mapa.regra("DISPENSA-LIMITE")
    try:
        fora = carregar_limiares()["recorrente_sem_contrato"]["elementos_sem_contrato"]
    except (KeyError, OSError):
        fora = []
    out.quadro_pncp = quadro_pncp(compras, contratos, desde)
    out.quadro_portal = quadro_portal(empenhos, publicados)
    out.quadro_amparos = quadro_amparos(compras, desde)
    documentos = documentos_por_tema(con)
    out.cobertura["compras_com_documento_lido"] = len(documentos)
    _pncp(compras, contratos, itens, coletas, desde, out, prazos_do_mapa(mapa), documentos)
    _despesa(empenhos, publicados, regra, fora, _naturezas(con), out)
    _documentos_da_compra(con, compras, contratos, desde, out)
    out.achados = [a for a in out.achados if a.mes[:4].isdigit() and int(a.mes[:4]) >= desde]
    out.cobertura["empenhos_no_escopo"] = len(empenhos)
    out.cobertura["empenhos_com_modalidade"] = sum(1 for e in empenhos if e.modalidade_fonte)
    out.cobertura["desde"] = desde
    out.cobertura["modalidades_lidas_no_pncp"] = sorted({c.modalidade_fonte for c in compras if c.modalidade_fonte})
    out.cobertura.update(procura_das_modalidades(con, desde))
    return out


def procura_das_modalidades(con, desde: int) -> dict:
    """Até onde o coletor já procurou as modalidades do PNCP (as marcas ``pncp_procura`` e
    ``pncp_procura_modalidades`` do meta): quantas modalidades a tabela do PNCP tem, quantos meses do escopo já
    foram procurados em todas, quantos faltam e os códigos que o PNCP recusou."""
    import json
    if not _tabela(con, "meta"):
        return {}
    meta = dict(con.execute("select chave, valor from meta where chave in ('intervalo', 'pncp_procura', "
                            "'pncp_procura_modalidades', 'pncp_modalidades_recusadas')"))
    try:
        procura = set(json.loads(meta.get("pncp_procura") or "[]"))
        novas = set(json.loads(meta.get("pncp_procura_modalidades") or "[]"))
        recusadas = json.loads(meta.get("pncp_modalidades_recusadas") or "{}")
    except ValueError:
        return {}
    meses: list[str] = []
    intervalo = str(meta.get("intervalo") or "")
    if " a " in intervalo:
        a, b = (x.strip() for x in intervalo.split(" a ", 1))
        if re.fullmatch(r"\d{4}-\d{2}", a) and re.fullmatch(r"\d{4}-\d{2}", b) and a <= b:
            ano, mes = int(a[:4]), int(a[5:7])
            while f"{ano:04d}-{mes:02d}" <= b:
                if ano >= desde:
                    meses.append(f"{ano:04d}-{mes:02d}")
                ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    completos = [m for m in meses if m in procura and all(f"{m} m{c}" in novas for c in pncp_modalidades.NOVAS)]
    return {"modalidades_pedidas_ao_pncp": len(pncp_modalidades.TODAS),
            "meses_com_todas_as_modalidades": len(completos),
            "meses_sem_todas_as_modalidades": len(meses) - len(completos),
            "modalidades_recusadas_pelo_pncp": sorted(
                f"{k} {v.get('nome', '')}".strip() if isinstance(v, dict) else str(k) for k, v in recusadas.items())}


# --- Fichas ------------------------------------------------------------------------------------------

TITULOS = {
    "sem_licitacao": "Despesa sem licitação nem contratação direta publicada",
    "licitacao_sem_pncp": "Licitação declarada no portal e não publicada no PNCP",
    "contrato_sem_pncp": "Contrato pago e não publicado no PNCP",
    "publicacao_atrasada": "Contratos publicados no PNCP depois do prazo",
    "amparo_fora": "Amparo legal fora das hipóteses da modalidade",
    "amparo_ausente": "Amparo legal da contratação direta não publicado",
    "calamidade": "Contratação pela lei de calamidade pública",
    "deserta_sem_licitacao": "Dispensa por licitação deserta sem a licitação anterior",
    "inexigivel_com_concorrencia": "Inexigibilidade de objeto comprado em licitação",
    "fracionamento_despesa": "Fracionamento na despesa (dispensas do portal somadas)",
    "modalidade_extinta": "Modalidade extinta em processo de 2024 em diante",
    "pregao_obra": "Pregão para obra",
    "indenizacao": "Indenização a fornecedor sem contrato vigente",
    "sem_edital": "Contratação sem edital, aviso ou ato de autorização publicado no PNCP",
}

CODIGOS = {"sem_licitacao": "PRC-LIC01", "licitacao_sem_pncp": "PRC-LIC02", "contrato_sem_pncp": "PRC-LIC03",
           "publicacao_atrasada": "PRC-LIC04", "amparo_fora": "PRC-LIC05", "amparo_ausente": "PRC-LIC06",
           "calamidade": "PRC-LIC07", "deserta_sem_licitacao": "PRC-LIC08", "inexigivel_com_concorrencia": "PRC-LIC09",
           "fracionamento_despesa": "PRC-FRAC02", "modalidade_extinta": "PRC-LIC10", "pregao_obra": "PRC-LIC11",
           "indenizacao": "PRC-LIC12", "sem_edital": "PRC-LIC13"}

_BASE = {
    "sem_licitacao": dict(
        gravidade="alta", norma="CF, art. 37, XXI; Lei 14.133/2021, arts. 72, parágrafo único, 75 e 94",
        como_deveria="Acima do limite de dispensa a regra é licitar; a contratação direta cabe só nas hipóteses dos "
                     "arts. 74 e 75 e é publicada no PNCP, com o ato que a autoriza.",
        niveis=[Nivel.B, Nivel.F],
        providencia="Pedir o processo de cada empenho (o número está no portal), a justificativa da contratação direta "
                    "e a publicação no PNCP."),
    "licitacao_sem_pncp": dict(
        gravidade="alta", norma="Lei 14.133/2021, arts. 54, 94 e 174",
        como_deveria="O edital, o resultado e o contrato de toda licitação da Lei 14.133/2021 ficam no PNCP; o contrato "
                     "só tem eficácia depois de publicado lá.",
        niveis=[Nivel.B, Nivel.F], documento_faltante=True,
        providencia="Pedir o edital, a ata de julgamento e o contrato do processo e cobrar a publicação no PNCP."),
    "contrato_sem_pncp": dict(
        gravidade="alta", norma="Lei 14.133/2021, art. 94 (publicação no PNCP como condição de eficácia)",
        como_deveria="O contrato é publicado no PNCP antes de produzir efeito; pagamento de contrato sem publicação é "
                     "pagamento de contrato sem eficácia.",
        niveis=[Nivel.B, Nivel.F], documento_faltante=True,
        providencia="Pedir o contrato citado no empenho, a prova da publicação e as liquidações já pagas."),
    "publicacao_atrasada": dict(
        gravidade="media", norma="Lei 14.133/2021, art. 94, I e II",
        como_deveria="O contrato sai no PNCP em até 20 dias úteis da assinatura, na licitação, e em até 10 dias úteis, "
                     "na contratação direta; antes disso ele não tem eficácia.",
        niveis=[Nivel.C], providencia="Pedir a data exata da publicação de cada contrato e os pagamentos feitos "
                                      "antes dela."),
    "amparo_fora": dict(
        gravidade="alta", norma="Lei 14.133/2021, arts. 28, 74 e 75",
        como_deveria="Cada modalidade tem o seu fundamento: o pregão e a concorrência no art. 28, a inexigibilidade no "
                     "art. 74, a dispensa no rol fechado do art. 75.",
        niveis=[Nivel.C], providencia="Pedir o ato que autorizou a contratação e o parecer jurídico do fundamento."),
    "amparo_ausente": dict(
        gravidade="media", norma="Lei 14.133/2021, art. 72, parágrafo único",
        como_deveria="O ato que autoriza a contratação direta é publicado com o seu fundamento legal.",
        niveis=[Nivel.F], documento_faltante=True,
        providencia="Pedir o ato que autorizou a contratação direta, com o inciso, e cobrar a publicação."),
    "calamidade": dict(
        gravidade="alta", norma="Lei 14.981/2024",
        como_deveria="A lei de calamidade só ampara a compra destinada ao enfrentamento dos impactos da calamidade "
                     "pública formalmente declarada; o objeto precisa ter relação com ela.",
        niveis=[Nivel.C], providencia="Pedir o decreto de calamidade pública e o ato que o reconhece, e a relação do "
                                      "objeto com o enfrentamento da calamidade."),
    "deserta_sem_licitacao": dict(
        gravidade="media", norma="Lei 14.133/2021, art. 75, III",
        como_deveria="A dispensa pelo art. 75, III repete as condições de licitação realizada há menos de um ano que "
                     "ficou deserta ou fracassada; adesão a ata de registro de preços segue o art. 86.",
        niveis=[Nivel.C], providencia="Pedir a licitação deserta ou fracassada que fundamenta a dispensa e o seu "
                                      "resultado."),
    "inexigivel_com_concorrencia": dict(
        gravidade="media", norma="Lei 14.133/2021, art. 74",
        como_deveria="Inexigibilidade é inviabilidade de competição; objeto que o Município compra por licitação tem "
                     "competição.",
        niveis=[Nivel.C], providencia="Pedir a justificativa da inviabilidade de competição, a carta de exclusividade "
                                      "e a pesquisa de mercado."),
    "fracionamento_despesa": dict(
        gravidade="alta", norma="Lei 14.133/2021, art. 75, § 1º",
        como_deveria="As dispensas de objetos da mesma natureza, no mesmo órgão e exercício, somam-se para o limite; "
                     "passando dele, a regra é licitar.",
        niveis=[Nivel.B], providencia="Pedir o plano de contratações anual e os processos das dispensas somadas, com "
                                      "o inciso de cada uma (as emergenciais não entram na soma)."),
    "modalidade_extinta": dict(
        gravidade="alta", norma="Lei 14.133/2021, arts. 28 e 193, II",
        como_deveria="Desde 30/12/2023 as modalidades são as do art. 28 da Lei 14.133/2021; convite, tomada de preços "
                     "e RDC só valem para processo anterior.",
        niveis=[Nivel.B], providencia="Pedir o processo e o edital da licitação declarada no empenho."),
    "pregao_obra": dict(
        gravidade="media", norma="Lei 14.133/2021, art. 29, parágrafo único",
        como_deveria="O pregão não se aplica a obra nem a serviço especial de engenharia; para elas, a concorrência.",
        niveis=[Nivel.C], providencia="Pedir o termo de referência e o projeto que classificaram o objeto."),
    "sem_edital": dict(
        gravidade="alta", norma="Lei 14.133/2021, arts. 54 e 72, parágrafo único",
        como_deveria="A licitação publica o edital no PNCP; a contratação direta publica o ato que a autoriza ou o "
                     "extrato do contrato.",
        niveis=[Nivel.B, Nivel.F], documento_faltante=True,
        providencia="Pedir o edital ou o ato que autorizou a contratação direta e cobrar a publicação no PNCP."),
    "indenizacao": dict(
        gravidade="alta", norma="Lei 14.133/2021, arts. 95 e 149; Lei 4.320/1964, art. 60",
        como_deveria="Serviço e fornecimento têm contrato vigente antes da execução; a indenização por serviço sem "
                     "contrato é exceção, com apuração de responsabilidade de quem deu causa.",
        niveis=[Nivel.B], providencia="Pedir o processo da indenização, o termo de reconhecimento da dívida, a apuração "
                                      "de responsabilidade e a licitação do serviço."),
}


def ficha(a, competencia: str | None = None) -> Ficha | None:
    base = _BASE.get(a.tipo)
    if base is None:
        return None
    custodia = [Original(url=o.get("url", ""), coletado_em=o.get("coletado_em", ""), sha256=o.get("sha256", ""),
                         fonte=o.get("fonte", "")) for o in a.dados.get("custodia") or [] if o.get("url")]
    obs = ("Indício, não acusação: o cruzamento usa o CNPJ inteiro do credor (matriz e filiais) e o órgão; a "
           "providência diz o documento que fecha o alerta.")
    return emitir(codigo=f"{CODIGOS[a.tipo]}-{a.chave}", familia=Familia.PRC,
                  titulo=f"{TITULOS[a.tipo]}: {a.orgao.title() if a.orgao else 'órgão não informado'}",
                  como_esta=a.descricao[:1].upper() + a.descricao[1:] + ".", competencia=competencia,
                  custodia=custodia, observacao=obs, **base)
