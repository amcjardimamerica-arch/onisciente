"""O empenho de cada emenda na origem: quando o Estado ou a União empenhou, para quem e para quê.

Pedido do titular de 24/12/2026 ("quem foi o parlamentar que enviou a emenda e data de empenho e objeto"). As leituras são
de ``coletores/emendas_empenhos.py``; aqui elas são ligadas às emendas. Nada disto se soma ao que o Município empenhou.

O empenho do Estado só entra com o número da emenda **e** o nome do deputado (ou o CNPJ da entidade) iguais aos da lista
da lei. As partes de uma emenda que a lista deixa A DEFINIR (815.1, 815.2) entram na aba quando o empenho escreve
município de Goiânia, com o valor empenhado: a lei não dá valor a cada parte.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from ..coletores.cnpj import so_cnpj
from . import emendas as M

PASTA = M.RAIZ / "dados" / "onisciente" / "emendas"


def ler(nome: str, pasta: Path = PASTA, prefixo: str = "empenhos") -> dict:
    p = Path(pasta) / f"{prefixo}_{nome}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


# --- O que o empenho do Estado escreve ----------------------------------------------------------------

_CIDADE = re.compile(r"\b(?:MUNICIPIO|MUN|CIDADE UF|CIDADE) (?:DE |DO |DA )?([A-Z]{3,}(?: [A-Z]+){0,4})")
_CREDOR_CIDADE = re.compile(r"(?:FUNDO MUNICIPAL DE SAUDE|PREFEITURA MUNICIPAL|MUNICIPIO|SECRETARIA MUNICIPAL DE SAUDE)(?: DE| DO| DA)? ([A-Z]{3,}.*)")
_OBJETO = re.compile(r"\bobj(?:eto|\.)(?: da emenda)?(?: [ée]\b)?\s*[:\-–.,]*\s*(.+)", re.I | re.S)
_SEM_ROTULO = re.compile(r"(?:tem por finalidade|, para)\s+(.+)", re.I | re.S)
_FIM = re.compile(r"[.,;\s]*(?:\bconforme;|\b(?:despacho|parecer) n?[º°]?\s?\d|\bconforme (?:manifesta|parecer|plano de trabalho|despacho|requisi)|\bmodalidade\b|\btermo de (?:fomento|colabora\w+|conv\w+) n|"
                  r"\bpagamento conforme|\brequisi[çc][ãa]o de despesa|\brd n?[º°]?\s?\d|\bvl:|\bautorizo da despesa|, na modalidade transfer).*$", re.I | re.S)


def cidade(texto: str, credor: str = "") -> str:
    """'goiania', 'outra' ou '' (o empenho não escreve). Vale a primeira cidade que ele cita; sem ela, a do fundo ou da prefeitura credora."""
    m = _CIDADE.search(M.chato(texto)) or _CREDOR_CIDADE.search(M.chato(credor))
    return "" if not m else "goiania" if re.match(r"GOIANIA\b", m[1]) else "outra"


def objeto(texto: str) -> str:
    """O objeto como o empenho escreve, sem os números de parecer e de despacho que vêm depois."""
    m = _OBJETO.search(texto) or _SEM_ROTULO.search(texto)
    t = " ".join(_FIM.sub("", m[1] if m else texto).split()).strip(" -–.:;,")
    t = t if len(t) > 5 else " ".join(texto.split())
    return t[:1].upper() + t[1:]


# --- O Estado -----------------------------------------------------------------------------------------

_TITULO = set("DEP DEPUTADO DEPUTADA DEL DELEGADO DELEGADA CEL CORONEL MAJOR DR DRA DE DA DO DOS DAS".split())


def _nome(autor: str) -> set[str]:
    t = {x for x in M.chato(autor).split() if len(x) > 2 and x not in _TITULO}
    return t


def _registro(x: dict) -> dict:
    return {"numero": x["empenho"], "data": x["data"], "valor": x["valor"], "credor": x["credor"], "cnpj": x["cnpj"], "objeto": objeto(x["texto"]),
            "texto": x["texto"], "pago": x.get("pago") or 0.0, "primeiro": x.get("primeiro_pagamento", ""), "ultimo": x.get("ultimo_pagamento", ""),
            "sha256": x["sha256"], "fonte": "estado"}


def _quanto(x: dict) -> float:
    """O que o empenho vale: o saldo empenhado; no mês em que o Estado não publica a tabela dos empenhos, o que ele pagou."""
    return x["valor"] if x["valor"] is not None else x.get("pago") or 0.0


def estado(est: dict[str, M.Emenda], anexo: dict, lido: dict) -> dict:
    """Liga os empenhos do Estado às emendas de Goiânia, acrescenta as partes de Goiânia que a lista deixa A DEFINIR e
    devolve a conta do destino do que está A DEFINIR."""
    lista = {M._numero_estadual(x["numero"]): x for x in anexo.get("numeros") or []}
    conta = {k: {"n": set(), "v": 0.0} for k in ("goiania", "outras", "sem_cidade", "sem_ligacao")}
    por_pai: dict[str, float] = defaultdict(float)
    fora = []
    for x in lido.get("empenhos") or []:
        n = x["emenda"]
        pai = n if n in lista else n.split(".")[0]
        da_lei = lista.get(pai)
        if not da_lei:
            fora.append(x["empenho"])
            continue
        palavras, onde, indefinida = set(M.chato(x["texto"]).split()), cidade(x["texto"], x["credor"]), da_lei["cidade"] == "A DEFINIR"
        # Uma emenda A DEFINIR vai a várias cidades e entidades com o mesmo número: a linha da aba é a do número com a entidade.
        chave = f"{n}-{x['cnpj'] or x['empenho']}" if indefinida and n == pai else n
        alvo = est.get(chave) or (est.get(pai) if da_lei["cidade"] == "GOIANIA" else None)
        if indefinida and onde != "goiania" and not (alvo and alvo.origem != "empenho_estadual"):
            alvo = None
        do_autor = bool(_nome(da_lei["autor"]) & palavras)
        da_entidade = alvo is not None and x["cnpj"] and x["cnpj"][:8] == alvo.cnpj[:8]
        outro = next((a for a in {y["autor"] for y in lista.values()} if not do_autor and _nome(a) and _nome(a) <= palavras), "")
        if not do_autor and not da_entidade and not outro:
            fora.append(x["empenho"])
            continue
        v = _quanto(x)
        if indefinida and v > 0:
            c = conta["goiania" if onde == "goiania" else "outras" if onde else "sem_cidade"]
            c["n"].add(chave)
            c["v"] += v
            por_pai[pai] += v
        if alvo is None and indefinida and onde == "goiania" and v > 0:       # saldo zerado: o empenho foi anulado
            alvo = est[chave] = M.Emenda(
                id=f"E-{chave}", esfera="estadual", ano=M.EXERCICIO, numero=n, autor=da_lei["autor"], entidade=x["credor"], cnpj=so_cnpj(x["cnpj"]),
                como_cnpj="credor" if x["cnpj"] else "", finalidade=objeto(x["texto"]), valor=0.0, origem="empenho_estadual", sha256=x["sha256"],
                tipo="Emenda impositiva estadual", situacao="Empenhada pelo Estado", recorte="O empenho do Estado escreve município de Goiânia",
                notas=[f"Na lista da lei, a emenda {pai} está A DEFINIR. A entidade, o objeto e o valor são os do empenho do Estado."])
        if alvo is None:
            continue
        alvo.origem_empenhos.append(_registro(x))
        if outro and "autor_diverge" not in alvo.alertas:
            alvo.alertas.append("autor_diverge")
            alvo.notas.append(f"A lista da lei traz {da_lei['autor']}; o empenho do Estado escreve {outro}.")
        if onde == "outra" and "cidade_diverge" not in alvo.alertas:
            alvo.alertas.append("cidade_diverge")
    for e in est.values():
        oe = e.origem_empenhos
        if not oe:
            continue
        oe.sort(key=lambda r: (r["data"] or r["primeiro"], r["numero"]))
        maior = max(oe, key=lambda r: (r["valor"] if r["valor"] is not None else r["pago"]))
        if e.origem == "empenho_estadual":
            e.valor = round(sum(r["valor"] if r["valor"] is not None else r["pago"] for r in oe), 2) or None
        e.entidade = e.entidade or maior["credor"]
        if any(r["pago"] for r in oe):
            e.situacao += "; o Estado já pagou" if e.origem != "empenho_estadual" else " e paga"
        if not e.cnpj and maior["cnpj"]:
            e.cnpj, e.como_cnpj = maior["cnpj"], "credor"
        if not e.finalidade:
            e.finalidade = maior["objeto"]
    # A parte não passa da emenda: em algumas, a soma dos empenhos passa do valor da lei (empenho refeito).
    lei = {n: float(x["valor"]) for n, x in lista.items()}
    com = round(sum(min(v, lei[p]) for p, v in por_pai.items()), 2)
    return {"total": round(sum(float(x["valor"]) for x in lista.values() if x["cidade"] == "A DEFINIR"), 2), "com_destino": com,
            "acima": round(sum(por_pai.values()) - com, 2), "empenhos": len(lido.get("empenhos") or []), "fora": len(fora),
            **{k: {"n": len(c["n"]), "v": round(c["v"], 2)} for k, c in conta.items() if k != "sem_ligacao"}}


# --- A União ------------------------------------------------------------------------------------------

_PLANO_VAZIO = re.compile(r"EMENDA (?:INDIVIDUAL|DE BANCADA|DE COMISSAO|DE RELATOR)")


def _frase(t: str) -> str:
    t = " ".join(str(t or "").split())
    return t[:1].upper() + t[1:].lower() if t.isupper() else t


_CITADO = re.compile(r"PARLAMENTAR(?:ES)?\s*:\s*([A-Z][A-Z .]{4,38}?)\s*[(/,-]\s*BANCADA")


def citados(e: M.Emenda, emps: dict) -> list[str]:
    """Na emenda de bancada, o parlamentar que o empenho do Município escreve ao lado dela ("PARLAMENTAR: FULANO (BANCADA...")."""
    hs = (M.historico_chato(emps[n].historico) for n, _v in e.empenhos)
    return sorted({" ".join(p.capitalize() if len(p) > 2 else p.lower() for p in m[1].split()) for h in hs for m in _CITADO.finditer(h)})


def uniao(fed: dict[str, M.Emenda], lido: dict, emps: dict) -> None:
    """Os empenhos da União de cada emenda federal a quem tem sede em Goiânia, a ação como objeto e quem apoiou."""
    por: dict[str, list] = defaultdict(list)
    for x in lido.get("empenhos") or []:
        por[x["emenda"]].append(x)
    apoio: dict[str, list] = defaultdict(list)
    for x in lido.get("apoio") or []:
        apoio[x["emenda"]].append(x)
    autores = lido.get("autores") or {}
    for e in fed.values():
        cod = e.numero if len(e.numero) == 12 else f"{e.ano}{e.numero}" if e.ano else ""
        if not e.autor and re.fullmatch(r"\d{8}", e.numero):    # os quatro primeiros dígitos são o código do autor
            e.autor = autores.get(e.numero[:4], "")
            if e.autor:
                e.notas.append("O parlamentar vem do código do autor, os quatro primeiros dígitos do número da emenda, na tabela da União.")
        for x in sorted(por.get(cod, []), key=lambda r: (r["data"], r["documento"])):
            plano = "" if _PLANO_VAZIO.match(M.chato(x["plano"])) else x["plano"]
            e.origem_empenhos.append({"numero": x["empenho"], "data": x["data"], "valor": x["valor"], "credor": x["nome"], "cnpj": x["cnpj"],
                                      "objeto": _frase(x["acao"]) + (f": {_frase(plano)}" if plano else ""), "texto": "", "pago": 0.0, "primeiro": "", "ultimo": "",
                                      "sha256": M.sha(x), "fonte": "uniao", "orgao": x["orgao"], "documento": x["documento"]})
        e.indicou = sorted({x["apoiador"] for x in apoio.get(cod, [])}) or (citados(e, emps) if "BANCADA" in M.chato(e.autor) else [])
        if not e.finalidade and e.origem_empenhos:
            e.finalidade = "; ".join(list(dict.fromkeys(r["objeto"] for r in e.origem_empenhos))[:3])


# --- Os três dados ------------------------------------------------------------------------------------

def datas(e: M.Emenda, emps: dict) -> list[str]:
    """Os dias em que a emenda foi empenhada, por quem quer que seja, sem repetir."""
    return sorted({emps[n].data[:10] for n, _v in e.empenhos if emps[n].data} | {r["data"] for r in e.origem_empenhos if r["data"]})


def por_que_sem_data(e: M.Emenda, emps: dict) -> str:
    """Por que a data do empenho não aparece, em palavras diretas. Vazio quando ela aparece."""
    if datas(e, emps):
        return ""
    if e.esfera == "municipal":
        return f"sem empenho no Portal da Transparência; no painel: {e.situacao[:1].lower() + e.situacao[1:]}" if e.situacao else "sem empenho no Portal da Transparência"
    pagas = sorted(r["primeiro"] for r in e.origem_empenhos if r["primeiro"])
    if pagas:
        return f"o Estado não publica a data deste empenho; o primeiro pagamento foi em {'/'.join(reversed(pagas[0].split('-')))}"
    if e.esfera == "estadual":
        return "nenhum empenho nos dados que o Estado publica de 2026" if e.ano == M.EXERCICIO else "nenhum empenho publicado encontrado"
    return "a União não publica empenho com este número para quem tem sede em Goiânia"


def tres_dados(ems: list[M.Emenda], emps: dict) -> dict[str, int]:
    """Quantas têm o parlamentar, a data do empenho e o objeto, e quantas têm os três."""
    a, d, o = ([bool(e.autor) for e in ems], [bool(datas(e, emps)) for e in ems], [bool(e.finalidade) for e in ems])
    return {"com_parlamentar": sum(a), "com_data": sum(d), "com_objeto": sum(o), "com_os_tres": sum(all(t) for t in zip(a, d, o))}
