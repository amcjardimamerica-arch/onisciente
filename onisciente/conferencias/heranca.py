"""As trilhas do Rato e do Mato ligadas às fichas do Onisciente.

* **Rato (vínculos).** O Cadê o Queijo cruza o quadro de sócios das beneficiárias com os servidores
  e grava os alertas em ``referencias/vinculos/alertas.json`` (homonímia, sobrenome raro
  compartilhado, mesma pessoa em várias beneficiárias). Cada alerta vira ficha da família VIN,
  sempre marcada como coincidência de nome: nome igual não prova que é a mesma pessoa. O
  cruzamento novo com a Receita Federal é da conferência de empresas; aqui só se lê o que o Rato
  já gravou.
  O alerta A1 do Rato (homonímia entre sócio e servidor) e o cruzamento sócio e servidor da
  conferência de empresas (ficha EMP-SERV01) podem apontar a mesma pessoa: nesse caso fica um único
  alerta, o da conferência de empresas (que traz o contrato), citando as duas fontes
  (``unificar_socio_servidor``).
* **Mato (casos semelhantes).** Os precedentes de outros estados em
  ``referencias/transparencia/precedentes.json`` inspiram a providência e nunca fundamentam. Cada
  ficha sem caso semelhante recebe o precedente mais próximo pelo tema, com a fonte e o aviso de
  que precisa de confirmação na fonte oficial.
* **Rato no banco.** Desde 09/12/2026 o Rato também roda sobre o banco da coleta (``rato_do_banco``):
  o quadro de sócios da Receita (``cnpj_socios``) das empresas contratadas pelo Município (PNCP:
  contratos e itens com vencedor) cruzado com a folha por servidor de Goiânia (``folha_servidores``) e
  com os cadastros de sancionados (``sancoes`` e ``impedimentos``). Os três alertas são os do Cadê o
  Queijo (A1 mesmo nome, A2 sobrenome raro em comum, A3 mesma pessoa em várias empresas), com os
  nomes e documentos como as fontes os publicam. Coincidência de nome é alerta, nunca confirmação.
* **Gato (a régua).** A norma que cada ficha cita é procurada no corpus normativo do Cadê o Queijo
  (``corpus/federal``, ``corpus/municipal``): a lei está lá e o artigo citado está no texto publicado?
  A ficha leva a régua conferida (lei, artigo e a impressão digital do texto); norma que o corpus não
  tem vira nota do panorama, porque a régua dela não pôde ser conferida (``aplicar_gato``).
* **Fogo (o julgamento dominical).** O julgamento de domingo (``relatorios/avaliacao_dominical``) que
  consolida a competência, ou o último dela, é lido: cada ficha que ele cita leva a data e a situação
  do julgamento (julgado pelo modelo ou pendente, só com o dossiê determinístico) (``aplicar_fogo``).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from ..nucleo.indicios import Familia, Ficha, emitir
from ..nucleo.provas import Nivel
from .banco import Base, Parte

TIPOS_RATO = {
    "A1_HOMONIMIA_SOCIO_SERVIDOR": ("Sócio ou administrador com o mesmo nome de servidor", "alta"),
    "A2_PARENTESCO_POSSIVEL": ("Sobrenome raro em comum entre sócio e servidor", "media"),
    "A3_SOCIO_MULTIEMPRESA": ("A mesma pessoa no quadro de sócios de várias beneficiárias", "media"),
}
# Como deveria ser, a norma e a providência de cada alerta do Rato.
REGUA_RATO = {
    "A1_HOMONIMIA_SOCIO_SERVIDOR": (
        "Servidor não contrata nem recebe por meio de empresa da qual é sócio ou administrador, "
        "e o parentesco com quem decide a contratação é declarado e afastado.",
        "Lei Orgânica, art. 29; Lei 14.133/2021, art. 14, IV; Lei 8.429/1992, art. 11",
        "Pedir o quadro funcional com CPF parcial e conferir no quadro de sócios da Receita; "
        "nome igual não prova que é a mesma pessoa."),
    "A2_PARENTESCO_POSSIVEL": (
        "Quem decide a contratação não tem parente no quadro da contratada, e o parentesco é declarado e "
        "afastado da decisão.",
        "Constituição, art. 37; Lei 14.133/2021, art. 14, IV; Lei 8.429/1992, art. 11",
        "Pedir a declaração de parentesco do servidor e o processo da compra; sobrenome em comum não prova "
        "parentesco."),
    "A3_SOCIO_MULTIEMPRESA": (
        "Empresas que contratam com o Município são independentes entre si, e a mesma pessoa por trás de "
        "várias delas é conhecida e conferida na habilitação.",
        "Lei 14.133/2021, art. 14, § 1º; Lei 12.846/2013, art. 5º",
        "Pedir os contratos sociais e as declarações de beneficiário final das empresas e somar o que cada "
        "uma recebeu; o mesmo nome em empresas diferentes pede a conferência do CPF."),
}

# Tema da ficha (palavras do título, da norma e da família) -> palavras do título do precedente.
TEMAS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("DIARIA", "PASSAGE"), ("DIARIA",)),
    (("ADITIVO", "CONTRAT", "LICITA", "DISPENSA", "FRACION", "ALUGUEL", "LOCACAO", "PRC"), ("LICITA", "CONTRAT")),
    (("EMENDA",), ("EMENDA",)),
    (("CONCURSO", "FOLHA", "SERVIDOR", "PES", "APOSENTA", "PREVIDENC"), ("CONCURSO", "NOMEA", "SELETIVO")),
    (("VIN", "SOCIO", "PARENT", "NEPOT"), ("NEPOTISMO",)),
    (("OBRA", "INVESTIMENTO"), ("OBRA",)),
    (("PUBLICA", "TRANSPAR", "PORTAL", "OFICIO", "PRAZO", "CTA", "AUSENC"), ("TRANSPAR", "PORTAL")),
    (("CONSELHO", "CONTROLE SOCIAL"), ("CONSELHO",)),
)
FONTES_PREFERIDAS = ("TRIBUNAL", "TCE", "TCM", "MINIST", "MP", "JUSTI")


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").upper()


def _json(caminho: Path) -> dict:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _alertas_do_arquivo(raiz: Path) -> list[dict]:
    return list(_json(raiz / "referencias" / "vinculos" / "alertas.json").get("alertas") or [])


def fichas_do_rato(raiz: Path, alertas: list[dict] | None = None, base: Base | None = None) -> list[Ficha]:
    """Cada alerta do Rato vira uma ficha VIN, sempre por coincidência de nome.

    Sem ``alertas``, lê o arquivo do Cadê o Queijo (``referencias/vinculos/alertas.json``). O alerta que
    traz o próprio código (os do banco, ``rato_do_banco``) fica com ele, que não muda de um mês para o
    outro; os do arquivo são numerados na ordem. Com a ``base``, a ficha leva os originais das leituras
    em que o alerta se apoia (o quadro de sócios de cada empresa e a página da folha de cada servidor).
    """
    if alertas is None:
        alertas = _alertas_do_arquivo(raiz)
    saida = []
    for n, a in enumerate(alertas, 1):
        titulo, gravidade = TIPOS_RATO.get(a.get("tipo", ""), ("Possível vínculo entre beneficiária e servidor", "media"))
        gravidade = a.get("gravidade") or gravidade
        quem = a.get("socio") or a.get("nome") or a.get("pessoa") or ""
        empresa = a.get("empresa") or a.get("razao_social") or ", ".join(a.get("empresas") or [])
        como_esta = (a.get("descricao") or a.get("detalhe")
                     or f"{titulo}: {quem}{' em ' + empresa if empresa else ''}").strip()
        como_deveria, norma, providencia = REGUA_RATO.get(a.get("tipo", ""), REGUA_RATO["A1_HOMONIMIA_SOCIO_SERVIDOR"])
        saida.append(emitir(
            codigo=a.get("codigo") or f"VIN-RATO-{n:03d}", familia=Familia.VIN, titulo=titulo, gravidade=gravidade,
            como_deveria=como_deveria, norma=norma,
            como_esta=como_esta[:1].upper() + como_esta[1:] + ("" if como_esta.endswith(".") else "."),
            niveis=[Nivel.D] if _do_arquivo(a) else [Nivel.C], por_coincidencia_de_nome=True,
            providencia=a.get("providencia_onisciente") or providencia,
            custodia=_originais_do_alerta(a, base),
            observacao="Indício por coincidência de nome, não acusação."))
    return saida


def _do_arquivo(a: dict) -> bool:
    """O alerta veio do arquivo do Cadê o Queijo (sem código próprio), não do banco."""
    return bool(a.get("_do_arquivo")) or not a.get("codigo")


def _originais_do_alerta(a: dict, base: Base | None) -> list:
    if base is None:
        return []
    vistos: dict[tuple, object] = {}
    for cnpj in (a.get("fontes") or {}).get("cnpj") or []:
        o = base.coleta("cnpj", cnpj)
        if o is not None:
            vistos.setdefault(("cnpj", cnpj), o)
    for orgao, comp in (a.get("fontes") or {}).get("folha") or []:
        o = base.coleta("folha_goiania", f"{orgao}:{comp}")
        if o is not None:
            vistos.setdefault(("folha", orgao, comp), o)
    return list(vistos.values())


RATO = "alerta A1 do Rato (referencias/vinculos/alertas.json)"
RATO_BANCO = "alerta A1 do Rato (quadro de sócios da Receita cruzado com a folha por servidor, no banco)"
EMPRESAS = "cruzamento sócio e servidor da conferência de empresas contratadas"


def _nome(texto) -> str:
    return re.sub(r"\s+", " ", _sem_acento(str(texto or ""))).strip()


def unificar_socio_servidor(fichas: list[Ficha], raiz: Path, alertas: list[dict] | None = None) -> list[Ficha]:
    """Um único alerta quando o Rato (A1) e o cruzamento sócio e servidor apontam a mesma pessoa.

    A ficha da conferência de empresas (EMP-SERV01) fica, porque traz o contrato, e passa a citar as duas
    fontes; a ficha VIN-RATO do mesmo alerta sai. A mesma pessoa é o mesmo nome (sem acento e sem
    espaços repetidos) no início da descrição e, quando o Rato diz a empresa, a mesma empresa na
    descrição. Alerta que só uma das fontes tem fica como está. Sem ``alertas``, os do arquivo do Rato.
    """
    if alertas is None:
        alertas = _alertas_do_arquivo(raiz)
    servidores = [i for i, f in enumerate(fichas) if f.codigo.startswith("EMP-SERV01-")]
    if not alertas or not servidores:
        return fichas
    nomes = {i: _nome(fichas[i].como_esta) for i in servidores}     # uma vez só: com a folha são milhares
    sai: set[str] = set()
    citacoes: dict[int, list[tuple[str, str]]] = {}
    for n, a in enumerate(alertas, 1):
        if a.get("tipo") != "A1_HOMONIMIA_SOCIO_SERVIDOR":
            continue
        quem = _nome(a.get("socio") or a.get("nome") or a.get("pessoa"))
        empresa = _nome(a.get("empresa") or a.get("razao_social"))
        if not quem:
            continue
        iguais = [i for i in servidores if nomes[i].startswith(quem + " (")
                  and (not empresa or empresa in nomes[i])]
        if iguais:
            codigo = a.get("codigo") or f"VIN-RATO-{n:03d}"
            sai.add(codigo)
            for i in iguais:
                citacoes.setdefault(i, []).append((codigo, RATO if _do_arquivo(a) else RATO_BANCO))
    saida = []
    for i, f in enumerate(fichas):
        if f.codigo in sai:
            continue
        if i in citacoes:
            fontes = sorted({fonte for _c, fonte in citacoes[i]})
            f = replace(f, como_esta=f"{f.como_esta} Fontes: {EMPRESAS} e {' e '.join(fontes)}, que aponta a mesma "
                                    f"pessoa ({', '.join(c for c, _f in citacoes[i])}); é um único alerta, não dois.")
        saida.append(f)
    return saida


# --- O Rato no banco da coleta ------------------------------------------------------------------------

PARTICULAS = {"DA", "DE", "DO", "DAS", "DOS", "E", "D"}
SUFIXOS = {"FILHO", "FILHA", "JUNIOR", "JR", "NETO", "NETA", "SOBRINHO", "SOBRINHA", "SEGUNDO", "TERCEIRO"}
# Os sobrenomes mais comuns do país (lista do Cadê o Queijo, cadeoqueijo/cruza_vinculos.py): nunca são raros.
COMUNS = {"SILVA", "SANTOS", "OLIVEIRA", "SOUZA", "SOUSA", "LIMA", "PEREIRA", "FERREIRA", "COSTA", "RODRIGUES",
          "ALMEIDA", "NASCIMENTO", "ALVES", "CARVALHO", "GOMES", "MARTINS", "ARAUJO", "RIBEIRO", "BARBOSA",
          "MOREIRA", "SANTANA", "JESUS", "ROCHA", "DIAS", "CAMPOS", "CARDOSO", "TEIXEIRA", "CORREIA", "VIEIRA",
          "MENDES", "FREITAS", "RAMOS"}
# Sobrenome raro: o de família (o último, sem Filho, Júnior, Neto) de no máximo tantas pessoas na folha inteira.
RARO_NA_FOLHA = 2


def chave_de_nome(texto) -> str:
    """O nome para comparar: sem acento, só letras, maiúsculas e espaços simples (a fonte não muda)."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z ]", " ", t).split())


