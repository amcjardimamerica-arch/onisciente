"""Os dados da tela Entidades que receberam emendas (entidades.html): uma ficha por entidade.

Pedido do titular de 25/12/2026: mapear as associações e entidades que receberam emendas, com o objeto, o valor, o
presidente, o contato e os outros dados públicos. Nenhuma conta nova: a tela parte da aba Emendas (``telas.emendas``) e
junta por CNPJ o que lá está por emenda. O valor de cada entidade é a parte dela (``conferencias.emendas.quem_recebeu``).
Pago ou recebido é outra etapa do mesmo dinheiro, e os dois nunca se somam.

Pedidos do titular de 27/12/2026: a lista é só das organizações da sociedade civil ("Remova sindicatos também") e, depois,
"Volte as cooperativas e sistema S": a cooperativa e o serviço social autônomo voltaram, com o tipo deles à vista. Órgão público, sindicato,
conselho escolar e empresa ficam fora dela e seguem na aba Emendas e no ``emendas.json``, que contam todo o dinheiro.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from .. import partes as _partes
from ..conferencias import entidades as N
from ..conferencias.emendas_sislog import nome_da_cidade

# O braço da escola pública: o conselho, a caixa escolar, a associação de pais e mestres, a coordenação regional de educação.
ESCOLA = re.compile(r"\b(CONS(?:ELHO)?\.? ESC(?:OLAR)?|CAIXA ESCOLAR|CONSELHO GESTOR|UNIDADE EXECUTORA|CONSELHO MUNICIPAL DA ESCOLA|ASSOCIACAO DE PAIS E MESTRES"
                    r"|COLEGIO ESTADUAL|ESCOLA ESTADUAL|ESCOLA MUNICIPAL|COORDENACAO REGIONAL DE EDUCACAO)\b")
_OSC = re.compile(r"associa|funda[cç][aã]o privada|religios|organiza[cç][aã]o social", re.I)
_PUB = re.compile(r"municipio|p[uú]blic|autarquia|estado ou|orgao", re.I)
TIPOS = {"osc": "Associação, fundação ou instituto", "esc": "Conselho escolar ou unidade executora de órgão público", "sin": "Sindicato", "coo": "Cooperativa",
         "ssa": "Serviço social autônomo", "pub": "Prefeitura, fundo ou órgão público", "emp": "Empresa que vendeu ou prestou serviço", "nd": "Natureza não lida"}
# Quem entra na lista: as organizações da sociedade civil, as cooperativas e o Sistema S.
NA_LISTA = ("osc", "coo", "ssa")
# O que fica fora da lista, no plural, na ordem em que a tela diz.
FORA = {"pub": "órgãos públicos", "sin": "sindicatos", "esc": "conselhos escolares e unidades executoras de órgão público",
        "emp": "empresas", "nd": "sem natureza jurídica lida"}


def tipo(natureza: str, nome: str, fantasia: str = "") -> str:
    """O tipo pela natureza jurídica da Receita e, onde ela não basta, pelo nome.

    Pedido do titular de 27/12/2026 ("Deve ser OSCs apenas. Remova sindicatos também"): "osc" é a entidade privada sem fins
    lucrativos da Lei 13.019/2014, artigo 2º, I. O sindicato registrado como associação é sindicato; o conselho escolar é
    associação privada só no registro; da cooperativa, só a social conta como OSC."""
    if not natureza:
        return "nd"
    n = N.chato(nome).upper()
    if re.search(r"sindical", natureza, re.I) or re.match(r"SINDICATO\b", n):
        return "sin"
    if re.search(r"cooperativa", natureza, re.I):
        return "osc" if "COOPERATIVA SOCIAL" in n else "coo"
    if re.search(r"servi[cç]o social aut", natureza, re.I):
        return "ssa"
    if _OSC.search(natureza):
        return "esc" if ESCOLA.search(n) or re.match(r"(COLEGIO|ESCOLA) (ESTADUAL|MUNICIPAL)\b", N.chato(fantasia).upper()) else "osc"
    return "pub" if _PUB.search(natureza) else "emp"


def _papel(e: dict, c: str, emps: dict) -> str:
    """Como a entidade aparece na emenda: a indicada pela fonte, quem a União pagou ou o credor do Município."""
    if c == e.get("c"):
        return "i"
    if any(f[1] == c for f in e.get("fv", [])):
        return "u"
    if any(emps[x[0]][3] == c for x in e.get("em", [])):
        return "m"
    return "c" if e["e"] == "f" else "o"


def _objeto(e: dict, c: str, emps: dict) -> str:
    """O objeto da parte desta entidade: o da parceria dela, o do empenho em nome dela ou o da emenda."""
    da_uniao = [f[5] for f in e.get("fv", []) if f[1] == c and len(f) > 5 and f[5]]
    na_origem = [x[5] for x in e.get("oe", []) if x[4] == c and x[5]]
    do_municipio = [emps[x[0]][11] for x in e.get("em", []) if emps[x[0]][3] == c]
    if c == e.get("c"):
        return e.get("fi") or e.get("ob") or next(iter(na_origem + do_municipio), "")
    return next(iter(da_uniao + na_origem + do_municipio), "") or e.get("fi") or ""


def _dias(e: dict, c: str, emps: dict) -> list[str]:
    """As datas de empenho em nome desta entidade; se nenhum empenho a traz como credora, as da emenda."""
    d = {x[1] for x in e.get("oe", []) if x[4] == c and x[1]} | {emps[x[0]][0][:10] for x in e.get("em", []) if emps[x[0]][3] == c}
    return sorted(d) if d else (e.get("da") or [] if c == e.get("c") else [])


def dados(ctx, em: dict) -> dict:
    """``em``: o que ``telas.emendas.dados`` devolveu."""
    emps, cad, ano = em["empenhos"], em["entidades"], em["ano"]
    avisos = {a["id"]: [a["t"], a["d"]] for a in em["alertas"] if a["g"] != "sem_dado"}
    linhas: dict[str, list] = defaultdict(list)
    for e in em["emendas"]:
        for c, v, p in e.get("qr", []):
            linhas[c].append([e["i"], e["e"], e.get("a"), e.get("n", ""), e.get("au", ""), _objeto(e, c, emps), 0 if e.get("su") else v, p,
                              _papel(e, c, emps), _dias(e, c, emps), 1 if e.get("su") else 0, (e.get("ic") or [])[:6],
                              [a for a in e.get("al", []) if a in avisos] if c == e.get("c") else []])
    mapa, cnaes = N.mapa(), _cnaes(ctx.con)
    f = ctx.originais.externo("ent:mapa", "Mapa das Organizações da Sociedade Civil (Ipea)", N.PAGINA_DO_MAPA, quando=N.mapa_lido_em(),
                              nota="A base que o Ipea publica para baixar: a área de atuação e as certificações federais de cada entidade.")
    out = []
    for c, ls in linhas.items():
        x = cad.get(c) or {"n": ""}
        do_ano = [y for y in ls if y[2] == ano]
        ls.sort(key=lambda y: (y[2] != ano, -max(y[6], y[7])))
        d = {k: v for k, v in x.items() if k != "h"} | {
            "c": c, "t": tipo(x.get("na", ""), x.get("r") or x.get("n", ""), x.get("f", "")), "l": ls, "no": len(do_ano),
            "v": round(sum(y[6] for y in do_ano), 2), "pg": round(sum(y[7] for y in do_ano), 2), "cd": cnaes.get(x.get("cn", ""), "")}
        d |= mapa.get(c, {})
        d["q"] = [q[:3] for q in d.get("q", [])]       # o CPF do dirigente, mesmo com asteriscos, não ajuda a falar com a entidade
        if d.get("mu"):
            d["mu"] = nome_da_cidade(d["mu"])
        if d["t"] in NA_LISTA:
            x["oc"] = 1             # a aba Emendas só leva à ficha de quem está nesta lista
        out.append({k: v for k, v in d.items() if v not in ("", None, [])})
    out.sort(key=lambda d: (-d.get("v", 0), -d.get("pg", 0), d["c"]))
    oscs = [d for d in out if d["t"] in NA_LISTA]
    com_ano = [d for d in oscs if d["no"]]
    fora = Counter(d["t"] for d in out if d["no"] and d["t"] not in NA_LISTA)
    por_area: dict[str, list[dict]] = defaultdict(list)
    for d in com_ano:
        for a in d.get("ar") or ["Sem área no Mapa das OSCs"]:
            por_area[a].append(d)
    areas = [[a, len(ds), round(sum(d.get("v", 0) for d in ds), 2), round(sum(d.get("pg", 0) for d in ds), 2)] for a, ds in por_area.items()]
    sem = [e for e in em["emendas"] if e.get("a") == ano and not e.get("qr")]
    chaves = em["chaves"] | {"mapa_oscs": f}
    return {"ano": ano, "chaves": chaves, "fontes": [{"fonte": k} for k in chaves.values()], "alertas": avisos,
            "entidades": oscs, "resumo": _resumo(com_ano), "areas": sorted(areas, key=lambda a: (-a[2], a[0])),
            "fora": [[FORA[t], fora[t]] for t in FORA if fora[t]], "todas": out,
            "sem_cnpj": {"n": len(sem), "nomes": sorted({e["en"] for e in sem if e.get("en")})},
            "espelho": N.consulta_ao_sei(), "outras": N.leitura_das_outras() | {"entidades": sum(bool(d.get("of")) for d in oscs)}, "contato_lido": N.contato_lido_em(), "mapa_lido": N.mapa_lido_em()}


def _cnaes(con) -> dict[str, str]:
    """O nome de cada atividade econômica, da tabela da própria Receita."""
    if con is None or not _partes.tem_tabela(con, "cnpj_codigos"):
        return {}
    return dict(con.execute("SELECT codigo, descricao FROM cnpj_codigos WHERE tabela = 'Cnaes'"))


def _presidente(d: dict) -> bool:
    return any(re.search(r"presidente|diretor|administrador", q[1] or "", re.I) for q in d.get("q", [])) or bool(d.get("of", {}).get("pr"))


def para_o_arquivo(d: dict) -> dict[str, dict]:
    """O que o arquivo ``emendas.json`` ganha por entidade, inclusive as que não são OSC: a parte dela, as emendas e o que o Mapa das OSCs diz."""
    return {x["c"]: {"tipo": TIPOS[x["t"]], "osc": x["t"] == "osc", "na_lista": x["t"] in NA_LISTA, "emendas_no_ano": x.get("no", 0), "destinado": x.get("v", 0), "pago_ou_recebido": x.get("pg", 0),
                     "emendas": [y[0] for y in x["l"]], "atividade": x.get("cd", ""), "areas_de_atuacao": x.get("ar", []), "certificacoes": x.get("ce", [])}
            for x in d["todas"]}


def _resumo(ds: list[dict]) -> dict:
    return {"n": len(ds), "emendas": sum(d["no"] for d in ds), "valor": round(sum(d.get("v", 0) for d in ds), 2),
            "pago": round(sum(d.get("pg", 0) for d in ds), 2), "presidente": sum(_presidente(d) for d in ds),
            "telefone": sum(bool(d.get("te") or d.get("es", {}).get("te") or d.get("of", {}).get("te")) for d in ds),
            "email": sum(bool(d.get("em") or d.get("es", {}).get("em") or d.get("of", {}).get("em")) for d in ds), "espelho": sum(bool(d.get("es")) for d in ds),
            "endereco": sum(bool(d.get("en")) for d in ds),
            "irregular": sum(d.get("s", "ATIVA") != "ATIVA" for d in ds),
            "cidades": len(Counter(d.get("mu") for d in ds if d.get("mu")))}
