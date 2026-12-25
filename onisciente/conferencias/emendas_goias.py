"""As emendas federais do estado inteiro, e só as que vão para Goiás (pedido do titular de 25/12/2026).

O arquivo da União diz o lugar de cada emenda individual e de bancada: entram as de lugar Goiás, com quem recebeu em cada
município. A de comissão sai como Nacional: dela entra só a parte que chegou a prefeitura, fundo, órgão ou entidade sem fins
lucrativos com sede em Goiás; a venda de empresa daqui não prova destino. Saem da aba as emendas de outros estados que só
pagaram alguém com sede em Goiânia.
"""

from __future__ import annotations

import re
from collections import defaultdict

from . import emendas as M
from .emendas_sislog import nome_da_cidade

_EMPRESA = re.compile(r"SOCIEDADE EMPRESARIA|SOCIEDADE ANONIMA|EMPRESARIO|EMPRESA |SOCIEDADE SIMPLES|SOCIEDADE UNIPESSOAL|EMPRESA PUBLICA")
_PUBLICO = re.compile(r"(?:FUNDO|MUNICIPIO|PREFEITURA|ESTADO DE GOIAS|ASSOCIACAO|SANTA CASA|FUNDACAO)\b")
LUGAR = "Destinada a Goiás"
PARTE = "De comissão: a parte que veio para Goiás"


def _cidades(nomes) -> list[str]:
    vazio = {"", "Múltiplo", "Sem Informação", "Sem informação", "Brasília"}
    return sorted({n for n in (nome_da_cidade(str(x or "")) for x in nomes) if n not in vazio})


def _receber(e: M.Emenda, linhas: list[dict], empenhos: list[dict]) -> None:
    """Quem recebeu em Goiás no ano, com a parte de cada um, no lugar do que a base só tinha de Goiânia."""
    por: dict[str, dict] = {}
    for x in linhas:
        f = por.setdefault(x["cnpj"], {"tipo": "recebido", "cnpj": x["cnpj"], "nome": x["nome"], "v": 0.0, "mes": "", "cidade": nome_da_cidade(x["municipio"])})
        f["v"] = round(f["v"] + x["recebido"], 2)
    velho = {f["cnpj"]: f.get("mes", "") for f in e.favorecidos if f["tipo"] == "recebido"}
    for c, f in por.items():
        f["mes"] = velho.get(c, "")
    e.favorecidos = [f for f in e.favorecidos if f["tipo"] != "recebido"] + sorted(por.values(), key=lambda f: -f["v"])
    e.recebido = round(sum(f["v"] for f in por.values()), 2) if por else None
    # Quem mais recebeu dá o nome à linha; sem recebimento ainda, quem teve o maior empenho.
    quem = {c: (f["v"], f["nome"], f["cidade"]) for c, f in por.items()}
    if not quem:
        for x in empenhos:
            v, *_ = quem.get(x["cnpj"], (0.0,))
            quem[x["cnpj"]] = (v + (x["valor"] or 0), x["nome"], nome_da_cidade(x.get("municipio") or ""))
    e.cnpj, e.como_cnpj, e.entidade = "", "", ""
    if quem:
        c, (_v, nome, cidade) = max(quem.items(), key=lambda q: (q[1][0], q[0]))
        e.cnpj, e.como_cnpj = c if len(c) == 14 else "", "emenda"
        e.entidade = nome + (f", {cidade}" if cidade and M.chato(cidade) not in M.chato(nome) else "") + (f" e mais {len(quem) - 1}" if len(quem) > 1 else "")


def _objeto(acoes) -> str:
    return "; ".join(dict.fromkeys(" ".join(str(a).split()).capitalize() for a in acoes))