def sobrenome_de_familia(chave: str) -> str:
    """O último sobrenome, sem Filho, Júnior, Neto e afins (o que passa de pai e mãe para filho)."""
    partes = chave.split()[1:]
    while partes and (partes[-1] in SUFIXOS or partes[-1] in PARTICULAS):
        partes.pop()
    return partes[-1] if partes else ""


def _tem(con, tabela: str) -> bool:
    from .. import partes as _partes
    try:
        return _partes.tem_tabela(con, tabela)
    except sqlite3.Error:
        return False


def _moeda(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _data_br(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if len(iso or "") >= 10 else (iso or "")


@dataclass
class _Empresa:
    basico: str
    cnpjs: set
    razao: str
    primeira: str          # data do primeiro contrato ou resultado de item (AAAA-MM-DD)
    contratos: int
    itens: int
    valor_contratos: float
    valor_itens: float

    @property
    def valor(self) -> float:
        """O que a empresa contratou: os contratos; sem contrato publicado, os itens ganhos."""
        return self.valor_contratos if self.contratos else self.valor_itens


def _empresas_contratadas(con, ate: str) -> dict[str, _Empresa]:
    """As empresas que contrataram com o Município até ``ate`` (PNCP: contratos e itens com vencedor), pela raiz
    do CNPJ (a matriz e as filiais são a mesma empresa)."""
    por: dict[str, _Empresa] = {}

    def somar(ni, nome, data, valor, contrato):
        ni = re.sub(r"\D", "", str(ni or ""))
        if len(ni) != 14 or not data or data[:10] > ate:
            return
        e = por.get(ni[:8])
        if e is None:
            e = por[ni[:8]] = _Empresa(ni[:8], set(), nome or "", data[:10], 0, 0, 0.0, 0.0)
        e.cnpjs.add(ni)
        e.primeira = min(e.primeira, data[:10])
        e.razao = e.razao or nome or ""
        if contrato:
            e.contratos += 1
            e.valor_contratos += float(valor or 0)
        else:
            e.itens += 1
            e.valor_itens += float(valor or 0)

    if _tem(con, "contratos_pncp"):
        for ni, nome, data, mes, valor in con.execute(
                "SELECT fornecedor_ni, fornecedor, data_assinatura, mes, valor_global FROM contratos_pncp"):
            somar(ni, nome, data or (f"{mes}-01" if mes else ""), valor, True)
    if _tem(con, "pncp_itens"):
        for ni, nome, data, valor in con.execute(
                "SELECT fornecedor_ni, fornecedor, data_resultado, total_resultado FROM pncp_itens "
                "WHERE fornecedor_ni IS NOT NULL AND fornecedor_ni <> ''"):
            somar(ni, nome, (data or "")[:10], valor, False)
    return por


def _servidores_da_folha(con, mes_limite: str) -> dict[str, list[dict]]:
    """A folha por servidor até ``mes_limite``, por nome (chave de comparação): uma linha por matrícula e órgão,
    com o cargo, a lotação e o vínculo do último mês em que a pessoa aparece. Os conselheiros pagos por jeton
    ficam de fora (não são servidores). A folha não publica CPF: o cruzamento é só pelo nome."""
    por: dict[str, list[dict]] = defaultdict(list)
    if not _tem(con, "folha_servidores"):
        return por
    for nome, matricula, orgao, ultimo, cargo, lotacao, vinculo, admissao in con.execute(
            "SELECT nome, matricula, orgao_id, max(competencia), cargo, lotacao, tipo_admissao, admissao "
            "FROM folha_servidores WHERE coalesce(tipo_admissao, '') <> 'JETON' AND coalesce(nome, '') <> '' "
            "AND competencia <= ? GROUP BY nome, matricula, orgao_id", (mes_limite,)):
        chave = chave_de_nome(nome)
        if chave:
            por[chave].append({"nome": nome, "matricula": matricula, "orgao": orgao, "ultimo": ultimo,
                               "cargo": cargo or "", "lotacao": lotacao or "", "vinculo": vinculo or "",
                               "admissao": admissao or ""})
    return por


def _servidor_txt(s: dict) -> str:
    partes = [p for p in (s["cargo"], s["lotacao"], s["vinculo"]) if p]
    return (f"{s['nome']} (matrícula {s['matricula']}{', ' + ', '.join(partes) if partes else ''}; "
            f"na folha até {s['ultimo']})")


def _empresa_txt(e: _Empresa) -> str:
    cnpj = sorted(e.cnpjs)[0]
    feitos = []
    if e.contratos:
        feitos.append(f"{e.contratos} contrato{'s' if e.contratos != 1 else ''} ({_moeda(e.valor_contratos)})")
    if e.itens:
        feitos.append(f"{e.itens} ite{'ns' if e.itens != 1 else 'm'} ganho{'s' if e.itens != 1 else ''} em compras "
                      f"({_moeda(e.valor_itens)})")
    return (f"{e.razao or 'razão social não informada'} (CNPJ {cnpj}; {' e '.join(feitos)} com o Município desde "
            f"{_data_br(e.primeira)})")


def rato_do_banco(con: sqlite3.Connection, ate: date | None = None) -> tuple[list[dict], dict] | None:
    """Os alertas do Rato a partir do banco da coleta, até ``ate``; ``None`` sem quadro de sócios ou contratos.

    * A1: sócio pessoa física de empresa contratada com o mesmo nome de servidor que estava na folha depois do
      primeiro contrato da empresa (quem saiu da folha antes dele fica de fora, como no Cadê o Queijo);
    * A2: sócio e servidor (nas mesmas condições) com o mesmo sobrenome de família, raro na folha inteira (de no
      máximo ``RARO_NA_FOLHA`` pessoas) e fora da lista dos mais comuns do país;
    * A3: a mesma pessoa (mesmo nome e os mesmos dígitos do CPF que a Receita publica) no quadro de sócios de
      duas ou mais empresas contratadas; mais grave quando uma delas está no CEIS, no CNEP ou no CEPIM.

    Os nomes e documentos vão como as fontes os publicam. Cada alerta diz em que leituras se apoia (o quadro de
    sócios de cada empresa e a página da folha de cada servidor), para a ficha levar os originais.
    """
    if not (_tem(con, "cnpj_socios") and (_tem(con, "contratos_pncp") or _tem(con, "pncp_itens"))):
        return None
    limite = (ate or date.today()).isoformat()
    empresas = _empresas_contratadas(con, limite)
    socios: dict[str, dict[tuple, dict]] = defaultdict(dict)       # raiz do CNPJ -> pessoa -> linha
    for cnpj, nome, doc, ident, qualif, entrada in con.execute(
            "SELECT cnpj, nome, cpf_cnpj, identificador, qualificacao, data_entrada FROM cnpj_socios"):
        cnpj = re.sub(r"\D", "", str(cnpj or ""))
        if cnpj[:8] not in empresas or "FISICA" not in _sem_acento(ident or "") or not nome:
            continue
        chave = chave_de_nome(nome)
        if chave:
            socios[cnpj[:8]].setdefault((chave, doc or ""), {"nome": nome, "doc": doc or "", "qualificacao": qualif or "",
                                                              "entrada": entrada or "", "cnpj": cnpj})
    servidores = _servidores_da_folha(con, limite[:7])
    familia: dict[str, set[str]] = defaultdict(set)
    for chave in servidores:
        s = sobrenome_de_familia(chave)
        if s:
            familia[s].add(chave)

    def na_folha_depois(lista: list[dict], e: _Empresa) -> list[dict]:
        return [s for s in lista if (s["ultimo"] or "") >= e.primeira[:7]]

    alertas: list[dict] = []
    pessoas: dict[tuple, list[tuple[str, dict]]] = defaultdict(list)
    for basico in sorted(socios):
        e = empresas[basico]
        for (chave, doc), s in sorted(socios[basico].items()):
            pessoas[(chave, doc)].append((basico, s))
            iguais = na_folha_depois(servidores.get(chave, []), e)
            fontes_cnpj = [s["cnpj"]]
            if iguais:
                alertas.append({
                    "tipo": "A1_HOMONIMIA_SOCIO_SERVIDOR", "codigo": f"VIN-RATO-A1-{basico}-{chave}"[:120],
                    "cnpj": s["cnpj"], "empresa": e.razao, "socio": s["nome"], "documento": s["doc"],
                    "qualificacao": s["qualificacao"], "servidor": iguais[0]["nome"],
                    "descricao": (f"{s['nome']} ({s['qualificacao'] or 'sócio'}, CPF {s['doc'] or 'não publicado'} "
                                  f"no quadro de sócios da Receita) da contratada {_empresa_txt(e)} tem o mesmo nome "
                                  f"de servidor do Município na folha por servidor: "
                                  + "; ".join(_servidor_txt(x) for x in iguais[:3])
                                  + (f" e mais {len(iguais) - 3}" if len(iguais) > 3 else "")
                                  + ". A folha não publica CPF: nome igual não prova que é a mesma pessoa"),
                    "fontes": {"cnpj": fontes_cnpj, "folha": sorted({(x["orgao"], x["ultimo"]) for x in iguais[:3]})}})
                continue
            sob = sobrenome_de_familia(chave)
            if not sob or sob in COMUNS or len(sob) < 3 or not (0 < len(familia.get(sob, ())) <= RARO_NA_FOLHA):
                continue
            parentes = [x for k in sorted(familia[sob]) for x in na_folha_depois(servidores[k], e)]
            if not parentes:
                continue
            alertas.append({
                "tipo": "A2_PARENTESCO_POSSIVEL", "codigo": f"VIN-RATO-A2-{basico}-{chave}"[:120],
                "cnpj": s["cnpj"], "empresa": e.razao, "socio": s["nome"], "documento": s["doc"],
                "servidor": parentes[0]["nome"], "sobrenomes_em_comum": [sob.title()],
                "descricao": (f"{s['nome']} ({s['qualificacao'] or 'sócio'} da contratada {_empresa_txt(e)}) tem o "
                              f"sobrenome de família {sob}, que na folha inteira do Município só aparece em "
                              f"{len(familia[sob])} pessoa{'s' if len(familia[sob]) != 1 else ''}: "
                              + "; ".join(_servidor_txt(x) for x in parentes[:3])
                              + ". Sobrenome em comum não prova parentesco"),
                "fontes": {"cnpj": fontes_cnpj, "folha": sorted({(x["orgao"], x["ultimo"]) for x in parentes[:3]})}})

    sancionadas = _sancionadas(con, {c for e in empresas.values() for c in e.cnpjs})
    for (chave, doc), onde in sorted(pessoas.items()):
        raizes = sorted({b for b, _s in onde})
        if len(raizes) < 2:
            continue
        nome = onde[0][1]["nome"]
        com_sancao = [(b, sancionadas[c]) for b in raizes for c in sorted(empresas[b].cnpjs) if c in sancionadas]
        texto = (f"{nome} (CPF {doc or 'não publicado'} no quadro de sócios da Receita) está no quadro de sócios de "
                 f"{len(raizes)} empresas que contrataram com o Município: "
                 + "; ".join(_empresa_txt(empresas[b]) for b in raizes)
                 + f". Somados os contratos (ou, sem contrato, os itens ganhos), "
                   f"{_moeda(sum(empresas[b].valor for b in raizes))}")
        if com_sancao:
            texto += ". " + "; ".join(f"{empresas[b].razao} consta no {s}" for b, s in com_sancao)
        alertas.append({
            "tipo": "A3_SOCIO_MULTIEMPRESA", "codigo": f"VIN-RATO-A3-{chave}-{re.sub(r'[^0-9]', '', doc)}"[:120],
            "socio": nome, "documento": doc, "empresas": [empresas[b].razao for b in raizes],
            "cnpjs": [s["cnpj"] for _b, s in onde], "gravidade": "alta" if com_sancao else "media",
            "descricao": texto + ". Mesmo nome e mesmos dígitos do CPF em empresas diferentes pedem a conferência "
                                 "do CPF inteiro no contrato social",
            "fontes": {"cnpj": sorted({s["cnpj"] for _b, s in onde}), "folha": []}})
    resumo = {"empresas": len(empresas), "empresas_com_socios": len(socios),
              "socios": sum(len(v) for v in socios.values()), "servidores": len(servidores),
              "por_tipo": {t: sum(1 for a in alertas if a["tipo"] == t) for t in TIPOS_RATO}}
    return alertas, resumo


def _sancionadas(con, cnpjs: set[str]) -> dict[str, str]:
    """CNPJ -> cadastro (CEIS, CNEP, CEPIM...) das contratadas que estão nos cadastros de sancionados."""
    saida: dict[str, str] = {}
    for tabela in ("sancoes", "impedimentos"):
        if not _tem(con, tabela):
            continue
        for doc, cadastro in con.execute(f"SELECT cnpj_cpf, cadastro FROM {tabela}"):
            d = re.sub(r"\D", "", str(doc or ""))
            if d in cnpjs:
                atual = saida.get(d)
                saida[d] = cadastro if not atual or cadastro in atual else f"{atual} e no {cadastro}"
    return saida


def precedentes(raiz: Path) -> list[dict]:
    itens = _json(raiz / "referencias" / "transparencia" / "precedentes.json").get("itens") or []
    return [i for i in itens if i.get("titulo")]


def caso_semelhante(ficha: Ficha, itens: list[dict]) -> str:
    """O precedente do Mato mais próximo pelo tema, ou vazio. Inspira, não fundamenta."""
    tema = _sem_acento(f"{ficha.titulo} {ficha.norma} {ficha.familia.value} {ficha.codigo}")
    for chaves, procura in TEMAS:
        if not any(re.search(rf"\b{c}", tema) for c in chaves):
            continue
        candidatos = [i for i in itens if any(p in _sem_acento(i["titulo"]) for p in procura)]
        if not candidatos:
            continue
        candidatos.sort(key=lambda i: (not any(p in _sem_acento(i.get("fonte", "")) for p in FONTES_PREFERIDAS),
                                       itens.index(i)))
        i = candidatos[0]
        titulo = re.sub(r"\s+-\s+[^-]+$", "", i["titulo"]).strip()
        return (f"{titulo} ({i.get('fonte') or 'fonte não identificada'}). Precedente de outro lugar: inspira a "
                "providência, não fundamenta, e precisa de confirmação na fonte oficial.")
    return ""


# --- O Gato: a régua de cada ficha no corpus normativo ----------------------------------------------

@dataclass
class Norma:
    chave: tuple            # ("LEI", numero, ano), ("LC", numero, ano) ou ("CF",)
    rotulo: str             # como a ficha cita: "Lei 14.133/2021"
    arquivo: str            # o texto no corpus, relativo à raiz
    sha256: str             # impressão digital do texto do corpus
    url: str = ""           # onde a norma é publicada (planalto.gov.br, Sileg)
    texto: str = ""

    def tem_artigo(self, n: int) -> bool:
        return bool(re.search(rf"(?m)^\s*Art\.\s*{n}(?!\d)", self.texto))


_ARQ = re.compile(r"^(lei|lc)_(\d+)_(\d{4})")


def _urls_do_gato(raiz: Path) -> dict[str, str]:
    """Os endereços oficiais das normas do corpus: a lista de fontes da atualização mensal do Cadê o Queijo
    (cadeoqueijo/atualiza_corpus.py, lida como texto, sem executar) e o manifesto do corpus."""
    urls: dict[str, str] = {}
    try:
        fonte = (raiz / "cadeoqueijo" / "atualiza_corpus.py").read_text(encoding="utf-8")
    except FileNotFoundError:
        fonte = ""
    base = dict(re.findall(r'^([A-Z])\s*=\s*"([^"]+)"', fonte, re.M))
    for rel, var, resto in re.findall(r'"([a-z]+/[a-z0-9_]+)\.html"\s*:\s*([A-Z])\+"([^"]+)"', fonte):
        if var in base:
            urls[Path(rel).name] = base[var] + resto
    for item in _json(raiz / "corpus" / "manifesto.json").get("indice") or []:
        m = re.match(r"^(l|lc)(\d+)_(\d{4})$", item.get("id", ""))
        if m and item.get("url"):
            urls[f"{'lc' if m[1] == 'lc' else 'lei'}_{m[2]}_{m[3]}"] = item["url"]
    return urls


def corpus_do_gato(raiz: Path) -> dict[tuple, Norma]:
    """As normas do corpus normativo (a régua do Gato), pela chave da citação."""
    urls = _urls_do_gato(raiz)
    saida: dict[tuple, Norma] = {}
    pastas = [raiz / "corpus" / "federal", raiz / "corpus" / "municipal", raiz / "corpus" / "controle_externo",
              raiz / "corpus_txt" / "controle_externo"]
    for pasta in pastas:
        for arq in sorted(pasta.glob("*.txt")) if pasta.is_dir() else []:
            nome = arq.stem
            m = _ARQ.match(nome)
            if nome.startswith("constituicao_federal"):
                chave, rotulo = ("CF",), "Constituição"
            elif m:
                tipo, numero, ano = m[1].upper(), int(m[2]), int(m[3])
                chave = (tipo, numero, ano)
                rotulo = f"{'Lei Complementar' if tipo == 'LC' else 'Lei'} {numero:,}/{ano}".replace(",", ".")
            elif re.search(r"_(\d{4,5})_(\d{4})$", nome):
                numero, ano = re.search(r"_(\d{4,5})_(\d{4})$", nome).groups()
                chave, rotulo = ("LEI", int(numero), int(ano)), f"Lei {int(numero):,}/{ano}".replace(",", ".")
            else:
                continue
            bruto = arq.read_bytes()
            url = urls.get(nome) or next((u for k, u in urls.items() if nome.startswith(k)), "")
            saida.setdefault(chave, Norma(chave, rotulo, str(arq.relative_to(raiz)), hashlib.sha256(bruto).hexdigest(),
                                          url, bruto.decode("utf-8", "replace")))
    return saida


_LEI = re.compile(r"\b(Lei Complementar|LC|Lei)\s+(?:(?:municipal|federal|estadual)\s+)?(?:n[º°o.]*\s*)?"
                  r"(\d{1,2}(?:\.\d{3})+|\d{1,5})\s*/\s*(\d{4}|\d{2})\b", re.I)
_CF = re.compile(r"\b(Constitui[çc][ãa]o(?: Federal| da República)?|CF)\b")


def citacoes(norma: str) -> list[tuple[tuple, str, list[int]]]:
    """As normas que a ficha cita, uma por trecho entre ponto e vírgula: (chave, rótulo citado, artigos)."""
    saida = []
    for trecho in re.split(r";", norma or ""):
        m = _LEI.search(trecho)
        if m:
            tipo = "LC" if m[1].upper() in ("LC", "LEI COMPLEMENTAR") else "LEI"
            ano = int(m[3]) if len(m[3]) == 4 else (2000 + int(m[3]) if int(m[3]) < 50 else 1900 + int(m[3]))
            chave, rotulo = (tipo, int(m[2].replace(".", "")), ano), m.group(0).strip()
        elif _CF.search(trecho):
            chave, rotulo = ("CF",), _CF.search(trecho).group(0)
        else:
            nome = trecho.split(",")[0].strip()
            if nome:
                saida.append(((), nome, []))
            continue
        artigos: list[int] = []
        a = re.search(r"\barts?\.", trecho[m.end() if m else 0:])
        if a:
            resto = trecho[(m.end() if m else 0) + a.end():]
            resto = re.sub(r"§+\s*(?:\d+[º°o]?|único)|\b(?:inciso|incisos|alínea|alíneas)\b[^,]*", " ", resto)
            artigos = list(dict.fromkeys(int(x) for x in re.findall(r"(?<![\d./])(\d{1,4})(?![\d/])", resto)))
        saida.append((chave, rotulo, artigos))
    return saida


@dataclass
class ReguaDoGato:
    conferidas: int = 0             # fichas com toda norma citada achada no corpus (e os artigos no texto)
    em_parte: int = 0               # fichas com parte das normas fora do corpus
    fora: dict | None = None        # norma citada fora do corpus -> quantas fichas
    sem_artigo: dict | None = None  # "Lei x, art. n" que o texto do corpus não tem -> quantas fichas

    def nota(self) -> str:
        fora = sorted((self.fora or {}).items(), key=lambda kv: (-kv[1], kv[0]))
        s = (f"Trilha do Gato (a régua): {self.conferidas} ficha{'s' if self.conferidas != 1 else ''} com a norma "
             f"citada conferida no texto do corpus normativo")
        if self.em_parte:
            s += f", {self.em_parte} com parte das normas fora do corpus"
        if fora:
            s += ("; normas citadas que o corpus não tem (a régua delas não foi conferida no texto): "
                  + ", ".join(f"{n} ({q})" for n, q in fora[:8]) + (" e outras" if len(fora) > 8 else ""))
        if self.sem_artigo:
            s += ("; artigo citado que o texto do corpus não tem: "
                  + ", ".join(sorted(self.sem_artigo)[:8]))
        return s + "."


MARCA_GATO = "Régua conferida no corpus normativo (trilha do Gato):"
MARCA_FOGO = "Julgamento dominical (trilha do Fogo):"


def _juntar_obs(atual: str, novo: str) -> str:
    atual = (atual or "").strip()
    if not atual:
        return novo
    return atual + ("" if atual.endswith(".") else ".") + " " + novo


def aplicar_gato(fichas: list[Ficha], corpus: dict[tuple, Norma]) -> ReguaDoGato:
    """Confere a norma de cada ficha no corpus e anota a régua na ficha (observação). Idempotente."""
    r = ReguaDoGato(fora={}, sem_artigo={})
    if not corpus:
        return r
    memo: dict[str, tuple[list[str], list[str], list[str]]] = {}
    for f in fichas:
        if f.norma not in memo:
            achadas, fora, sem = [], [], []
            for chave, rotulo, artigos in citacoes(f.norma):
                n = corpus.get(chave) if chave else None
                if n is None:
                    fora.append(rotulo)
                    continue
                faltam = [a for a in artigos if not n.tem_artigo(a)]
                sem += [f"{n.rotulo}, art. {a}" for a in faltam]
                arts = [a for a in artigos if a not in faltam]
                achadas.append(f"{n.rotulo}{', art. ' + ', '.join(map(str, arts)) if arts else ''} "
                               f"(sha256 {n.sha256[:12]})")
            memo[f.norma] = (achadas, fora, sem)
        achadas, fora, sem = memo[f.norma]
        for nome in fora:
            r.fora[nome] = r.fora.get(nome, 0) + 1
        for x in sem:
            r.sem_artigo[x] = r.sem_artigo.get(x, 0) + 1
        if not achadas:
            continue
        if fora:
            r.em_parte += 1
        else:
            r.conferidas += 1
        if MARCA_GATO not in (f.observacao or ""):
            f.observacao = _juntar_obs(f.observacao, f"{MARCA_GATO} {'; '.join(achadas)}.")
    return r


# --- O Fogo: o julgamento dominical ligado às fichas ---------------------------------------------------

# A marca dos dossiês sem avaliação: a de hoje e a dos arquivos anteriores a 31/12/2026.
SEM_AVALIACAO = ("AVALIACAO_EXTERNA", "AVALIACAO_PENDENTE_DE_MODELO")


@dataclass
class Julgamento:
    dia: date
    consolida: str | None   # a competência consolidada naquele domingo, se houver
    julgado: bool           # o arquivo traz a avaliação (senão, só o dossiê; decisão A-01)
    arquivo: str
    sha256: str
    texto: str

    @property
    def situacao(self) -> str:
        return "com avaliação" if self.julgado else "dossiê pronto, avaliação feita fora do sistema"


def julgamentos(raiz: Path) -> list[Julgamento]:
    saida = []
    pasta = raiz / "relatorios" / "avaliacao_dominical"
    for arq in sorted(pasta.glob("*.md")) if pasta.is_dir() else []:
        try:
            dia = date.fromisoformat(arq.stem)
        except ValueError:
            continue
        bruto = arq.read_bytes()
        texto = bruto.decode("utf-8", "replace")
        m = re.search(r"Competência consolidada neste domingo:\s*(\d{4}-\d{2})", texto)
        saida.append(Julgamento(dia, m[1] if m else None, not any(m in texto for m in SEM_AVALIACAO),
                                str(arq.relative_to(raiz)), hashlib.sha256(bruto).hexdigest(), texto))
    return saida


def julgamento_da_competencia(raiz: Path, competencia: str) -> Julgamento | None:
    """O julgamento que consolida a competência; sem ele, o último domingo dentro dela."""
    todos = julgamentos(raiz)
    consolida = [j for j in todos if j.consolida == competencia]
    if consolida:
        return consolida[-1]
    dentro = [j for j in todos if j.dia.isoformat()[:7] == competencia]
    return dentro[-1] if dentro else None


def aplicar_fogo(fichas: list[Ficha], j: Julgamento) -> int:
    """Anota nas fichas que o julgamento cita a data e a situação dele. Devolve quantas foram citadas."""
    citadas = 0
    for f in fichas:
        if not re.search(rf"(?<![A-Za-z0-9-]){re.escape(f.codigo)}(?![A-Za-z0-9-])", j.texto):
            continue
        citadas += 1
        if MARCA_FOGO not in (f.observacao or ""):
            f.observacao = _juntar_obs(f.observacao, f"{MARCA_FOGO} citada no de {_data_br(j.dia.isoformat())} "
                                                     f"({j.situacao}; {j.arquivo}, sha256 {j.sha256[:12]}).")
    return citadas


def nota_do_fogo(j: Julgamento | None, competencia: str, citadas: int) -> str:
    if j is None:
        return (f"Trilha do Fogo: nenhum julgamento dominical da competência {competencia} em "
                "relatorios/avaliacao_dominical.")
    papel = f"consolida a competência {competencia}" if j.consolida == competencia else "último domingo da competência"
    return (f"Trilha do Fogo: julgamento dominical de {_data_br(j.dia.isoformat())} ({papel}), {j.situacao}; "
            f"{citadas} ficha{'s' if citadas != 1 else ''} deste panorama citada{'s' if citadas != 1 else ''} nele.")


# --- A conferência ---------------------------------------------------------------------------------------

def _mesmo_alerta(a: dict) -> tuple:
    return (a.get("tipo"), _nome(a.get("socio") or a.get("nome") or a.get("pessoa")),
            _nome(a.get("empresa") or a.get("razao_social")))


def conferir(base: Base) -> Parte:
    """O Rato sobre o banco (quando há quadro de sócios e contratos) e o arquivo do Cadê o Queijo, sem repetir
    o mesmo alerta; os alertas vão junto na parte (``rato``), para a unificação com a conferência de empresas."""
    parte = Parte()
    do_banco = rato_do_banco(base.con, base.ate)
    alertas = list(do_banco[0]) if do_banco else []
    vistos = {_mesmo_alerta(a) for a in alertas}
    for n, a in enumerate(_alertas_do_arquivo(base.raiz), 1):
        if _mesmo_alerta(a) not in vistos:
            alertas.append({**a, "codigo": a.get("codigo") or f"VIN-RATO-{n:03d}", "_do_arquivo": True})
    parte.rato = alertas
    parte.fichas += fichas_do_rato(base.raiz, alertas, base)
    if do_banco:
        r = do_banco[1]
        t = r["por_tipo"]
        parte.notas.append(
            f"Trilha do Rato no banco: {r['socios']} sócios de {r['empresas_com_socios']} das {r['empresas']} empresas "
            f"contratadas cruzados com {r['servidores']} nomes da folha por servidor e com os cadastros de "
            f"sancionados: {t['A1_HOMONIMIA_SOCIO_SERVIDOR']} alerta(s) de mesmo nome (A1), "
            f"{t['A2_PARENTESCO_POSSIVEL']} de sobrenome raro em comum (A2) e {t['A3_SOCIO_MULTIEMPRESA']} da mesma "
            "pessoa em várias empresas (A3), todos por coincidência de nome.")
    elif parte.fichas:
        parte.notas.append(f"Trilha do Rato: {len(parte.fichas)} alerta(s) de vínculo por coincidência de nome.")
    return parte
