"""Se todas as emendas foram levantadas, e quanto cada lei orçamentária traz para Goiás (pedido do titular de 24/12/2026).

Três contas, cada uma com a fonte: o que a norma destina a emenda em cada fonte, o que a lei de cada ano traz para Goiás
(o estado inteiro, com Goiânia destacada) e a diferença entre a aba e o total oficial de 2026. O que é autorizado, o que é
empenhado e o que é pago nunca se somam. O dinheiro de Goiás fora de Goiânia fica só aqui, fora das somas da cidade.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import yaml

from .. import RAIZ

NORMAS = RAIZ / "config" / "emendas_normas.yml"
UNIAO = RAIZ / "dados" / "onisciente" / "emendas" / "uniao_goias.json"
PRIMEIROS = (2024, 2025, 2026)
NOMES = {"individual": "individuais", "bancada": "de bancada", "comissao": "de comissão", "relator": "de relator"}


def milhoes(v: float) -> str:
    if 0 < abs(v) < 1e6:
        return f"R$ {v / 1e3:.0f} mil"
    return f"R$ {v / 1e6:.1f} milhões".replace(".", ",")


def carregar(normas: Path = NORMAS, uniao: Path = UNIAO) -> tuple[dict, dict]:
    return (yaml.safe_load(normas.read_text(encoding="utf-8")),
            json.loads(uniao.read_text(encoding="utf-8")) if uniao.exists() else {})


def _por(linhas: list[dict], **filtro) -> dict[str, float]:
    s: dict[str, float] = defaultdict(float)
    for x in linhas:
        if all(x.get(k) == v for k, v in filtro.items()):
            for k, v in x.items():
                if isinstance(v, float):
                    s[k] += v
    return {k: round(v, 2) for k, v in s.items()}


def anos_lidos(u: dict) -> tuple[int, ...]:
    """Os três primeiros exercícios e os que a leitura da União já trouxe depois deles (R-02, 2027 continua)."""
    lidos = {x["ano"] for x in (u.get("lei") or {}).get("pais") or []}
    return tuple(sorted(set(PRIMEIROS) | {a for a in lidos if a > PRIMEIROS[-1]}))


def da_norma(cfg: dict, u: dict) -> list[dict]:
    """Por fonte e por ano: a receita de base, o que o percentual dá e o que a lei autorizou, empenhou e pagou."""
    rcl, saida = cfg["receitas"]["uniao"], []
    for f in cfg["fontes"]:
        anos = []
        for a in anos_lidos(u):
            if f["esfera"] == "federal":
                v = _por(u["lei"]["pais"], ano=a, tipo=f["id"])
                base = rcl.get((f.get("receita_do_ano") or {}).get(a))
                x = {"a": a, "base": base, "dv": f.get("limite", {}).get(a), "au": v.get("autorizado"), "em": v.get("empenhado"), "pg": v.get("pago")}
            else:
                c = f["anos"].get(a) or {}
                x = {"a": a, "base": c.get("receita"), "au": c.get("autorizado"), "em": c.get("empenhado"), "pg": c.get("pago"),
                     "nt": c.get("nota"), "url": c.get("url"), "ap": 1 if c.get("aproximado") else None}
            if x["base"] and f["percentual"]:
                x["dv"] = round(x["base"] * f["percentual"] / 100, 2)
            anos.append({k: v for k, v in x.items() if v is not None})
        saida.append({"id": f["id"], "e": f["esfera"][0], "t": f["titulo"], "r": f["regra"], "p": f["percentual"], "n": f["norma"], "u": f["url"], "anos": anos})
    return saida


def para_goias(cfg: dict, u: dict, municipal: dict) -> list[dict]:
    """Por ano, o que cada lei traz para o estado inteiro. A comissão fica sem autorizado: a lei federal a deixa como
    "Nacional", e só o recebimento diz que ela chegou a Goiás."""
    por_id, saida = {f["id"]: f for f in cfg["fontes"]}, []
    for a in anos_lidos(u):
        linhas = []
        for t in ("individual", "bancada"):
            v = _por(u["lei"]["goias"], ano=a, tipo=t)
            linhas.append({"t": f"União, {NOMES[t]}", "e": "f", "au": v.get("autorizado", 0), "em": v.get("empenhado", 0), "pg": v.get("pago", 0)})
        linhas.append({"t": "União, de comissão", "e": "f", "nt": "A lei federal não diz o estado: a verba sai como Nacional."})
        e, m = por_id["estado"]["anos"].get(a) or {}, por_id["municipio"]["anos"].get(a) or {}
        linhas.append({"t": "Estado de Goiás", "e": "e", "au": e.get("autorizado"), "pg": e.get("pago"), "ap": 1 if e.get("aproximado") else None})
        m = {"t": "Município de Goiânia", "e": "m", "au": m.get("autorizado")}
        if a == 2026:
            m |= {"em": municipal.get("empenhado"), "pg": municipal.get("pago")}
        linhas.append(m)
        rec = u["portal"]["recebido_em_goias"]
        recebido = [{"t": NOMES[t], "gyn": round(sum(x["recebido"] for x in rec if x["ano"] == a and x["tipo"] == t and x["municipio"].upper() == "GOIÂNIA"), 2),
                     "resto": round(sum(x["recebido"] for x in rec if x["ano"] == a and x["tipo"] == t and x["municipio"].upper() != "GOIÂNIA"), 2)}
                    for t in NOMES]
        saida.append({"a": a, "l": [{k: v for k, v in x.items() if v is not None} for x in linhas],
                      "uniao": round(sum(x.get("au", 0) for x in linhas if x["e"] == "f"), 2), "rec": recebido,
                      "antes": round(sum(x["recebido"] for x in rec if x["ano"] == a and x["ano_da_emenda"] < a), 2)})
    return saida


def lista_do_estado(anexo: dict, destino: dict | None = None) -> dict | None:
    """A lista das emendas estaduais, versão por versão, e o que mudou para Goiânia desde a primeira que lemos."""
    vs = anexo.get("versoes") or []
    if not vs:
        return None
    return {"v": [{"t": v["nome"], "n": v["norma"], "d": v["data"], "u": v["url"], "q": v["total"]["linhas"], "to": v["total"]["valor"],
                   "ad": v["a_definir"]["valor"], "gy": v["goiania"]["valor"], "ng": v["goiania"]["linhas"], "ou": v["outras"]["valor"]} for v in vs],
            "de": destino, "desde": anexo.get("mudancas_desde", ""),
            "m": [[x["numero"], x["autor"], float(x["valor"]), x["tipo"], x["antes"]["beneficiario"], x["antes"]["localizacao"],
                   x["agora"]["beneficiario"], x["agora"]["localizacao"]] for x in anexo.get("mudancas") or []]}


def _deputados(est: dict, resumo: dict, d: dict) -> dict:
    """As estaduais do estado inteiro: a lista da lei contra o que o sistema do Estado já indica; sem a leitura dele, a lista da lei."""
    if not d.get("inteiro"):
        return {"t": "Emendas dos deputados estaduais", "of": est["total"]["valor"], "ab": resumo["valor"], "s": "falta",
                "p": f"A lista mais nova do Estado ainda traz {milhoes(est['a_definir']['valor'])} como A DEFINIR."}
    sd = {k: v["valor"] for k, v in (resumo.get("sedes") or {}).items()}
    falta = f"Restam {milhoes(d['falta'])} de emendas ainda sem indicação completa." if d["falta"] >= 50000 else "Nada falta."
    return {"t": "Emendas dos deputados estaduais, estado inteiro", "of": est["total"]["valor"], "ab": resumo["valor"], "s": "ok",
            "p": f"O sistema de emendas do Estado, lido em {'/'.join(reversed(d['lida_em'].split('-')))}, traz {milhoes(d['inteiro']['tudo'])} com beneficiário e município, em "
                 f"{d['cidades']} cidades, e tudo está nesta aba. {falta} Em Goiânia estão registrados {milhoes(d['inteiro']['goiania'])}: "
                 f"{milhoes(sd.get('goiania', 0))} de entidade com sede na capital, {milhoes(sd.get('orgao', 0))} de órgão do Estado e {milhoes(sd.get('fora', 0))} "
                 f"de entidade com sede em outra cidade."}


def _diferenca_da_uniao(u: dict, autorizado: float, aba: float) -> str:
    """O empenhado com lugar Goiás no Portal contra o autorizado com lugar Goiás na lei. Os dois arquivos não marcam o lugar
    igual: desde 30/12/2026 o Portal traz em Goiás mais do que a lei escreveu ali."""
    if aba <= autorizado:
        return "A diferença é o que a lei autoriza e a União ainda não empenhou."
    na_lei = sum(x["empenhado"] for x in u["lei"]["goias"] if x["ano"] == 2026)
    return (f"O valor passa do autorizado em {milhoes(aba - autorizado)} porque o Portal da Transparência marca com lugar Goiás mais do que a lei: "
            f"só nas que a lei já trazia em Goiás, o empenhado é de {milhoes(na_lei)}.")


def _da_uniao(u: dict, resumo: dict, f: dict | None) -> list[dict]:
    """As federais: o que a lei autoriza com lugar Goiás contra o que a União já empenhou, e a parte das comissões."""
    go = round(sum(x["autorizado"] for x in u["lei"]["goias"] if x["ano"] == 2026), 2)
    if not f:
        return [{"t": "Emendas federais com Goiás escrito na lei", "of": go, "ab": resumo["federal"]["valor"], "s": "parte",
                 "p": "A lei federal escreve quase sempre Estado de Goiás, sem a cidade."}]
    return [{"t": "Emendas federais com lugar Goiás", "of": go, "ab": f["lugar"]["v"], "s": "ok",
             "p": f"As {f['lugar']['n']} emendas individuais e de bancada que a União publica com lugar Goiás estão na aba, com o valor empenhado. {_diferenca_da_uniao(u, go, f['lugar']['v'])} "
                  f"Somam-se a elas {f['comissao']['n']} emendas de comissão, com {milhoes(f['comissao']['v'])}: a lei as traz como nacionais, e aqui entra só "
                  f"a parte que veio para prefeitura, fundo ou entidade sem fins lucrativos de Goiás. Saíram da aba {f['fora']['n']} emendas de outros estados, que só pagaram alguém com sede em Goiânia."}]


def _sumidas(l: list[dict]) -> str:
    """As emendas da lei que saíram do painel da Prefeitura sem que outra do mesmo vereador recebesse o valor."""
    if not l:
        return ""
    quais = ", ".join(f"{x['n']} ({milhoes(x['v'])})" for x in l)
    return f"Saíram do painel da Prefeitura, sem o valor aparecer em outra emenda do mesmo vereador: {quais}. "


def _diferenca_do_painel(d: float) -> str:
    """O que separa o painel da Prefeitura do total da lei, no dia da leitura."""
    if abs(d) < 5:
        return f"A diferença, de {abs(d):.0f} reais, é de arredondamento do painel."
    return (f"A aba soma {milhoes(abs(d))} {'a mais' if d > 0 else 'a menos'} do que a lei: valores de emendas "
            "foram mudados depois da lei.")


def levantado(cfg: dict, u: dict, resumo: dict, anexo: dict, destino: dict | None = None, federal: dict | None = None) -> list[dict]:
    """A aba contra o total oficial de 2026: quanto falta, e por quê."""
    est, oficial_m = anexo["versoes"][-1], next(f for f in cfg["fontes"] if f["id"] == "municipio")["anos"][2026]["autorizado"]
    return [
        {"t": "Emendas dos vereadores", "of": oficial_m, "ab": resumo["municipal"]["valor"], "s": "ok",
         "p": "As 977 emendas da lei estão na aba. " + _sumidas(resumo["municipal"].get("sumidas") or [])
              + _diferenca_do_painel(resumo["municipal"]["valor"] - oficial_m)},
        _deputados(est, resumo["estadual"], destino or {}),
        *_da_uniao(u, resumo, federal),
    ]


def lista_de_goias(u: dict) -> list[list]:
    """As emendas federais com o lugar Goiás, de 2024 a 2026: [ano, tipo, autor, código, município, ação, empenhado, pago]. O pago
    soma o do ano e os restos pagos depois."""
    soma: dict[tuple, list] = {}
    for x in u["portal"]["goias"]:
        k = (x["ano"], x["tipo"], x["autor"], x["codigo"], x["municipio"] if x["municipio"].lower() not in ("múltiplo", "sem informação") else "")
        s = soma.setdefault(k, [set(), 0.0, 0.0])
        s[0].add(x["acao"].capitalize())
        s[1] += x["empenhado"]
        s[2] += x["pago"] + x["restos_pagos"]
    return sorted(([*k, "; ".join(sorted(a)), round(e, 2), round(p, 2)] for k, (a, e, p) in soma.items()), key=lambda x: (-x[0], -x[6]))


def quadro(resumo: dict, anexo: dict, destino: dict | None = None, federal: dict | None = None) -> dict | None:
    cfg, u = carregar()
    if not u:
        return None
    return {"lido": u["lida_em"], "arquivo": u["portal"]["arquivo_de"][:10], "receita": {"t": cfg["receitas"]["fonte"], "u": cfg["receitas"]["url"]},
            "norma": da_norma(cfg, u), "goias": para_goias(cfg, u, resumo["municipal"]), "levantado": levantado(cfg, u, resumo, anexo, destino, federal),
            "estado": lista_do_estado(anexo, destino),
            "lista": lista_de_goias(u)}