def so_goias(fed: dict[str, M.Emenda], u: dict, lido: dict) -> tuple[dict, dict]:
    """Troca as federais do ano pelas de Goiás inteiro e tira as de outros estados. Devolve os empenhos que valem e a conta."""
    if not u.get("portal"):
        return lido, {}
    ano = M.EXERCICIO
    lugar: dict[str, list] = defaultdict(list)
    for x in u["portal"]["goias"]:
        lugar[x["codigo"]].append(x)
    recebeu: dict[str, list] = defaultdict(list)
    for x in u["portal"]["recebido_em_goias"]:
        if x["ano"] == ano and x["ano_da_emenda"] == ano:
            recebeu[x["codigo"]].append(x)
    empenhos: dict[str, list] = defaultdict(list)
    for x in lido.get("empenhos") or []:
        empenhos[x["emenda"]].append(x)
    fora = {"n": 0, "recebido": 0.0}
    for cod, e in list(fed.items()):
        fica = cod in lugar or not e.so_sede or M.chato(e.autor) == "BANCADA DE GOIAS" or (e.ano == ano and "COM" == M.chato(e.autor)[:3])
        if not fica:
            fora["n"] += 1
            fora["recebido"] = round(fora["recebido"] + (e.recebido or 0), 2)
            del fed[cod]
        elif e.so_sede and e.ano != ano:
            e.recorte = "Recebida em Goiânia, com lugar Goiás na fonte"
    for cod, linhas in lugar.items():
        if linhas[0]["ano"] != ano:
            continue
        e = fed.get(cod) or M.Emenda(id=f"F-{cod}", esfera="federal", ano=ano, numero=cod, autor=linhas[0]["autor"], origem="portal_uniao")
        fed[cod] = e
        e.recorte, e.tipo, e.autor = LUGAR, linhas[0]["modalidade"], linhas[0]["autor"]
        e.valor, e.notas, e.sha256 = round(sum(x["empenhado"] for x in linhas), 2), [], M.sha(linhas)
        e.area = _objeto(x["area"] for x in linhas)
        if not e.finalidade or e.finalidade == e.area:
            e.finalidade = _objeto(x["acao"] for x in linhas)
        _receber(e, recebeu.get(cod) or [], empenhos.get(cod) or [])
        e.cidades = _cidades([*(x["municipio"] for x in linhas), *(x["municipio"] for x in recebeu.get(cod) or []), *(x.get("municipio") for x in empenhos.get(cod) or [])])
    n_com, v_com = 0, 0.0
    autores = lido.get("autores") or {}
    comissoes = {c for c, ls in recebeu.items() if ls[0]["tipo"] == "comissao"} | {c for c in empenhos if autores.get(c[4:8], "").startswith("COM")}
    for cod in sorted(c for c in comissoes if c.startswith(str(ano)) and c not in lugar):
        rs = [x for x in recebeu.get(cod) or [] if not _EMPRESA.search(M.chato(x["natureza"]))]
        donos = {x["cnpj"] for x in rs}
        empresas = {x["cnpj"] for x in recebeu.get(cod) or []} - donos
        es = [x for x in empenhos.get(cod) or [] if x["cnpj"] in donos or (x["cnpj"] not in empresas and _PUBLICO.match(M.chato(x["nome"])) and x.get("municipio") != "BRASILIA")]
        empenhos[cod] = es
        if not rs and not es:
            if cod in fed:
                fora["n"] += 1
                fora["recebido"] = round(fora["recebido"] + (fed.pop(cod).recebido or 0), 2)
            continue
        autor = next((x["autor"] for x in recebeu.get(cod) or []), "") or autores.get(cod[4:8], "")
        e = fed.get(cod) or M.Emenda(id=f"F-{cod}", esfera="federal", ano=ano, numero=cod, autor=autor, origem="portal_uniao")
        fed[cod] = e
        e.recorte, e.tipo, e.autor = PARTE, e.tipo or "Emenda de Comissão", e.autor or autor
        _receber(e, rs, es)
        e.valor = round(max(sum(x["valor"] for x in es), e.recebido or 0), 2)
        e.notas = ["Valor: o empenhado a prefeituras, fundos e entidades com sede em Goiás. A emenda inteira é nacional."]
        e.sha256 = M.sha([*rs, *es])
        if not e.finalidade or e.finalidade == e.area:
            e.finalidade = _objeto(x["acao"] for x in es)
        e.cidades = _cidades([*(x["municipio"] for x in rs), *(x.get("municipio") for x in es)])
        n_com, v_com = n_com + 1, v_com + e.valor
    for e in fed.values():
        if e.ano != ano and not e.cidades:
            e.cidades = ["Goiânia"]
    com_lugar = [e for e in fed.values() if e.ano == ano and e.recorte == LUGAR]
    return lido | {"empenhos": [x for ls in empenhos.values() for x in ls]}, {
        "fora": fora, "lugar": {"n": len(com_lugar), "v": round(sum(e.valor or 0 for e in com_lugar), 2)}, "comissao": {"n": n_com, "v": round(v_com, 2)}}
