"""Quem representa a contratada: o documento do contrato no PNCP contra o quadro de sócios da Receita.

Pedido da titular de 01/12/2026: "Veja se tem como validar se existem procurações de administrador de alguma
destas empresas". Não há índice público e gratuito de procurações (relatorios/onisciente/
procuracoes_viabilidade.md); o que o sistema alcança sozinho é o termo do contrato publicado no PNCP, que a
Lei 14.133/2021, art. 89, § 1º, manda nomear os representantes das partes. O motor ``pncp_arquivos`` guarda o
recorte do texto que qualifica as partes, o fecho e os signatários dos certificados digitais; esta conferência
cruza isso com o quadro de sócios e administradores (``cnpj_socios``) e aponta, como indício a conferir:

* **assinante fora do quadro**: quem assina ou é qualificado como representante da contratada e não está no
  quadro de sócios e administradores daquele CNPJ (indício de procurador);
* **contrato cita procuração**: o texto da contratada fala em procuração, procurador ou outorgado;
* **mesmo representante em CNPJs diferentes**: a mesma pessoa representando empresas diferentes (liga as
  empresas). A pessoa é o nome inteiro com os seis dígitos do meio do CPF, nunca o nome sozinho (a chave
  ``PF:NOME|NNNNNN`` é a mesma da conferência dos grupos, frente S), para que dois homônimos não virem um só;
* **contrato sem o representante da contratada**: o texto lido não nomeia quem representa a contratada;
* **contrato sem documento no PNCP**: a lista de documentos do contrato respondeu vazia (art. 94).

O que o sistema não leu (PDF sem camada de texto, download que falhou, contratada sem o quadro no banco) é falha
de leitura do próprio sistema, em cinza, nunca culpa do Município e nunca palpite. Cada indício leva a fonte (o
endereço do documento no PNCP), o SHA-256 do arquivo e o hash do registro no formato do rastreio, e a
providência é o pedido pela Lei de Acesso da cópia da procuração apresentada na habilitação e na assinatura
(``oficios``). A certidão da JUCEG e a busca na Central de Escrituras e Procurações (CENSEC) respondem o resto,
mas são pagas e pedidas por pessoa identificada: ficam fora do alcance automático.

    python -m onisciente procuracoes
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .. import RAIZ
from .. import partes as _partes
from .. import rastreio
from ..coletores import pncp_arquivos as pa
from ..coletores.impedimentos import documento, miolo_cpf
from ..lai import Oficio, oficios_por_orgao
from ..nucleo.ausencias import Ausencia
from ..nucleo.custodia import Original
from ..nucleo.indicios import Familia, Ficha, emitir
from ..nucleo.provas import Nivel
from .compras import Achado, _norm, _tabela

SAIDA = RAIZ / "relatorios" / "onisciente"
AVISO = ("Indício a conferir, não acusação: o representante pode agir por procuração regular, e o quadro da "
         "Receita pode estar desatualizado. A conferência só cruza registros públicos.")
LIMIAR_AGENTE = 3   # quem assina por 3 ou mais contratadas do mesmo órgão, sem nunca aparecer como contratada,
                    # é tratado como agente do órgão (o secretário assina todos os contratos)

TITULOS = {
    "assinante_fora_do_qsa": "Representante da contratada fora do quadro de sócios e administradores",
    "cita_procuracao": "Contrato cita procuração ou procurador da contratada",
    "mesmo_representante": "A mesma pessoa representa contratadas diferentes",
    "sem_representante": "Contrato sem o nome do representante da contratada",
    "sem_documento": "Contrato sem documento publicado no PNCP",
}
CODIGOS = {"assinante_fora_do_qsa": "PRC-PROC01", "cita_procuracao": "PRC-PROC02",
           "mesmo_representante": "PRC-PROC03", "sem_representante": "PRC-PROC04", "sem_documento": "PRC-PROC05"}
GRAVIDADE = {"assinante_fora_do_qsa": "alta", "cita_procuracao": "alta", "mesmo_representante": "alta",
             "sem_representante": "media", "sem_documento": "media"}
NORMA_LAI = ("Lei 14.133/2021, arts. 62, I, 66 e 89, § 1º; Lei 12.527/2011, arts. 7º, VI, 8º e 10; "
             "Lei municipal 9.262/2013")
PROVIDENCIA = ("Pedir ao órgão contratante, pela Lei de Acesso à Informação, a cópia da procuração (ou do ato que "
               "deu poderes ao representante) e dos atos constitutivos que a contratada apresentou na habilitação "
               "e na assinatura do contrato; o ofício pronto sai em relatorios/onisciente/oficios_procuracoes.txt. "
               "Sem resposta, a certidão de atos arquivados da JUCEG e a busca na Central de Escrituras e "
               "Procurações respondem, mas são pagas e pedidas por pessoa identificada (fora do alcance "
               "automático).")
_BASE = {
    "assinante_fora_do_qsa": (
        "Lei 14.133/2021, art. 89, § 1º; Código Civil, arts. 1.060 a 1.062",
        "Quem assina pela contratada é sócio ou administrador no quadro da Receita, ou age por procuração que o "
        "órgão confere na assinatura e guarda no processo; o contrato diz o nome e a qualidade de quem assina."),
    "cita_procuracao": (
        "Lei 14.133/2021, art. 89, § 1º; Código Civil, arts. 653 e 654",
        "Quando a contratada é representada por procurador, a procuração com poderes para contratar fica no "
        "processo e é pública como o contrato."),
    "mesmo_representante": (
        "Lei 14.133/2021, art. 89, § 1º",
        "Cada contratada é representada por quem a administra; a mesma pessoa representando empresas diferentes "
        "perante o Município tem de estar explicada no processo (procuração de cada uma, grupo declarado)."),
    "sem_representante": (
        "Lei 14.133/2021, art. 89, § 1º",
        "Todo contrato menciona os nomes das partes e os de seus representantes."),
    "sem_documento": (
        "Lei 14.133/2021, arts. 94 e 174; Lei 12.527/2011, art. 8º, § 1º, IV",
        "O contrato e os aditivos são divulgados no PNCP, com o documento assinado: é condição de eficácia."),
}

PARTICULAS = {"DE", "DA", "DO", "DAS", "DOS", "E", "D"}
_PALAVRAS_QUE_NAO_SAO_NOME = re.compile(
    r"LTDA|EIRELI|EMPRESA|CONTRAT|MUNIC|SECRET|PREFEIT|CNPJ|ESTADO|NESTE|DOCUMENTO|INSTRUMENTO|PROCURA|"
    r"OUTORG|SOCIEDADE|PESSOA|JURIDIC|FUNDO|ORGAO|DIRETORIA|CONFORME|CLAUSULA")
_REPRESENTADA = re.compile(r"REPRESENT\w*\s+(?:LEGALMENTE\s+)?(?:NESTE\s+ATO\s+)?(?:POR|PEL[OA]S?)\s+", re.I)
_QUALIDADE = re.compile(
    r"^(?:(?:SEUS?|SUAS?|OS?|AS?|E|SEU\(SUA\))\s+|(?:S[OÓ]CI[OA]S?|ADMINISTRADOR(?:A|ES)?|PROCURADOR(?:A|ES)?|"
    r"DIRETOR(?:A|ES)?|PRESIDENTE|TITULAR|PROPRIET[AÁ]RI[OA]|GERENTE|EMPRES[AÁ]RI[OA]|REPRESENTANTES?|LEGAL|"
    r"LEGALMENTE|CONSTITU[IÍ]D[OA]|BASTANTE|OUTORGAD[OA]|GERAL|EXECUTIV[OA]|COMERCIAL|FINANCEIR[OA]|"
    r"ADMINISTRATIV[OA]|SUBSTABELECID[OA]|S[OÓ]CIO-ADMINISTRADOR(?:A)?|S[OÓ]CIO-GERENTE)[\s,/-]+)+", re.I)
_TRATAMENTO = re.compile(r"^(?:(?:O|A)\s+)?(?:SR\.?|SRA\.?|SENHORA?|DR\.?|DRA\.?)\s+", re.I)
_FIM_DO_NOME = re.compile(
    r",|;|\(|\n|\bPORTADOR|\bINSCRIT|\bCPF|\bC\.P\.F|\bRG\b|\bBRASILEIR|\bNACIONALIDADE|\bRESIDENTE|\bDOMICILIAD|"
    r"\bCASAD|\bSOLTEIR|\bDIVORCIAD|\bVI[UÚ]V|\bEMPRES[AÁ]RI|\bADMINISTRADOR|\bENGENHEIR|\bCONTADOR|\bDORAVANTE",
    re.I)
_CPF = re.compile(r"(?<![\d*])(\d{3}\.?\d{3}\.?\d{3}\s?-?\s?\d{2}|\*{3}\.?\d{3}\.?\d{3}-?\*{2})(?![\d*])")
_PROCURADOR_DO_MUNICIPIO = re.compile(
    r"PROCURADOR(?:A)?[\s-]+GERAL|PROCURADORIA|PROCURADOR(?:A)?\s+(?:DO|DA)\s+(?:MUNIC|ESTADO|FAZENDA)|"
    r"PROCURADOR(?:A)?\s+JUR[IÍ]DIC|PROCURADOR(?:A)?\s+MUNICIPAL")


def _sem_acento(t) -> str:
    return pa._sem_acento(str(t or ""))


def nome_de_pessoa(nome) -> str:
    """O nome normalizado (maiúsculas, sem acento) sem o CPF que algumas fontes juntam a ele."""
    t = re.sub(r"\*{3}[.\d*-]*\*{2}|\d{3}\.?\d{3}\.?\d{3}-?\d{2}|\d{11}", " ", str(nome or ""))
    t = re.sub(r"[^A-Z ]+", " ", _norm(t))
    return " ".join(t.split())


def comparavel(nome) -> str:
    """O nome sem as partículas (de, da, dos, e): "MARIA DA SILVA" e "MARIA SILVA" são o mesmo nome escrito."""
    return " ".join(t for t in nome_de_pessoa(nome).split() if t not in PARTICULAS)


def chave_pessoa(nome, cpf) -> str | None:
    """``PF:NOME|NNNNNN``: o nome inteiro com os seis dígitos do meio do CPF (o formato da chave dos grupos, frente
    S). ``None`` sem os seis dígitos: o nome sozinho nunca identifica ninguém."""
    m = miolo_cpf(cpf)
    n = nome_de_pessoa(nome)
    if not n or not m or m == "000000":
        return None
    return f"PF:{n}|{m}"


def _formatar_cpf(cpf: str) -> str:
    d = re.sub(r"\D", "", cpf or "")
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (cpf or "")


# --- Leitura do texto -----------------------------------------------------------------------------

@dataclass
class Representante:
    nome: str
    cpf: str = ""                # como o documento traz (inteiro, ou mascarado pela fonte)
    qualidade: str = ""
    origem: str = ""             # texto, certificado, e-CNPJ
    lado: str = ""               # contratada, contratante, testemunha ou vazio (não identificado)

    @property
    def comparavel(self) -> str:
        return comparavel(self.nome)

    @property
    def chave(self) -> str | None:
        return chave_pessoa(self.nome, self.cpf)


_FIM_DA_QUALIFICACAO = re.compile(r"CONTRATAD[AO]|RESOLVE[MR]|CELEBRA[MR]|AJUSTA[MR]|CLAUSULA\s+PRIMEIRA|"
                                  r"T[EE]M\s+(?:ENTRE\s+SI\s+)?JUST")


def partes_do_texto(qualificacao: str, ancora: int | None) -> tuple[str, str]:
    """(o trecho do contratante, o trecho da contratada) da qualificação das partes.

    Os dois jeitos de escrever: "O MUNICÍPIO ..., representado por X, doravante CONTRATANTE, e a empresa Y, CNPJ
    ..., representada por Z, doravante CONTRATADA" (o rótulo vem depois) e "CONTRATANTE: ... CONTRATADA: Y, CNPJ
    ..., representada por Z" (o rótulo vem antes). O trecho da contratada começa no rótulo CONTRATADA logo antes
    do CNPJ dela ou, sem ele, depois do rótulo CONTRATANTE; e termina no rótulo CONTRATADA seguinte ou no começo
    das cláusulas."""
    q = qualificacao or ""
    s = _sem_acento(q)
    if ancora is None or not 0 <= ancora < len(q):
        m = re.search(r"CONTRATAD[AO]\s*:", s) or re.search(r"CONTRATANTE", s)
        if not m:
            return "", ""
        ancora = m.end()
    rotulo = None
    for r in re.finditer(r"CONTRATAD[AO]", s[max(0, ancora - 300):ancora]):
        rotulo = max(0, ancora - 300) + r.start()
    if rotulo is not None:
        ini = rotulo
    else:
        antes = s.rfind("CONTRATANTE", max(0, ancora - 700), ancora)
        ini = antes + len("CONTRATANTE") if antes >= 0 else max(0, ancora - 250)
    m = _FIM_DA_QUALIFICACAO.search(s, ancora, ancora + 1600)
    fim = (m.end() if m.group(0).startswith("CONTRATAD") else m.start()) if m else min(len(q), ancora + 1600)
    return q[:ini], q[ini:fim]


def representantes_no_texto(trecho: str) -> list[Representante]:
    """Quem o trecho da contratada diz que a representa: nome, CPF (se vier) e a qualidade."""
    saida: list[Representante] = []
    for m in _REPRESENTADA.finditer(trecho or ""):
        resto = trecho[m.end():m.end() + 400]
        q = _QUALIDADE.match(resto)
        qualidade = " ".join(_sem_acento(q.group(0)).replace(",", " ").split()) if q else ""
        qualidade = re.sub(r"^(?:(?:SEUS?|SUAS?|OS?|AS?|E)\s+)+", "", qualidade).strip(" -/")
        resto = resto[q.end():] if q else resto
        resto = _TRATAMENTO.sub("", resto.lstrip(" :"))
        fim = _FIM_DO_NOME.search(resto)
        nome = " ".join(resto[:fim.start() if fim else 90].split())
        sem = _sem_acento(nome)
        palavras = re.findall(r"[A-Z]+", sem)
        if (len([p for p in palavras if p not in PARTICULAS]) < 2 or len(palavras) > 10
                or re.search(r"\d", nome) or _PALAVRAS_QUE_NAO_SAO_NOME.search(sem)):
            continue
        apos = resto[len(nome) if not fim else fim.start():][:300]
        c = _CPF.search(apos)
        cpf = c.group(1) if c else ""
        if any(r.comparavel == comparavel(nome) for r in saida):
            continue
        saida.append(Representante(nome, cpf, qualidade, "texto", "contratada"))
    return saida


def menciona_procuracao(trecho: str) -> str:
    """O pedaço do trecho que fala em procuração da contratada (o procurador do Município fica de fora)."""
    s = _sem_acento(trecho or "")
    for m in pa.PROCURACAO.finditer(s):
        volta = s[max(0, m.start() - 40):m.end() + 40]
        if _PROCURADOR_DO_MUNICIPIO.search(volta):
            continue
        return " ".join(trecho[max(0, m.start() - 160):m.end() + 160].split())
    return ""


def lado_no_texto(nome: str, contratante: str, contratada: str, fecho: str) -> str:
    """Em que lado do texto o nome aparece: no trecho da contratada, no do contratante, ou no fecho perto do rótulo
    da assinatura (CONTRATADA, CONTRATANTE, TESTEMUNHA)."""
    alvo = _sem_acento(" ".join(nome_de_pessoa(nome).split()))
    if not alvo:
        return ""
    if alvo in _sem_acento(" ".join(contratada.split())):
        return "contratada"
    if alvo in _sem_acento(" ".join(contratante.split())):
        return "contratante"
    f = _sem_acento(" ".join((fecho or "").split()))
    i = f.find(alvo)
    if i < 0:
        return ""
    depois = f[i + len(alvo):i + len(alvo) + 160]
    antes = f[max(0, i - 80):i]
    rotulos = [(m.start(), m.group(0)) for m in re.finditer(r"CONTRATAD[AO]|CONTRATANTE|TESTEMUNHA|SECRETARI|"
                                                             r"PREFEIT|FISCAL|GESTOR", depois)]
    if rotulos:
        r = min(rotulos)[1]
    elif "TESTEMUNHA" in antes:
        r = "TESTEMUNHA"
    else:
        return ""
    return "contratada" if r.startswith("CONTRATAD") else "testemunha" if r == "TESTEMUNHA" else "contratante"


# --- Leitura do banco -----------------------------------------------------------------------------

@dataclass(eq=False)
class Documento:
    contrato_id: str
    sequencial: int
    tipo: str
    titulo: str
    url: str
    situacao: str
    motivo: str
    sha256: str
    quando: str
    qualificacao: str
    ancora: int | None
    fecho: str
    trechos: list
    assinaturas: list
    registro: str               # hash do registro (rastreio.hash_registro), para conferir pelo rastreio

    @property
    def do_contrato(self) -> bool:
        t = _sem_acento(f"{self.tipo} {self.titulo}")
        return "CONTRAT" in t and "EXTRATO" not in t


@dataclass
class Contrato:
    id: str
    mes: str
    orgao_cnpj: str
    orgao: str
    cnpj: str
    fornecedor: str
    processo: str = ""


@dataclass
class Pessoa:
    nome: str
    cpf: str
    qualificacao: str


def _linhas(con, sql: str, args=()) -> list[dict]:
    cur = con.execute(sql, args)
    nomes = [c[0] for c in cur.description]
    return [dict(zip(nomes, r)) for r in cur]


def _json_lista(texto) -> list:
    try:
        v = json.loads(texto) if texto else []
    except ValueError:
        return []
    return v if isinstance(v, list) else []


def ler_documentos(con) -> dict[str, list[Documento]]:
    saida: dict[str, list[Documento]] = defaultdict(list)
    if not _tabela(con, "pncp_arquivos"):
        return saida
    for r in _linhas(con, "SELECT * FROM pncp_arquivos ORDER BY contrato_id, sequencial_documento"):
        saida[r["contrato_id"]].append(Documento(
            r["contrato_id"], r["sequencial_documento"], r.get("tipo") or "", r.get("titulo") or "",
            r.get("url") or "", r.get("situacao") or "", r.get("motivo") or "", r.get("sha256") or "",
            r.get("quando") or "", r.get("qualificacao") or "", r.get("ancora"), r.get("fecho") or "",
            _json_lista(r.get("trechos_procuracao")), _json_lista(r.get("assinaturas")),
            rastreio.hash_registro("pncp_arquivos", r)))
    return saida


def ler_contratos(con, escopo=pa.ESCOPO) -> dict[str, Contrato]:
    tem_det = _tabela(con, "pncp_contratos_detalhe")
    sql = ("SELECT c.pncp_id, COALESCE(c.data_assinatura, c.mes, ''), COALESCE(c.mes, ''), c.orgao_cnpj, c.orgao, "
           "c.fornecedor_ni, c.fornecedor, " + ("d.processo " if tem_det else "NULL ") + "FROM contratos_pncp c "
           + ("LEFT JOIN pncp_contratos_detalhe d ON d.contrato_id = c.pncp_id" if tem_det else ""))
    saida = {}
    for pid, data, mes, ocnpj, orgao, ni, forn, proc in con.execute(sql):
        ano = str(data or mes)[:4]
        if not (ano.isdigit() and escopo[0] <= int(ano) <= escopo[1]):
            continue
        saida[pid] = Contrato(pid, (mes or str(data))[:7], ocnpj or "", orgao or "", re.sub(r"\D", "", ni or ""),
                              forn or "", proc or "")
    return saida


def ler_quadros(con) -> tuple[dict[str, list[Pessoa]], dict[str, dict], dict[str, list[str]]]:
    """O quadro de cada CNPJ (sócios pessoa física, administradores e representantes legais), o cadastro e os
    hashes dos registros do quadro (para a ficha se apoiar neles)."""
    quadros: dict[str, list[Pessoa]] = defaultdict(list)
    hashes: dict[str, list[str]] = defaultdict(list)
    cadastro: dict[str, dict] = {}
    if _tabela(con, "cnpj_empresas"):
        for r in _linhas(con, "SELECT * FROM cnpj_empresas"):
            cadastro[r["cnpj"]] = r
    if _tabela(con, "cnpj_socios"):
        for r in _linhas(con, "SELECT * FROM cnpj_socios"):
            hashes[r["cnpj"]].append(rastreio.hash_registro("cnpj_socios", r))
            if documento(r.get("cpf_cnpj"))[0] != "PJ" and nome_de_pessoa(r.get("nome")):
                quadros[r["cnpj"]].append(Pessoa(r.get("nome") or "", r.get("cpf_cnpj") or "",
                                                 r.get("qualificacao") or ""))
            if nome_de_pessoa(r.get("representante")):
                quadros[r["cnpj"]].append(Pessoa(r.get("representante") or "", r.get("representante_cpf") or "",
                                                 r.get("qualificacao_representante") or "representante legal"))
    return quadros, cadastro, hashes


def no_quadro(rep: Representante, quadro: list[Pessoa]) -> tuple[Pessoa | None, bool]:
    """A pessoa do quadro que é o representante, e se o casamento foi só pelo nome (sem CPF de um dos lados).
    Mesmo nome com CPF diferente (inteiro, ou os seis do meio quando a fonte mascara) é homônimo: não casa."""
    alvo = rep.comparavel
    for p in quadro:
        if comparavel(p.nome) != alvo:
            continue
        tr, dr = documento(rep.cpf)
        tq, dq = documento(p.cpf)
        if tr == "PF" and tq == "PF":
            if dr == dq:
                return p, False
            continue
        mr, mq = miolo_cpf(rep.cpf), miolo_cpf(p.cpf)
        if mr and mq and mq != "000000":
            if mr == mq:
                return p, False
            continue
        return p, True
    return None, False


# --- A conferência --------------------------------------------------------------------------------

@dataclass
class ConferenciasProcuracoes:
    achados: list[Achado] = field(default_factory=list)
    cobertura: dict = field(default_factory=dict)
    falhas: list[dict] = field(default_factory=list)       # documentos que o sistema não leu (cinza)

    def por_tipo(self) -> dict[str, int]:
        c = Counter(a.tipo for a in self.achados)
        return {t: c.get(t, 0) for t in TITULOS}

    def fichas(self, competencia: str | None = None) -> list[Ficha]:
        out = [ficha(a, competencia) for a in self.achados]
        if self.falhas:
            n = Counter(f["situacao"] for f in self.falhas)
            out.append(emitir(
                codigo="SIS-PROCURACOES-LEITURA", familia=Familia.SIS,
                titulo="Documentos de contrato do PNCP que o sistema não leu", gravidade="media",
                como_deveria="Cada documento do contrato baixado e lido, com o texto e os assinantes.",
                norma="Desenho do Onisciente: falha de leitura é falha do sistema, nunca silêncio do Município",
                como_esta=f"{n.get(pa.TEXTO_NAO_EXTRAIDO, 0)} documento(s) sem texto extraído (imagem digitalizada, "
                          f"sem OCR no robô, ou arquivo ilegível) e {n.get(pa.FALHA_LEITURA, 0)} download(s) que "
                          "falharam. Nesses contratos o representante não foi conferido.",
                niveis=[Nivel.F], documento_faltante=True,
                providencia="Rodar de novo o motor pncp_arquivos (os downloads que falharam são refeitos) e, para "
                            "as imagens, ligar um OCR no robô.", competencia=competencia))
        if self.cobertura.get("sem_quadro"):
            out.append(emitir(
                codigo="SIS-PROCURACOES-QSA", familia=Familia.SIS,
                titulo="Contratadas sem o quadro de sócios no banco para conferir o representante",
                gravidade="media",
                como_deveria="O quadro de sócios e administradores de cada contratada coletado da Receita.",
                norma="Desenho do Onisciente: falha de coleta é falha do sistema",
                como_esta=f"{len(self.cobertura['sem_quadro'])} CNPJ(s) com representante lido no contrato e sem o "
                          "cadastro da Receita no banco.",
                niveis=[Nivel.F], documento_faltante=True,
                providencia="Rodar o motor cnpj na coleta histórica.", competencia=competencia))
        return out

    def ausencias(self) -> list[Ausencia]:
        """Um pedido de cópia da procuração por contrato apontado (o ofício sai pelo ``lai``)."""
        vistos, saida = set(), []
        for a in self.achados:
            if a.tipo == "sem_documento":
                continue
            for cid in a.dados.get("contratos", []):
                k = (cid, a.dados.get("cnpj"))
                if k in vistos:
                    continue
                vistos.add(k)
                info = a.dados.get("info", {}).get(cid, {})
                saida.append(Ausencia(
                    o_que_falta=(f"Cópia da procuração (ou do ato que deu poderes ao representante) e dos atos "
                                 f"constitutivos que {a.dados.get('razao') or 'a contratada'} (CNPJ "
                                 f"{a.dados.get('cnpj')}) apresentou na habilitação e na assinatura do contrato "
                                 f"{cid}" + (f", processo {info['processo']}" if info.get("processo") else "")),
                    conferencia_impedida="quem de fato representa a contratada e com que poderes",
                    onde_deveria_estar="no processo da contratação, no órgão contratante, e no PNCP com o contrato",
                    fundamento=NORMA_LAI, periodo=a.mes, orgao=info.get("orgao") or a.orgao or "",
                    bloco="procuracoes"))
        return saida

    def oficios(self) -> list[Oficio]:
        return oficios_por_orgao(self.ausencias(), "Cópia de procuração e atos constitutivos de contratadas")

    def como_dict(self) -> dict:
        fichas = {f.codigo: f for f in (ficha(a) for a in self.achados)}
        return {"por_tipo": self.por_tipo(), "cobertura": self.cobertura, "falhas": self.falhas,
                "indicios": [_item(a, fichas[_codigo(a)]) for a in self.achados]}


def _codigo(a: Achado) -> str:
    return f"{CODIGOS[a.tipo]}-{a.chave}"[:120]


def _item(a: Achado, f: Ficha) -> dict:
    docs = a.dados.get("documentos") or []
    return {"tipo": a.tipo, "titulo": TITULOS[a.tipo], "gravidade": GRAVIDADE[a.tipo], "cnpj": a.dados.get("cnpj"),
            "razao": a.dados.get("razao"), "texto": a.descricao, "mes": a.mes, "orgao": a.orgao_cnpj,
            "contratos": a.dados.get("contratos", []), "pessoa": a.dados.get("pessoa"),
            "trecho": a.dados.get("trecho", ""), "por_nome": bool(a.dados.get("por_nome")),
            "documentos": docs, "hash": f.hash_achado, "hash_apoio": f.hash_apoio, "codigo": f.codigo,
            "providencia": f.providencia}


def ficha(a: Achado, competencia: str | None = None) -> Ficha:
    norma, como_deveria = _BASE[a.tipo]
    docs = a.dados.get("documentos") or []
    custodia = [Original(url=d["url"], coletado_em=(d.get("quando") or "")[:10], sha256=d.get("sha256") or "",
                         trecho=(a.dados.get("trecho") or "")[:300], fonte="PNCP", registro=d.get("registro") or "")
                for d in docs if d.get("url")]
    faltante = a.tipo == "sem_documento"
    return emitir(
        codigo=_codigo(a), familia=Familia.PRC,
        titulo=f"{TITULOS[a.tipo]}: {(a.dados.get('razao') or a.orgao or '').title()}".rstrip(": "),
        gravidade=GRAVIDADE[a.tipo], como_deveria=como_deveria, norma=norma,
        como_esta=a.descricao[:1].upper() + a.descricao[1:] + ". " + AVISO,
        niveis=[Nivel.F] if faltante else [Nivel.C], documento_faltante=faltante,
        por_coincidencia_de_nome=bool(a.dados.get("por_nome")),
        providencia=(("Pedir ao órgão a publicação do contrato assinado no PNCP e, enquanto não publicado, a "
                      "cópia por meio eletrônico (Lei de Acesso à Informação).") if faltante else PROVIDENCIA),
        custodia=custodia, apoio=list(a.dados.get("apoio") or []), competencia=competencia)


def _doc_ref(d: Documento) -> dict:
    return {"url": d.url, "sha256": d.sha256, "registro": d.registro, "quando": d.quando,
            "documento": f"{d.tipo or 'documento'} {d.sequencial}".strip()}


def conferir(banco: Path | sqlite3.Connection, *, hoje: date | None = None) -> ConferenciasProcuracoes:
    con = banco if isinstance(banco, sqlite3.Connection) else _partes.conectar_leitura(banco)
    try:
        return _conferir(con)
    finally:
        if con is not banco:
            con.close()


def _conferir(con) -> ConferenciasProcuracoes:
    out = ConferenciasProcuracoes()
    if not _tabela(con, "contratos_pncp"):
        out.cobertura = {"sem_dados": True}
        return out
    contratos = ler_contratos(con)
    documentos = ler_documentos(con)
    quadros, cadastro, hashes_quadro = ler_quadros(con)
    listas = ({r["contrato_id"]: r for r in _linhas(con, "SELECT * FROM pncp_arquivos_listas")}
              if _tabela(con, "pncp_arquivos_listas") else {})
    cob = Counter()
    cob["contratos"] = len(contratos)
    cob["listados"] = sum(1 for c in contratos if c in listas)

    # 1. Em cada documento lido: o trecho da contratada, quem o texto diz que a representa, as assinaturas.
    por_contrato: dict[str, dict] = {}
    lado_global: dict[str, set[str]] = defaultdict(set)           # nome comparável -> lados vistos no texto
    assinou_por: dict[tuple[str, str], set[str]] = defaultdict(set)  # (órgão, nome) -> CNPJs
    for cid, c in contratos.items():
        if len(c.cnpj) != 14:
            continue                          # pessoa física contratada: não tem quadro de sócios
        info = {"reps": [], "assinantes": [], "procuracao": [], "lidos": [], "trecho_ok": False,
                "fala_em_representacao": False}
        for d in documentos.get(cid, []):
            if d.situacao in (pa.TEXTO_NAO_EXTRAIDO, pa.FALHA_LEITURA):
                out.falhas.append({"contrato": cid, "documento": d.sequencial, "situacao": d.situacao,
                                   "motivo": d.motivo, "url": d.url, "sha256": d.sha256})
            if d.situacao != pa.LIDO:
                continue
            cob["documentos_lidos"] += 1
            info["lidos"].append(d)
            contratante, contratada = partes_do_texto(d.qualificacao, d.ancora)
            info["trecho_ok"] |= bool(contratada.strip())
            info["fala_em_representacao"] |= bool(re.search(r"REPRESENT", _sem_acento(contratada)))
            for r in representantes_no_texto(contratada):
                info["reps"].append((r, d))
                if "PROCURA" in r.qualidade or "OUTORG" in r.qualidade or "SUBSTAB" in r.qualidade:
                    info["procuracao"].append((f"{r.nome}, qualificado como {r.qualidade.lower()}", d))
            achado = menciona_procuracao(contratada)
            if achado:
                info["procuracao"].append((achado, d))
            for t in d.trechos:
                txt = str(t.get("texto") or "") if isinstance(t, dict) else ""
                s = _sem_acento(txt)
                if ("CONTRATAD" in s or c.cnpj[:8] in re.sub(r"\D", "", txt)
                        or (c.fornecedor and _sem_acento(c.fornecedor)[:20] in s)):
                    trecho = menciona_procuracao(txt)
                    if trecho:
                        info["procuracao"].append((trecho, d))
            for a in d.assinaturas:
                if not isinstance(a, dict):
                    continue
                if a.get("cnpj"):
                    if re.sub(r"\D", "", a["cnpj"]) == c.cnpj and a.get("responsavel"):
                        info["assinantes"].append((Representante(a["responsavel"], a.get("responsavel_cpf") or "",
                                                                 "responsável pelo certificado da empresa",
                                                                 "e-CNPJ", "contratada"), d))
                    continue
                if not nome_de_pessoa(a.get("nome")):
                    continue
                lado = lado_no_texto(a["nome"], contratante, contratada, d.fecho)
                rep = Representante(a["nome"], a.get("cpf") or "", "", "certificado", lado)
                info["assinantes"].append((rep, d))
                if lado:
                    lado_global[rep.comparavel].add(lado)
                assinou_por[(c.orgao_cnpj, rep.comparavel)].add(c.cnpj)
        for r, _d in info["reps"]:
            lado_global[r.comparavel].add("contratada")
        por_contrato[cid] = info

    # 2. O lado de quem assinou sem o texto dizer: o quadro da contratada, o que o texto disse em outros
    # contratos, e quem assina por muitas contratadas do mesmo órgão (o agente do órgão).
    for cid, info in por_contrato.items():
        c = contratos[cid]
        quadro = quadros.get(c.cnpj, [])
        for rep, _d in info["assinantes"]:
            if rep.lado:
                continue
            if no_quadro(rep, quadro)[0] is not None:
                rep.lado = "contratada"
            elif lado_global.get(rep.comparavel, set()) & {"contratante", "testemunha"} and \
                    "contratada" not in lado_global.get(rep.comparavel, set()):
                rep.lado = "contratante"
            elif "contratada" in lado_global.get(rep.comparavel, set()):
                rep.lado = "contratada"
            elif len(assinou_por.get((c.orgao_cnpj, rep.comparavel), ())) >= LIMIAR_AGENTE:
                rep.lado = "contratante"
            else:
                cob["assinantes_sem_lado"] += 1

    # 3. Os indícios.
    fora: dict[tuple[str, str], dict] = {}
    pessoas: dict[str, dict] = {}
    for cid, info in por_contrato.items():
        c = contratos[cid]
        razao = (cadastro.get(c.cnpj) or {}).get("razao") or c.fornecedor
        base = {"cnpj": c.cnpj, "razao": razao, "info": {cid: {"orgao": c.orgao, "processo": c.processo}}}
        # Junta texto e certificado pelo nome: o certificado completa o CPF do texto.
        reps: dict[str, tuple[Representante, list[Documento]]] = {}
        for rep, d in info["reps"] + [(r, d) for r, d in info["assinantes"] if r.lado == "contratada"]:
            atual = reps.get(rep.comparavel)
            if atual is None:
                reps[rep.comparavel] = (Representante(rep.nome, rep.cpf, rep.qualidade, rep.origem, "contratada"),
                                        [d])
            else:
                r0, ds = atual
                if not r0.cpf and rep.cpf:
                    r0.cpf = rep.cpf
                r0.qualidade = r0.qualidade or rep.qualidade
                if rep.origem not in r0.origem:
                    r0.origem = f"{r0.origem} e {rep.origem}"
                if d not in ds:
                    ds.append(d)
        if reps:
            cob["contratos_com_representante"] += 1
        tem_cadastro = c.cnpj in cadastro or bool(quadros.get(c.cnpj))
        quadro = list(quadros.get(c.cnpj, []))
        if tem_cadastro and not quadro:
            # Empresário individual e MEI: não há quadro; o titular é o nome na razão social.
            titular = re.sub(r"^[\d.\s]+", "", str(razao or ""))
            quadro = [Pessoa(titular, "", "titular (nome na razão social)")]
        for k, (rep, ds) in reps.items():
            if not tem_cadastro:
                out.cobertura.setdefault("sem_quadro", set()).add(c.cnpj)
            else:
                pessoa, por_nome = no_quadro(rep, quadro)
                if pessoa is None and quadro and quadro[0].qualificacao.startswith("titular"):
                    if rep.comparavel and rep.comparavel in comparavel(quadro[0].nome):
                        pessoa, por_nome = quadro[0], True
                if pessoa is None:
                    chave = rep.chave or f"NOME:{rep.comparavel}"
                    item = fora.setdefault((c.cnpj, chave), {**base, "rep": rep, "contratos": [], "docs": [],
                                                             "mes": c.mes, "orgao": c.orgao_cnpj,
                                                             "orgao_nome": c.orgao, "info": {}})
                    item["contratos"].append(cid)
                    item["docs"].extend(ds)
                    item["info"][cid] = {"orgao": c.orgao, "processo": c.processo}
                    item["mes"] = max(item["mes"], c.mes)
            if rep.chave:
                p = pessoas.setdefault(rep.chave, {"rep": rep, "cnpjs": {}, "contratos": [], "docs": [],
                                                   "mes": c.mes, "orgao": c.orgao_cnpj, "info": {}})
                p["cnpjs"].setdefault(c.cnpj[:8], (c.cnpj, razao))
                p["contratos"].append(cid)
                p["docs"].extend(ds)
                p["info"][cid] = {"orgao": c.orgao, "processo": c.processo}
                p["mes"] = max(p["mes"], c.mes)
        # (b) o texto da contratada fala em procuração
        if info["procuracao"]:
            trecho, d = info["procuracao"][0]
            out.achados.append(Achado(
                "cita_procuracao", c.orgao_cnpj, c.orgao, f"{cid}", c.mes,
                f"o contrato {cid} da contratada {razao} (CNPJ {c.cnpj}) fala em procuração ou procurador: "
                f"\"{trecho[:300]}\"", dados={**base, "contratos": [cid], "trecho": trecho[:500],
                                               "documentos": [_doc_ref(x) for _t, x in info["procuracao"]][:3],
                                               "apoio": [x.registro for _t, x in info["procuracao"]][:3],
                                               "gravidade": GRAVIDADE["cita_procuracao"]}))
        # (d) nenhum documento do contrato nomeia o representante da contratada
        contratos_lidos = [d for d in info["lidos"] if d.do_contrato]
        if contratos_lidos and not reps and not info["fala_em_representacao"]:
            onde = ("o trecho que qualifica a contratada" if info["trecho_ok"]
                    else "o texto lido (a qualificação da contratada não foi localizada pelo CNPJ nem pela razão social)")
            out.achados.append(Achado(
                "sem_representante", c.orgao_cnpj, c.orgao, cid, c.mes,
                f"em {onde} do contrato {cid}, da contratada {razao} (CNPJ {c.cnpj}), não aparece quem a representa "
                f"nem assinatura digital de alguém do quadro dela", dados={
                    **base, "contratos": [cid], "documentos": [_doc_ref(d) for d in contratos_lidos][:3],
                    "apoio": [d.registro for d in contratos_lidos][:3], "gravidade": GRAVIDADE["sem_representante"]}))

    # (a) representante fora do quadro
    for (cnpj, _chave), it in sorted(fora.items(), key=lambda x: (x[0][0], x[0][1])):
        rep = it["rep"]
        cpf = rep.cpf if rep.cpf else "sem CPF no documento"
        data_base = (cadastro.get(cnpj) or {}).get("data_base") or "a base no banco"
        quali = f", qualificado como {rep.qualidade.lower()}" if rep.qualidade else ""
        contratos_txt = ", ".join(it["contratos"][:5]) + (f" e mais {len(it['contratos']) - 5}"
                                                         if len(it["contratos"]) > 5 else "")
        out.achados.append(Achado(
            "assinante_fora_do_qsa", it["orgao"], it["orgao_nome"], f"{cnpj}-{nome_de_pessoa(rep.nome)[:40]}",
            it["mes"], f"{rep.nome} (CPF {_formatar_cpf(cpf) if rep.cpf else cpf}){quali}, representa a contratada "
                       f"{it['razao']} (CNPJ {cnpj}) no(s) contrato(s) {contratos_txt}, pelo {rep.origem}, e não "
                       f"está no quadro de sócios e administradores da Receita ({data_base})",
            dados={"cnpj": cnpj, "razao": it["razao"], "contratos": it["contratos"],
                   "pessoa": {"nome": rep.nome, "cpf": rep.cpf, "qualidade": rep.qualidade, "origem": rep.origem},
                   "por_nome": not rep.cpf, "info": it["info"],
                   "documentos": [_doc_ref(d) for d in dict.fromkeys(it["docs"])][:3],
                   "apoio": [d.registro for d in dict.fromkeys(it["docs"])][:3] + hashes_quadro.get(cnpj, [])[:5],
                   "gravidade": GRAVIDADE["assinante_fora_do_qsa"]}))
    # (c) a mesma pessoa (nome e CPF) representando CNPJs diferentes
    for chave, p in sorted(pessoas.items()):
        if len(p["cnpjs"]) < 2:
            continue
        rep = p["rep"]
        empresas = "; ".join(f"{r} (CNPJ {c})" for c, r in sorted(p["cnpjs"].values()))
        out.achados.append(Achado(
            "mesmo_representante", p["orgao"], "", chave, p["mes"],
            f"{rep.nome} (CPF {_formatar_cpf(rep.cpf)}) representa {len(p['cnpjs'])} contratadas diferentes: "
            f"{empresas}, nos contratos {', '.join(p['contratos'][:6])}",
            dados={"cnpj": sorted(p["cnpjs"].values())[0][0], "razao": sorted(p["cnpjs"].values())[0][1],
                   "cnpjs": [c for c, _r in sorted(p["cnpjs"].values())], "contratos": p["contratos"],
                   "pessoa": {"nome": rep.nome, "cpf": rep.cpf, "chave": chave}, "info": p["info"],
                   "documentos": [_doc_ref(d) for d in dict.fromkeys(p["docs"])][:3],
                   "apoio": [d.registro for d in dict.fromkeys(p["docs"])][:5],
                   "gravidade": GRAVIDADE["mesmo_representante"]}))
    # (e) a lista de documentos respondeu vazia
    for cid, lista in listas.items():
        c = contratos.get(cid)
        if c is None or (lista.get("documentos") or 0) > 0:
            continue
        out.achados.append(Achado(
            "sem_documento", c.orgao_cnpj, c.orgao, cid, c.mes,
            f"o PNCP respondeu que o contrato {cid}, da contratada {c.fornecedor} (CNPJ {c.cnpj or 'pessoa física'}), "
            f"não tem documento publicado", dados={
                "cnpj": c.cnpj, "razao": c.fornecedor, "contratos": [cid],
                "documentos": [{"url": lista.get("url") or "", "sha256": lista.get("sha256") or "",
                                "registro": rastreio.hash_registro("pncp_arquivos_listas", lista),
                                "quando": lista.get("quando") or "", "documento": "lista de documentos"}],
                "apoio": [rastreio.hash_registro("pncp_arquivos_listas", lista)],
                "gravidade": GRAVIDADE["sem_documento"]}))
    sem_quadro = sorted(out.cobertura.pop("sem_quadro", set()))
    out.cobertura = {**{k: v for k, v in cob.items() if k != "sem_quadro"},
                     "sem_documento_lido": sum(1 for cid in contratos if len(contratos[cid].cnpj) == 14
                                               and not por_contrato.get(cid, {}).get("lidos")),
                     "falhas_de_leitura": len(out.falhas), "sem_quadro": sem_quadro}
    if not documentos and not listas:
        out.cobertura["coleta_nao_feita"] = True
    return out


# --- Linha de comando -----------------------------------------------------------------------------

def gravar(conf: ConferenciasProcuracoes, pasta: Path = SAIDA, *, hoje: date | None = None) -> list[Path]:
    hoje = hoje or date.today()
    pasta.mkdir(parents=True, exist_ok=True)
    j = pasta / "procuracoes.json"
    j.write_text(json.dumps({"gerado_em": hoje.isoformat(), **conf.como_dict()}, ensure_ascii=False, indent=1,
                            default=sorted) + "\n", encoding="utf-8")
    t = pasta / "oficios_procuracoes.txt"
    oficios = conf.oficios()
    t.write_text(("\n\n" + "=" * 72 + "\n\n").join(o.texto(hoje=hoje) for o in oficios)
                 if oficios else "Nenhum contrato apontado nesta rodada: nenhum ofício.\n", encoding="utf-8")
    return [j, t]


def cmd(args) -> int:
    banco = Path(args.banco) if getattr(args, "banco", None) else RAIZ / "dados" / "onisciente" / "historico.db"
    if not banco.exists():
        print(f"Banco histórico não encontrado em {banco}.")
        return 1
    conf = conferir(banco)
    for arq in gravar(conf, Path(args.saida) if getattr(args, "saida", None) else SAIDA):
        print("gravado:", arq)
    cob = conf.cobertura
    print(f"{cob.get('contratos', 0)} contratos de 2024 a 2026; {cob.get('listados', 0)} com a lista de documentos "
          f"lida; {cob.get('documentos_lidos', 0)} documentos lidos; {cob.get('falhas_de_leitura', 0)} não lidos.")
    for t, n in conf.por_tipo().items():
        print(f"  {TITULOS[t]}: {n}")
    return 0
