"""Grupos empresariais e indícios de parentesco entre sócios, administradores e agentes públicos.

Pedidos da titular: 28/11/2026, "cruzamento de sócios e administradores de empresas com contratação pública
pra fazer um cruzamento de empresas fantasmas ou grupo empresarial para totalização de valores recebidos e
apuração de onde estão gastando"; 01/12/2026, "cruzamento de dados de sobrenomes de pessoas que indicam ser
parentes, permitindo avaliar a condição de laranja de administradores ou sócios de empresas".

O que faz, só lendo o banco (nada é gravado nem mudado):

* **Grupos.** Cada empresa (o CNPJ básico, matriz e filiais juntas) é um nó. Duas empresas se ligam pela
  mesma pessoa no quadro (sócio, administrador ou representante), por sócio pessoa jurídica em comum ou que é
  a outra empresa, pelo mesmo endereço (com o complemento), pelo mesmo telefone ou pelo mesmo correio
  eletrônico. O grupo é o componente ligado. A Receita publica o CPF do sócio mascarado (``***NNNNNN**``): a
  pessoa é o nome inteiro junto com os seis dígitos do meio, nunca o nome sozinho, para que dois homônimos
  não virem a mesma pessoa. Sem os seis dígitos (``000000`` ou vazio), a pessoa não liga empresa nenhuma.
  Contato repetido em muitas empresas (o do escritório de contabilidade) não une empresas sozinho.
* **Totais.** O que cada grupo recebeu de 2024 a 2026, ano a ano e fonte a fonte: contratos do PNCP
  (contratado), pagamentos da Prefeitura de Goiânia, liberações do FNDE, ações do FNS, transferências da
  União e emendas parlamentares (pagos). Para onde vai: os órgãos que pagam e os objetos. O que o grupo paga
  adiante não está em fonte nenhuma do banco, e a tela diz isso.
* **Sinais de fachada.** Capital baixo diante do recebido, empresa recente, empresas do grupo concorrendo na
  mesma compra, CNAE incompatível (da conferência das empresas), sócio que também é agente público ou recebe
  do Município como pessoa física, empresa inapta ou baixada recebendo.
* **Parentesco.** Sobrenomes em comum entre sócios e administradores do mesmo grupo, de empresas que
  disputaram a mesma compra e entre eles e agentes públicos (nomeados no Diário Oficial, vereadores,
  responsáveis julgados pelo TCM, servidores pagos como pessoa física na despesa). O peso de cada sobrenome cai
  com a frequência dele em todos os nomes do banco; Silva, Santos e Oliveira não pesam quase nada. Sinais que
  corroboram somam pontos. Cada pessoa ganha a nota de possível laranja, com os motivos e as linhas de origem.

Tudo é indício a conferir, nunca conclusão: sobrenome igual não prova parentesco. Cada linha de origem leva o
hash do registro no formato do rastreio (``rastreio.hash_registro``), para conferir com
``python -m onisciente rastreio --hash``.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations
from pathlib import Path

import yaml

from .. import RAIZ
from .. import partes as _partes
from .. import escopo, rastreio
from ..coletores.impedimentos import documento, miolo_cpf
from .compras import _norm, _tabela

LIMIARES = RAIZ / "config" / "limiares_grupos.yml"
NOMEACOES = RAIZ / "referencias" / "servidores" / "nomeacoes.json"
VEREADORES = RAIZ / "dados" / "emendas_loa_2026.json"
AVISO = ("Indício a conferir, não acusação: sobrenome em comum não prova parentesco e empresas ligadas por "
         "endereço ou contato podem ter explicação legítima. Cada número e cada ligação trazem a linha de origem "
         "com o hash.")

# fonte: (rótulo, natureza). "pago" soma no recebido; "contratado" é o valor do contrato (pode ser o mesmo
# dinheiro que depois aparece pago), mostrado à parte para não contar duas vezes.
FONTES = {
    "pncp": ("Contratos no PNCP (valor global contratado)", "contratado"),
    "goiania": ("Pagamentos da Prefeitura de Goiânia (portal da despesa)", "pago"),
    "fnde": ("Liberações do FNDE", "pago"),
    "fns": ("Ações do Fundo Nacional de Saúde", "pago"),
    "transferencias": ("Transferências da União (Portal da Transparência)", "pago"),
    "emendas": ("Emendas parlamentares pagas (Portal da Transparência)", "pago"),
}
TABELA_DA_FONTE = {"pncp": "contratos_pncp", "goiania": "despesa_eventos", "fnde": "liberacoes_fnde",
                   "fns": "fns_acoes", "transferencias": "transferencias_federais", "emendas": "emendas_municipio"}

PARTICULAS = {"DE", "DA", "DO", "DOS", "DAS", "E", "DI", "DU", "DEL", "VAN", "VON", "D", "Y"}
SUFIXOS = {"FILHO", "FILHA", "JUNIOR", "JR", "NETO", "NETA", "SOBRINHO", "SOBRINHA", "SEGUNDO", "II", "III",
           "MATRICULA"}
TITULOS_PESSOA = {"DR", "DRA", "PROF", "PROFESSOR", "PROFESSORA", "CABO", "CORONEL", "SARGENTO", "MAJOR",
                  "PASTOR", "PASTORA", "IRMAO", "IRMA", "DELEGADO", "DELEGADA", "TENENTE", "CAPITAO", "VEREADOR",
                  "VEREADORA", "SANCHES"}
NAO_NOME = {"OS", "AS", "COMO", "SERVIDORES", "MEMBROS", "QUE", "GESTORES", "ANEXO", "RELACIONADOS", "COMPOR",
            "IRAO", "COMISSAO", "EQUIPE"}
SEM_CAPITAL = ("ASSOCIACAO", "FUNDACAO", "ORGANIZACAO RELIGIOSA", "SERVICO SOCIAL", "SINDICAL", "ORGAO PUBLICO",
               "AUTARQUIA", "PARTIDO")
# Placeholders de telefone e correio que a fonte usa para "não informado".
_TEL_VAZIO = re.compile(r"^(\d)\1+$")


# --- Limiares e utilidades -----------------------------------------------------------------------

def carregar_limiares(caminho: Path = LIMIARES) -> dict:
    return yaml.safe_load(caminho.read_text(encoding="utf-8"))


def _v(cfg: dict, nome: str):
    return cfg["limiares"][nome]["valor"]


def _ano(texto) -> int | None:
    m = re.match(r"(\d{4})", str(texto or ""))
    return int(m.group(1)) if m else None


def _d(texto) -> date | None:
    m = re.match(r"(\d{4})-(\d{2})(?:-(\d{2}))?", str(texto or ""))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))
    except ValueError:
        return None


def _meses(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month - (1 if b.day < a.day else 0)


def moeda(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _hash_obj(rotulo: str, obj) -> str:
    """O hash de um registro que não está numa tabela do banco (uma linha de arquivo JSON do repositório),
    no mesmo formato canônico do rastreio."""
    return rastreio.hash_registro(rotulo, obj if isinstance(obj, dict) else {"valor": obj})


def telefone(t) -> str:
    d = re.sub(r"\D", "", str(t or ""))
    if len(d) < 8 or _TEL_VAZIO.match(d) or _TEL_VAZIO.match(d[2:]) or set(d) <= {"0"}:
        return ""
    return d.lstrip("0")


def email(e) -> str:
    e = str(e or "").strip().lower()
    return e if "@" in e and "." in e.split("@")[-1] else ""


def endereco(e: dict) -> str:
    """O endereço com o complemento: dois escritórios no mesmo prédio comercial não viram o mesmo lugar."""
    log, cep = _norm(e.get("logradouro")), re.sub(r"\D", "", str(e.get("cep") or ""))
    if not log or len(cep) != 8:
        return ""
    num = _norm(e.get("numero")).replace("S/N", "SN") or "SN"
    comp = re.sub(r"[^A-Z0-9]+", " ", _norm(e.get("complemento"))).strip()
    return f"{log}|{num}|{comp}|{cep}"


def nome_de_pessoa(nome) -> str:
    """O nome normalizado (maiúsculas, sem acento) sem o CPF que algumas fontes juntam a ele."""
    t = re.sub(r"\*{3}[.\d*-]*\*{2}|\d{3}\.?\d{3}\.?\d{3}-?\d{2}|\d{11}", " ", str(nome or ""))
    t = re.sub(r"[^A-Z ]+", " ", _norm(t))
    return " ".join(t.split())


def tokens_do_nome(nome) -> list[str]:
    toks = [t for t in nome_de_pessoa(nome).split() if t not in TITULOS_PESSOA]
    return toks


def sobrenomes(nome) -> list[str]:
    """Os sobrenomes: o nome sem o prenome, sem as partículas (de, da, dos) e sem Filho, Júnior ou Neto.
    Um prenome composto (Maria Aparecida) entra aqui, mas pesa pouco porque é frequente como prenome."""
    toks = tokens_do_nome(nome)
    if len(toks) < 2 or toks[0] in NAO_NOME:
        return []
    out = []
    for t in toks[1:]:
        if t in PARTICULAS or t in SUFIXOS or t in NAO_NOME or len(t) < 3:
            continue
        if t not in out:
            out.append(t)
    return out


def chave_pessoa(nome, doc, identificador: str = "") -> str | None:
    """A identidade da pessoa: ``PJ:raiz`` para pessoa jurídica (a Receita publica o CNPJ básico do sócio pessoa
    jurídica, oito dígitos); ``PF:NOME|NNNNNN`` (nome inteiro e os seis dígitos do meio do CPF) para pessoa
    física. ``None`` quando não há os seis dígitos: o nome sozinho nunca identifica ninguém."""
    if eh_pj(doc, identificador):
        d = re.sub(r"\D", "", str(doc or ""))
        return f"PJ:{d[:8].zfill(8)}" if d else None
    m = miolo_cpf(doc)
    n = nome_de_pessoa(nome)
    if not n or not m or m == "000000":
        return None
    return f"PF:{n}|{m}"


def eh_pj(doc, identificador: str = "") -> bool:
    if "JURIDICA" in _norm(identificador):
        return True
    tipo, _ = documento(doc)
    d = re.sub(r"\D", "", str(doc or ""))
    return tipo == "PJ" or ("*" not in str(doc or "") and len(d) == 8)


# --- Peso dos sobrenomes -------------------------------------------------------------------------

@dataclass
class Sobrenomes:
    """A frequência de cada sobrenome e de cada prenome entre todos os nomes de pessoa do banco."""
    total: int
    como_sobrenome: Counter
    como_prenome: Counter
    comuns: set[str]
    frequencia_comum: float

    @classmethod
    def de_nomes(cls, nomes, cfg: dict) -> "Sobrenomes":
        unicos = {nome_de_pessoa(n) for n in nomes if nome_de_pessoa(n)}
        sob, pre = Counter(), Counter()
        for n in unicos:
            toks = tokens_do_nome(n)
            if toks:
                pre[toks[0]] += 1
            for s in sobrenomes(n):
                sob[s] += 1
        return cls(len(unicos), sob, pre, {str(x).upper() for x in _v(cfg, "sobrenomes_comuns")},
                   float(_v(cfg, "frequencia_comum")))

    @property
    def limiar_comum(self) -> float:
        return max(10.0, self.total * self.frequencia_comum)

    def peso(self, s: str) -> float:
        """1 para o sobrenome que só as duas pessoas comparadas têm; 0 para o frequente."""
        n = max(2, self.como_sobrenome.get(s, 0))
        comum = self.limiar_comum
        p = 0.0 if n >= comum else math.log(comum / n) / math.log(comum / 2)
        pre = self.como_prenome.get(s, 0)               # também usado como prenome: nome composto, não família
        if pre >= 2:
            p *= 0.2
        elif pre == 1:
            p *= 0.5
        if s in self.comuns:
            p = min(p, 0.05)
        return round(max(0.0, min(1.0, p)), 3)

    def em_comum(self, a, b) -> list[tuple[str, float, int]]:
        """(sobrenome, peso, pessoas no banco com ele) de cada sobrenome que os dois nomes dividem. Quando os dois
        têm o mesmo prenome, o nome logo depois dele em ambos é, em regra, parte de um prenome composto (Paulo de
        Tarso, Marcelo Eustáquio) e pesa menos."""
        sa, sb = sobrenomes(a), sobrenomes(b)
        ta, tb = tokens_do_nome(a), tokens_do_nome(b)
        composto = sa[0] if sa and sb and ta and tb and ta[0] == tb[0] and sa[0] == sb[0] else None
        out = []
        for s in sa:
            if s in sb:
                w = self.peso(s)
                if s == composto:
                    w = round(w * 0.3, 3)
                out.append((s, w, self.como_sobrenome.get(s, 0)))
        return out


def nota_par(pesos: list[float], corroboracoes: list[str]) -> int:
    """A nota (0 a 100) do indício de parentesco. Os sobrenomes dão até 55 pontos; cada sinal que corrobora
    soma (PONTOS). Sobrenome comum sozinho nunca passa de 15."""
    soma = sum(pesos)
    nota = 45 * min(1.0, soma)
    if sum(1 for p in pesos if p >= 0.3) >= 2:
        nota += 10
    nota += sum(PONTOS.get(c, 0) for c in set(corroboracoes))
    if soma < 0.2:
        nota = min(nota, 15)
    return int(round(min(100.0, nota)))


PONTOS = {"mesmo_contato": 15, "mesma_compra": 10, "mesmo_grupo": 10, "agente": 10, "capital_baixo": 5,
          "recente": 5, "gestao_cruzada": 5}
TEXTO_CORROBORA = {
    "mesmo_contato": "as empresas das duas pessoas dividem endereço, telefone ou correio eletrônico",
    "mesma_compra": "as empresas das duas pessoas disputaram a mesma compra",
    "mesmo_grupo": "as duas pessoas estão em empresas diferentes do mesmo grupo",
    "agente": "uma das pessoas é agente público",
    "capital_baixo": "empresa com capital baixo diante do que recebe",
    "recente": "empresa aberta pouco antes do primeiro valor recebido",
    "gestao_cruzada": "uma é só sócia, sem poder de gestão, e a outra administra",
}


def faixa(nota: int, cfg: dict) -> str | None:
    f = _v(cfg, "faixas")
    if nota >= f["forte"]:
        return "forte"
    if nota >= f["medio"]:
        return "medio"
    if nota >= f["fraco"]:
        return "fraco"
    return None


# --- Estruturas ----------------------------------------------------------------------------------

@dataclass
class Linha:
    """Uma linha de origem: a tabela (ou o arquivo), o hash do registro e um rótulo curto."""
    tabela: str
    hash: str
    rotulo: str
    url: str = ""

    def como_dict(self) -> dict:
        d = {"t": self.tabela, "h": self.hash, "r": self.rotulo}
        if self.url:
            d["u"] = self.url
        return d


@dataclass
class Pessoa:
    chave: str                  # identidade (ver chave_pessoa); única por linha quando não há os seis dígitos
    nome: str                   # como a fonte publica
    doc: str                    # como a fonte publica (a Receita mascara o CPF)
    pj: bool
    qualificacao: str
    gestao: bool
    faixa: str
    entrada: str
    raiz: str
    cnpj: str
    linha: Linha
    ligavel: bool               # tem os seis dígitos (ou é pessoa jurídica) e pode ligar empresas
    papel: str = "socio"        # socio ou representante (o representante legal do sócio, no QSA)
    representa: str = ""        # do representante: o sócio que ele representa e a qualificação desse sócio
    # O CPF inteiro que outra fonte publica para a mesma pessoa (o nome e os seis do meio), com a fonte; o doc
    # fica como a Receita publicou (decisão do usuário de 03/12/2026, P-02: nenhum CPF mascarado na tela).
    doc_inteiro: str = ""

    @property
    def mostrar(self) -> str:
        return self.doc_inteiro or self.doc


@dataclass
class Recebimento:
    raiz: str
    cnpj: str
    fonte: str
    ano: int
    data: str
    valor: float
    pagador: str
    objeto: str
    linha: Linha
    pagador_id: str = ""        # o CNPJ do órgão, quando a fonte traz (PNCP)


@dataclass
class Membro:
    raiz: str
    cnpjs: list[str]
    razao: str
    situacao: str
    data_situacao: str
    abertura: str
    capital: float | None
    cnae: str
    natureza: str
    endereco: str
    telefone: str
    email: str
    linha: Linha


@dataclass
class Ligacao:
    a: str
    b: str
    tipo: str                   # pessoa, socio_pj, endereco, telefone, email
    texto: str
    linhas: list[Linha]


@dataclass
class Agente:
    nome: str
    papel: str                  # o que a fonte diz: cargo, vereador, responsável julgado, credor de pessoal
    fonte: str
    linha: Linha
    cpf: str = ""               # inteiro quando a fonte publica (despesa de Goiânia)


@dataclass
class Indicio:
    """Um par de pessoas com sobrenome em comum."""
    a: Pessoa | Agente
    b: Pessoa | Agente
    sobrenomes: list[tuple[str, float, int]]
    contextos: list[str]
    corroboracoes: list[str]
    nota: int
    faixa: str

    @property
    def chave(self) -> tuple[str, str]:
        return (_id(self.a), _id(self.b))


def _id(p) -> str:
    return p.chave if isinstance(p, Pessoa) else f"AG:{p.fonte}:{nome_de_pessoa(p.nome)}"


@dataclass
class Laranja:
    pessoa: Pessoa
    empresas: list[str]
    nota: int
    faixa: str
    motivos: list[tuple[str, list[Linha]]]


@dataclass
class Grupo:
    id: str
    membros: list[Membro]
    ligacoes: list[Ligacao]
    recebimentos: list[Recebimento]
    sinais: list[dict] = field(default_factory=list)

    def total(self, natureza: str = "pago") -> float:
        return round(sum(r.valor for r in self.recebimentos if FONTES[r.fonte][1] == natureza), 2)

    @property
    def volume(self) -> float:
        """A ordem da lista: o maior entre o pago e o contratado, para não somar o mesmo dinheiro duas vezes."""
        return max(self.total("pago"), self.total("contratado"))

    def por_ano(self) -> dict[int, dict[str, float]]:
        out: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for r in self.recebimentos:
            out[r.ano][r.fonte] += r.valor
        return {a: {f: round(v, 2) for f, v in d.items()} for a, d in sorted(out.items())}

    def pagadores(self, n: int = 12) -> list[tuple[str, str, float]]:
        c: Counter = Counter()
        for r in self.recebimentos:
            c[(r.fonte, r.pagador or "não informado")] += r.valor
        return [(f, p, round(v, 2)) for (f, p), v in c.most_common(n)]

    def objetos(self, n: int = 10) -> list[tuple[str, float]]:
        c: Counter = Counter()
        for r in self.recebimentos:
            if r.objeto:
                c[" ".join(r.objeto.split())[:160]] += r.valor
        return [(o, round(v, 2)) for o, v in c.most_common(n)]

    @property
    def nome(self) -> str:
        valor: Counter = Counter()
        for r in self.recebimentos:
            valor[r.raiz] += r.valor
        m = max(self.membros, key=lambda m: (valor.get(m.raiz, 0.0), m.razao))
        return m.razao


@dataclass
class Resultado:
    grupos: list[Grupo] = field(default_factory=list)
    indicios: list[Indicio] = field(default_factory=list)
    laranjas: list[Laranja] = field(default_factory=list)
    representacoes: list[dict] = field(default_factory=list)
    membros: dict[str, Membro] = field(default_factory=dict)
    pessoas: list[Pessoa] = field(default_factory=list)
    cobertura: dict = field(default_factory=dict)
    limites: list[str] = field(default_factory=list)
    limiares: dict = field(default_factory=dict)

    def por_faixa(self) -> dict[str, int]:
        c = Counter(i.faixa for i in self.indicios)
        return {f: c.get(f, 0) for f in ("forte", "medio", "fraco")}

    def laranjas_por_faixa(self) -> dict[str, int]:
        c = Counter(x.faixa for x in self.laranjas)
        return {f: c.get(f, 0) for f in ("forte", "medio", "fraco")}


# --- Leitura do banco ----------------------------------------------------------------------------

def _linhas(con, sql: str, args=()):
    cur = con.execute(sql, args)
    nomes = [d[0] for d in cur.description]
    for r in cur:
        yield dict(zip(nomes, r))


def _sem_rowid(r: dict) -> dict:
    return {k: v for k, v in r.items() if k != "_rowid"}


def _linha(tabela: str, r: dict, rotulo: str, url: str = "") -> Linha:
    return Linha(tabela, rastreio.hash_registro(tabela, _sem_rowid(r)), rotulo, url)


def _gestao(q) -> bool:
    q = _norm(q)
    return any(p in q for p in ("ADMINISTRADOR", "DIRETOR", "PRESIDENTE", "TITULAR", "GERENTE", "PROCURADOR",
                                "RESPONSAVEL", "EMPRESARIO"))


def ler_empresas(con) -> tuple[dict[str, Membro], dict[str, list[dict]]]:
    membros: dict[str, Membro] = {}
    cadastros: dict[str, list[dict]] = defaultdict(list)
    if not _tabela(con, "cnpj_empresas"):
        return membros, cadastros
    for r in _linhas(con, "SELECT rowid AS _rowid, * FROM cnpj_empresas ORDER BY cnpj"):
        cnpj = str(r.get("cnpj") or "")
        if len(cnpj) != 14:
            continue
        raiz = cnpj[:8]
        cadastros[raiz].append(r)
    for raiz, linhas in cadastros.items():
        r = next((x for x in linhas if str(x.get("matriz") or "") in ("1", "S", "MATRIZ") or x["cnpj"][8:12] == "0001"),
                 linhas[0])
        cap = r.get("capital_social")
        membros[raiz] = Membro(
            raiz, [x["cnpj"] for x in linhas], r.get("razao") or raiz, _norm(r.get("situacao")),
            r.get("data_situacao") or "", r.get("data_abertura") or "",
            float(cap) if cap not in (None, "") else None, str(r.get("cnae_principal") or ""), r.get("natureza") or "",
            r.get("endereco") or "", r.get("telefone") or "", r.get("email") or "",
            _linha("cnpj_empresas", r, f"cadastro do CNPJ {r['cnpj']} na Receita ({r.get('fonte') or 'fonte não informada'})"))
    return membros, cadastros


def ler_pessoas(con) -> list[Pessoa]:
    out: list[Pessoa] = []
    if not _tabela(con, "cnpj_socios"):
        return out
    for r in _linhas(con, "SELECT rowid AS _rowid, * FROM cnpj_socios ORDER BY cnpj, rowid"):
        cnpj = str(r.get("cnpj") or "")
        if len(cnpj) != 14:
            continue
        lin = _linha("cnpj_socios", r, f"quadro societário do CNPJ {cnpj}: {r.get('nome')} ({r.get('qualificacao')})")
        pj = eh_pj(r.get("cpf_cnpj"), r.get("identificador") or "")
        ch = chave_pessoa(r.get("nome"), r.get("cpf_cnpj"), r.get("identificador") or "")
        out.append(Pessoa(ch or f"PFN:{nome_de_pessoa(r.get('nome'))}|{cnpj}|{r['_rowid']}", r.get("nome") or "",
                          r.get("cpf_cnpj") or "", pj, r.get("qualificacao") or "",
                          _gestao(r.get("qualificacao")), str(r.get("faixa_etaria") or ""),
                          r.get("data_entrada") or "", cnpj[:8], cnpj, lin, ch is not None))
        rep = r.get("representante")
        if rep and nome_de_pessoa(rep):
            chr_ = chave_pessoa(rep, r.get("representante_cpf"))
            out.append(Pessoa(chr_ or f"PFN:{nome_de_pessoa(rep)}|{cnpj}|{r['_rowid']}|rep", rep,
                              r.get("representante_cpf") or "", False,
                              r.get("qualificacao_representante") or "representante legal", True, "",
                              r.get("data_entrada") or "", cnpj[:8], cnpj, lin, chr_ is not None, "representante",
                              f"{r.get('nome')} ({r.get('qualificacao')})"))
    from .. import cpf_sem_mascara
    inteiros = cpf_sem_mascara.inteiros_do_banco(con)
    for p in out:
        if not p.pj:
            mostrado = cpf_sem_mascara.mostrar(p.nome, p.doc, inteiros)
            if mostrado != p.doc:
                p.doc_inteiro = mostrado
    return out


def ler_recebimentos(con, raizes: set[str], anos: set[int]) -> tuple[list[Recebimento], dict]:
    """O que cada empresa recebeu, linha a linha, de 2024 a 2026. Devolve também o que ficou de fora."""
    out: list[Recebimento] = []
    fora = Counter()

    def add(fonte, cnpj, data, valor, pagador, objeto, tabela, r, url="", pagador_id=""):
        cnpj = re.sub(r"[^0-9A-Za-z]", "", str(cnpj or "")).upper()
        if len(cnpj) != 14 or cnpj[:8] not in raizes:
            return
        ano = _ano(data)
        if ano not in anos:
            fora[f"{fonte}: fora de {min(anos)} a {max(anos)}"] += 1
            return
        try:
            v = float(valor or 0)
        except (TypeError, ValueError):
            return
        if not v:
            return
        out.append(Recebimento(cnpj[:8], cnpj, fonte, ano, str(data or "")[:10], v, str(pagador or "").strip(),
                               str(objeto or "").strip(),
                               _linha(tabela, r, f"{FONTES[fonte][0]}: {moeda(v)} a {cnpj} em {str(data)[:10]}", url),
                               pagador_id))

    if _tabela(con, "contratos_pncp"):
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM contratos_pncp"):
            add("pncp", r.get("fornecedor_ni"), r.get("data_assinatura") or r.get("mes"), r.get("valor_global"),
                r.get("orgao"), r.get("objeto"), "contratos_pncp", r, pagador_id=r.get("orgao_cnpj") or "")
    if _tabela(con, "despesa_eventos"):
        historico: dict[str, str] = {}
        for emp, hist in con.execute("SELECT empenho, historico FROM despesa_eventos WHERE tipo = 'empenho' "
                                     "AND historico IS NOT NULL AND historico != ''"):
            historico.setdefault(emp, hist)
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM despesa_eventos WHERE tipo = 'pagamento' "
                              "AND length(documento) = 14"):
            if str(r.get("elemento") or "").startswith("319"):
                fora["goiania: natureza de pessoal (3.1.90) paga a banco, que é a folha creditada"] += 1
                continue
            add("goiania", r.get("documento"), r.get("data"), r.get("valor"), r.get("orgao"),
                historico.get(r.get("empenho")) or f"natureza {r.get('elemento') or 'não informada'}",
                "despesa_eventos", r, r.get("url") or "")
    if _tabela(con, "liberacoes_fnde"):
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM liberacoes_fnde"):
            add("fnde", r.get("cnpj"), r.get("data") or r.get("mes") or r.get("ano"), r.get("valor"), "FNDE",
                r.get("programa"), "liberacoes_fnde", r)
    if _tabela(con, "fns_acoes"):
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM fns_acoes"):
            add("fns", r.get("cnpj"), r.get("ano"), r.get("pago"), "Fundo Nacional de Saúde", r.get("descricao"),
                "fns_acoes", r)
    if _tabela(con, "transferencias_federais"):
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM transferencias_federais"):
            add("transferencias", r.get("favorecido"), r.get("mes"), r.get("valor"), r.get("orgao"),
                r.get("nome_acao"), "transferencias_federais", r)
    if _tabela(con, "emendas_municipio"):
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM emendas_municipio"):
            add("emendas", r.get("cnpj"), r.get("ano"), r.get("valor_pago"),
                f"emenda {r.get('emenda') or ''} ({r.get('autor') or 'autor não informado'})", r.get("objeto"),
                "emendas_municipio", r)
    return out, dict(fora)


def ler_participacoes(con) -> dict[str, set[str]]:
    """Compra -> CNPJs básicos que participaram (venceram item ou assinaram contrato da compra)."""
    out: dict[str, set[str]] = defaultdict(set)
    if _tabela(con, "pncp_itens"):
        for compra, ni in con.execute("SELECT compra_id, fornecedor_ni FROM pncp_itens WHERE fornecedor_ni != ''"):
            ni = re.sub(r"\D", "", str(ni or ""))
            if compra and len(ni) == 14:
                out[compra].add(ni[:8])
    if _tabela(con, "pncp_contratos_detalhe") and _tabela(con, "contratos_pncp"):
        for compra, ni in con.execute("SELECT d.compra_id, c.fornecedor_ni FROM contratos_pncp c JOIN "
                                      "pncp_contratos_detalhe d ON d.contrato_id = c.pncp_id"):
            ni = re.sub(r"\D", "", str(ni or ""))
            if compra and len(ni) == 14:
                out[compra].add(ni[:8])
    return out


def ler_agentes(con, *, nomeacoes: Path = NOMEACOES, vereadores: Path = VEREADORES) -> tuple[list[Agente], dict]:
    """Os agentes públicos que o banco e o repositório têm por nome: nomeados e designados no Diário Oficial,
    vereadores (emendas à LOA), responsáveis com contas julgadas irregulares pelo TCM e credores pessoa física
    da despesa com natureza de pessoal ou diárias (servidores e ex-servidores, com o CPF que o portal publica)."""
    out: list[Agente] = []
    fontes = Counter()
    if nomeacoes and Path(nomeacoes).is_file():
        try:
            bruto = json.loads(Path(nomeacoes).read_text(encoding="utf-8"))
        except ValueError:
            bruto = {}
        for r in bruto.get("registros") or []:
            nome = r.get("nome_completo") or ""
            if not sobrenomes(nome):
                continue
            papel = f"{r.get('ato') or 'ato'} no Diário Oficial de {r.get('data') or ''}" + (
                f": {r['cargo']}" if r.get("cargo") else "") + (
                " (desligado)" if r.get("situacao_atual") == "DESLIGADO" else "")
            out.append(Agente(nome, papel, "nomeacoes", Linha("referencias/servidores/nomeacoes.json",
                                                              _hash_obj("nomeacoes", r),
                                                              f"Diário Oficial, edição {r.get('edicao')}, página {r.get('pagina')} "
                                                              f"(sha256 da edição {str(r.get('sha256_edicao') or '')[:12]})",
                                                              r.get("url_edicao") or "")))
            fontes["nomeados no Diário Oficial"] += 1
    if vereadores and Path(vereadores).is_file():
        try:
            lista = json.loads(Path(vereadores).read_text(encoding="utf-8"))
        except ValueError:
            lista = []
        vistos = set()
        for r in lista if isinstance(lista, list) else []:
            nome = r.get("vereador") or ""
            if not nome or nome in vistos:
                continue
            vistos.add(nome)
            out.append(Agente(nome, "vereador de Goiânia (nome parlamentar, emendas à LOA de 2026)", "vereadores",
                              Linha("dados/emendas_loa_2026.json", _hash_obj("emendas_loa_2026", r),
                                    f"emenda {r.get('item')} de {nome} à LOA de 2026")))
            fontes["vereadores (nome parlamentar)"] += 1
    if _tabela(con, "contas_irregulares_tcm"):
        vistos = set()
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM contas_irregulares_tcm"):
            nome = r.get("responsavel") or ""
            if not nome or nome in vistos:
                continue
            vistos.add(nome)
            out.append(Agente(nome, f"responsável com contas julgadas irregulares pelo TCM ({r.get('entidade')}, "
                                    f"processo {r.get('processo')})", "tcm",
                              _linha("contas_irregulares_tcm", r, f"TCM-GO, contas irregulares: {nome}",
                                     r.get("url_processo") or "")))
            fontes["responsáveis julgados pelo TCM"] += 1
    if _tabela(con, "despesa_eventos"):
        vistos = set()
        for r in _linhas(con, "SELECT rowid AS _rowid, * FROM despesa_eventos WHERE tipo = 'pagamento' "
                              "AND length(documento) = 11 AND (elemento LIKE '319%' OR elemento LIKE '339014%' "
                              "OR elemento LIKE '339046%' OR elemento LIKE '339049%')"):
            chave = (r.get("documento"), r.get("credor"))
            if chave in vistos or _ano(r.get("data")) is None or _ano(r.get("data")) < 2024:
                continue
            vistos.add(chave)
            out.append(Agente(r.get("credor") or "", f"credor pessoa física da Prefeitura com natureza "
                                                     f"{r.get('elemento')} (pessoal ou diárias), {r.get('orgao')}",
                              "despesa", _linha("despesa_eventos", r, f"pagamento de {moeda(float(r.get('valor') or 0))} "
                                                                     f"a {r.get('credor')} em {r.get('data')}",
                                                r.get("url") or ""), cpf=str(r.get("documento") or "")))
            fontes["servidores e ex-servidores pagos como pessoa física"] += 1
    return out, dict(fontes)


def ler_credores_pf(con) -> list[dict]:
    """Todos os credores pessoa física da despesa (com o CPF inteiro que o portal publica)."""
    if not _tabela(con, "despesa_eventos"):
        return []
    out, vistos = [], set()
    for r in _linhas(con, "SELECT rowid AS _rowid, * FROM despesa_eventos WHERE length(documento) = 11 "
                          "AND tipo = 'pagamento'"):
        k = (r.get("documento"), r.get("credor"))
        if k in vistos:
            continue
        vistos.add(k)
        out.append(r)
    return out


def nomes_do_banco(con, pessoas: list[Pessoa], agentes: list[Agente], credores: list[dict]) -> list[str]:
    """Todos os nomes de pessoa física que o banco tem, para a frequência dos sobrenomes."""
    nomes = [p.nome for p in pessoas if not p.pj] + [a.nome for a in agentes] + [c.get("credor") or "" for c in credores]
    if _tabela(con, "fns_entidades"):
        nomes += [n for (n,) in con.execute("SELECT nome FROM fns_entidades WHERE pessoa_fisica = 1")]
    return nomes


# --- O cruzamento --------------------------------------------------------------------------------

class _Uniao:
    def __init__(self):
        self.pai: dict[str, str] = {}

    def achar(self, x: str) -> str:
        self.pai.setdefault(x, x)
        while self.pai[x] != x:
            self.pai[x] = self.pai[self.pai[x]]
            x = self.pai[x]
        return x

    def unir(self, a: str, b: str) -> None:
        ra, rb = self.achar(a), self.achar(b)
        if ra != rb:
            self.pai[max(ra, rb)] = min(ra, rb)


def conferir(banco: Path | sqlite3.Connection, *, limiares: dict | None = None, nomeacoes: Path = NOMEACOES,
             vereadores: Path = VEREADORES, achados_empresas: list | None = None) -> Resultado:
    """Os grupos, os indícios de parentesco e as notas de possível laranja, lidos do banco sem mudar nada."""
    cfg = limiares or carregar_limiares()
    con = banco if isinstance(banco, sqlite3.Connection) else _partes.conectar_leitura(Path(banco))
    try:
        return _Cruzamento(con, cfg, nomeacoes, vereadores, achados_empresas).rodar()
    finally:
        if not isinstance(banco, sqlite3.Connection):
            con.close()


class _Cruzamento:
    def __init__(self, con, cfg, nomeacoes, vereadores, achados_empresas):
        self.con, self.cfg = con, cfg
        self.anos = {a for a in escopo.exercicios() if a >= min(int(x) for x in _v(cfg, "anos"))}
        self.membros, self.cadastros = ler_empresas(con)
        self.pessoas = ler_pessoas(con)
        self.receb, self.fora = ler_recebimentos(con, set(self.membros), self.anos)
        self.participa = ler_participacoes(con)
        self.agentes, self.fontes_agentes = ler_agentes(con, nomeacoes=nomeacoes, vereadores=vereadores)
        self.credores_pf = ler_credores_pf(con)
        self.sob = Sobrenomes.de_nomes(nomes_do_banco(con, self.pessoas, self.agentes, self.credores_pf), cfg)
        self.achados_empresas = achados_empresas
        self.por_raiz: dict[str, list[Pessoa]] = defaultdict(list)
        for p in self.pessoas:
            self.por_raiz[p.raiz].append(p)
        self.receb_raiz: dict[str, list[Recebimento]] = defaultdict(list)
        for r in self.receb:
            self.receb_raiz[r.raiz].append(r)

    # -- ligações ------------------------------------------------------------------------------
    def _contatos(self) -> dict[str, dict[str, set[str]]]:
        """tipo -> valor normalizado -> raízes (todas as filiais contam)."""
        out: dict[str, dict[str, set[str]]] = {"endereco": defaultdict(set), "telefone": defaultdict(set),
                                                "email": defaultdict(set)}
        for raiz, linhas in self.cadastros.items():
            for r in linhas:
                e = endereco(r)
                if e:
                    out["endereco"][e].add(raiz)
                for t in str(r.get("telefone") or "").split(","):
                    t = telefone(t)
                    if t:
                        out["telefone"][t].add(raiz)
                m = email(r.get("email"))
                if m:
                    out["email"][m].add(raiz)
        return out

    def ligacoes(self) -> tuple[list[Ligacao], dict]:
        lig: list[Ligacao] = []
        excluidos = Counter()
        por_chave: dict[str, list[Pessoa]] = defaultdict(list)
        for p in self.pessoas:
            if p.ligavel:
                por_chave[p.chave].append(p)
        for ch, ps in sorted(por_chave.items()):
            raizes = sorted({p.raiz for p in ps})
            if ch.startswith("PJ:") and ch[3:] in self.membros:
                for r in raizes:
                    if r != ch[3:]:
                        q = next(p for p in ps if p.raiz == r)
                        lig.append(Ligacao(r, ch[3:], "socio_pj",
                                           f"{self.membros[ch[3:]].razao} (CNPJ básico {q.doc}) é sócia de "
                                           f"{self.membros[r].razao if r in self.membros else r} ({q.qualificacao})", [q.linha, self.membros[ch[3:]].linha]))
            for a, b in combinations(raizes, 2):
                pa = next(p for p in ps if p.raiz == a)
                pb = next(p for p in ps if p.raiz == b)
                tipo = "socio_pj" if ch.startswith("PJ:") else "pessoa"
                lig.append(Ligacao(a, b, tipo,
                                   f"{pa.nome} ({pa.mostrar}) está no quadro de {self._razao(a)} ({self._papel(pa)}) e "
                                   f"de {self._razao(b)} ({self._papel(pb)})", [pa.linha, pb.linha]))
        maximo = int(_v(self.cfg, "max_empresas_por_contato"))
        rotulo = {"endereco": "mesmo endereço", "telefone": "mesmo telefone", "email": "mesmo correio eletrônico"}
        for tipo, valores in self._contatos().items():
            for valor, raizes in sorted(valores.items()):
                if len(raizes) < 2:
                    continue
                if len(raizes) > maximo:
                    excluidos[f"{rotulo[tipo]} em {len(raizes)} empresas (provável escritório de contabilidade)"] += 1
                    continue
                for a, b in combinations(sorted(raizes), 2):
                    texto = valor.replace("|", ", ").strip(", ") if tipo == "endereco" else valor
                    lig.append(Ligacao(a, b, tipo, f"{rotulo[tipo]}: {texto}",
                                       [self.membros[a].linha, self.membros[b].linha]))
        return lig, dict(excluidos)

    @staticmethod
    def _papel(p: Pessoa) -> str:
        if p.papel == "representante":
            return f"representante legal, {p.qualificacao}, de {p.representa}" if p.representa else \
                f"representante legal, {p.qualificacao}"
        return p.qualificacao

    def _razao(self, raiz: str) -> str:
        return self.membros[raiz].razao if raiz in self.membros else raiz

    # -- grupos --------------------------------------------------------------------------------
    def grupos(self, lig: list[Ligacao]) -> list[Grupo]:
        u = _Uniao()
        for x in lig:
            u.unir(x.a, x.b)
        comp: dict[str, set[str]] = defaultdict(set)
        for x in lig:
            comp[u.achar(x.a)].update((x.a, x.b))
        out = []
        for raiz, nos in comp.items():
            membros = [self.membros[n] for n in sorted(nos) if n in self.membros]
            if len(membros) < 2:
                continue
            ls = [x for x in lig if x.a in nos and x.b in nos]
            rs = [r for n in sorted(nos) for r in self.receb_raiz.get(n, [])]
            out.append(Grupo(f"G{min(nos)}", membros, ls, rs))
        out.sort(key=lambda g: (-g.volume, g.id))
        return out

    # -- sinais de fachada ---------------------------------------------------------------------
    def _primeiro_recebimento(self, raiz: str) -> str:
        datas = [r.data for r in self.receb_raiz.get(raiz, []) if r.data]
        return min(datas) if datas else ""

    def capital_baixo(self, raiz: str) -> tuple[float, float] | None:
        """(capital, maior valor) quando o capital social fica abaixo da fração do maior valor: o maior pago num
        ano ou o maior contrato. Associação, fundação, entidade religiosa ou sindical e órgão público não têm
        capital social, e ficam de fora."""
        m = self.membros.get(raiz)
        if not m or m.capital is None or any(t in _norm(m.natureza) for t in SEM_CAPITAL):
            return None
        anos: dict[int, float] = defaultdict(float)
        maior_contrato = 0.0
        for r in self.receb_raiz.get(raiz, []):
            if FONTES[r.fonte][1] == "pago":
                anos[r.ano] += r.valor
            else:
                maior_contrato = max(maior_contrato, r.valor)
        maior = max([*anos.values(), maior_contrato], default=0.0)
        if maior and m.capital < float(_v(self.cfg, "fracao_capital_recebido")) * maior:
            return m.capital, maior
        return None

    def recente(self, raiz: str) -> tuple[str, str, int] | None:
        m = self.membros.get(raiz)
        ab, pri = _d(m.abertura if m else None), _d(self._primeiro_recebimento(raiz))
        if not ab or not pri:
            return None
        meses = _meses(ab, pri)
        if meses < int(_v(self.cfg, "meses_empresa_recente")):
            return m.abertura, self._primeiro_recebimento(raiz), meses
        return None

    def inapta_recebendo(self, raiz: str) -> tuple[str, str, float] | None:
        m = self.membros.get(raiz)
        if not m or not m.situacao or m.situacao == "ATIVA":
            return None
        depois = [r for r in self.receb_raiz.get(raiz, []) if not m.data_situacao or r.data >= m.data_situacao]
        if not depois:
            return None
        return m.situacao, m.data_situacao, round(sum(r.valor for r in depois), 2)

    def sinais(self, g: Grupo, achados_por_raiz: dict, agentes_por_pessoa: dict) -> list[dict]:
        out = []
        raizes = {m.raiz for m in g.membros}
        for m in g.membros:
            cb = self.capital_baixo(m.raiz)
            if cb:
                out.append({"tipo": "capital_baixo", "raiz": m.raiz,
                            "texto": f"{m.razao}: capital social de {moeda(cb[0])} diante de {moeda(cb[1])} recebidos "
                                     f"num só ano", "linhas": [m.linha]})
            rc = self.recente(m.raiz)
            if rc:
                out.append({"tipo": "recente", "raiz": m.raiz,
                            "texto": f"{m.razao}: aberta em {rc[0]}, {rc[2]} meses antes do primeiro valor recebido no "
                                     f"banco ({rc[1]})", "linhas": [m.linha]})
            ir = self.inapta_recebendo(m.raiz)
            if ir:
                out.append({"tipo": "inapta_recebendo", "raiz": m.raiz,
                            "texto": f"{m.razao}: situação {ir[0]} desde {ir[1] or 'data não informada'} e recebeu "
                                     f"{moeda(ir[2])} depois disso", "linhas": [m.linha]})
            for a in achados_por_raiz.get(m.raiz, []):
                out.append({"tipo": a["tipo"], "raiz": m.raiz, "texto": f"{m.razao}: {a['texto']}", "linhas": [m.linha]})
        for compra, part in sorted(self.participa.items()):
            juntos = sorted(part & raizes)
            if len(juntos) >= 2:
                out.append({"tipo": "concorrentes", "raiz": juntos[0],
                            "texto": f"{len(juntos)} empresas do grupo na mesma compra {compra}: "
                                     + ", ".join(self.membros[r].razao for r in juntos),
                            "linhas": [self.membros[r].linha for r in juntos]})
        for p in (p for r in sorted(raizes) for p in self.por_raiz.get(r, [])):
            for texto, linhas in agentes_por_pessoa.get(p.chave, []):
                out.append({"tipo": "socio_agente", "raiz": p.raiz, "texto": texto, "linhas": [p.linha, *linhas]})
        return out

    # -- agentes e identidade ------------------------------------------------------------------
    def agentes_das_pessoas(self) -> dict[str, list[tuple[str, list[Linha]]]]:
        """Sócio ou administrador que é agente público ou credor pessoa física da Prefeitura: pelo CPF (os seis
        dígitos do meio e o nome) quando a fonte do agente publica o CPF; pelo nome idêntico quando não publica
        (e então o texto diz que pode ser homônimo)."""
        out: dict[str, list[tuple[str, list[Linha]]]] = defaultdict(list)
        por_nome: dict[str, list[Pessoa]] = defaultdict(list)
        for p in self.pessoas:
            if not p.pj:
                por_nome[nome_de_pessoa(p.nome)].append(p)
        for a in self.agentes:
            for p in por_nome.get(nome_de_pessoa(a.nome), []):
                if a.cpf:
                    if miolo_cpf(p.doc) and miolo_cpf(p.doc) == a.cpf[3:9]:
                        out[p.chave].append((f"{p.nome} ({p.mostrar}), {p.qualificacao}, é a mesma pessoa (nome e os seis "
                                             f"dígitos do CPF {a.cpf}) que o {a.papel}", [a.linha]))
                else:
                    out[p.chave].append((f"{p.nome} ({p.qualificacao}) tem o nome idêntico ao de {a.nome}, {a.papel}; a "
                                         f"fonte do agente não publica o CPF, então pode ser homônimo", [a.linha]))
        for c in self.credores_pf:
            for p in por_nome.get(nome_de_pessoa(c.get("credor")), []):
                cpf = str(c.get("documento") or "")
                if miolo_cpf(p.doc) and miolo_cpf(p.doc) == cpf[3:9] and not any(cpf in t for t, _ in out[p.chave]):
                    out[p.chave].append((f"{p.nome} ({p.mostrar}), {p.qualificacao}, recebe da Prefeitura como pessoa física "
                                         f"(CPF {cpf}, natureza {c.get('elemento')}, {c.get('orgao')})",
                                         [_linha("despesa_eventos", c, f"pagamento a {c.get('credor')} em {c.get('data')}",
                                                 c.get("url") or "")]))
        return {k: list({t: (t, ls) for t, ls in v}.values()) for k, v in out.items()}

    # -- parentesco ----------------------------------------------------------------------------
    def parentesco(self, grupos: list[Grupo]) -> list[Indicio]:
        pares: dict[tuple[str, str], dict] = {}
        grupo_de = {m.raiz: g.id for g in grupos for m in g.membros}
        contatos = self._contatos()
        idx_contato: dict[str, set[str]] = defaultdict(set)    # raiz -> raízes com contato em comum
        maximo = int(_v(self.cfg, "max_empresas_por_contato"))
        for valores in contatos.values():
            for raizes in valores.values():
                if 2 <= len(raizes) <= maximo:
                    for r in raizes:
                        idx_contato[r] |= raizes - {r}

        def registrar(a: Pessoa, b, contexto: str):
            if isinstance(b, Pessoa) and (a.chave == b.chave or a.pj or b.pj):
                return
            if isinstance(b, Pessoa) and b.chave < a.chave:
                a, b = b, a
            k = (_id(a), _id(b))
            if k not in pares:
                comum = self.sob.em_comum(a.nome, b.nome)
                if not comum:
                    return
                pares[k] = {"a": a, "b": b, "sob": comum, "ctx": set(), "rotulos": []}
            pares[k]["ctx"].add(contexto.split(":")[0])
            if len(pares[k]["rotulos"]) < 4 and contexto not in pares[k]["rotulos"]:
                pares[k]["rotulos"].append(contexto)

        for g in grupos:
            ps = [p for m in g.membros for p in self.por_raiz.get(m.raiz, []) if not p.pj]
            for a, b in combinations(ps, 2):
                registrar(a, b, f"mesmo_grupo:grupo {g.id} ({g.nome})" if a.raiz != b.raiz
                          else f"grupo:grupo {g.id} ({g.nome}), mesma empresa")
        for compra, part in sorted(self.participa.items()):
            raizes = sorted(r for r in part if r in self.por_raiz)
            for ra, rb in combinations(raizes, 2):
                for a in self.por_raiz[ra]:
                    for b in self.por_raiz[rb]:
                        if not a.pj and not b.pj:
                            registrar(a, b, f"mesma_compra:compra {compra}")
        # Agentes: só os pares com sobrenome de peso (o universo é grande) ou o nome idêntico.
        minimo = float(_v(self.cfg, "peso_minimo_agente"))
        por_sob: dict[str, list[Pessoa]] = defaultdict(list)
        for p in self.pessoas:
            if not p.pj:
                for s in sobrenomes(p.nome):
                    por_sob[s].append(p)
        for ag in self.agentes:
            cands: dict[str, Pessoa] = {}
            for s in sobrenomes(ag.nome):
                if self.sob.peso(s) <= 0:
                    continue
                for p in por_sob.get(s, []):
                    cands[p.chave] = p
            for p in cands.values():
                if ag.cpf and miolo_cpf(p.doc) == ag.cpf[3:9] and nome_de_pessoa(p.nome) == nome_de_pessoa(ag.nome):
                    continue            # a mesma pessoa: vira sinal de sócio agente, não parentesco
                pesos = [w for _, w, _ in self.sob.em_comum(p.nome, ag.nome)]
                if nome_de_pessoa(p.nome) == nome_de_pessoa(ag.nome):
                    continue            # nome idêntico: possível mesma pessoa (sinal de sócio agente), não parente
                if sum(pesos) >= minimo:
                    registrar(p, ag, f"agente:{ag.papel}")

        out = []
        for k, x in pares.items():
            a, b = x["a"], x["b"]
            cor = set(x["ctx"]) & set(PONTOS)
            ra = {a.raiz} if isinstance(a, Pessoa) else set()
            rb = {b.raiz} if isinstance(b, Pessoa) else set()
            if ra and rb and ra != rb:
                if idx_contato.get(a.raiz, set()) & rb:
                    cor.add("mesmo_contato")
                if grupo_de.get(a.raiz) and grupo_de.get(a.raiz) == grupo_de.get(b.raiz):
                    cor.add("mesmo_grupo")
            for p in (a, b):
                if isinstance(p, Pessoa):
                    if self.capital_baixo(p.raiz):
                        cor.add("capital_baixo")
                    if self.recente(p.raiz):
                        cor.add("recente")
            if isinstance(a, Pessoa) and isinstance(b, Pessoa) and a.gestao != b.gestao:
                cor.add("gestao_cruzada")
            pesos = [w for _, w, _ in x["sob"]]
            nota = nota_par(pesos, sorted(cor))
            fx = faixa(nota, self.cfg)
            if not fx:
                continue
            out.append(Indicio(a, b, x["sob"], x["rotulos"], sorted(cor), nota, fx))
        out.sort(key=lambda i: (-i.nota, _id(i.a), _id(i.b)))
        return out

    def laranjas(self, indicios: list[Indicio], agentes_por_pessoa) -> list[Laranja]:
        melhor: dict[str, Indicio] = {}
        for i in indicios:
            for p in (i.a, i.b):
                if isinstance(p, Pessoa) and (p.chave not in melhor or melhor[p.chave].nota < i.nota):
                    melhor[p.chave] = i
        atipicas = {"1", "2", "9"}
        meses_quadro = int(_v(self.cfg, "meses_entrada_no_quadro"))
        por_chave: dict[str, list[Pessoa]] = defaultdict(list)
        for p in self.pessoas:
            if not p.pj:
                por_chave[p.chave].append(p)
        out = []
        for ch, ps in por_chave.items():
            p = ps[0]
            raizes = sorted({x.raiz for x in ps})
            if not any(self.receb_raiz.get(r) for r in raizes):
                continue
            motivos: list[tuple[str, list[Linha]]] = []
            nota = 0.0
            i = melhor.get(ch)
            if i:
                outro = i.b if _id(i.a) == ch else i.a
                nome_outro = outro.nome
                nota += 0.6 * i.nota
                motivos.append((f"possível parente de {nome_outro} (indício {i.faixa}, nota {i.nota}): sobrenome(s) "
                                + ", ".join(s for s, _, _ in i.sobrenomes),
                                [p.linha] + ([outro.linha] if isinstance(outro, (Pessoa, Agente)) else [])))
            if any(x.faixa in atipicas for x in ps):
                nota += 15
                motivos.append(("faixa etária atípica para sócio de empresa que recebe recurso público", [p.linha]))
            if len(raizes) >= 3:
                nota += 10
                motivos.append((f"está no quadro de {len(raizes)} empresas que recebem", [x.linha for x in ps]))
            for x in ps:
                pri = _d(self._primeiro_recebimento(x.raiz))
                ent = _d(x.entrada)
                if pri and ent and 0 <= _meses(ent, pri) < meses_quadro:
                    nota += 10
                    motivos.append((f"entrou no quadro em {x.entrada}, menos de {meses_quadro} meses antes do primeiro "
                                    f"valor recebido pela empresa ({self._primeiro_recebimento(x.raiz)})", [x.linha]))
                    break
            for r in raizes:
                if self.capital_baixo(r):
                    nota += 10
                    motivos.append((f"empresa {self.membros[r].razao} com capital baixo diante do que recebe",
                                    [self.membros[r].linha]))
                    break
            for r in raizes:
                if self.recente(r):
                    nota += 10
                    motivos.append((f"empresa {self.membros[r].razao} aberta pouco antes do primeiro valor recebido",
                                    [self.membros[r].linha]))
                    break
            for r in raizes:
                if self.inapta_recebendo(r):
                    nota += 10
                    motivos.append((f"empresa {self.membros[r].razao} inapta ou baixada e recebendo",
                                    [self.membros[r].linha]))
                    break
            for x in getattr(self, "_repr", []):
                if x["pessoa"] != ch:
                    continue
                pts = {"socio_menor": 20, "exterior_procurador": 10, "representante_varias": 10,
                       "representante_socio": 5, "representante_agente": 0}.get(x["tipo"], 0)
                if pts:
                    nota += pts
                    motivos.append((x["texto"], x["linhas"]))
            for texto, linhas in agentes_por_pessoa.get(ch, [])[:2]:
                nota += 20 if "mesma pessoa" in texto or "recebe da Prefeitura" in texto else 15
                motivos.append((texto, [p.linha, *linhas]))
            nota_i = int(round(min(100.0, nota)))
            fx = faixa(nota_i, self.cfg)
            if fx and motivos:
                out.append(Laranja(p, [f"{self.membros[r].razao} ({r})" if r in self.membros else r for r in raizes],
                                   nota_i, fx, motivos))
        out.sort(key=lambda x: (-x.nota, x.pessoa.nome))
        return out

    # -- representação legal ------------------------------------------------------------------
    def representacoes(self, agentes_por_pessoa) -> list[dict]:
        """Indícios da representação legal que o QSA publica (a única procuração aberta e automática): sócio
        menor representado em empresa que recebe; sócio no exterior representado por procurador no Brasil; o
        mesmo representante em várias empresas; representante que é sócio ou administrador em outra empresa
        ou agente público. A pessoa é o nome com os seis dígitos do CPF, como os sócios."""
        out: list[dict] = []
        recebe = {r for r, rs in self.receb_raiz.items() if rs}
        por_chave: dict[str, list[Pessoa]] = defaultdict(list)
        for p in self.pessoas:
            if p.ligavel:
                por_chave[p.chave].append(p)
        reps = [p for p in self.pessoas if p.papel == "representante"]
        for p in self.pessoas:
            if p.papel != "socio" or p.raiz not in recebe:
                continue
            q = _norm(p.qualificacao)
            r = next((x for x in reps if x.linha.hash == p.linha.hash), None)
            if "MENOR" in q:
                out.append({"tipo": "socio_menor", "raiz": p.raiz, "pessoa": p.chave,
                            "texto": f"{p.nome} ({p.mostrar}) é sócio menor de idade (assistido ou representado) de "
                                     f"{self._razao(p.raiz)}, que recebe recurso público"
                                     + (f"; representante: {r.nome} ({r.mostrar}), {r.qualificacao}" if r else ""),
                            "linhas": [p.linha, self.membros[p.raiz].linha]})
            elif "EXTERIOR" in q and r is not None:
                out.append({"tipo": "exterior_procurador", "raiz": p.raiz, "pessoa": r.chave,
                            "texto": f"{p.nome} ({p.mostrar}), sócio no exterior de {self._razao(p.raiz)}, é representado "
                                     f"no Brasil por {r.nome} ({r.mostrar}), {r.qualificacao}: quem age pela empresa aqui "
                                     f"é o representante", "linhas": [p.linha, self.membros[p.raiz].linha]})
        vistos = set()
        for r in reps:
            if not r.ligavel or r.chave in vistos:
                continue
            vistos.add(r.chave)
            todos = por_chave.get(r.chave, [])
            como_rep = sorted({x.raiz for x in todos if x.papel == "representante"})
            como_socio = sorted({x.raiz for x in todos if x.papel == "socio"})
            if len(como_rep) >= 2:
                out.append({"tipo": "representante_varias", "raiz": como_rep[0], "pessoa": r.chave,
                            "texto": f"{r.nome} ({r.mostrar}) é representante legal de sócio em {len(como_rep)} empresas: "
                                     + ", ".join(self._razao(x) for x in como_rep),
                            "linhas": [x.linha for x in todos if x.papel == "representante"][:6]})
            fora = [x for x in como_socio if x not in como_rep]
            if fora:
                out.append({"tipo": "representante_socio", "raiz": como_rep[0] if como_rep else fora[0],
                            "pessoa": r.chave,
                            "texto": f"{r.nome} ({r.mostrar}), representante legal de sócio em "
                                     + ", ".join(self._razao(x) for x in como_rep)
                                     + ", também é sócio ou administrador de outra empresa: "
                                     + ", ".join(self._razao(x) for x in fora),
                            "linhas": ([x.linha for x in todos if x.papel == "representante"][:3]
                                       + [x.linha for x in todos if x.papel == "socio" and x.raiz in fora][:3])})
            for texto, linhas in agentes_por_pessoa.get(r.chave, []):
                out.append({"tipo": "representante_agente", "raiz": como_rep[0] if como_rep else r.raiz,
                            "pessoa": r.chave, "texto": f"representante legal: {texto}", "linhas": [r.linha, *linhas]})
        return out

    # -- tudo ----------------------------------------------------------------------------------
    def rodar(self) -> Resultado:
        res = Resultado(limiares=self.cfg, membros=self.membros, pessoas=self.pessoas)
        lig, excluidos = self.ligacoes()
        grupos = self.grupos(lig)
        achados = defaultdict(list)
        for a in self._achados_empresas():
            achados[a["raiz"]].append(a)
        agentes_p = self.agentes_das_pessoas()
        for g in grupos:
            g.sinais = self.sinais(g, achados, agentes_p)
        res.grupos = grupos
        res.indicios = self.parentesco(grupos)
        res.representacoes = self.representacoes(agentes_p)
        self._repr = res.representacoes
        res.laranjas = self.laranjas(res.indicios, agentes_p)
        for g in grupos:
            membros_g = {m.raiz for m in g.membros}
            g.sinais += [{"tipo": x["tipo"], "raiz": x["raiz"], "texto": x["texto"], "linhas": x["linhas"]}
                         for x in res.representacoes if x["raiz"] in membros_g]
        sem_seis = sum(1 for p in self.pessoas if not p.pj and not p.ligavel)
        res.cobertura = {
            "empresas": len(self.membros), "cnpjs": sum(len(m.cnpjs) for m in self.membros.values()),
            "pessoas": len({p.chave for p in self.pessoas}), "pessoas_sem_seis_digitos": sem_seis,
            "ligacoes": len(lig), "contatos_excluidos": excluidos, "grupos": len(grupos),
            "empresas_em_grupos": sum(len(g.membros) for g in grupos),
            "recebimentos": len(self.receb), "fora_do_total": self.fora,
            "agentes": self.fontes_agentes, "nomes_para_frequencia": self.sob.total,
            "limiar_sobrenome_comum": round(self.sob.limiar_comum, 1),
            "por_fonte": {f: round(sum(r.valor for r in self.receb if r.fonte == f), 2) for f in FONTES},
        }
        res.limites = self.limites(res)
        return res

    def _achados_empresas(self) -> list[dict]:
        """Os alertas da conferência das empresas que valem como sinal de fachada (CNAE incompatível,
        endereço residencial, sócio laranja, sanção), por raiz."""
        achados = self.achados_empresas
        if achados is None:
            try:
                from . import empresas
                achados = empresas.conferir(self.con).achados
            except Exception:   # noqa: BLE001 - sem a conferência das empresas, os grupos saem assim mesmo
                achados = []
        tipos = {"cnae_incompativel": "atividade (CNAE) incompatível com o objeto contratado",
                 "endereco_residencial": "sede com indício de endereço residencial ou virtual",
                 "sancionada": "sancionada ou impedida na data do contrato",
                 "situacao_irregular": "situação cadastral diferente de ATIVA"}
        out, vistos = [], set()
        for a in achados:
            tipo = getattr(a, "tipo", None)
            cnpj = (getattr(a, "dados", {}) or {}).get("cnpj") or ""
            if tipo not in tipos or len(cnpj) != 14 or (tipo, cnpj[:8]) in vistos:
                continue
            vistos.add((tipo, cnpj[:8]))
            out.append({"tipo": tipo, "raiz": cnpj[:8], "texto": f"{tipos[tipo]} (conferência das empresas: "
                                                                 f"{str(a.descricao)[:220]})"})
        return out

    def limites(self, res: Resultado) -> list[str]:
        cob = res.cobertura
        out = [
            "O que as empresas pagam adiante (fornecedores, sócios, folha) não está em fonte nenhuma do banco: o "
            "'para onde vai' mostra quem paga o grupo e por quê, e o caminho do dinheiro depois disso só a quebra "
            "de sigilo bancário ou a escrituração da empresa mostram.",
            f"A Receita publica o CPF do sócio mascarado (só os seis dígitos do meio). {cob['pessoas_sem_seis_digitos']} "
            "linhas de sócio ou representante vêm sem esses dígitos e por isso não ligam empresa nenhuma: o nome "
            "sozinho não identifica ninguém.",
            "Procuração: a única representação aberta e automática é o representante legal do sócio que o QSA "
            "publica (sócio menor, sócio no exterior, pessoa jurídica sócia). Procurador nomeado por instrumento "
            "particular ou público, fora do QSA, só aparece na Junta Comercial, no cartório ou nos documentos do "
            "contrato.",
            "A folha nominal dos servidores não está no banco. Os agentes públicos vêm dos atos de pessoal lidos no "
            "Diário Oficial (nomes, sem CPF), da lista de vereadores das emendas à LOA (nome parlamentar), dos "
            "responsáveis julgados pelo TCM (só os dois primeiros dígitos do CPF) e dos servidores pagos como "
            "pessoa física na despesa (com o CPF). Fora dos credores da despesa, o cruzamento com agente é por nome "
            "e pode ser homônimo.",
            "Parentesco por sobrenome é só indício: o sobrenome pode vir do casamento, ser coincidência ou faltar "
            "entre parentes de fato. A procuração de administrador (quem assina pela empresa sem estar no quadro) "
            "não está em fonte aberta do banco: só a Junta Comercial (JUCEG) e os cartórios a mostram.",
            "Os contratos do PNCP são o valor contratado, que pode ser o mesmo dinheiro que depois aparece pago; por "
            "isso o contratado fica à parte e a ordem dos grupos usa o maior entre o pago e o contratado.",
        ]
        if cob.get("fora_do_total"):
            out.append("Fora dos totais: " + "; ".join(f"{k} ({v} linhas)" for k, v in sorted(cob["fora_do_total"].items()))
                       + ".")
        if cob.get("contatos_excluidos"):
            out.append("Contatos que não uniram empresas: " + "; ".join(
                f"{k} ({v})" for k, v in sorted(cob["contatos_excluidos"].items())) + ".")
        return out


# --- Saída ---------------------------------------------------------------------------------------

def _pessoa_dict(p) -> dict:
    if isinstance(p, Pessoa):
        return {"nome": p.nome, "doc": p.mostrar, "doc_da_fonte": p.doc, "papel": p.qualificacao, "empresa": p.cnpj, "linha": p.linha.como_dict(),
                "tipo": "socio"}
    return {"nome": p.nome, "doc": p.cpf, "papel": p.papel, "empresa": "", "linha": p.linha.como_dict(),
            "tipo": "agente", "fonte": p.fonte}


def como_dict(res: Resultado) -> dict:
    return {
        "cobertura": res.cobertura, "limites": res.limites, "por_faixa": res.por_faixa(),
        "laranjas_por_faixa": res.laranjas_por_faixa(),
        "grupos": [{"id": g.id, "nome": g.nome, "membros": [m.raiz for m in g.membros], "pago": g.total("pago"),
                    "contratado": g.total("contratado"), "por_ano": g.por_ano(), "pagadores": g.pagadores(),
                    "ligacoes": [{"a": x.a, "b": x.b, "tipo": x.tipo, "texto": x.texto} for x in g.ligacoes],
                    "sinais": [{k: v for k, v in s.items() if k != "linhas"} for s in g.sinais]} for g in res.grupos],
        "indicios": [{"a": _pessoa_dict(i.a), "b": _pessoa_dict(i.b), "sobrenomes": i.sobrenomes,
                      "contextos": i.contextos, "corroboracoes": i.corroboracoes, "nota": i.nota, "faixa": i.faixa}
                     for i in res.indicios],
        "representacoes": [{k: v for k, v in x.items() if k != "linhas"} for x in res.representacoes],
        "laranjas": [{"pessoa": _pessoa_dict(x.pessoa), "empresas": x.empresas, "nota": x.nota, "faixa": x.faixa,
                      "motivos": [m for m, _ in x.motivos]} for x in res.laranjas],
    }


def indice_de_pessoas(pessoas: list[Pessoa], membros: dict[str, Membro] | None = None) -> dict[str, list[dict]]:
    """Chave da pessoa (``chave_pessoa``) -> as empresas e os papéis dela no QSA."""
    out: dict[str, list[dict]] = defaultdict(list)
    for p in pessoas:
        if not p.ligavel:
            continue
        out[p.chave].append({"cnpj": p.cnpj, "raiz": p.raiz,
                             "razao": (membros or {}).get(p.raiz).razao if (membros or {}).get(p.raiz) else "",
                             "papel": p.papel, "qualificacao": p.qualificacao, "representa": p.representa,
                             "nome": p.nome, "doc": p.mostrar, "doc_da_fonte": p.doc, "hash": p.linha.hash})
    return dict(out)


def papeis_da_pessoa(nome, doc, banco: Path | sqlite3.Connection | None = None, *,
                     indice: dict[str, list[dict]] | None = None) -> list[dict]:
    """As empresas e os papéis (sócio, administrador, representante legal) de uma pessoa no QSA do banco, pela
    mesma identidade dos grupos: o nome inteiro com os seis dígitos do meio do CPF (``chave_pessoa``), ou o
    CNPJ básico de pessoa jurídica. Devolve vazio quando não há os seis dígitos: o nome sozinho não identifica.
    Para muitas consultas, monte o índice uma vez com ``indice_de_pessoas`` e passe ``indice``."""
    ch = chave_pessoa(nome, doc)
    if ch is None:
        return []
    if indice is None:
        con = banco if isinstance(banco, sqlite3.Connection) else _partes.conectar_leitura(
            Path(banco) if banco else RAIZ / "dados" / "onisciente" / "historico.db")
        try:
            membros, _ = ler_empresas(con)
            indice = indice_de_pessoas(ler_pessoas(con), membros)
        finally:
            if not isinstance(banco, sqlite3.Connection):
                con.close()
    return list(indice.get(ch, []))


def cmd(args) -> int:
    """``python -m onisciente grupos``: os grupos e os indícios de parentesco, sem rede."""
    banco = Path(args.banco) if getattr(args, "banco", None) else RAIZ / "dados" / "onisciente" / "historico.db"
    if not banco.exists():
        print("Banco histórico não encontrado; rode `python -m onisciente historico`.")
        return 1
    if getattr(args, "pessoa", None):
        nome, doc = args.pessoa
        if chave_pessoa(nome, doc) is None:
            print("Sem os seis dígitos do meio do CPF o nome sozinho não identifica a pessoa.")
            return 1
        papeis = papeis_da_pessoa(nome, doc, banco)
        for x in papeis:
            print(f"  {x['cnpj']} {x['razao'][:60]}: {x['papel']} ({x['qualificacao']})"
                  + (f", representa {x['representa']}" if x["representa"] else "") + f" hash {x['hash'][:16]}")
        if not papeis:
            print("Nenhuma empresa com essa pessoa no quadro do banco.")
        return 0
    res = conferir(banco)
    cob = res.cobertura
    print(f"{cob['empresas']} empresas ({cob['cnpjs']} CNPJs), {cob['pessoas']} pessoas no quadro; "
          f"{cob['grupos']} grupos com {cob['empresas_em_grupos']} empresas.")
    for g in res.grupos[:10]:
        print(f"  {g.id} {g.nome[:60]}: {len(g.membros)} empresas, pago {moeda(g.total('pago'))}, "
              f"contratado {moeda(g.total('contratado'))}")
    print("Indícios de parentesco:", res.por_faixa(), "| possível laranja:", res.laranjas_por_faixa())
    if getattr(args, "json", None):
        Path(args.json).write_text(json.dumps(como_dict(res), ensure_ascii=False, indent=1), encoding="utf-8")
        print("->", args.json)
    return 0


def resumo_hash(linhas: list[Linha]) -> str:
    """A raiz de Merkle dos hashes de várias linhas (a soma de um total), como o rastreio calcula."""
    hs = sorted({x.hash for x in linhas if x.hash})
    return rastreio.raiz_de(hs) if hs else ""


def _sha(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()
