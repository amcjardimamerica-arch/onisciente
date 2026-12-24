"""Coerência do pago do portal com a matriz de saldos contábeis (requisito 193).

O pago que o portal da Prefeitura publica (``despesa_eventos``, tipo pagamento) é confrontado com o pago da
MSC entregue ao SICONFI: conta 6221304 (pago do exercício) mais 6314 e 6322 (restos a pagar pagos), sempre
sem a modalidade 91 (intraorçamentária), que o portal também deixa de fora.

Antes de julgar, a diferença é separada em três partes, porque cada uma tem causa e consequência próprias:

* fora do portal: o pago do Poder Legislativo (poder/órgão da MSC que começa por 2). A Câmara não entra no
  portal da Prefeitura e a MSC é consolidada do Município; não é pagamento ausente do portal do Executivo.
* diferença de data: o que sai de um mês e entra em outro. Medida, por natureza da despesa, como a soma das
  diferenças mensais em valor absoluto menos a diferença líquida, dividida por dois (o valor deslocado).
* pagamento ausente ou a mais: a diferença líquida do Executivo que sobra depois disso, por ano, no
  acumulado dos meses comparados e por natureza da despesa.

O verificador julga só a parte ausente ou a mais: o pago do Executivo é coerente se a diferença líquida
acumulada e a de cada ano ficam dentro da tolerância. A diferença de data entra como informação.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict

from .. import partes as _partes

SOMA = "sum(case when natureza_conta = 'C' then valor else -valor end)"
CONTAS_DO_PAGO = ("6221304%", "6314%", "6322%")
TOLERANCIA = 0.01          # 1% do pago da MSC, no acumulado e em cada ano
MINIMO_POR_NATUREZA = 1_000_000.0


def _meses_comparaveis(con: sqlite3.Connection, comeco: str) -> tuple[list[str], list[str]]:
    """Os meses entregues na MSC entre o primeiro e o último mês que as duas fontes têm, e, entre eles, os que o
    portal não traz. Um mês que só a MSC tem fica na conta com o portal em zero: tirá-lo esconderia justamente
    o pagamento ausente (revisão do PR 32)."""
    msc = {r[0] for r in con.execute("select distinct mes from msc_itens where mes >= ?", (comeco,))}
    portal = {r[0] for r in con.execute(
        "select distinct substr(data, 1, 7) from despesa_eventos where tipo = 'pagamento' and data >= ?", (comeco,))}
    comuns = msc & portal
    if not comuns:
        return [], []
    de, ate = min(comuns), max(comuns)
    meses = sorted(m for m in msc | portal if de <= m <= ate)
    return meses, sorted(m for m in meses if m not in portal)


def _meses_sem_msc(con: sqlite3.Connection, meses: list[str]) -> list[str]:
    msc = {r[0] for r in con.execute("select distinct mes from msc_itens")}
    return [m for m in meses if m not in msc]


def medir(con: sqlite3.Connection | None, *, comeco: str = "2024-01", tolerancia: float = TOLERANCIA) -> dict | None:
    """A medida completa, ou None se o banco não tem as duas fontes."""
    if con is None or not (_partes.tem_tabela(con, "msc_itens") and _partes.tem_tabela(con, "despesa_eventos")):
        return None
    meses, sem_portal = _meses_comparaveis(con, comeco)
    if not meses:
        return None
    sem_msc = _meses_sem_msc(con, meses)   # mês do portal que a MSC não entregou: o pago dele fica na conta
    marcas = ",".join("?" for _ in meses)
    contas = " or ".join("conta_contabil like ?" for _ in CONTAS_DO_PAGO)
    msc: dict[tuple[str, str], float] = defaultdict(float)
    legislativo: dict[str, float] = defaultdict(float)
    for mes, poder, nat, v in con.execute(
            f"select mes, substr(coalesce(poder_orgao, ''), 1, 1), substr(coalesce(natureza_despesa, ''), 1, 8), "
            f"{SOMA} from msc_itens where ({contas}) and substr(coalesce(natureza_despesa, ''), 3, 2) != '91' "
            f"and mes in ({marcas}) group by 1, 2, 3", [*CONTAS_DO_PAGO, *meses]):
        if poder == "2":
            legislativo[mes[:4]] += v or 0.0
        else:
            msc[(mes, nat)] += v or 0.0
    portal: dict[tuple[str, str], float] = defaultdict(float)
    for mes, nat, v in con.execute(
            "select substr(data, 1, 7), substr(coalesce(elemento, ''), 1, 8), sum(valor) from despesa_eventos "
            "where tipo = 'pagamento' and substr(coalesce(elemento, ''), 3, 2) != '91' group by 1, 2"):
        if mes in meses:
            portal[(mes, nat)] += v or 0.0
    naturezas = sorted({n for _, n in msc} | {n for _, n in portal})

    def bloco(ms: list[str]) -> dict:
        m = sum(msc[(x, n)] for x in ms for n in naturezas)
        p = sum(portal[(x, n)] for x in ms for n in naturezas)
        por_mes = {x: sum(portal[(x, n)] - msc[(x, n)] for n in naturezas) for x in ms}
        msc_mes = {x: sum(msc[(x, n)] for n in naturezas) for x in ms}
        data = 0.0
        diferencas = []
        for n in naturezas:
            d = [portal[(x, n)] - msc[(x, n)] for x in ms]
            liquida = sum(d)
            data += (sum(abs(v) for v in d) - abs(liquida)) / 2
            if abs(liquida) >= MINIMO_POR_NATUREZA:
                diferencas.append({"natureza": n, "msc": round(sum(msc[(x, n)] for x in ms), 2),
                                   "portal": round(sum(portal[(x, n)] for x in ms), 2), "diferenca": round(liquida, 2)})
        diferencas.sort(key=lambda r: r["diferenca"])
        pct_mes = {x: (por_mes[x] / msc_mes[x] if msc_mes[x] else (0.0 if abs(por_mes[x]) < 0.005 else 1.0))
                   for x in ms}
        pior = min(pct_mes, key=pct_mes.get) if pct_mes else None
        melhor = max(pct_mes, key=pct_mes.get) if pct_mes else None
        # MSC em zero: só o portal em zero empata; qualquer valor contra zero não tem proporção e reprova
        proporcao = round((p - m) / m, 6) if m else (0.0 if abs(p) < 0.005 else None)
        return {"meses": len(ms), "msc": round(m, 2), "portal": round(p, 2), "diferenca": round(p - m, 2),
                "proporcao": proporcao, "diferenca_de_data": round(data, 2),
                "mes_mais_abaixo": [pior, round(pct_mes[pior], 6)] if pior else None,
                "mes_mais_acima": [melhor, round(pct_mes[melhor], 6)] if melhor else None,
                "naturezas": diferencas}

    anos = {a: bloco([x for x in meses if x.startswith(a)]) for a in sorted({x[:4] for x in meses})}
    for a, b in anos.items():
        b["fora_do_portal_legislativo"] = round(legislativo.get(a, 0.0), 2)
    acumulado = bloco(meses)
    acumulado["fora_do_portal_legislativo"] = round(sum(legislativo.values()), 2)
    fora = [a for a, b in anos.items() if b["proporcao"] is None or abs(b["proporcao"]) > tolerancia]
    coerente = (acumulado["proporcao"] is not None and abs(acumulado["proporcao"]) <= tolerancia and not fora
                and not sem_portal and not sem_msc)
    return {"de": meses[0], "ate": meses[-1], "tolerancia": tolerancia, "anos": anos, "acumulado": acumulado,
            "anos_fora_da_tolerancia": fora, "meses_sem_portal": sem_portal, "meses_sem_msc": sem_msc,
            "coerente": coerente}


def _reais(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(v: float | None) -> str:
    return "sem proporção (matriz em zero)" if v is None else f"{100 * v:+.2f}".replace(".", ",") + "%"


def descrever(m: dict) -> str:
    """Uma frase para a prova do selo e para o parecer."""
    a = m["acumulado"]
    anos = "; ".join(f"{ano}: {_pct(b['proporcao'])}" for ano, b in m["anos"].items())
    base = (f"de {m['de']} a {m['ate']}, o pago do Executivo no portal soma {_reais(a['portal'])} contra "
            f"{_reais(a['msc'])} na MSC, diferença líquida de {_reais(a['diferenca'])} ({_pct(a['proporcao'])}; {anos}); "
            f"{_reais(a['diferenca_de_data'])} só mudam de mês entre as duas fontes (diferença de data), e "
            f"{_reais(a['fora_do_portal_legislativo'])} são do Legislativo, que não entra no portal da Prefeitura")
    if m["coerente"]:
        return base + f"; dentro da tolerância de {_pct(m['tolerancia'])[1:]}, sem pagamento ausente"
    piores = ", ".join(f"{n['natureza']} ({_reais(n['diferenca'])})" for n in a["naturezas"][:4])
    sem = m.get("meses_sem_portal") or []
    return base + (f"; fora da tolerância de {_pct(m['tolerancia'])[1:]}"
                   + (f"; meses que a MSC tem e o portal não traz: {', '.join(sem)}" if sem else "")
                   + (f"; meses do portal que a MSC não entregou: {', '.join(m['meses_sem_msc'])}"
                      if m.get("meses_sem_msc") else "")
                   + (f" nos anos {', '.join(m['anos_fora_da_tolerancia'])}" if m["anos_fora_da_tolerancia"] else "")
                   + (f"; naturezas com a maior diferença: {piores}" if piores else ""))
