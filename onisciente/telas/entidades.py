"""Os dados da tela Entidades que receberam emendas (entidades.html): uma ficha por entidade.

Pedido do titular de 25/12/2026: mapear as associações e entidades que receberam emendas, com o objeto, o valor, o
presidente, o contato e os outros dados públicos. Nenhuma conta nova: a tela parte da aba Emendas (``telas.emendas``) e
junta por CNPJ o que lá está por emenda. O valor de cada entidade é a parte dela (``conferencias.emendas.quem_recebeu``).
Pago ou recebido é outra etapa do mesmo dinheiro, e os dois nunca se somam.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from .. import partes as _partes
from ..conferencias import entidades as N
from ..conferencias.emendas_sislog import nome_da_cidade

ESCOLA = re.compile(r"\b(CONS(?:ELHO)?\.? ESC(?:OLAR)?|CAIXA ESCOLAR|CONSELHO GESTOR|UNIDADE EXECUTORA|ASSOCIACAO DE PAIS E MESTRES)\b")
_TIPOS = (("osc", re.compile(r"associa|funda[cç][aã]o privada|religios|organiza[cç][aã]o social|servi[cç]o social aut|sindical|cooperativa|partido", re.I)),
          ("pub", re.compile(r"municipio|p[uú]blic|autarquia|estado ou|orgao", re.I)))
TIPOS = {"osc": "Associação, fundação ou instituto", "esc": "Conselho ou caixa escolar", "sin": "Sindicato ou cooperativa",
         "pub": "Prefeitura, fundo ou órgão público", "emp": "Empresa que vendeu ou prestou serviço", "nd": "Natureza não lida"}


def tipo(natureza: str, nome: str) -> str:
    """O tipo pela natureza jurídica da Receita; o conselho escolar é associação privada e aparece à parte pelo nome."""
    if not natureza:
        return "nd"
    if re.search(r"sindical|cooperativa", natureza, re.I):
        return "sin"
    t = next((k for k, r in _TIPOS if r.search(natureza)), "emp")
    return "esc" if t == "osc" and ESCOLA.search(N.chato(nome)) else t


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
            "c": c, "t": tipo(x.get("na", ""), x.get("r") or x.get("n", "")), "l": ls, "no": len(do_ano),
            "v": round(sum(y[6] for y in do_ano), 2), "pg": round(sum(y[7] for y in do_ano), 2), "cd": cnaes.get(x.get("cn", ""), "")}
        d |= mapa.get(c, {})
        d["q"] = [q[:3] for q in d.get("q", [])]       # o CPF do dirigente, mesmo com asteriscos, não ajuda a falar com a entidade
        if d.get("mu"):
            d["mu"] = nome_da_cidade(d["mu"])
        out.append({k: v for k, v in d.items() if v not in ("", None, [])})
    out.sort(key=lambda d: (-d.get("v", 0), -d.get("pg", 0), d["c"]))
    com_ano = [d for d in out if d["no"]]
    por_tipo = {t: _resumo([d for d in com_ano if d["t"] == t]) for t in TIPOS}
    sem = [e for e in em["emendas"] if e.get("a") == ano and not e.get("qr")]
    chaves = em["chaves"] | {"mapa_oscs": f}
    return {"ano": ano, "chaves": chaves, "fontes": [{"fonte": k} for k in chaves.values()], "tipos": TIPOS,
            "alertas": avisos, "entidades": out, "resumo": por_tipo, "terceiro_setor": _resumo([d for d in com_ano if d["t"] in ("osc", "esc", "sin")]),
            "sem_cnpj": {"n": len(sem), "nomes": sorted({e["en"] for e in sem if e.get("en")})},
            "espelho": N.consulta_ao_sei(), "outras": N.leitura_das_outras(), "contato_lido": N.contato_lido_em(), "mapa_lido": N.mapa_lido_em()}


def _cnaes(con) -> dict[str, str]:
    """O nome de cada atividade econômica, da tabela da própria Receita."""
    if con is None or not _partes.tem_tabela(con, "cnpj_codigos"):
        return {}
    return dict(con.execute("SELECT codigo, descricao FROM cnpj_codigos WHERE tabela = 'Cnaes'"))


def _presidente(d: dict) -> bool:
    return any(re.search(r"presidente|diretor|administrador", q[1] or "", re.I) for q in d.get("q", [])) or bool(d.get("of", {}).get("pr"))


def para_o_arquivo(d: dict) -> dict[str, dict]:
    """O que o arquivo ``emendas.json`` ganha por entidade: a parte dela, as emendas e o que o Mapa das OSCs diz."""
    return {x["c"]: {"tipo": TIPOS[x["t"]], "emendas_no_ano": x.get("no", 0), "destinado": x.get("v", 0), "pago_ou_recebido": x.get("pg", 0),
                     "emendas": [y[0] for y in x["l"]], "atividade": x.get("cd", ""), "areas_de_atuacao": x.get("ar", []), "certificacoes": x.get("ce", [])}
            for x in d["entidades"]}


def _resumo(ds: list[dict]) -> dict:
    return {"n": len(ds), "emendas": sum(d["no"] for d in ds), "valor": round(sum(d.get("v", 0) for d in ds), 2),
            "pago": round(sum(d.get("pg", 0) for d in ds), 2), "presidente": sum(_presidente(d) for d in ds),
            "telefone": sum(bool(d.get("te") or d.get("es", {}).get("te") or d.get("of", {}).get("te")) for d in ds),
            "email": sum(bool(d.get("em") or d.get("es", {}).get("em") or d.get("of", {}).get("em")) for d in ds), "espelho": sum(bool(d.get("es")) for d in ds),
            "endereco": sum(bool(d.get("en")) for d in ds),
            "irregular": sum(d.get("s", "ATIVA") != "ATIVA" for d in ds),
            "cidades": len(Counter(d.get("mu") for d in ds if d.get("mu")))}
