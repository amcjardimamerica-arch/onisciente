"""As emendas parlamentares do ano, uma a uma, e o caminho do dinheiro de cada uma.

Pedido do titular de 24/12/2026: uma aba que identifique todas as emendas parlamentares do ano, com o empenho, a
entidade, a finalidade, o contato da entidade que recebeu, o cadastro dela na Receita e o que mais ajude a montar o
caminho do dinheiro. São dados públicos da entidade e vão inteiros, como a fonte publica.

De onde vem cada parte (nada aqui vai à rede):

- **municipais**: o painel da Prefeitura (captura em ``dados/onisciente/capturas``) é a lista; a lei do orçamento
  (o texto da Lei 11.590/2026, em ``corpus``) dá a finalidade e os centavos; o empenho, a liquidação e o pagamento vêm da
  despesa do Portal da Transparência (``despesa_eventos``), ligados pelo número da emenda escrito no histórico;
- **estaduais**: o Anexo IV da lei do orçamento do Estado e a lista do portal do Município (capturas), mais as
  emendas estaduais citadas no histórico dos empenhos do Município;
- **federais**: o arquivo único do Portal da Transparência da União (``emendas_municipio``), mais as citadas no
  histórico dos empenhos do Município.

A ligação do empenho com a emenda é pelo número que o próprio empenho escreve, e só vale quando outro dado do
empenho confirma (o parlamentar, a entidade ou o valor). O que não confirma fica sem ligação e vira alerta: nada é
adivinhado. O CNPJ é o do credor do empenho ou o que a fonte publica; quando só o nome existe, ele é procurado entre
os credores do Município e só entra com o nome igual, e a tela diz como foi achado.
"""

from __future__ import annotations

import calendar
import difflib
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .. import RAIZ
from .. import partes as _partes
from ..coletores.cnpj import cnpj_valido, so_cnpj

CAPTURAS = RAIZ / "dados" / "onisciente" / "capturas"
PAINEL_DO_ROBO = RAIZ / "dados" / "onisciente" / "emendas" / "painel_goiania.json"     # coletores/emendas_fontes.py, todo dia
LOA = RAIZ / "corpus" / "orcamento" / "loa_2026_lei_11590_texto.txt"
EXERCICIO = 2026
CNPJ_MUNICIPIO = "01612092000123"
ESFERAS = ("municipal", "estadual", "federal")

# As fontes de recurso do Município que carregam emenda de fora (código antigo do TCM-GO, dois últimos dígitos).
FONTES_ESTADUAIS = {"137", "237", "131", "231"}
FONTES_FEDERAIS = {"181", "281", "182", "282"}

# Os alertas: código -> (gravidade, título curto, o que quer dizer). "sem_dado" é falta de publicação.
ALERTAS: dict[str, tuple[str, str, str]] = {
    "impedida": ("critica", "Impedimento que alcança o repasse",
                 "No dia do empenho ou no mês do recebimento, quem recebeu estava impedido por sanção que vale para o "
                 "repasse. Conferir a data do contrato: a sanção não desfaz o contrato assinado antes dela."),
    "cadastro_inativo": ("critica", "Cadastro na Receita que não está ativo",
                         "A Receita publica a entidade com situação diferente de ATIVA."),
    "menos_de_um_ano": ("alta", "Entidade com menos de um ano no empenho",
                        "Para parceria com o Município, a Lei 13.019/2014, artigo 33, V, a, pede no mínimo um ano de "
                        "existência com cadastro ativo."),
    "acima_da_emenda": ("alta", "Pago acima do valor da emenda",
                        "O pago pelos empenhos desta emenda passa do valor dela. Pode haver outro recurso no mesmo "
                        "empenho, ou aumento da emenda que não está publicado."),
    "empenho_repetido": ("media", "Empenhos acima do valor, sem pagamento a mais",
                         "A soma dos empenhos passa do valor da emenda, e o pago não passa. Pode ser empenho refeito, com "
                         "a anulação do primeiro ainda não publicada."),
    "sancao_registrada": ("media", "Sanção registrada, conferir alcance",
                          "Quem recebeu tinha sanção vigente em cadastro público, aplicada por outro órgão. Pelo que o "
                          "cadastro publica, ela vale para quem a aplicou; o arquivo não diz quem pagou, e por isso o "
                          "alcance sobre este dinheiro não está provado."),
    "autor_diverge": ("alta", "O empenho cita outro parlamentar",
                      "O número é o desta emenda, mas o histórico do empenho traz o nome de outro parlamentar."),
    "cidade_diverge": ("media", "O empenho escreve outra cidade",
                       "O Estado registra esta emenda em Goiânia, onde fica a sede de quem recebe, e o empenho do Estado escreve outro "
                       "município. Pode ser entidade com sede num lugar e ação em outro."),
    "estado_pagou_acima": ("media", "Pagamentos do Estado acima do valor da emenda",
                           "Os dados abertos do Estado somam mais pagamento do que o valor desta emenda. Pode ser ordem que o banco "
                           "devolveu e foi refeita, o que os dados não dizem. É ponto a conferir, não prova de pagamento a mais."),
    "pago_fora_do_painel": ("media", "Pago no Portal, sem pagamento no painel",
                            "O Portal da Transparência traz pagamento e o painel das emendas mostra zero ou outro valor."),
    "painel_sem_pagamento": ("media", "Painel diz pago, sem valor pago",
                             "A situação no painel é Pagamento efetuado, e nem o painel nem o Portal mostram o valor pago."),
    "valor_diverge": ("media", "Valor do painel diferente do da lei do orçamento",
                      "Pode ser remanejamento; o ato que mudou o valor não está publicado junto da emenda."),
    "recebedor_diverge": ("alta", "Empenho a entidade diferente da do painel",
                          "O painel nomeia uma entidade e o repasse foi empenhado a outra, de nome diferente. Pode ser "
                          "troca de entidade ou repasse por entidade de apoio; o ato não está publicado junto da emenda."),
    "finalidade_outra": ("media", "Finalidade cita outra entidade",
                         "A finalidade escrita na lei do orçamento nomeia uma entidade, um órgão ou uma unidade pública, e "
                         "quem recebe é outra entidade. Pode ser remanejamento regular, ou entidade que executa o serviço para "
                         "quem a lei cita. O painel da Prefeitura tem uma coluna que diz se houve redestinação, e o detalhe "
                         "da emenda mostra o que ela escreve; o ato da troca não está publicado."),
    "troca_nao_declarada": ("media", "Entidade diferente da lei, sem redestinação declarada",
                            "A lei do orçamento nomeia uma entidade, um órgão ou uma unidade pública, quem recebe é outra entidade, "
                            "e o painel da Prefeitura escreve que não houve redestinação. Pode ser preenchimento incompleto do painel."),
    "cnpj_diverge": ("media", "CNPJ do painel diferente do credor",
                     "O nome é o mesmo no painel e no empenho, e o CNPJ não. O mais provável é erro de digitação no painel."),
    "cnpj_invalido": ("media", "CNPJ do painel com erro",
                      "O CNPJ que o painel da Prefeitura publica para esta emenda não existe: falta dígito ou o número "
                      "verificador não confere."),
    "nao_acatada": ("media", "Emenda não acatada",
                    "O painel mostra a emenda como não acatada. O motivo do impedimento técnico não está publicado."),
    "fora_do_painel": ("sem_dado", "Fora do painel da Prefeitura",
                       "A emenda está na lei do orçamento ou num empenho e não aparece no painel das emendas."),
    "sem_empenho": ("sem_dado", "Sem empenho localizado",
                    "Nenhum empenho do Portal da Transparência cita esta emenda."),
    "sem_entidade": ("sem_dado", "Sem a entidade beneficiada", "A fonte não diz quem recebe."),
    "sem_cnpj": ("sem_dado", "Entidade sem CNPJ publicado",
                 "A fonte traz só o nome, ou um CNPJ que não existe, e ainda não há empenho que diga o CNPJ."),
    "sem_cadastro": ("sem_dado", "Cadastro da Receita ainda não lido",
                     "O CNPJ é conhecido e a leitura do cadastro entra na próxima coleta do sistema."),
    "sem_contato": ("sem_dado", "Sem telefone nem e-mail na Receita",
                    "O cadastro da Receita não traz telefone nem e-mail da entidade."),
    "sem_finalidade": ("sem_dado", "Sem a finalidade publicada",
                       "O objeto da emenda não foi localizado em nenhuma fonte lida."),
}
SEM_SELO = {"sem_dado"}


# =============================================================================================
# Peças
# =============================================================================================

def sha(obj) -> str:
    """O hash de um registro: o JSON com as chaves em ordem, sem espaços."""
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                          .encode("utf-8")).hexdigest()


