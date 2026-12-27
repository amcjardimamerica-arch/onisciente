"""O histórico de recursos públicos de cada organização da sociedade civil, por ano, esfera e tipo.

Pedido do titular de 27/12/2026: ver tudo o que cada entidade já recebeu, ano a ano, com M, E e F, quem enviou e o tipo
do recurso. Só usa o que o banco já tem; nenhuma consulta nova. Cada real entra uma vez:

* o que o Município pagou sai do empenho dele, de qualquer origem (a emenda estadual ou federal que passa pela Prefeitura
  fica com a esfera de quem mandou o dinheiro e o órgão de quem pagou);
* o que o Estado pagou direto sai dos dados abertos dele (só 2026);
* o que a União pagou direto sai do Portal da Transparência: a emenda, por quem recebeu; o resto, das transferências, sem a
  parte que já é emenda.

O ano do botão é o do pagamento; sem pagamento, o do recurso. Contrato de serviço (hospital credenciado, aluguel) entra
marcado com ``repasse`` falso e fora do total, porque é venda de serviço e não recurso recebido.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache

from .. import partes as _partes
from . import emendas as M
from . import emendas_origem as O

ESFERAS = {"municipal": "M", "estadual": "E", "federal": "F"}
TIPOS = {"emenda": "Emenda parlamentar", "fia": "FIA, fundo da criança e do adolescente", "idoso": "Fundo da pessoa idosa",
         "pnab": "Lei Aldir Blanc (PNAB)", "lpg": "Lei Paulo Gustavo", "cultura": "Fomento à cultura", "assistencia": "Assistência social",
         "educacao": "Educação, vagas em creche e escola", "esporte": "Fomento ao esporte", "evento": "Turismo e eventos", "saude": "Saúde",
         "pdde": "Dinheiro Direto na Escola (PDDE)", "pesquisa": "Pesquisa e inovação", "convenio": "Convênio", "parceria": "Fomento, colaboração ou subvenção",
         "programa": "Programa federal", "contrato": "Contrato de serviço"}
P_MUN = "https://www10.goiania.go.gov.br/transweb/Portal_Despesas.aspx"
P_TRANSF = "https://portaldatransparencia.gov.br/download-de-dados/transferencias"
P_EMENDA = "https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares"

_AUTOR = re.compile(r"(?:VEREA-?\s?DOR(?:A|ES|\(A\))?|\bVER\.?|(?:DO|DA) PARLAMENTAR|DEP(?:UTAD[OA]|\.)?(?: \(A\)|\(A\))?(?: ESTADUAL| FEDERAL)?|SENADOR(?:A)?)[:\s]+((?:[A-Z][A-Z.']+ ?){1,5})")
_FIM = re.compile(r"\b(?:DESTIN\w*|DEST|PARA|NA|NO|CONF\w*|VALOR|REFER\w*|JUNTO|QUE|SERVICO|TERMO|EM|SCC|SOLICIT\w*|MODALIDADE|OBJETO|POR|COM|AO|A|TOTAL|PROPOST\w*|NOTA|PELO|PELA|ITEM|EPI|EVENTO|PROJETO|NR|DESPESA|REALIZ\w*|CUSTEIO|AUTORIZ\w*|PARTIDO|MUNICIPIO|ATRAVES|SEI|PROCESSO|NUMERO|REF|EMENDAS?|VER|VEREADORA?|ASSOCIACAO|INSTITUTO|E|DE AUTORIA|IMPOSITIVA)\b.*")
_LEI = re.compile(r"(?:PROJETO DE )?LEI(?: COMPLEMENTAR)? ?(?:N[RO.]*)? ?[\d.]+(?:/\d{2,4})?")
_LISTA = re.compile(r"EMENDAS?\b[A-Z\s()]{0,50}?(?:N[RO.]*\s*)((?:\d{1,4}(?:\.\d{1,2})?(?:/20\d\d)?(?:\s*(?:,|;|E)\s*(?=\d))?)+)")
_EPI = re.compile(r"(?<![\d.,])\d{1,2}\.\d{2}(?![\d.,])")


def _nome(t: str) -> str:
    """O nome do parlamentar como o empenho o escreve, sem a frase que vem depois."""
    ps = _FIM.sub("", " " + t.strip() + " ").strip(" .-").split()
    while ps and len(ps[-1]) <= 2 and ps[-1] != "JR":
        ps.pop()
    return " ".join(p.capitalize() if len(p) > 2 else p.lower() for p in ps)


# Vereadores das legislaturas de 2021 e 2025 que os empenhos citam e que não têm emenda na aba de 2026.
_OUTROS = ("Anderson Sales", "Bill Guerra", "Dr. Gian", "Edgar Duarte", "Gabriela Rodart", "Izídio Alves", "Joãozinho Guimarães", "Kleybe Morais", "Leandro Sena",
           "Luciula do Recanto", "Pastor Wilson", "Paulo Magalhães", "Raphael da Saúde", "Sandes Júnior")
_APELIDO = {"WELLINGTONBESSA": "Bessa", "WELINGTONBESSA": "Bessa", "THIALULUSTOSA": "Thialu Guiotti", "KLEYBELEMES": "Kleybe Morais", "KLEIBEDEMORAIS": "Kleybe Morais", "KATIAMASANTOS": "Kátia Maria"}
_NAO_E_NOME = re.compile(r"^(?:MUNICIPAL|INDIVIDUAL|ESTADUAL|FEDE|MU NICIPAL|MUBE|DO |DE )|NATUREZA")


def _reconhece(nome: str, conhecidos: dict[str, str]) -> str:
    """O nome da lista que está no começo do texto, com até uma ou outra letra trocada; vazio se não é ninguém da lista."""
    return _mais_parecido(nome, tuple(conhecidos.items()))


@lru_cache(maxsize=20_000)
def _mais_parecido(nome: str, conhecidos: tuple[tuple[str, str], ...]) -> str:
    t = re.sub(r"[^A-Z]", "", nome)
    if t in _APELIDO:
        return _APELIDO[t]
    melhor, nota = "", 0.0
    for k, v in conhecidos:
        c = re.sub(r"[^A-Z]", "", k)
        r = 1 + len(c) / 100 if t.startswith(c) else max(SequenceMatcher(None, t[:len(c) + d], c).ratio() for d in (0, 1))
        if r > nota:
            melhor, nota = v, r
    return melhor if nota >= 0.83 else ""


def autores(h: str, conhecidos: dict[str, str]) -> list[str]:
    """Quem o empenho diz que mandou a emenda; o nome escrito de outro jeito vira o da lista dos parlamentares conhecidos."""
    out = []
    for m in _AUTOR.findall(h):
        cru = M.chato(m).strip(" .")
        if _NAO_E_NOME.search(cru):
            continue
        n = _reconhece(cru, conhecidos) or _nome(m)
        if n and (n in conhecidos.values() or n.count(" ") and len(n) > 6):
            out.append(n)
    return list(dict.fromkeys(out))


def numeros(h: str, ano: int) -> list[str]:
    """Os números das emendas municipais citadas: "15.10" desde 2025, "240, 295 E 645" em 2024. Número de lei não conta."""
    h = _LEI.sub(" ", h)
    if ano >= 2025 and (ns := _EPI.findall(h)):
        return list(dict.fromkeys(f"{int(n.split('.')[0])}.{n.split('.')[1]}" for n in ns))
    return list(dict.fromkeys(str(int(n)) for m in _LISTA.findall(h) for n in re.findall(r"(?<![/\d])\d{1,4}(?![\d.])", m) if int(n)))


def donos_dos_numeros(textos: list[tuple[int, str]], conhecidos: dict[str, str]) -> dict[tuple[int, str], str]:
    """De quem é cada número de emenda, pelos empenhos que dizem os dois. Em 2025 o começo do número é o do vereador."""
    votos: dict[tuple[int, str], Counter] = defaultdict(Counter)
    for ano, h in textos:
        ns, us = numeros(h, ano), autores(h, conhecidos)
        if len(ns) == len(us) == 1:
            votos[ano, ns[0].split(".")[0]][us[0]] += 1
    return {k: v.most_common(1)[0][0] for k, v in votos.items() if v.most_common(1)[0][1] >= 0.8 * sum(v.values())}


def origem(fonte: str, h: str, emenda: bool) -> str:
    """De quem é o dinheiro que o Município pagou: pela fonte do empenho e, na emenda, pelo que ele escreve."""
    if fonte in M.FONTES_ESTADUAIS or emenda and re.search(r"DEPUTAD[OA] ESTADUAL|EMENDA (?:PARLAMENTAR )?ESTADUAL|EMENDA PARLAM\.? ?ESTADUAL", h):
        return "estadual"
    if fonte in M.FONTES_FEDERAIS or fonte[1:] in ("29", "34", "78") or emenda and re.search(r"DEP(?:UTAD[OA]|\.)?(?: ?\(A\))? FE-? ?DE-? ?RAL|SENADOR|EMENDA (?:PARLAMENTAR )?FEDERAL", h):
        return "federal"
    return "municipal"


def tipo_do_empenho(orgao: str, elemento: str, fonte: str, h: str) -> str:
    """O tipo do recurso municipal, do mais específico para o mais geral. Só a emenda escapa do elemento: o Município paga parte
    das emendas da saúde como serviço de terceiro."""
    if M._E_EMENDA.search(h):
        return "emenda"
    if not elemento.startswith(("3350", "4450")):
        return "contrato"
    o = M.chato(orgao).upper()
    if "FMDCA" in h or "INFANCIA E ADOLESC" in h or fonte[1:] == "50" and "IDOSO" not in h.replace("ASSOCIACAO DOS IDOSOS", ""):
        return "fia"
    if "FMDPI" in h or "FUNDO MUNICIPAL DOS DIREITOS DO IDOSO" in h or "FUNDO MUNICIPAL DOS DIREITOS DA PESSOA IDOSA" in h:
        return "idoso"
    if fonte[1:] == "78" or "PAULO GUSTAVO" in h:
        return "lpg"
    if fonte[1:] == "34" or "PNAB" in h or "ALDIR" in h:
        return "pnab"
    for t, r in (("educacao", "EDUCACAO"), ("cultura", "CULTURA"), ("assistencia", "ASSISTENCIA SOCIAL|DESENVOLVIMENTO HUMANO|DIREITOS HUMANOS"),
                 ("esporte", "ESPORTE"), ("evento", "TURISMO"), ("saude", "SAUDE")):
        if re.search(r, o):
            return t
    return "convenio" if "CONVENIO" in h else "parceria"


def tipo_do_programa(acao: str, orgao: str) -> str:
    a = M.chato(f"{acao} {orgao}").upper()
    for t, r in (("pdde", "DINHEIRO DIRETO"), ("cultura", "CULTUR"), ("esporte", "ESPORT|DESPORT"), ("pesquisa", r"PESQUISA|INOVACAO|\bCT-"),
                 ("saude", "SAUDE"), ("educacao", "EDUCACAO|ENSINO"), ("assistencia", "ASSISTENCIA SOCIAL|DIREITOS")):
        if re.search(r, a):
            return t
    return "programa"


class Livro:
    """As linhas do histórico, somadas por entidade, recurso e ano do pagamento."""

    def __init__(self) -> None:
        self.linhas: dict[tuple, dict] = {}
        self.nomes: dict[str, str] = {}
        self.naturezas: dict[str, str] = {}
        self.cidades: dict[str, str] = {}

    def soma(self, cnpj: str, chave: str, ano_pago: int | None, *, ano: int | None, esfera: str, tipo: str, enviou: str, orgao: str, objeto: str,
             numero: str, termo: str = "", empenho: str = "", destinado=None, empenhado=None, pago=None, fonte: str = "", pagina: str = "", nome: str = "", notas=()) -> None:
        if len(cnpj) != 14:
            return
        if nome:
            self.nomes.setdefault(cnpj, nome)
        x = self.linhas.get((cnpj, chave, ano_pago))
        if x is None:
            x = self.linhas[cnpj, chave, ano_pago] = {
                "cnpj": cnpj, "recurso": chave, "ano": ano, "ano_pagamento": ano_pago, "esfera": esfera, "tipo": tipo, "enviou": enviou, "orgao": orgao,
                "numero": numero, "termo": termo, "empenhos": [], "destinado": None, "empenhado": None, "pago": None, "objeto": objeto, "fonte": fonte, "pagina": pagina, "notas": list(notas)}
        for k in ("enviou", "objeto", "numero", "termo"):
            x[k] = x[k] or locals()[k]
        if empenho and empenho not in x["empenhos"]:
            x["empenhos"].append(empenho)
        for k, v in (("destinado", destinado), ("empenhado", empenhado), ("pago", pago)):
            if v is not None:
                x[k] = round((x[k] or 0) + v, 2)


def _conhecidos(emendas: list[dict]) -> dict[str, str]:
    """Os parlamentares da aba Emendas, por nome sem acento, para reconhecer o mesmo nome escrito de outro jeito."""
    out = {M.chato(n): n for n in _OUTROS}
    for e in emendas:
        n = re.sub(r"^DEP\. ", "", e.get("au") or "")
        if e["e"] != "f" and n:
            out.setdefault(M.chato(n), n if not n.isupper() else n.title().replace(" De ", " de ").replace(" Do ", " do ").replace(" Da ", " da "))
    return out


_TERMO = re.compile(r"((?:TERMO DE (?:FOMENTO|COLABORACAO|COMPROMISSO)|CONVENIO|CONTRATO)(?: EMERGENCIAL)?) ?(?:N[RO.]*)? ?(\d{1,4}(?:\.\d{3})? ?/ ?\d{4})")


def _termo(h: str) -> str:
    m = _TERMO.search(h)
    return f"{m[1].capitalize()} {m[2].replace(' ', '')}" if m else ""


def _notas(tipo: str, elem: str, h: str, pelo_numero: bool, dito: bool) -> list[str]:
    out = []
    if pelo_numero:
        out.append("parlamentar identificado pelo número da emenda")
    if tipo == "emenda" and not elem.startswith(("3350", "4450")) and not dito and not pelo_numero and re.search(
            r"GERENCIAMENTO|PLENO FUN-? ?CIONAMENTO|TERMO DE COLABORACAO|CONVENIO N|CONTRATO N", h):
        out.append("a conferir: verba de emenda paga dentro de contrato ou convênio de gestão")
    return out


def do_municipio(con, liv: Livro, emendas: list[dict], serve=lambda c: True) -> None:
    """Todo empenho do Município a quem tem CNPJ, com o que foi pago em cada ano. As emendas de 2026 já vêm ligadas da aba."""
    if con is None or not _partes.tem_tabela(con, "despesa_eventos"):
        return
    ligadas: dict[str, list[dict]] = defaultdict(list)
    for e in emendas:
        for n, *_ in e.get("em", []):
            ligadas[n].append(e)
    pagos: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    anulado: dict[str, float] = defaultdict(float)
    for t, n, dia, v in con.execute("SELECT tipo, empenho, data, valor FROM despesa_eventos WHERE tipo IN ('anulacao', 'pagamento') AND length(documento) = 14"):
        if t == "anulacao":
            anulado[n] += float(v or 0)
        elif dia:
            pagos[n][int(dia[:4])] += float(v or 0)
    conhecidos = _conhecidos(emendas)
    linhas = [(*x, M.historico_chato(x[-1])) for x in con.execute(
        "SELECT empenho, data, orgao, credor, documento, valor, coalesce(elemento, ''), coalesce(fonte, ''), historico FROM despesa_eventos "
        "WHERE tipo = 'empenho' AND length(documento) = 14") if serve(x[4])]
    donos = donos_dos_numeros([(int(x[1][:4]), x[-1]) for x in linhas if M._E_EMENDA.search(x[-1]) and origem(x[7], x[-1], True) == "municipal"], conhecidos)
    for n, dia, orgao, credor, doc, valor, elem, fonte, hist, h in linhas:
        es = ligadas.get(n) or []
        tipo = "emenda" if es else tipo_do_empenho(orgao or "", elem, fonte, h)
        ano, liquido = int(dia[:4]), float(valor or 0) - anulado.get(n, 0)
        quem = es[0] if len(es) == 1 else None
        esfera = {"m": "municipal", "e": "estadual", "f": "federal"}[es[0]["e"]] if es else origem(fonte, h, tipo == "emenda")
        ns = [str(e.get("n") or "") for e in es] if es else numeros(h, ano) if tipo == "emenda" and esfera != "federal" else []
        us = [e["au"] for e in es if e.get("au")] if es else autores(h, conhecidos) if tipo == "emenda" else []
        pelo_numero = [] if es or esfera != "municipal" else [d for x in ns if (d := donos.get((ano, x.split(".")[0]))) and d not in us]
        base = dict(ano=quem.get("a") or ano if quem else ano, tipo=tipo, orgao=" ".join((orgao or "").split()), objeto=" ".join(str(hist or "").split()), fonte="Despesas da Prefeitura de Goiânia",
                    esfera=esfera, enviou="; ".join(dict.fromkeys(us + pelo_numero)), numero=", ".join(dict.fromkeys(x for x in ns if x)),
                    pagina=P_MUN, nome=credor or "", empenho=n, termo=_termo(h), notas=_notas(tipo, elem, h, bool(pelo_numero), bool(us)))
        if quem and quem.get("fi"):
            base["objeto"] = quem["fi"]
        chave = quem["i"] if quem else f"empenho-{n}"
        por_ano = pagos.get(n) or {}
        primeiro = min(por_ano, default=None)
        for a in sorted(por_ano) or [None]:
            um = a == primeiro
            liv.soma(doc, chave, a, empenhado=liquido if um else None, destinado=None if quem or not um else liquido, pago=por_ano.get(a, 0.0), **base)


def das_emendas_do_ano(liv: Livro, todas: list[dict], emendas: list[dict], ano: int) -> None:
    """O destinado de cada emenda municipal e estadual do ano e o que o Estado pagou direto."""
    por_id = {e["i"]: e for e in emendas}
    indice = {(k[0], k[1]) for k in liv.linhas}
    for x in todas:
        c = x["c"]
        for i, esf, a, n, au, ob, v, _p, *_ in x["l"]:
            if esf == "f":
                continue
            e = por_id[i]
            oe = [y for y in e.get("oe", []) if y[4] == c] if esf == "e" else []
            pago = round(sum(y[6] or 0 for y in oe), 2)
            chaves = [k for k in liv.linhas if k[0] == c and k[1] == i] if (c, i) in indice else []
            base = dict(ano=a or ano, esfera="municipal" if esf == "m" else "estadual", tipo="emenda", enviou=au, objeto=ob, numero=str(n or ""),
                        orgao="Prefeitura de Goiânia" if esf == "m" else "Governo do Estado de Goiás",
                        fonte="Painel de emendas da Prefeitura de Goiânia" if esf == "m" else "Emendas e dados abertos do Estado de Goiás",
                        pagina=M_PAINEL if esf == "m" else E_EMENDAS, nome=x.get("r") or x.get("n", ""))
            if pago:
                liv.soma(c, i, ano, destinado=None if chaves else v, empenhado=sum(y[2] or 0 for y in oe) or None, pago=pago, **base)
                if chaves:
                    liv.linhas[min(chaves, key=lambda k: k[2] or 9999)]["destinado"] = v
            elif chaves:
                liv.linhas[min(chaves, key=lambda k: k[2] or 9999)]["destinado"] = v
            elif v:
                liv.soma(c, i, None, destinado=v, empenhado=sum(y[2] or 0 for y in oe) if oe else None, pago=0.0, **base)


M_PAINEL = "https://www.goiania.go.gov.br/sing_transparencia/painel-emendas-parlamentares-2026/"
E_EMENDAS = "https://dadosabertos.go.gov.br/dataset/pagamentos"


def da_uniao(con, liv: Livro, goias: dict, empenhos: dict) -> dict[tuple, dict[str, float]]:
    """As emendas federais: quem recebeu em Goiás em cada ano (2024 em diante) e o empenhado em nome dele desde 2019."""
    autor = empenhos.get("autores") or {}
    recebeu: dict[tuple, dict] = defaultdict(dict)
    for x in (goias.get("portal") or {}).get("recebido_em_goias") or []:
        k = x["cnpj"], x["codigo"]
        y = recebeu[k].setdefault(x["ano"], {"v": 0.0, "x": x})
        y["v"] += x["recebido"]
        liv.nomes.setdefault(x["cnpj"], x["nome"])
        liv.naturezas[x["cnpj"]] = liv.naturezas.get(x["cnpj"]) or x["natureza"]
        liv.cidades.setdefault(x["cnpj"], x["municipio"])
    emp: dict[tuple, list[dict]] = defaultdict(list)
    for x in {y["documento"]: y for y in empenhos.get("empenhos") or []}.values():
        emp[x["cnpj"], x["emenda"]].append(x)
    fonte = dict(fonte="Portal da Transparência da União, emendas parlamentares", pagina=P_EMENDA, esfera="federal", tipo="emenda")
    # O recebido de cada ano, pela ação da emenda ("" quando o empenho não diz ou diz mais de uma).
    por_ano: dict[tuple, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    acoes = defaultdict(set)
    for x in (goias.get("portal") or {}).get("goias") or []:
        acoes[x["codigo"]].add(M.chato(x["acao"]))
    for c, cod in sorted({*recebeu, *emp}):
        es, rs = emp.get((c, cod), []), recebeu.get((c, cod), {})
        quem = next(iter(rs.values()))["x"]["autor"] if rs else autor.get(cod[4:8], "")
        ob = "; ".join(dict.fromkeys(" ".join(e["acao"].split()).capitalize() for e in es))
        base = dict(ano=int(cod[:4]) if re.fullmatch(r"20\d{10}", cod) else None, enviou="" if M.chato(quem).startswith("SEM INFO") else quem, numero=cod if cod[:2] == "20" else "", objeto=ob,
                    orgao=next((e["orgao"] for e in es if e.get("orgao")), ""), nome=es[0]["nome"] if es else "", **fonte)
        total = round(sum(e["valor"] or 0 for e in es), 2) if es else None
        suas = {M.chato(e["acao"]) for e in es if e.get("acao")} or acoes.get(cod) or set()
        if rs:
            for j, (a, y) in enumerate(sorted(rs.items())):
                por_ano[c, a][next(iter(suas)) if len(suas) == 1 else ""] += y["v"]
                liv.soma(c, f"F-{cod}", a, destinado=total if not j else None, empenhado=total if not j else None, pago=round(y["v"], 2), **base)
                for e in es if not j else []:
                    liv.soma(c, f"F-{cod}", a, empenho=e["empenho"], **base)
        else:
            # Sem recebimento na lista: até 2023 o banco não tem quem recebeu, só o empenho; de 2024 em diante, não houve.
            for a in sorted({e["ano"] for e in es}):
                v = round(sum(e["valor"] or 0 for e in es if e["ano"] == a), 2)
                if not v:
                    continue
                for e in es:
                    if e["ano"] == a:
                        liv.soma(c, f"F-{cod}-{a}", None, empenho=e["empenho"], **base | {"ano": a})
                liv.soma(c, f"F-{cod}-{a}", None, destinado=v, empenhado=v, pago=0.0 if a >= 2024 else None, **base | {"ano": a})
    return por_ano


def _sem_as_emendas(ls: list[list], recebido: dict[str, float]) -> list[list]:
    """As transferências de um ano sem a parte que já é emenda: cada emenda sai primeiro da ação dela; o que a ação não explica
    sai da transferência de mesmo valor e, por fim, da maior. O PDDE nunca é emenda."""
    ls = [list(x) for x in sorted(ls, key=lambda x: -x[0]) if x[1] != "0515"] + [list(x) for x in ls if x[1] == "0515"]
    livres = [x for x in ls if x[1] != "0515"]
    falta = 0.0
    for acao, v in recebido.items():
        for x in livres:
            if acao and M.chato(x[2]) == acao:
                tira = min(x[0], v)
                x[0], v = x[0] - tira, v - tira
        falta += v
    for x in sorted(livres, key=lambda x: (abs(x[0] - falta) >= 1, -x[0])):
        tira = min(x[0], falta)
        x[0], falta = x[0] - tira, falta - tira
    return [[round(x[0], 2), *x[1:]] for x in ls if x[0] >= 1]


def dos_programas(con, liv: Livro, emendas_por_ano: dict[tuple, dict[str, float]]) -> None:
    """O que a União repassou às entidades com sede em Goiânia fora das emendas: a transferência menos a emenda do mesmo ano."""
    if con is None or not _partes.tem_tabela(con, "transferencias_federais"):
        return
    por: dict[tuple, list[list]] = defaultdict(list)
    for a, acao, nome_acao, orgao, c, nome, v in con.execute(
            "SELECT substr(mes, 1, 4), acao, max(nome_acao), max(orgao), favorecido, max(nome_favorecido), sum(valor) FROM transferencias_federais "
            "WHERE tipo_favorecido LIKE '%Sem Fins%' GROUP BY 1, acao, favorecido"):
        por[c, int(a)].append([v, acao, nome_acao or "", orgao or "", nome or ""])
    for (c, a), ls in por.items():
        for v, acao, nome_acao, orgao, nome in _sem_as_emendas(ls, emendas_por_ano.get((c, a)) or {}):
            liv.naturezas[c] = liv.naturezas.get(c) or "Entidade sem fins lucrativos"
            liv.cidades.setdefault(c, "GOIÂNIA")
            liv.soma(c, f"T-{acao}-{a}", a, ano=a, esfera="federal", tipo=tipo_do_programa(nome_acao, orgao), enviou="", orgao=orgao, objeto=nome_acao.capitalize(),
                     numero="", termo=f"ação {acao}", pago=v, fonte="Portal da Transparência da União, transferências", pagina=P_TRANSF, nome=nome)


def dos_convenios(con, liv: Livro) -> None:
    """Os convênios de emenda de 2014 a 2018, que a fonte traz só com o nome. De 2019 em diante o empenho já os cobre."""
    if con is None or not _partes.tem_tabela(con, "emendas_municipio"):
        return
    por_nome = {M.chato(n): c for c, n in liv.nomes.items()}
    vistos = set()
    for cod, a, nome, ob, ref, v in con.execute("SELECT emenda, ano, nome, objeto, referencia, valor FROM emendas_municipio WHERE planilha = 'convenios' AND ano < 2019"):
        c = por_nome.get(M.chato(nome or ""))
        if not c or ref in vistos:
            continue
        vistos.add(ref)
        n = str(cod) if re.fullmatch(r"20\d{10}", str(cod)) else ""
        liv.soma(c, f"C-{ref}", None, ano=int(a), esfera="federal", tipo="convenio", enviou="", orgao="União", objeto=" ".join((ob or "").split()), numero=n, termo=f"convênio {ref}",
                 destinado=float(v or 0), fonte="Portal da Transparência da União, convênios de emendas", pagina=P_EMENDA, nome=nome)


FICAM = ("osc", "coo", "ssa")
_CARA_DE_OSC = re.compile(r"\b(ASSOC\w*|INST\w*|FUNDACAO|LIGA|OBRAS?|IGREJA|CENTRO|LAR|CRECHE|ABRIGO|CASA|PROJETO|FEDERACAO|CONFEDERACAO|CLUBE|GRUPO|ONG|MINISTERIO|SOCIEDADE"
                          r"|COMUNIDADE|MISSAO|PASTORAL|CARITAS|APAE|SANTA CASA|HOSPITAL|COOPERATIVA|MOVIMENTO|UNIAO|FRATERNIDADE|ACADEMIA)\b")


def cadastros(con) -> dict[str, dict]:
    """O cadastro de cada CNPJ que o banco já leu: o da Receita, o coletado para as emendas e a natureza dada pela União."""
    out: dict[str, dict] = {}
    if con is not None and _partes.tem_tabela(con, "cnpj_empresas"):
        for c, r, f, na, cn, mu, uf, te, em, si, ab in con.execute("SELECT cnpj, razao, nome_fantasia, natureza, cnae_principal, municipio, uf, telefone, email, situacao, data_abertura FROM cnpj_empresas"):
            out[c] = {"r": r or "", "f": f or "", "na": na or "", "cn": cn or "", "mu": mu or "", "uf": uf or "", "te": te or "", "em": em or "", "s": si or "", "ab": ab or ""}
    return out


def tipo_da_entidade(liv: Livro, c: str, cad: dict[str, dict], dita: dict[str, str], repasse: set[str]) -> tuple[str, bool]:
    """(tipo, a conferir): pela natureza jurídica; sem ela, só fica quem recebeu repasse a entidade sem fins lucrativos e tem nome de entidade."""
    from ..telas.entidades import tipo  # a mesma regra da página das entidades
    x = cad.get(c, {})
    nome = x.get("r") or liv.nomes.get(c, "")
    if re.match(r"(?:SERVICO (?:NACIONAL|SOCIAL) D|SE(?:SI|SC|NAI|NAC|NAR|BRAE)\b)", M.chato(nome)):
        return "ssa", False
    na = x.get("na") or liv.naturezas.get(c) or dita.get(c, "")
    if na == "Entidade sem fins lucrativos":
        na = "Associação Privada"
        t = tipo(na, nome, x.get("f", ""))
        return t, t == "osc"
    t = tipo(na, nome, x.get("f", ""))
    if t == "nd" and c in repasse:
        t = tipo("Associação Privada", nome, x.get("f", "")) if _CARA_DE_OSC.search(M.chato(nome)) and not re.search(r"\b(LTDA|EIRELI|S/?A|ME|EPP|COMERCIO|MUNICIPIO|MUNICIPAL|FEDERAL|FUNDO|PREFEITURA|PREVIDENCIA|SECRETARIA|ESTADO DE GOIAS)\b", M.chato(nome)) else "nd"
        return t, True
    return t, False


def montar(con, emendas: list[dict], todas: list[dict]) -> Livro:
    """``emendas``: as da aba Emendas; ``todas``: as fichas de ``telas.entidades``, com as que não são OSC."""
    liv = Livro()
    for x in todas:
        liv.nomes[x["c"]] = x.get("r") or x.get("n", "")
        liv.naturezas[x["c"]] = x.get("na", "")
    do_municipio(con, liv, emendas)
    das_emendas_do_ano(liv, todas, emendas, M.EXERCICIO)
    recebido = da_uniao(con, liv, O.ler("goias", prefixo="uniao"), O.ler("uniao"))
    dos_programas(con, liv, recebido)
    dos_convenios(con, liv)
    return liv


_CPF = re.compile(r"(?<![\d./-])(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{9}-\d{2}|\d{11})(?![\d/-])")
_CONTA = re.compile(r"(?i)\s*[-–,.]?\s*\(?\b(?:c\s*/\s*c\s*d[eé]bito|conta\s*(?:d[eé]bito|cr[eé]dito|corrente|banc[aá]ria|poupan[cç]a)?|c\s*/\s*[cdp]|ag[eê]ncia|ag\.?|banco)"
                    r"\s*:?\s*(?:n[ºo.r]*\.?)?\s*:?\s*\d[\d.\-/]*(?:-?[xX])?\)?")
_FONE = re.compile(r"(?i)\b(?:fone|telefone|tel|cel|celular|whatsapp)\b[.:\s]*\(?\d[\d\s().-]{7,}|\(\d{2}\)\s?9?\d{4}-?\d{4}|\S+@\S+")


def limpo(texto: str, tamanho: int = 420) -> str:
    """O objeto sem CPF, conta bancária, telefone nem e-mail que o empenho às vezes traz: a página é pública."""
    t = _FONE.sub("", _CONTA.sub("", _CPF.sub("", re.sub(r"[\x00-\x1f\x7f]", " ", texto or ""))))
    t = re.sub(r"\s+", " ", re.sub(r"\.{3,}", " ", t)).strip(" -.;:")
    return t if len(t) <= tamanho else t[:tamanho].rsplit(" ", 1)[0] + "…"


# A divisão do CNAE que diz a área de quem o Mapa das OSCs não traz, da mais específica para a mais geral.
AREAS = [("9491", "Religião"), ("9411", "Associações patronais e profissionais"), ("9412", "Associações patronais e profissionais"),
         ("9420", "Associações patronais e profissionais"), ("9430", "Desenvolvimento e defesa de direitos"), ("9493", "Cultura, esporte e recreação"),
         ("86", "Saúde"), ("87", "Saúde"), ("88", "Assistência social"), ("85", "Educação e pesquisa"), ("72", "Educação e pesquisa"),
         ("90", "Cultura, esporte e recreação"), ("91", "Cultura, esporte e recreação"), ("93", "Cultura, esporte e recreação"), ("01", "Agropecuária")]


PELO_NOME = [("Educação e pesquisa", r"CRECHE|EDUCACAO|EDUCACIONAL|EDUCANDARIO|ESCOLA|PESQUISA|ENSINO|UNIVERSI"), ("Saúde", r"SAUDE|HOSPITAL|CANCER|CLINIC|REABILITA|RAROS|AUTIS"),
             ("Cultura, esporte e recreação", r"ESPORT|FUT[EV]|ATLET|CULTUR|\bARTE|MUSIC|TEATRO|DANCA|SPORTS|SAMBA|CLUBE|DESPORT|FEDERACAO|LIGA|CORRIDA|RACING"),
             ("Meio ambiente e proteção animal", r"AMBIENT|ANIMA|CERRADO|RECICLA"), ("Religião", r"IGREJA|PAROQUIA|DIOCESE|MINISTERIO|MISSAO"),
             ("Assistência social", r"OBRAS|ASSISTENC|IDOSO|CRIANCA|ESPIRITA|BENEFICENTE|FILANTROP|CARITAS|LAR\b|ABRIGO|SOLIDARI|FAMILIA|DEFICIEN"),
             ("Desenvolvimento e defesa de direitos", r"MORADORES|CIDADANIA|DIREITOS|COMUNITARI|BAIRRO|SOCIAL|MULHER")]


def area(c: str, cnae: str, nome: str, mapa: dict[str, dict]) -> tuple[list[str], str]:
    ar = (mapa.get(c) or {}).get("ar") or []
    k = next((b for a, b in AREAS if cnae and cnae.zfill(7).startswith(a)), "")
    if ar:
        geral = ("Desenvolvimento e defesa de direitos", "Outras atividades associativas")
        frente = k if k in ar and k not in geral else next((z for z in ar if z not in geral), ar[0])
        return [frente] + [z for z in ar if z != frente], "Mapa das OSCs (Ipea)"
    if cnae:
        return [k or "Outras atividades associativas"], "atividade econômica na Receita"
    n = M.chato(nome)
    achada = next((a for a, r in PELO_NOME if re.search(r, n)), "")
    return ([achada], "pelo nome da entidade, a conferir") if achada else (["Não informada"], "")


# O que cada fonte do banco cobre: ano sem leitura não é ano sem recurso.
def cobertura(con) -> list[dict]:
    """Por esfera, fonte e tipo: os anos lidos, o que falta e o que isso quer dizer. Os anos saem do próprio banco."""
    def anos(tabela: str, coluna: str, onde: str = "1=1") -> list[int]:
        if con is None or not _partes.tem_tabela(con, tabela):
            return []
        return sorted({int(a) for a, in con.execute(f"SELECT DISTINCT substr({coluna}, 1, 4) FROM {tabela} WHERE {onde}") if a and str(a).isdigit()})
    uniao = O.ler("uniao").get("empenhos") or []
    portal = (O.ler("goias", prefixo="uniao").get("portal") or {}).get("recebido_em_goias") or []
    mun = anos("despesa_eventos", "data", "tipo = 'pagamento'")
    rec = sorted({x["ano"] for x in portal})
    return [
        {"esfera": "municipal", "fonte": "Despesas da Prefeitura de Goiânia", "tipos": "emendas, FIA municipal, fundos, cultura, creches, assistência, esporte, convênios e contratos", "anos_com_pagamento": mun, "anos_so_com_empenho": [],
         "falta": f"Pagamentos de Goiânia antes de {min(mun, default=0)} e todas as outras prefeituras."},
        {"esfera": "estadual", "fonte": "Emendas e pagamentos do Estado de Goiás", "tipos": "emendas parlamentares", "anos_com_pagamento": [M.EXERCICIO], "anos_so_com_empenho": [],
         "falta": f"Emendas do Estado antes de {M.EXERCICIO}, salvo as poucas que passaram pela Prefeitura de Goiânia; convênios e outros repasses do Estado."},
        {"esfera": "federal", "fonte": "Emendas, Portal da Transparência da União", "tipos": "emendas parlamentares", "anos_com_pagamento": rec,
         "anos_so_com_empenho": sorted({x["ano"] for x in uniao} - set(rec)), "falta": "O pagamento por entidade antes de 2024: nesses anos a tela mostra o valor empenhado."},
        {"esfera": "federal", "fonte": "Transferências, Portal da Transparência da União", "tipos": "programas federais fora das emendas", "anos_com_pagamento": anos("transferencias_federais", "mes"), "anos_so_com_empenho": [],
         "falta": "Entidades com sede fora de Goiânia e os anos anteriores."},
        {"esfera": "federal", "fonte": "Convênios de emendas, Portal da Transparência da União", "tipos": "convênios", "anos_com_pagamento": [], "anos_so_com_empenho": anos("emendas_municipio", "ano", "planilha = 'convenios' AND ano < 2019"),
         "falta": "A fonte traz só o nome da entidade: entraram os que batem por inteiro, e o valor é o do convênio."},
        *({"esfera": e, "fonte": n, "tipos": n, "anos_com_pagamento": [], "anos_so_com_empenho": [], "falta": "O banco não tem esta fonte em nenhum ano. Vazio quer dizer não lido, e não que a entidade não recebeu."}
          for n, e in (("Lei Rouanet", "federal"), ("Goyazes", "estadual"), ("FIA estadual", "estadual"))),
    ]


def _por_ano(ls: list[dict]) -> list[dict]:
    """O que cada botão de ano mostra. "recebeu": pagamento lido; "empenhado": a fonte só traz o empenho; "destinado": ainda sem pagamento."""
    anos: dict[int, list[dict]] = defaultdict(list)
    for x in ls:
        if x["repasse"] and (a := x["ano_pagamento"] or x["ano"]):
            anos[a].append(x)
    out = []
    for a, xs in sorted(anos.items()):
        pago = round(sum(x["pago"] or 0 for x in xs), 2)
        so_emp = round(sum(x["empenhado"] or x["destinado"] or 0 for x in xs if x["pago"] is None), 2)
        falta = round(sum(x["destinado"] or x["empenhado"] or 0 for x in xs if x["pago"] == 0), 2)
        bons = [x for x in xs if x["pago"]] or [x for x in xs if x["pago"] is None] or xs
        if pago or so_emp or falta:
            out.append({"ano": a, "situacao": "recebeu" if pago else "empenhado" if so_emp else "destinado", "recebido": pago, "empenhado_sem_pagamento_na_fonte": so_emp,
                        "destinado_sem_pagamento": falta, "letras": [z for e, z in ESFERAS.items() if any(x["esfera"] == e for x in bons)],
                        "tipos": sorted({x["tipo"] for x in bons}), "registros": len(xs)})
    return out


def dados(con, emendas: list[dict], todas: list[dict], mapa: dict[str, dict] | None = None) -> list[dict]:
    """Uma ficha por entidade privada sem fins lucrativos, da que mais recebeu para a que menos recebeu."""
    liv = montar(con, emendas, todas)
    cad = cadastros(con)
    for x in todas:
        cad[x["c"]] = cad.get(x["c"], {}) | {k: x[k] for k in ("r", "f", "na", "cn", "mu", "uf", "s", "ab") if x.get(k)}
    # A filial sem cadastro lido leva a natureza, a atividade e a cidade de outro CNPJ da mesma entidade.
    raiz = {c[:8]: x for c, x in cad.items() if x.get("na")}
    por: dict[str, list[dict]] = defaultdict(list)
    for x in liv.linhas.values():
        if x["destinado"] or x["empenhado"] or x["pago"]:
            por[x["cnpj"]].append(x)
    repasse = {c for c, ls in por.items() if any(x["tipo"] != "contrato" for x in ls)}
    na_lista = {x["c"] for x in todas if x.get("no")}
    out = []
    for c, ls in por.items():
        if not cad.get(c, {}).get("na") and c[:8] in raiz:
            cad[c] = {k: raiz[c[:8]].get(k, "") for k in ("na", "cn", "mu", "uf")} | {"r": liv.nomes.get(c, "")} | {k: v for k, v in cad.get(c, {}).items() if v}
        t, conferir = tipo_da_entidade(liv, c, cad, {}, repasse)
        x = cad.get(c, {})
        uf = x.get("uf") or ("GO" if c in liv.cidades else "")
        if t not in FICAM or uf not in ("GO", "") and c not in repasse:
            continue
        for y in ls:
            y["repasse"] = y["tipo"] != "contrato"
            y["objeto"] = limpo(y["objeto"])
        ls.sort(key=lambda y: (-(y["ano_pagamento"] or y["ano"] or 0), -(y["pago"] or y["empenhado"] or y["destinado"] or 0), y["recurso"]))
        rep = [y for y in ls if y["repasse"]]
        soma = lambda f, k="pago": round(sum(y[k] or 0 for y in rep if f(y)), 2)
        ar, da_area = area(c, x.get("cn", ""), x.get("r") or liv.nomes.get(c, ""), mapa or {})
        out.append({
            "cnpj": c, "nome": x.get("r") or liv.nomes.get(c, ""), "nome_fantasia": x.get("f", ""), "tipo_de_entidade": t, "a_conferir": conferir,
            "natureza_juridica": x.get("na") or liv.naturezas.get(c, ""), "area": ar[0], "areas": ar, "fonte_da_area": da_area,
            "cidade": x.get("mu") or liv.cidades.get(c, ""), "uf": uf, "emenda_2026": c in na_lista,
            "total_recebido": soma(lambda y: True), "total_de_emendas": soma(lambda y: y["tipo"] == "emenda"),
            "empenhado_sem_pagamento_na_fonte": round(sum(y["empenhado"] or y["destinado"] or 0 for y in rep if y["pago"] is None), 2),
            "destinado_sem_pagamento": round(sum(y["destinado"] or y["empenhado"] or 0 for y in rep if y["pago"] == 0), 2),
            "contratos_de_servico": round(sum(y["pago"] or 0 for y in ls if not y["repasse"]), 2),
            "por_esfera": {z: soma(lambda y: y["esfera"] == e) for e, z in ESFERAS.items() if any(y["esfera"] == e for y in rep)},
            "por_tipo": {k: soma(lambda y: y["tipo"] == k) for k in TIPOS if any(y["tipo"] == k for y in rep)},
            "anos": _por_ano(ls), "registros": ls})
    out.sort(key=lambda d: (-d["total_recebido"], -d["empenhado_sem_pagamento_na_fonte"], d["cnpj"]))
    return out


ARQUIVO = "historico-oscs.json"
TIPOS_DE_ENTIDADE = {"osc": "Associação, fundação ou instituto", "coo": "Cooperativa", "ssa": "Sistema S (serviço social autônomo)"}


def _para_fora(d: dict) -> dict:
    """A ficha como o arquivo publica: nomes por extenso, e vazio (``null``) onde a fonte não traz."""
    e = {k: v for k, v in d.items() if k not in ("registros", "anos", "tipo_de_entidade")}
    e["tipo_de_entidade"] = TIPOS_DE_ENTIDADE[d["tipo_de_entidade"]]
    e["letras"] = [z for z in ESFERAS.values() if z in d["por_esfera"]]
    e["tipo_de_recurso_nomes"] = {t: TIPOS[t] for t in d["por_tipo"]}
    e["anos"] = d["anos"]
    e["registros"] = [{
        "ano_do_recurso": r["ano"], "ano_do_pagamento": r["ano_pagamento"], "esfera": r["esfera"], "letra": ESFERAS[r["esfera"]], "tipo": r["tipo"], "tipo_nome": TIPOS[r["tipo"]],
        "enviou": r["enviou"] or None, "orgao": r["orgao"] or None, "numero": r["numero"] or None, "termo": r["termo"] or None, "empenhos": r["empenhos"],
        "destinado": r["destinado"], "empenhado": r["empenhado"], "pago": r["pago"], "objeto": r["objeto"] or None, "fonte": r["fonte"], "endereco_da_fonte": r["pagina"],
        "conta_no_total": r["repasse"], "observacoes": r["notas"], "id": r["recurso"]} for r in d["registros"]]
    return e


def exportar(con, fichas: list[dict]) -> str:
    """O texto do ``historico-oscs.json``: uma entidade por linha, para a diferença de um dia para o outro ser pequena no repositório."""
    es = [_para_fora(d) for d in fichas]
    cab = {"uso": "Só dados públicos da entidade. O contato está em emendas.json e na página das entidades, pelo CNPJ.", "chave": "cnpj",
           "aviso": "Ano sem leitura não é ano sem recurso: ver cobertura. Destinado, empenhado e pago são etapas do mesmo dinheiro e não se somam. "
                    "Contrato de serviço vem com conta_no_total falso e fica fora do total.",
           "entidades_total": len(es), "total_recebido": round(sum(e["total_recebido"] for e in es), 2), "total_de_emendas": round(sum(e["total_de_emendas"] for e in es), 2),
           "cobertura": cobertura(con)}
    return (json.dumps(cab, ensure_ascii=False)[:-1] + ', "entidades": [\n'
            + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in es) + "\n]}\n")
