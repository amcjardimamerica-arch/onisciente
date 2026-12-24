"""Os dados da aba Portal da Prefeitura (portal.html): tudo o que o portal da transparência de Goiânia publica além
da despesa e da folha, que têm tela própria.

Pedido do titular de 24/12/2026: "Considere os dados abertos agora e extraia todas as informações faltantes ainda e
implante no Onisciente". As tabelas grandes (os pagamentos na ordem cronológica, por exemplo) não cabem dentro da
página: ela traz a contagem, a soma, a data e o código de integridade de cada uma, e abre a tabela inteira do arquivo
que o site publica ao lado (``portal/``), só quando a pessoa pede.

O que o portal só mostra a quem navega (o endereço que recusa o robô) entra com a marca "leitura de tela" e a data.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .. import RAIZ
from ..coletores import goiania_transweb as tw
from ..coletores import portal_goiania as P
from .base import limpa

TELAS = ("convenios_recebidos", "obras", "obras_paralisadas", "renuncia_receita", "padrao_remuneratorio", "documentos")


def _leitura(o, pasta: Path, nome: str) -> dict | None:
    arq = pasta / "leitura_tela" / f"{nome}.json"
    if not arq.exists():
        return None
    corpo = arq.read_bytes()
    d = json.loads(corpo)
    url = d.get("pagina") or d.get("pagina_do_portal") or ""
    d["fonte"] = o.externo(f"ptl:tela:{nome}", f"Portal da Prefeitura: {d.get('titulo') or nome}", url,
                           sha256=hashlib.sha256(corpo).hexdigest(), quando=str(d.get("lida_em_utc") or "")[:10],
                           nota="Leitura de tela: o endereço recusa o robô (HTTP 403) e abre no navegador comum. O texto foi "
                                "copiado da página e conferido linha a linha; o código é o do arquivo com a cópia.")
    return d


def _modulo(o, mod: dict, reg: dict, pasta: Path, anos: list[int]) -> dict:
    recs = reg.get("recortes") or {}
    lidos = {r: g for r, g in recs.items() if g.get("lido_em") and not g.get("erro")}
    ultimo = max((g["lido_em"] for g in lidos.values()), default="")
    chave = o.externo(f"ptl:{mod['id']}", f"Portal da Prefeitura: {mod['nome']}", reg.get("url", ""), quando=ultimo[:10],
                      sha256=next((g["sha256"] for g in lidos.values() if g["lido_em"] == ultimo), ""),
                      nota="Exportação da própria página. Cada período tem o seu código de integridade no índice da coleta.")
    por_ano: dict[str, dict] = {}
    for nome, a in sorted((reg.get("arquivos") or {}).items()):
        linhas = P.ler_jsonl(pasta / nome)
        for x in linhas:
            ano = x["_recorte"][:4]
            if ano == "tudo":
                d = tw.data_br(x.get(mod.get("data", ""), ""))
                ano = str(d.year) if d and d.year in anos else "outros"
            y = por_ano.setdefault(ano, {"n": 0, "v": 0.0})
            y["n"] += 1
            if mod.get("valor"):
                y["v"] += tw.valor_br(x.get(mod["valor"], "")) or 0.0
    for r, g in lidos.items():
        if g.get("resumo"):
            por_ano[r] = {"n": g["linhas"], "v": g["resumo"]["soma"]}
    falhas = [[r, g["erro"], (g.get("tentado_em") or "")[:10]] for r, g in recs.items() if g.get("erro")]
    return {"id": mod["id"], "n": mod["nome"], "f": chave, "u": reg.get("url", ""), "lido": ultimo,
            "anos": {k: {"n": v["n"], **({"v": round(v["v"], 2)} if mod.get("valor") else {})} for k, v in sorted(por_ano.items())},
            "arqs": [[k, a["linhas"], a["sha256"]] for k, a in sorted((reg.get("arquivos") or {}).items())],
            "cols": reg.get("colunas") or [], "vazios": sorted(r for r, g in lidos.items() if not g["linhas"]),
            **({"obs": mod["observacao"]} if mod.get("observacao") else {}), **({"falhas": falhas} if falhas else {}),
            **({"resumo": 1} if mod.get("so_resumo") else {})}


def dados(ctx, pasta: Path = P.PASTA) -> dict:
    cfg, ind, o = P.carregar_config(), P.carregar_indice(pasta), ctx.originais
    anos = cfg["anos"]
    mods = [_modulo(o, m, ind["modulos"].get(m["id"]) or {}, pasta, anos) for m in cfg["modulos"]]
    docs = []
    for m in cfg["documentos"]:
        reg = ind["documentos"].get(m["id"]) or {}
        ch = o.externo(f"ptl:doc:{m['id']}", f"Portal da Prefeitura: {m['nome']}", reg.get("url", ""), quando=(reg.get("lido_em") or "")[:10])
        docs.append({"n": m["nome"], "f": ch, "avisos": reg.get("avisos") or [],
                     "itens": [[x["grupo"], x["ano"], limpa(x["titulo"]), x["url"]] for x in reg.get("itens") or []],
                     **({"erro": reg["erro"]} if reg.get("erro") else {})})
    telas = {n: t for n in TELAS if (t := _leitura(o, pasta, n))}
    return {"anos": anos, "modulos": mods, "documentos": docs, "telas": telas, "faltas": cfg.get("faltas") or [],
            "alertas": alertas(telas), "atualizado": (ind.get("atualizado_em") or "")}


def alertas(telas: dict) -> list[dict]:
    """O que as próprias listas do portal dizem e pede conferência. Indício, nunca acusação."""
    out = []
    ob = telas.get("obras")
    if ob:
        def pct(x):
            return tw.valor_br(str(x).replace("%", "")) or 0.0
        cols = ob["colunas"]
        i_n, i_f, i_v, i_p, i_s = (cols.index(c) for c in ("Obra", "Previsão de Término", "Valor do Contrato", "Percentual Executado", "Status"))
        conc = [l for l in ob["linhas"] if l[i_s] == "Concluído" and pct(l[i_p]) < 95]
        if conc:
            out.append({"t": "Obra dada como concluída com execução parcial", "n": len(conc), "f": ob["fonte"],
                        "d": "O portal marca a obra como concluída e, na mesma linha, um percentual executado menor que 95%. Falta explicar o que ficou sem fazer ou corrigir o andamento.",
                        "l": [[l[i_n], l[i_p], l[i_v]] for l in conc]})
        lida = str(ob.get("lida_em_utc", ""))[:10]
        venc = [l for l in ob["linhas"] if l[i_s] == "Em Execução" and (d := tw.data_br(l[i_f])) and d.isoformat() < lida]
        if venc:
            out.append({"t": "Obra em execução com o prazo vencido", "n": len(venc), "f": ob["fonte"],
                        "d": f"A previsão de término já tinha passado na data da leitura ({lida[8:]}/{lida[5:7]}/{lida[:4]}) e a obra seguia em execução, sem nova data na lista.",
                        "l": [[l[i_n], l[i_p], "término previsto em " + l[i_f]] for l in venc]})
    pa = telas.get("obras_paralisadas")
    if pa and pa["linhas"]:
        c = pa["colunas"]
        out.append({"t": "Obra paralisada", "n": len(pa["linhas"]), "f": pa["fonte"],
                    "d": "A lista de obras paralisadas do próprio portal, com a data em que a Prefeitura diz que a obra volta.",
                    "l": [[l[c.index("Obra")], l[c.index("Percentual Executado")], "volta prevista para " + l[c.index("Data de Reinício")]] for l in pa["linhas"]]})
    re_ = telas.get("renuncia_receita")
    if re_:
        sem = [l for l in re_["linhas"] if l[re_["colunas"].index("Beneficiários")].strip() in ("", ".")]
        if sem:
            out.append({"t": "Renúncia de receita sem o beneficiário", "n": len(sem), "f": re_["fonte"],
                        "d": "A coluna Beneficiários traz só um ponto. Sem o nome ou a quantidade de beneficiados, a lista não diz quem deixou de pagar.", "l": []})
        alta = [l for l in re_["linhas"] if (tw.valor_br(l[re_["colunas"].index("Valor")]) or 0) > 1e9]
        if alta:
            out.append({"t": "Valor de renúncia fora de proporção", "n": len(alta), "f": re_["fonte"],
                        "d": "Uma linha por ano passa de 18 bilhões de reais, mais que o orçamento inteiro do Município; as outras ficam abaixo de meio bilhão. "
                             "Pode ser outra grandeza, como o valor dos imóveis. Não some como renúncia antes de a Prefeitura explicar.",
                        "l": [[l[0], l[1], "R$ " + l[2]] for l in alta]})
    cv = telas.get("convenios_recebidos")
    if cv:
        nums = [l[0].replace(" ", "") for l in cv["linhas"] if len(l) > 1]
        rep = sorted({l[0] for l in cv["linhas"] if len(l) > 1 and nums.count(l[0].replace(" ", "")) > 1})
        if rep:
            linhas = [l for l in cv["linhas"] if l[0] in rep]
            out.append({"t": "Convênio repetido com valores diferentes", "n": len(rep), "f": cv["fonte"],
                        "d": "O mesmo número aparece em duas linhas da lista de convênios recebidos, cada uma com um valor.",
                        "l": [[l[0], l[1], l[4]] for l in linhas]})
    return out


def contagem(d: dict) -> dict:
    return {"n": sum(a["n"] for a in d["alertas"]), "critica": 0,
            "rotulo": "ponto(s) do portal da Prefeitura a conferir"}