def chato(texto) -> str:
    """Sem acento, em caixa alta, só letras e números: só para comparar, nunca para mostrar."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]+", " ", t).strip()


_VAZIAS = set("DE DA DO DAS DOS E A O EM PARA NO NA DR DRA ASSOCIACAO INSTITUTO FUNDACAO GOIANIA GOIAS LTDA ME EPP "
              "EIRELI MUNICIPAL SECRETARIA ESCOLA CONSELHO ESCOLAR GESTOR CENTRO VEREADOR VEREADORA".split())


def termos(texto) -> set[str]:
    return {t for t in chato(texto).split() if len(t) > 2 and t not in _VAZIAS}


def reais(texto) -> float | None:
    """'1.234,56', '1234.56' ou número -> float; vazio -> None."""
    if isinstance(texto, (int, float)):
        return float(texto)
    t = str(texto or "").strip().replace("R$", "").strip()
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def numero(texto) -> str:
    """O número da emenda municipal na forma da comparação: '09.15' e '9.15' são a mesma ('9.15')."""
    partes = [p for p in str(texto or "").strip().split(".") if p.isdigit()]
    if not partes:
        return ""
    return ".".join([str(int(partes[0])), *(f"{int(p):02d}" for p in partes[1:])])


_NUM = re.compile(r"(?<!\d)(?<!\d[.,/])(\d{1,2})[.,](\d{2,3})(?:[.,](\d{2}))?(?![.,]?\d)")
_NUM_COLADO = re.compile(r"EMENDA[^0-9]{0,60}?(\d{3,4})(?!\d|[.,/]\d)")
_MOEDA = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{3})*,\d{2})(?!\d)")
_E_EMENDA = re.compile(r"EMEN-?\s*M?N?DA|IMPOSITIV|PARLAMENTAR|VEREADOR|\bEPI\b")
_LOA_ANTERIOR = re.compile(r"EXERCICIO (?:FINANCEIRO )?DE (20\d\d)")


def historico_chato(texto) -> str:
    return unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().upper()


def numeros_no_historico(h: str) -> list[tuple[str, int, int]]:
    """Os números com cara de emenda municipal no histórico: (número, começo, fim). O histórico escreve '30.47',
    '4,19' e, sem o ponto, '1708' (17.08)."""
    out = [(numero(".".join(g for g in m.groups() if g)), m.start(), m.end()) for m in _NUM.finditer(h)]
    for m in _NUM_COLADO.finditer(h):
        s = m.group(1)
        out.append((numero(f"{s[:-2]}.{s[-2:]}"), m.start(1), m.end(1)))
    return out


@dataclass
class Empenho:
    numero: str
    data: str
    orgao: str
    credor: str
    documento: str
    valor: float
    fonte: str
    elemento: str
    historico: str
    sha256: str
    anulado: float = 0.0
    liquidado: float = 0.0
    pago: float = 0.0
    ultimo_pagamento: str = ""

    @property
    def liquido(self) -> float:
        return round(self.valor - self.anulado, 2)


@dataclass
class Emenda:
    id: str
    esfera: str
    ano: int | None
    numero: str
    autor: str
    entidade: str = ""
    cnpj: str = ""
    como_cnpj: str = ""             # emenda, credor, painel, nome_igual
    cnpj_painel: str = ""           # municipais: o CNPJ como o painel da Prefeitura escreve, com os erros dele
    finalidade: str = ""
    area: str = ""
    situacao: str = ""
    processo: str = ""
    objeto_painel: str = ""         # municipais: o objeto que o painel publica, quando difere do da lei
    redestinacao: str = ""          # municipais: o que o painel escreve em Redestinação/Observação
    substituida: bool = False       # municipais: está na lei e saiu do painel; o valor dela já está em outra linha
    valor: float | None = None
    valor_loa: float | None = None
    pago_painel: float | None = None
    recebido: float | None = None   # federais: o que o favorecido recebeu no ano (Portal da União)
    tipo: str = ""
    recorte: str = ""
    origem: str = ""                # a fonte da lista (chave em FONTES)
    sha256: str = ""                # hash da linha na fonte
    empenhos: list[tuple[str, float]] = field(default_factory=list)       # (número do empenho, parte desta emenda)
    favorecidos: list[dict] = field(default_factory=list)
    alertas: list[str] = field(default_factory=list)
    notas: list[str] = field(default_factory=list)
    origem_empenhos: list[dict] = field(default_factory=list)   # o empenho do Estado ou da União (emendas_origem.py); não soma com o do Município
    indicou: list[str] = field(default_factory=list)        # comissão: quem apoiou o pedido (União); bancada: quem o empenho do Município cita
    cidades: list[str] = field(default_factory=list)        # estaduais e federais: os municípios de Goiás que recebem
    lugar: str = ""                 # estaduais do sistema do Estado: orgao, goiania (sede aqui) ou fora (sede em outra cidade)
    sancoes: list[dict] = field(default_factory=list)       # as sanções que coincidem com o dinheiro (sancoes_da_emenda)

    @property
    def so_sede(self) -> bool:
        """Federal paga a quem tem sede em Goiânia, sem destino a Goiânia na fonte: pode ser venda a outro estado."""
        return self.esfera == "federal" and self.recorte.startswith("Recebida por quem tem sede")


def _captura(prefixo: str, pasta: Path = CAPTURAS) -> dict:
    """A captura mais nova com esse prefixo (o nome termina com a data da leitura)."""
    return next(iter(_capturas(prefixo, pasta)), {})


def _capturas(prefixo: str, pasta: Path = CAPTURAS):
    """Todas as capturas com esse prefixo, da mais nova para a mais antiga."""
    for a in sorted(Path(pasta).glob(f"{prefixo}_*.json"), reverse=True):
        yield json.loads(a.read_text(encoding="utf-8"))


def painel_municipal() -> dict:
    """O painel da Prefeitura: a leitura diária do robô; sem ela, a captura feita à mão em 24/12/2026."""
    if PAINEL_DO_ROBO.exists():
        return json.loads(PAINEL_DO_ROBO.read_text(encoding="utf-8"))
    return _captura("emendas_municipais")


# =============================================================================================
# A despesa
# =============================================================================================

def ler_empenhos(con, ano: int = EXERCICIO) -> dict[str, Empenho]:
    """Os empenhos do ano cujo histórico fala de emenda, com a anulação, a liquidação e o pagamento de cada um."""
    if con is None or not _partes.tem_tabela(con, "despesa_eventos"):
        return {}
    de, ate = f"{ano}-01-01", f"{ano}-12-31"
    out: dict[str, Empenho] = {}
    for emp, dia, orgao, credor, doc, valor, fonte, elem, hist, sh in con.execute(
            "SELECT empenho, data, orgao, credor, documento, valor, fonte, elemento, historico, sha256 "
            "FROM despesa_eventos WHERE tipo = 'empenho' AND data BETWEEN ? AND ?", (de, ate)):
        if emp and _E_EMENDA.search(historico_chato(hist)):
            out[emp] = Empenho(emp, dia or "", orgao or "", credor or "", doc or "", float(valor or 0), fonte or "",
                               elem or "", " ".join(str(hist or "").split()), sh or "")
    if not out:
        return out
    for tipo, emp, dia, valor in con.execute(
            "SELECT tipo, empenho, data, valor FROM despesa_eventos WHERE tipo IN ('anulacao', 'liquidacao', 'pagamento') "
            "AND data >= ?", (de,)):
        e = out.get(emp)
        if e is None:
            continue
        v = float(valor or 0)
        if tipo == "anulacao":
            e.anulado += v
        elif tipo == "liquidacao":
            e.liquidado += v
        else:
            e.pago += v
            e.ultimo_pagamento = max(e.ultimo_pagamento, dia or "")
    return out


# =============================================================================================
# Municipais
# =============================================================================================

def municipais(painel: dict, loa: list[dict]) -> dict[str, Emenda]:
    """número -> emenda. O painel é a lista; a lei do orçamento completa a finalidade e os centavos."""
    out: dict[str, Emenda] = {}
    da_loa = {numero(x.get("item")): x for x in loa if numero(x.get("item"))}
    for p in painel.get("linhas") or []:
        n = numero(p.get("emenda"))
        if not n:
            continue
        x = da_loa.get(n) or {}
        pai = da_loa.get(".".join(n.split(".")[:2])) or {} if n.count(".") == 2 else {}
        v, vl = reais(p.get("valor")), reais(x.get("valor"))
        # O painel corta os centavos: quando a lei tem o mesmo valor, valem os centavos da lei.
        valor = vl if v is not None and vl is not None and abs(v - vl) < 1 else v
        e = Emenda(id=f"M-{n}", esfera="municipal", ano=EXERCICIO, numero=str(p.get("emenda") or "").strip(),
                   autor=str(p.get("parlamentar") or "").strip(), entidade=str(p.get("instituicao") or "").strip(),
                   finalidade=_objeto(x.get("objeto") or pai.get("objeto")), area=str(x.get("area") or pai.get("area") or ""),
                   situacao=str(p.get("situacao") or "").replace("_", " ").strip(),
                   processo=str(p.get("processo") or "").strip(" -"), valor=valor, valor_loa=vl,
                   pago_painel=reais(p.get("pago")), cnpj_painel=str(p.get("cnpj") or "").strip(), origem="painel_municipal", sha256=str(p.get("sha256") or ""),
                   tipo="Emenda impositiva municipal", recorte="Orçamento de Goiânia")
        if v is not None and vl is not None and abs(v - vl) >= 1:
            e.alertas.append("valor_diverge")
        obj = _objeto(p.get("objeto"))
        e.objeto_painel = obj if obj and chato(obj) != chato(e.finalidade) else ""
        e.finalidade = e.finalidade or obj
        e.redestinacao = " ".join(str(p.get("redestinacao") or "").split())
        out[n] = e
    # O painel fecha com o total da lei: a emenda que saiu dele já tem o valor em outra linha, e somar as duas contaria
    # o mesmo dinheiro duas vezes (sete emendas, R$ 465 mil, em 24/12/2026). 31/12/2026: a regra pedia o total igual ao
    # da lei; bastou a Prefeitura mudar o valor de três emendas e devolver uma ao painel (R$ 100 mil no total) para as sete voltarem a contar em
    # dobro. Agora elas ficam fora da soma quando o painel sem elas está mais perto do total da lei do que com elas.
    faltam = {n: x for n, x in da_loa.items() if n not in out and not any(m.startswith(n + ".") for m in out)}
    # A conta é por vereador (o número antes do primeiro ponto): o aumento da emenda de um não paga o sumiço da de outro.
    fecha: dict[str, bool] = {}
    for g in {n.split(".")[0] for n in faltam}:
        lei = sum(reais(x.get("valor")) or 0 for n, x in da_loa.items() if n.split(".")[0] == g)
        no_painel = sum(e.valor or 0 for n, e in out.items() if n.split(".")[0] == g)
        fora = sum(reais(x.get("valor")) or 0 for n, x in faltam.items() if n.split(".")[0] == g)
        fecha[g] = no_painel > 0 and abs(no_painel - lei) < abs(no_painel + fora - lei)
    for n, x in faltam.items():
        out[n] = Emenda(id=f"M-{n}", esfera="municipal", ano=EXERCICIO, numero=str(x.get("item")),
                        autor=str(x.get("vereador") or ""), finalidade=_objeto(x.get("objeto")),
                        area=str(x.get("area") or ""), valor=reais(x.get("valor")), valor_loa=reais(x.get("valor")),
                        origem="loa_municipal", sha256=sha(x), tipo="Emenda impositiva municipal",
                        recorte="Orçamento de Goiânia", alertas=["fora_do_painel"], substituida=fecha[n.split(".")[0]])
    return out


def emendas_da_lei(texto: str) -> list[dict]:
    """A lista "EMENDAS IMPOSITIVAS APROVADAS" do texto da lei do orçamento: número, parlamentar, objeto e valor.

    Lida do texto publicado no Sileg. A lista antiga (``dados/emendas_loa_2026.json``) tem 938 das 977 emendas e o
    começo de vários objetos cortado; a do texto está inteira, e a soma dela é a do painel da Prefeitura."""
    linhas = [" ".join(x.split()) for x in texto.splitlines()]
    try:
        i = next(k for k, x in enumerate(linhas) if x.startswith("EMENDAS IMPOSITIVAS APROVADAS"))
    except StopIteration:
        return []
    out, num = [], re.compile(r"\d{1,2}\.\d{2,3}")
    while i < len(linhas):
        if not num.fullmatch(linhas[i]):
            i += 1
            continue
        item, bloco, i = linhas[i], [], i + 1
        while i < len(linhas) and not linhas[i].startswith("R$") and not num.fullmatch(linhas[i]):
            if linhas[i]:
                bloco.append(linhas[i])
            i += 1
        if i < len(linhas) and linhas[i].startswith("R$") and bloco:
            out.append({"item": item, "vereador": bloco[0], "objeto": " ".join(bloco[1:]), "valor": reais(linhas[i])})
            i += 1
    return out


def _objeto(texto) -> str:
    return " ".join(str(texto or "").split())


def _casa(e: Emenda, emp: Empenho, h: str, perto: bool, parlamentares: dict[str, set[str]]) -> tuple[int, bool]:
    """(pontos da ligação, outro parlamentar citado)."""
    th = termos(h)
    autor = bool(parlamentares.get(e.autor, termos(e.autor)) & th)
    entidade = bool(termos(e.entidade) & (termos(emp.credor) | th))
    valor = e.valor is not None and abs(e.valor - emp.valor) < 1.5
    outro = not autor and any(ts and ts <= th for a, ts in parlamentares.items() if a != e.autor)
    return 3 * autor + 2 * entidade + 2 * valor + perto, outro


def ligar_municipais(ems: dict[str, Emenda], emps: dict[str, Empenho]) -> set[str]:
    """Liga os empenhos às emendas municipais; devolve os empenhos usados. Um empenho que cita duas emendas com o
    valor de cada uma é repartido como ele mesmo diz; sem o valor de cada uma, fica na primeira, com a nota."""
    parlamentares = {e.autor: termos(e.autor) for e in ems.values() if e.autor}
    filhos: dict[str, list[str]] = defaultdict(list)
    for n in ems:
        if n.count(".") == 2:
            filhos[".".join(n.split(".")[:2])].append(n)
    usados: set[str] = set()
    for emp in emps.values():
        h = historico_chato(emp.historico)
        ano = _LOA_ANTERIOR.search(h)
        if (ano and int(ano.group(1)) < EXERCICIO) or "268/2024" in h:
            continue
        achadas: list[tuple[int, str, int, int, bool]] = []
        for n, i, f in numeros_no_historico(h):
            alvos = [n] if n in ems else filhos.get(n, [])
            perto = any(t in h[max(0, i - 60):i] for t in ("EMENDA", "IMPOSI", "EPI"))
            melhor = None
            for a in alvos:
                pts, outro = _casa(ems[a], emp, h, perto, parlamentares)
                if melhor is None or pts > melhor[0]:
                    melhor = (pts, a, i, f, outro)
            if melhor and melhor[0] >= 2 and melhor[1] not in {x[1] for x in achadas}:
                achadas.append(melhor)
        # Emenda de fora (fonte de recurso estadual ou federal) só entra com o parlamentar e mais um dado.
        if emp.fonte in FONTES_ESTADUAIS | FONTES_FEDERAIS:
            achadas = [x for x in achadas if x[0] >= 5]
        if not achadas:
            sem_numero = _sem_numero(ems, emp, h, parlamentares)
            if sem_numero:
                e = ems[sem_numero]
                e.empenhos.append((emp.numero, emp.valor))
                e.notas.append(f"O empenho {emp.numero} não escreve o número da emenda: ligado pelo parlamentar, pela "
                               "entidade e pelo valor, iguais aos desta emenda e de nenhuma outra.")
                usados.add(emp.numero)
            continue
        # Só fica mais de uma quando o empenho dá o valor de cada uma; senão, a de mais pontos.
        fortes = [x for x in achadas if x[0] >= 3]
        partes = _repartir(emp, h, fortes) if len(fortes) > 1 else {}
        if not partes:
            m = max(achadas, key=lambda x: x[0])
            partes = {m[1]: emp.valor}
            for x in fortes:
                if x[1] != m[1]:
                    ems[m[1]].notas.append(f"O empenho {emp.numero} cita também a emenda {ems[x[1]].numero}, sem dizer "
                                           "quanto é de cada uma; o valor inteiro está aqui.")
                    ems[x[1]].notas.append(f"Citada no empenho {emp.numero}, somado inteiro na emenda "
                                           f"{ems[m[1]].numero}, porque ele não diz quanto é de cada uma.")
        for n, v in partes.items():
            ems[n].empenhos.append((emp.numero, v))
            if next(x[4] for x in achadas if x[1] == n) and "autor_diverge" not in ems[n].alertas:
                ems[n].alertas.append("autor_diverge")
        usados.add(emp.numero)
    return usados


def _repartir(emp: Empenho, h: str, achadas: list[tuple]) -> dict[str, float]:
    """Os valores que o histórico escreve logo depois de cada emenda, se somam o empenho."""
    ordem = sorted(achadas, key=lambda x: x[2])
    out: dict[str, float] = {}
    for i, x in enumerate(ordem):
        fim = ordem[i + 1][2] if i + 1 < len(ordem) else x[3] + 70
        m = _MOEDA.search(h[x[3]:fim])
        if not m:
            return {}
        out[x[1]] = reais(m.group(1)) or 0.0
    return out if abs(sum(out.values()) - emp.valor) < 1 else {}


def _sem_numero(ems: dict[str, Emenda], emp: Empenho, h: str, parlamentares: dict[str, set[str]]) -> str:
    """A única emenda com o mesmo parlamentar, a mesma entidade e o mesmo valor do empenho sem número."""
    if emp.fonte in FONTES_ESTADUAIS | FONTES_FEDERAIS or "MUNICIPAL" not in h:
        return ""
    th, tc = termos(h), termos(emp.credor)
    achadas = [n for n, e in ems.items() if e.valor is not None and abs(e.valor - emp.valor) < 1.5
               and parlamentares.get(e.autor, set()) & th and len(termos(e.entidade) & tc) >= 1]
    return achadas[0] if len(achadas) == 1 else ""


def municipais_de_antes(emps: dict[str, Empenho], usados: set[str], ems: dict[str, Emenda]) -> list[Emenda]:
    """As emendas municipais que só o empenho mostra: as da lei de um ano anterior, empenhadas em 2026, e as deste
    ano que não estão nem no painel nem na lista da lei."""
    out: dict[str, Emenda] = {}
    for emp in emps.values():
        if emp.numero in usados or emp.fonte in FONTES_ESTADUAIS | FONTES_FEDERAIS:
            continue
        h = historico_chato(emp.historico)
        ano = _LOA_ANTERIOR.search(h)
        ano_da_lei = int(ano.group(1)) if ano else (2025 if "268/2024" in h else EXERCICIO)
        if not (re.search(r"EMENDA (?:PARLAMENTAR |IMPOSITIVA )*M[IU]N[IC]{1,3}IPAL|NATUREZA IMPOSITIVA|EPI[\s.-]*N|"
                          r"IMPOSITIVA PARLAMENTAR", h)):
            continue
        nums = [n for n, i, _f in numeros_no_historico(h)
                if re.search(r"EMENDA|EPI|IMPOSI", h[max(0, i - 60):i])]
        if not nums:
            continue
        # A lista da lei deste ano está inteira: número que não está nela, sem o ano escrito, é de um ano que o empenho
        # não diz.
        if not ano and ano_da_lei == EXERCICIO:
            ano_da_lei = None
        chave = f"{ano_da_lei or '-sem-ano'}-{nums[0]}"
        if chave not in out:
            m = re.search(r"(?:PARLAMENTAR|VEREADORA?)[:\s]+([A-Z .]{5,40})", h)
            out[chave] = Emenda(id=f"M{ano_da_lei or '-sem-ano'}-{nums[0]}", esfera="municipal", ano=ano_da_lei, numero=nums[0],
                                autor=_autor_do_historico(m.group(1) if m else ""), entidade=emp.credor,
                                finalidade=emp.historico, situacao="Só no empenho", origem="despesa",
                                sha256=emp.sha256, tipo="Emenda impositiva municipal",
                                recorte="Orçamento de Goiânia", alertas=["fora_do_painel"])
        out[chave].empenhos.append((emp.numero, emp.valor))
        usados.add(emp.numero)
    return list(out.values())


def _autor_do_historico(t: str) -> str:
    t = re.split(r"\b(?:AUTORIZA|ITEM|ITENS|PRODUTO|MODALIDADE|EM ATEND|REFER|PEDIDO|DESTIN|CONF|PARA|ANEXO|ESPELHO|ASSOCIACAO|INSTITUTO|PROCESSO|VALOR|NA MODALIDADE|PEDIDO|NR|SEI|SCC|PORTARIA|PROPOSTA)",
                 " ".join(t.split()))[0].strip(" .-/")
    t = re.sub(r"^DEP\w*\.?\s+(?:EST\w+|FED\w+)\s+", "", t)
    ps = t.split()
    while ps and len(ps[-1]) <= 2:                       # sobra da frase seguinte: "ACCORSI NA", "ALVES DE"
        ps.pop()
    if " ".join(ps) in ("", "FEDERAL", "ESTADUAL", "PARLAMENTAR", "INDIVIDUAIS", "INDIVIDUAL", "BANCADA", "AMPOLA"):
        return ""
    return " ".join(p.capitalize() if len(p) > 2 else p.lower() for p in ps)


# =============================================================================================
# Estaduais
# =============================================================================================

def _numero_estadual(t) -> str:
    return str(t or "").strip().lstrip("0")


def estaduais(anexo: dict) -> dict[str, Emenda]:
    out: dict[str, Emenda] = {}
    mudou = {_numero_estadual(x["numero"]): x for x in anexo.get("mudancas") or []}
    for x in anexo.get("linhas") or []:
        n = _numero_estadual(x.get("numero"))
        cnpj = so_cnpj(x.get("cnpj"))
        proprio = cnpj == CNPJ_MUNICIPIO
        out[n] = Emenda(id=f"E-{n}", esfera="estadual", ano=EXERCICIO, numero=str(x.get("numero")),
                        autor=str(x.get("autor") or ""), entidade=str(x.get("beneficiario") or ""), cnpj=cnpj,
                        como_cnpj="emenda" if cnpj else "", finalidade=str(x.get("objeto") or ""),
                        area=str(x.get("area") or ""), valor=reais(x.get("valor")), origem="anexo_estadual",
                        sha256=str(x.get("sha256") or ""), tipo="Emenda impositiva estadual",
                        situacao="Na lei do orçamento do Estado",
                        recorte="Repasse ao Município" if proprio else "Entidade indicada, localização Goiânia",
                        processo="", notas=[f"Unidade do Estado que executa: {x.get('unidade')}."])
        if n in mudou:
            a = mudou[n]["antes"]
            cidade = "" if a["localizacao"] == x.get("localizacao") else f", com localização {a['localizacao']}"
            out[n].notas.append(f"A lista de {'/'.join(reversed(anexo['mudancas_desde'].split('-')))} trazia {a['beneficiario']}{cidade}.")
    for x in (anexo.get("portal_do_municipio") or {}).get("linhas") or []:
        n = _numero_estadual(x.get("numero"))
        if n in out:
            out[n].situacao = f"{x.get('situacao')} (portal do Município)"
            continue
        out[n] = Emenda(id=f"E-{n}", esfera="estadual", ano=EXERCICIO, numero=str(x.get("numero")),
                        autor=str(x.get("autor") or ""), entidade=str(x.get("beneficiario") or ""),
                        valor=reais(x.get("valor")), origem="portal_municipio_estaduais",
                        sha256=str(x.get("sha256") or ""), tipo="Emenda impositiva estadual",
                        situacao=f"{x.get('situacao')} (portal do Município)", recorte="Recebida pelo Município")
    return out


_EST_NUM = re.compile(r"(?:EMENDA\s*(?:PARLAMENTAR)?\s*(?:ESTADUAL)?\s*[-:]?\s*(?:N[RO.]*\s*[.:]?)?\s*|"
                      r"N[RO.]*\s*(?:DA\s*)?EMENDA\s*:?\s*)(\d{1,4}(?:\.\d{1,2})?)(?:/(20\d\d))?(?![\d.]*\d)")
_EST_AUTOR = re.compile(r"(?:DEPUTAD[OA] ESTADUAL|AUTORIA D[OA]|PARLAMENTAR\s*:|PARLAM[A-Z]*\.?\s*ESTADUAL\s*[:,]|/20\d\d\s*/)\s*"
                        r"(?:DEPUTAD[OA] ESTADUAL\s*)?([A-Z][A-Z ]{6,38})")


def estaduais_no_empenho(out: dict[str, Emenda], emps: dict[str, Empenho], usados: set[str]) -> None:
    """As emendas estaduais que o empenho do Município cita (compra ou repasse do Fundo de Saúde)."""
    for emp in emps.values():
        if emp.numero in usados:
            continue
        h = historico_chato(emp.historico)
        if not (emp.fonte in FONTES_ESTADUAIS or "EMENDA PARLAMENTAR ESTADUAL" in h or "EMENDA PARLAM.ESTADUAL" in h):
            continue
        if "EMENDA" not in h:
            continue
        m = _EST_NUM.search(h)
        a = _EST_AUTOR.search(h)
        autor = _autor_do_historico(a.group(1)) if a else ""
        n, ano = (m.group(1), int(m.group(2)) if m.group(2) else None) if m else ("", None)
        if ano is None and re.search(r"25[.\d]{12,}-\d|/2025", h) and n:
            ano = 2025
        alvo = out.get(n) if n and ano in (None, EXERCICIO) else None
        if alvo is not None and not (termos(alvo.autor) & termos(h)):
            alvo = None
        if alvo is None:
            chave = f"{n}/{ano or 's.a.'}" if n else f"sem número ({autor or 'parlamentar não escrito'})"
            alvo = out.get(chave)
            if alvo is None:
                alvo = out[chave] = Emenda(
                    id=f"E-{re.sub(r'[^0-9A-Za-z.]+', '-', chatinho(chave))}", esfera="estadual", ano=ano,
                    numero=n or "", autor=autor, finalidade=emp.historico, origem="despesa", sha256=emp.sha256,
                    tipo="Emenda estadual citada no empenho", situacao="Só no empenho do Município",
                    entidade="Fundo Municipal de Saúde de Goiânia", recorte="Recebida pelo Município",
                    notas=[] if n else ["O empenho não escreve o número da emenda."])
        elif autor and not alvo.autor:
            alvo.autor = autor
        alvo.empenhos.append((emp.numero, emp.valor))
        usados.add(emp.numero)


def chatinho(t: str) -> str:
    return chato(t).lower().replace(" ", "-") if not re.match(r"[\d./]+$", t) else t.replace("/", "-")


# =============================================================================================
# Federais
# =============================================================================================

def _identidade(x: tuple) -> tuple:
    """O que identifica uma linha do arquivo da União entre um retrato e outro, sem o que muda (situação e valores)."""
    pl, cod, mes, tipo, cnpj, nome, ref, js = x[0], x[1], x[3], x[4], x[6], x[7], x[10], x[15]
    if pl == "emendas":
        try:
            fixo = tuple(sorted((k, v) for k, v in json.loads(js).items() if not k.startswith("Valor")))
        except (ValueError, AttributeError):
            fixo = (js,)
        return pl, cod, fixo
    if pl == "favorecidos":
        return pl, cod, mes, tipo, cnpj, nome
    return pl, cod, ref, cnpj


def federais(con) -> dict[str, Emenda]:
    """código da emenda (doze dígitos, com o ano na frente) -> emenda. Entram as de 2026 e as de anos anteriores
    que pagaram alguém de Goiânia em 2026."""
    if con is None or not _partes.tem_tabela(con, "emendas_municipio"):
        return {}
    linhas = con.execute(
        "SELECT planilha, emenda, ano, mes, tipo, autor, cnpj, nome, situacao, objeto, referencia, "
        "valor_empenhado, valor_liquidado, valor_pago, valor, json FROM emendas_municipio "
        "WHERE emenda IS NOT NULL AND (ano = ? OR mes >= ?) ORDER BY rowid", (EXERCICIO, f"{EXERCICIO}01")).fetchall()
    # O banco guarda cada retrato do arquivo da União: a mesma linha volta com a situação ou o valor atualizado. Vale
    # o retrato mais novo de cada linha (o último gravado), senão a emenda somaria duas vezes.
    linhas = list({_identidade(x): x for x in linhas}.values())
    out: dict[str, Emenda] = {}
    vistos: dict[str, set] = defaultdict(set)
    for (pl, cod, _ano, mes, tipo, autor, cnpj, nome, sit, obj, ref, v_emp, _v_liq, _v_pago, valor, js) in linhas:
        cod = str(cod)
        e = out.get(cod)
        if e is None:
            ano = int(cod[:4]) if re.fullmatch(r"20\d{10}", cod) else None
            e = out[cod] = Emenda(id=f"F-{cod}", esfera="federal", ano=ano, numero=cod, autor=str(autor or ""),
                                  origem="portal_uniao", sha256="", recorte="Recebida por quem tem sede em Goiânia")
        e.tipo = e.tipo or str(tipo or "")
        e.autor = e.autor or str(autor or "")
        chave = (pl, js)
        if chave in vistos[cod]:
            continue
        vistos[cod].add(chave)
        if pl == "emendas":
            e.recorte = "Destinada a Goiânia"
            e.valor = round((e.valor if "emendas" in e.notas else 0) + float(v_emp or 0), 2) if v_emp else e.valor
            if "emendas" not in e.notas:
                e.notas.append("emendas")
            e.area = e.area or str(obj or "")
        elif pl == "parcerias":
            e.recorte = "Destinada a Goiânia"
            e.favorecidos.append({"tipo": "parceria", "cnpj": so_cnpj(cnpj), "nome": nome or "", "v": float(valor or 0),
                                  "objeto": obj or "", "situacao": sit or "", "ref": ref or ""})
            e.situacao = e.situacao or str(sit or "")
        elif pl == "plano_especiais":
            e.recorte = "Destinada a Goiânia"
            e.favorecidos.append({"tipo": "plano", "cnpj": so_cnpj(cnpj), "nome": nome or "", "v": float(valor or 0),
                                  "objeto": obj or "", "situacao": sit or "", "ref": ref or ""})
        elif pl == "favorecidos":
            e.favorecidos.append({"tipo": "recebido", "cnpj": so_cnpj(cnpj), "nome": nome or "", "v": float(valor or 0),
                                  "mes": str(mes or "")})
            e.recebido = round((e.recebido or 0) + float(valor or 0), 2)
    for e in out.values():
        pagou_antes = [n for n in e.notas if n != "emendas"]
        tinha_valor = "emendas" in e.notas
        e.notas = pagou_antes
        parc = [f for f in e.favorecidos if f["tipo"] == "parceria"]
        if not tinha_valor:
            e.valor = round(sum(f["v"] for f in parc), 2) if parc else None
            if parc:
                e.notas.append("Valor: a soma das parcerias da emenda com entidade de Goiânia.")
        objetos = list(dict.fromkeys(f["objeto"] for f in e.favorecidos if f.get("objeto")))
        e.finalidade = "; ".join(objetos[:6]) or e.area
        if len(objetos) > 6:
            e.finalidade += f"; e mais {len(objetos) - 6}"
        quem: dict[str, float] = defaultdict(float)
        for f in e.favorecidos:
            if f["cnpj"]:
                quem[f["cnpj"]] += f["v"]
        if quem:
            e.cnpj = max(quem, key=quem.get)
            e.como_cnpj = "emenda"
            e.entidade = next(f["nome"] for f in e.favorecidos if f["cnpj"] == e.cnpj)
        e.sha256 = sha(sorted(j for _p, j in vistos[e.numero]))
    return out


_FED_NUM = re.compile(r"(?<!\d)(\d{8})(?!\d)")
_FED_ANO = re.compile(r"(?:PROPOSTA|FNS)\D{0,8}\d{11}(20\d\d)|DE\s?\d{2}/\d{2}/\s?(?:20)?(2\d)\b")


def federais_no_empenho(out: dict[str, Emenda], emps: dict[str, Empenho], usados: set[str]) -> list[str]:
    """Liga os empenhos do Município às emendas federais pelo número de oito dígitos; devolve os que falam de emenda
    federal sem o número (ficam na lista dos sem ligação)."""
    sem_numero = []
    for emp in emps.values():
        if emp.numero in usados:
            continue
        h = historico_chato(emp.historico)
        if emp.fonte not in FONTES_FEDERAIS and not re.search(r"EMENDA (?:PARLAMENTAR )?FEDERAL|DEPUTAD[OA] FEDERAL", h):
            continue
        if not re.search(r"EMENDA|PARLAMENTAR", h):
            continue
        nums = [m.group(1) for m in _FED_NUM.finditer(h)
                if re.search(r"EMENDA|\bNR?\b|\bN[RO.]*$|BANCADA", h[max(0, m.start() - 45):m.start()])
                and "SEI" not in h[max(0, m.start() - 8):m.start()] and not m.group(1).startswith("0")]
        m = _FED_ANO.search(h)
        ano = int(m.group(1) or f"20{m.group(2)}") if m else None
        # O ano escrito no empenho manda: sem a emenda daquele ano na base, ela entra separada, e nunca vira a de outro
        # ano com o mesmo número. Sem ano escrito, vale a do exercício; sem ela, todos os empenhos do número se juntam.
        chaves = [f"{ano}{n}" for n in nums] if ano else [f"{EXERCICIO}{n}" for n in nums] + [f"s.a.-{n}" for n in nums]
        cod = next((c for c in chaves if c in out), "")
        if not cod and nums:
            cod = f"{ano}{nums[0]}" if ano else f"s.a.-{nums[0]}"
            a = re.search(r"PARLAMENTAR(?:ES)?\s*:?\s*([A-Z][A-Z .]{5,38})|DEP\w*\.? FEDERAL ([A-Z][A-Z .]{5,38})", h)
            out[cod] = Emenda(id=f"F-{cod}", esfera="federal", ano=ano, numero=nums[0],
                              autor=_autor_do_historico(next((g for g in a.groups() if g), "")) if a else "",
                              finalidade=emp.historico, origem="despesa", sha256=emp.sha256,
                              tipo="Emenda federal citada no empenho", situacao="Só no empenho do Município",
                              recorte="Recebida pelo Município", entidade=emp.credor)
        if not cod:
            sem_numero.append(emp.numero)
            continue
        out[cod].empenhos.append((emp.numero, emp.valor))
        if out[cod].origem == "portal_uniao" and not out[cod].cidades:       # sem a leitura do estado inteiro
            out[cod].recorte = "Destinada a Goiânia"
        usados.add(emp.numero)
    return sem_numero


# =============================================================================================
# Entidades: CNPJ, cadastro, contato, dirigentes e impedimentos
# =============================================================================================

def nomes_dos_credores(con) -> dict[str, str]:
    """nome comparável -> CNPJ, só dos nomes que têm um CNPJ só entre os credores do Município e o cadastro lido."""
    achados: dict[str, set[str]] = defaultdict(set)
    if con is None:
        return {}
    consultas = []
    if _partes.tem_tabela(con, "despesa_eventos"):
        consultas.append("SELECT DISTINCT credor, documento FROM despesa_eventos WHERE tipo = 'empenho'")
    if _partes.tem_tabela(con, "cnpj_empresas"):
        consultas += ["SELECT razao, cnpj FROM cnpj_empresas", "SELECT nome_fantasia, cnpj FROM cnpj_empresas"]
    for sql in consultas:
        for nome, doc in con.execute(sql):
            c = so_cnpj(doc)
            k = chato(nome)
            if len(c) == 14 and cnpj_valido(c) and len(k) >= 8:
                achados[k].add(c)
    return {k: next(iter(v)) for k, v in achados.items() if len(v) == 1}


_ORGAO = re.compile(r"(?:SECRETARIA|SECULT|SEMAS|SME|SMS|FUNDO|FMAS|FMS|CRAS|CREAS|CMEI|AGENCIA MUNICIPAL|AMMA)\b")
_REPASSE = ("335041", "335043", "445042")      # contribuição, subvenção social e auxílio a entidade sem fins lucrativos


def dar_cnpj(ems: list[Emenda], emps: dict[str, Empenho], por_nome: dict[str, str]) -> None:
    """O CNPJ de quem recebe: o que a fonte da emenda publica, o do credor do empenho, ou o do credor de nome igual."""
    for e in ems:
        if e.esfera == "federal" and e.origem == "portal_uniao":
            continue
        credores: dict[str, float] = defaultdict(float)
        for n, v in e.empenhos:
            c = so_cnpj(emps[n].documento)
            if len(c) == 14:
                credores[c] += v
        if not e.cnpj and credores:
            maior = max(credores, key=credores.get)
            # A compra feita pela secretaria tem como credor o fornecedor: ele aparece no empenho, e a emenda
            # continua com a unidade beneficiada como a fonte escreveu.
            nome = next(emps[n].credor for n, _v in e.empenhos if so_cnpj(emps[n].documento) == maior)
            e.cnpj, e.como_cnpj = maior, "credor"
            if not e.entidade:
                e.entidade = nome
        do_painel = so_cnpj(e.cnpj_painel)
        if len(do_painel) == 13:                         # a planilha da fonte come o zero do começo
            do_painel = do_painel.zfill(14)
        if do_painel and not (len(do_painel) == 14 and cnpj_valido(do_painel)):
            e.alertas.append("cnpj_invalido")
        elif do_painel and not e.cnpj:
            e.cnpj, e.como_cnpj = do_painel, "painel"
        elif do_painel and not _ORGAO.match(chato(e.entidade)):
            # Só no repasse direto à entidade: na compra, o credor é o fornecedor e difere mesmo. E só quando o painel
            # nomeia uma entidade: secretaria, CRAS e fundo são o próprio Município.
            for n, _v in e.empenhos:
                c = so_cnpj(emps[n].documento)
                if emps[n].elemento[:6] in _REPASSE and c and c[:8] != do_painel[:8] and emps[n].liquido > 0:
                    e.alertas.append("cnpj_diverge" if termos(e.entidade) & termos(emps[n].credor) else "recebedor_diverge")
        if not e.cnpj and e.entidade:
            c = por_nome.get(chato(e.entidade)) or por_nome.get(chato(e.entidade)[:60])
            if c:
                e.cnpj, e.como_cnpj = c, "nome_igual"


def cnpjs_das_emendas(con) -> list[str]:
    """Os CNPJs de quem recebe emenda do ano (credor do empenho, beneficiário estadual e favorecido federal), para o
    robô do cadastro da Receita buscar o que ainda falta. Só leitura; banco sem despesa nem emenda, lista vazia."""
    if con is None or not any(_partes.tem_tabela(con, t) and con.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone()
                              for t in ("despesa_eventos", "emendas_municipio")):
        return []
    achados: set[str] = set()
    # A fila do robô é a de Goiânia: do resto do estado, o cadastro já lido nas capturas basta (25/12/2026).
    lidos = {x["cnpj"] for k in _capturas("cadastro_emendas") for x in k.get("linhas") or [] if x.get("municipio") != "GOIANIA"}
    try:
        r = montar(con)
    except Exception:  # noqa: BLE001 - a lista das emendas nunca derruba o robô do cadastro
        return []
    for e in r["emendas"]:
        docs = [e.cnpj, *(f["cnpj"] for f in e.favorecidos), *(x["cnpj"] for x in e.origem_empenhos if x["fonte"] == "estado"), *(r["empenhos"][n].documento for n, _v in e.empenhos)]
        for d in docs:
            c = so_cnpj(d)
            if len(c) == 14 and cnpj_valido(c) and c not in lidos:
                achados.add(c)
    return sorted(achados)


def cadastros(con, cnpjs) -> dict[str, dict]:
    """O cadastro da Receita de cada CNPJ: o do banco e, no que ele ainda não tem, o da captura do dia."""
    out: dict[str, dict] = {}
    alvo = sorted({c for c in cnpjs if c})
    if con is not None and _partes.tem_tabela(con, "cnpj_empresas"):
        cols = ("cnpj, razao, nome_fantasia, situacao, data_situacao, motivo, data_abertura, natureza, porte, "
                "cnae_principal, municipio, uf, endereco, cep, telefone, email, fonte, data_base, consultado_em")
        for i in range(0, len(alvo), 400):
            parte = alvo[i:i + 400]
            marcas = ",".join("?" * len(parte))
            for r in con.execute(f"SELECT {cols} FROM cnpj_empresas WHERE cnpj IN ({marcas})", parte):
                out[r[0]] = dict(zip([c.strip() for c in cols.split(",")], r)) | {"qsa": []}
            if _partes.tem_tabela(con, "cnpj_socios"):
                for c, nome, doc, qual, ent in con.execute(
                        f"SELECT cnpj, nome, cpf_cnpj, qualificacao, data_entrada FROM cnpj_socios WHERE cnpj IN ({marcas})",
                        parte):
                    if c in out:
                        q = [nome, qual or "", ent or "", doc or ""]
                        if q not in out[c]["qsa"]:
                            out[c]["qsa"].append(q)
    # Cada leitura traz só as entidades que faltavam na anterior: valem todas, a mais nova primeiro.
    for cap, x in ((k, x) for k in _capturas("cadastro_emendas") for x in k.get("linhas") or []):
        c = x.get("cnpj")
        if c in alvo and c not in out:
            out[c] = {k: x.get(k) for k in ("cnpj", "razao", "nome_fantasia", "situacao", "data_situacao", "motivo",
                                            "data_abertura", "natureza", "porte", "cnae_principal", "municipio", "uf",
                                            "endereco", "cep", "telefone", "email")}
            out[c] |= {"qsa": x.get("qsa") or [], "fonte": cap.get("fonte"), "consultado_em": cap.get("lida_em"),
                       "data_base": "", "sha256": x.get("sha256")}
    # O e-mail só vem na base mensal da Receita: a consulta de um CNPJ por vez deixa o campo vazio (25/12/2026).
    from .entidades import contatos
    lidos = contatos()
    for c, d in out.items():
        for campo in ("email", "telefone"):
            if not d.get(campo) and lidos.get(c, {}).get(campo):
                d[campo] = lidos[c][campo]
    return out


def impedidos(con, cnpjs) -> dict[str, list[dict]]:
    """Os registros de CEIS, CNEP, CEPIM e TCU de cada CNPJ (a raiz também: a matriz impedida alcança a filial)."""
    if con is None:
        return {}
    from ..coletores.impedimentos import ler_sancoes
    alvo = {c for c in cnpjs if c}
    raizes: dict[str, list[str]] = defaultdict(list)
    for c in alvo:
        raizes[c[:8]].append(c)
    out: dict[str, list[dict]] = defaultdict(list)
    for s in ler_sancoes(con):
        if s.tipo_doc != "PJ":
            continue
        for c in raizes.get(s.doc[:8], []):
            r = {"cadastro": s.cadastro, "inicio": s.inicio or "", "fim": s.fim or "", "orgao": s.orgao, "tipo": s.tipo,
                 "base": s.data_base or "", "mesmo": s.doc == c, "abrangencia": s.abrangencia, "esfera": s.esfera,
                 "fundamento": _lei(s.fundamento)}
            if r not in out[c]:
                out[c].append(r)
    return out


# =============================================================================================
# Os alertas
# =============================================================================================

def _um_ano_antes(dia: str) -> str:
    return f"{int(dia[:4]) - 1}{dia[4:10]}"


_OSC = re.compile(r"associa|funda|organiza|entidade", re.I)
_IMPEDE = re.compile(r"IMPEDIMENTO|PROIBICAO DE (?:CONTRATAR|RECEBER)|INIDONEIDADE|SUSPENSAO(?! INTERDICAO)")
_TODAS = re.compile(r"TODAS AS ESFERAS")


def _lei(texto: str) -> str:
    """'LEI 14133 - ART. 156, II - MULTA;LEI 14133 - ART. 156, III - ...' -> 'LEI 14133, ART. 156, III' (o último)."""
    achados = re.findall(r"(LEI [\d.]+(?: \([A-Z]{2}\))?) - (ART\. ?[^-;]{1,24}?) - ", str(texto or "") + " ")
    return ", ".join(achados[-1]).strip() if achados else ""


def parte(e: Emenda, emps: dict[str, Empenho], campo: str) -> float:
    """O que de um empenho cabe a esta emenda: o repartido entra na proporção da parte dela, também na anulação."""
    return round(sum(getattr(emps[n], campo) * (v / emps[n].valor if emps[n].valor else 0) for n, v in e.empenhos), 2)


def restringe(i: dict) -> bool:
    """A sanção impede de licitar, contratar ou receber? Multa e publicação da decisão, não."""
    return i["cadastro"] in ("CEPIM", "TCU-INIDONEOS") or bool(_IMPEDE.search(chato(i["tipo"])))


def alcanca(i: dict, esfera: str) -> bool:
    """A sanção vale, com certeza, para o dinheiro desta emenda? O impedimento comum vale no ente que o aplicou (Lei
    14.133/2021, artigo 156, § 4º), e o cadastro publica a abrangência; a inidoneidade vale para todos (§ 5º)."""
    tipo = chato(i["tipo"])
    if i["cadastro"] == "CEPIM":
        return esfera == "federal"
    if i["cadastro"] == "TCU-INIDONEOS":                # Lei 8.443/1992, artigo 46: licitação da administração federal
        return False
    if "INIDONEIDADE" in tipo or _TODAS.search(chato(i.get("abrangencia"))):
        return True
    orgao = chato(i["orgao"])
    return esfera == "municipal" and "MUNIC" in chato(i.get("esfera")) and bool(re.search(r"\bGOIANIA\b", orgao)) \
        and "APARECIDA" not in orgao


def quando(i: dict, periodos: list[tuple[str, str]]) -> str:
    """A sanção comparada com cada (começo, fim) do dinheiro: 'vigente' no período todo, 'no_mes' quando começou ou
    acabou dentro do mês (o arquivo da União só diz o mês), 'fora' quando não coincide."""
    r = "fora"
    for a, b in periodos:
        ini, fim = i["inicio"] or "", i["fim"] or "9999"
        if ini <= a and fim >= b:
            return "vigente"
        if ini <= b and fim >= a:
            r = "no_mes"
    return r


def sancoes_da_emenda(e: Emenda, emps: dict[str, Empenho], imp: dict[str, list[dict]]) -> list[dict]:
    """Cada sanção que coincide com o dinheiro da emenda, de qualquer um que recebeu, com o alcance e o tempo."""
    datas: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for f in e.favorecidos:
        if f["tipo"] == "recebido" and re.fullmatch(r"\d{6}", f.get("mes") or ""):
            m = f"{f['mes'][:4]}-{f['mes'][4:]}"
            datas[f["cnpj"]].add((f"{m}-01", f"{m}-{calendar.monthrange(int(m[:4]), int(m[5:]))[1]:02d}"))
    for n, _v in e.empenhos:
        if emps[n].data and emps[n].liquido > 0:
            datas[so_cnpj(emps[n].documento)].add((emps[n].data[:10], emps[n].data[:10]))
    for r in e.origem_empenhos:
        d = r["data"] or r["primeiro"]
        if r["fonte"] == "estado" and r["cnpj"] and d and (r["valor"] or r["pago"]):
            datas[r["cnpj"]].add((d, d))
    # O dinheiro que saiu do Município é o da despesa; o que veio direto da União é o da União.
    out = []
    for c, ds in sorted(datas.items()):
        for i in imp.get(c) or []:
            if not restringe(i):
                continue
            q = quando(i, sorted(ds))
            if q == "fora":
                continue
            esfera = "municipal" if any(so_cnpj(emps[n].documento) == c for n, _v in e.empenhos) else e.esfera
            out.append({"cnpj": c, **i, "quando": q, "alcanca": alcanca(i, esfera),
                        "periodos": sorted({a[:7] if a != b else a for a, b in ds
                                            if quando(i, [(a, b)]) != "fora"})})
    return out


_LIGA = set("DE DA DO DAS DOS E A O AS OS EM NO NA PARA COM AO".split())
# Palavras que metade das entidades tem no nome: sozinhas, não dizem que a finalidade cita quem recebe.
_COMUNS = _LIGA | set(
    "GOIANIA GOIAS GO GOIANA GOIANO ESTADO MUNICIPAL MUNICIPIO SECRETARIA ASSOCIACAO INSTITUTO FUNDACAO CENTRO GRUPO CASA "
    "LAR SOCIAL SAUDE EDUCACAO ASSISTENCIA APOIO UNIDADE COMUNIDADE COMUNITARIA COMUNITARIO BRASIL BRASILEIRO BRASILEIRA "
    "PROJETO ESPORTE ESPORTES ESPORTIVA CULTURA CULTURAL AMIGOS PESSOAS DESENVOLVIMENTO HOSPITAL FILANTROPICA SOCIEDADE "
    "FEDERACAO SETOR JARDIM ESPIRITA BENEFICENTE INCLUSAO CLUB CLUBE SPORT NACIONAL ORGANIZACAO CONSELHO INTEGRADO REGIONAL "
    "MORADORES CIDADE VIDA NOVA GESTAO LAZER ACAO ARTE HUMANO AMBIENTAL PAIS IDOSOS ESCOLA ESCOLAR ENTIDADE POLICIA MILITAR "
    "SERVICOS ATIVIDADES CUSTEIO LTDA UFG "
    # Nome e sobrenome de muita gente: a creche Maria Sabino Oliveira não é o Lar Espírita Canuto de Oliveira.
    "MARIA JOSE JOAO ANTONIO SAO SANTO SANTA NOSSA SENHORA OLIVEIRA SILVA SANTOS SOUZA SOUSA PEREIRA FERREIRA ALVES LIMA "
    "GOMES COSTA RIBEIRO MARTINS CARVALHO ALMEIDA LOPES SOARES FERNANDES VIEIRA BARBOSA ROCHA DIAS NUNES MOREIRA".split())
_NOMEIA_ENTIDADE = re.compile(
    r"\b(?:ASSOCIACAO|INSTITUTO|FUNDACAO(?! DO CENTRO)|FEDERACAO|SOCIEDADE|CONGREGACAO|SINDICATO|CLUBE|SPORT CLUB|ABRIGO|"
    r"OBRA SOCIAL|SANTA CASA|CATEDRAL|PAROQUIA|COLETIVO|LAR|CASA|GRUPO|COMUNIDADE ESPIRITA|CENTRO ESPIRITA|"
    r"CENTRO DE GESTAO|CENTRO DE TRADICOES|HOSPITAL|CLINICA|S O S|SOS|ORGANIZACAO|ONG)\s+(?:D[AEO]S? |E )?[A-Z0-9]{2,}")
_NOMEIA_ORGAO = re.compile(
    r"\b(?:SECRETARIA MUNICIPAL|FUNDO MUNICIPAL|SEINFRA|SEMEL|SECULT|AMMA|AGENCIA MUNICIPAL|AGENCIA DA GUARDA|UBS|UPA|USF|"
    r"CAIS|CRAS|CREAS|CMEI|SAMU|POLICIA MILITAR|ESCOLA MUNICIPAL|ESCOLA ESTADUAL|ESCOLA SUPERIOR|CENTRO MUNICIPAL|"
    r"CENTRO DE SAUDE|CENTRO DE ATENCAO|CENTRO DE REFERENCIA|CENTRO ESTADUAL|PRONTO SOCORRO|UNIVERSIDADE|AMBULATORIO)\b")
_RECEBE_ORGAO = re.compile(
    r"(?:SECRETARIA|SECULT|SEMAS|SEINFRA|SEHAB|SEMEL|SEGENP|SME|SMS|FUNDO MUNICIPAL|FMAS|FMS|CRAS|CREAS|CMEI|AGCM|AMMA|"
    r"AGENCIA|UFG|UNIVERSIDADE|CONSELHO MUNICIPAL|CENTRO MUNICIPAL|ESCOLA MUNICIPAL)\b")


def citado(nome, finalidade: str) -> bool:
    """O nome (ou a sigla dele) aparece na finalidade, já passada por ``chato``, mesmo escrito pela metade."""
    fs = set(finalidade.split())
    seguidas = [w for w in finalidade.split() if w not in _LIGA]
    for v in re.split(r"\s*[-–]\s+|\s+[-–]\s*|[()]", str(nome or "")):
        t = [w for w in chato(v).split() if w not in _LIGA]
        if not t:
            continue
        if len(t) >= 2 and f" {chato(v)} " in f" {finalidade} ":
            return True
        proprias = [w for w in t if len(w) > 2 and w not in _COMUNS]
        if any(w in fs or (len(w) > 5 and difflib.get_close_matches(w, fs, 1, 0.85)) for w in proprias):
            return True                                                          # FUTBOL, KARTE, PLANTADOES
        # Três em cada quatro palavras do nome, e juntas: espalhadas pela frase elas não formam o nome.
        if len(t) >= 4 and any(len(set(t) & set(seguidas[i:i + len(t) + 2])) >= 0.75 * len(set(t))
                               for i in range(len(seguidas))):
            return True
        if any(a + b in fs for a, b in zip(t, t[1:]) if len(a + b) > 8):        # SÓCIO CULTURAL, SOCIOCULTURAL
            return True
    return False


def finalidade_de_outra(e: Emenda, emps: dict[str, Empenho], cad: dict | None) -> str:
    """"entidade" ou "orgao" quando a finalidade da lei nomeia um deles e não cita a entidade privada que recebe.

    Não vale quando quem recebe é órgão do Município: a secretaria pode comprar para a entidade citada."""
    if e.esfera != "municipal" or not e.finalidade or not e.entidade or _RECEBE_ORGAO.match(chato(e.entidade)):
        return ""
    f = chato(e.finalidade)
    nomes = [e.entidade, (cad or {}).get("razao"), (cad or {}).get("nome_fantasia"),
             *(emps[n].credor for n, _v in e.empenhos)]
    if any(citado(n, f) for n in nomes if n):
        return ""
    return "entidade" if _NOMEIA_ENTIDADE.search(f) else "orgao" if _NOMEIA_ORGAO.search(f) else ""


_SEM_TROCA = re.compile(r"^NAO HOUVE REDESTINACAO")


def alertar(e: Emenda, emps: dict[str, Empenho], cad: dict | None, imp: dict[str, list[dict]]) -> None:
    a = e.alertas
    empenhado = parte(e, emps, "liquido")
    pago = round(sum(emps[n].pago for n, _v in e.empenhos), 2)
    inteiro = all(abs(v - emps[n].valor) < 0.01 for n, v in e.empenhos)     # nenhum empenho repartido
    if e.esfera == "municipal":
        if e.situacao == "Não acatada":
            a.append("nao_acatada")
        elif not e.empenhos:
            a.append("sem_empenho")
        if e.pago_painel is not None and e.empenhos and inteiro and pago - e.pago_painel > 1:
            a.append("pago_fora_do_painel")
        if e.situacao == "Pagamento efetuado" and not e.pago_painel and not pago:
            a.append("painel_sem_pagamento")
        if e.valor and parte(e, emps, "pago") - e.valor > 1:
            a.append("acima_da_emenda")
        elif e.valor and empenhado - e.valor > 1:
            a.append("empenho_repetido")
    if not e.entidade:
        a.append("sem_entidade")
    elif not e.cnpj:
        a.append("sem_cnpj")
    if not e.finalidade:
        a.append("sem_finalidade")
    elif finalidade_de_outra(e, emps, cad):
        a.append("finalidade_outra")
        if _SEM_TROCA.match(chato(e.redestinacao)):
            a.append("troca_nao_declarada")
    e.sancoes = sancoes_da_emenda(e, emps, imp)
    if any(s["alcanca"] and s["quando"] == "vigente" for s in e.sancoes):
        a.append("impedida")
    elif e.sancoes:
        a.append("sancao_registrada")
    if e.cnpj:
        if cad is None:
            a.append("sem_cadastro")
        else:
            if cad.get("situacao") and str(cad["situacao"]).upper() != "ATIVA":
                a.append("cadastro_inativo")
            if not (cad.get("telefone") or cad.get("email")):
                a.append("sem_contato")
            dias = [emps[n].data for n, _v in e.empenhos if emps[n].data
                    and emps[n].elemento[:6] in _REPASSE and so_cnpj(emps[n].documento) == e.cnpj]
            ab = str(cad.get("data_abertura") or "")
            if dias and re.match(r"\d{4}-\d{2}-\d{2}", ab) and ab > _um_ano_antes(min(dias)) \
                    and _OSC.search(str(cad.get("natureza") or "")):
                a.append("menos_de_um_ano")
    e.alertas = list(dict.fromkeys(a))


def quem_recebeu(e: Emenda, emps: dict[str, Empenho]) -> dict[str, tuple[float, float]]:
    """CNPJ -> (destinado, pago ou recebido) desta emenda, cada um com a sua parte. O destinado é o da parceria ou do
    plano com a entidade; na emenda com um só credor, o valor dela; repartida entre credores, o empenhado a cada um, pelo
    Município ou, na federal, pela União."""
    destinado: dict[str, float] = defaultdict(float)
    recebido: dict[str, float] = defaultdict(float)
    pago: dict[str, float] = defaultdict(float)
    empenhado: dict[str, float] = defaultdict(float)
    for f in e.favorecidos:
        if len(f["cnpj"]) == 14:
            (recebido if f["tipo"] == "recebido" else destinado)[f["cnpj"]] += f["v"]
    for n, v in e.empenhos:
        c, p = so_cnpj(emps[n].documento), v / emps[n].valor if emps[n].valor else 0
        if len(c) == 14:
            pago[c] += emps[n].pago * p
            empenhado[c] += emps[n].liquido * p
    for r in e.origem_empenhos:
        if r["fonte"] == "estado" and len(r["cnpj"]) == 14:
            recebido[r["cnpj"]] += r["pago"]
            if e.origem == "empenho_estadual":
                destinado[r["cnpj"]] += r["valor"] if r["valor"] is not None else r["pago"]
    if e.origem == "empenho_estadual":
        pass
    elif e.esfera != "federal":
        vivos = [c for c, v in empenhado.items() if v > 0.01]
        if len(vivos) > 1:
            destinado |= {c: empenhado[c] for c in vivos}
        elif vivos or e.cnpj:
            destinado[vivos[0] if vivos else e.cnpj] += e.valor or 0
    else:
        # A federal que vai a muitos: cada um com o empenhado em nome dele pela União, nunca a emenda inteira no primeiro da lista
        # (25/12/2026: o Sindicato Rural de Anápolis aparecia com os R$ 21,9 milhões de uma emenda de 18 municípios).
        da_uniao: dict[str, float] = defaultdict(float)
        for r in e.origem_empenhos:
            if r["fonte"] == "uniao" and len(r["cnpj"]) == 14:
                da_uniao[r["cnpj"]] += r["valor"] or 0
        vivos = {c: v for c, v in da_uniao.items() if v > 0.01}
        if len(vivos) > 1 or (vivos and set(vivos) != {e.cnpj}):
            destinado |= vivos
        elif not destinado and e.cnpj and (vivos or not set(recebido) - {e.cnpj}):
            destinado[e.cnpj] += e.valor or 0
    # Quem recebeu da União e também é credor do empenho recebeu o mesmo dinheiro uma vez só: vale o maior.
    todos = sorted({c for c in (*destinado, *recebido, *pago, e.cnpj) if c and len(c) == 14})
    return {c: (round(destinado.get(c, 0), 2), round(max(recebido.get(c, 0), pago.get(c, 0)), 2)) for c in todos}


# =============================================================================================
# Tudo junto
# =============================================================================================

def montar(con, *, painel: dict | None = None, loa: list | None = None, anexo: dict | None = None, origem: dict | None = None,
           sislog: dict | None = None) -> dict:
    """As emendas do ano com os empenhos ligados e o CNPJ de quem recebe (sem o cadastro nem os alertas)."""
    from . import emendas_origem as O
    from . import emendas_goias as G
    from . import emendas_sislog as S
    goias = O.ler("goias", prefixo="uniao") if origem is None and anexo is None else {}
    if sislog is None:
        sislog = _captura("emendas_sislog") if anexo is None else {}
    origem = {k: O.ler(k) for k in ("estado", "uniao")} if origem is None else origem
    painel = painel_municipal() if painel is None else painel
    anexo = _captura("emendas_estaduais") if anexo is None else anexo
    if loa is None:
        loa = emendas_da_lei(LOA.read_text(encoding="utf-8")) if LOA.exists() else []
    emps = ler_empenhos(con)
    mun = municipais(painel, loa)
    usados = ligar_municipais(mun, emps)
    antes = municipais_de_antes(emps, usados, mun)
    if sislog:
        est, destino = S.estado(sislog, anexo, origem.get("estado") or {})
    else:
        est = estaduais(anexo)
        destino = O.estado(est, anexo, origem.get("estado") or {})
    fed = federais(con)
    origem["uniao"], federal = G.so_goias(fed, goias, origem.get("uniao") or {}) if goias else (origem.get("uniao") or {}, {})
    sem_numero = federais_no_empenho(fed, emps, usados)
    estaduais_no_empenho(est, emps, usados)
    O.uniao(fed, origem.get("uniao") or {}, emps)
    ems = [*mun.values(), *antes, *est.values(), *fed.values()]
    dar_cnpj(ems, emps, nomes_dos_credores(con))
    return {"emendas": ems, "empenhos": emps, "usados": usados, "federais_sem_numero": sem_numero,
            "painel": painel, "anexo": anexo, "origem": origem, "destino": destino, "sislog": sislog, "federal": federal}


def conferir(con, **kw) -> dict:
    """O retrato completo: as emendas com os alertas, as entidades com cadastro e impedimentos, e as contas."""
    from . import emendas_sislog as S
    r = montar(con, **kw)
    ems, emps = r["emendas"], r["empenhos"]
    cnpjs = {e.cnpj for e in ems if e.cnpj}
    for e in ems:
        cnpjs |= {f["cnpj"] for f in e.favorecidos if f["cnpj"]} | {r["cnpj"] for r in e.origem_empenhos if len(r["cnpj"]) == 14}
        cnpjs |= {c for n, _v in e.empenhos if len(c := so_cnpj(emps[n].documento)) == 14}
    r["cadastros"] = cadastros(con, cnpjs)
    r["impedimentos"] = impedidos(con, cnpjs)
    S.sedes(ems, r["cadastros"])
    for e in ems:
        alertar(e, emps, r["cadastros"].get(e.cnpj), r["impedimentos"])
    r["cnpjs"] = sorted(cnpjs)
    return r
