"""Motor do IPCA mês a mês, por duas vias: o IBGE (SIDRA, tabela 1737, variável 63) e o Banco Central (SGS, série 433).

Lacuna L20 do relatório de 03/12/2026 (pedido do titular "Seguir a ordem toda"): sem a inflação no banco, a
revisão geral anual (CF, art. 37, X) só era conferida pela distinção entre carreiras. Com o IPCA, o índice de cada
lei de revisão é posto contra a inflação dos doze meses que antecedem a data-base.

O IPCA é índice de referência, não dado de execução: para conferir a revisão de 2024, entram os doze meses
anteriores à data-base de 2024, a partir de janeiro do ano anterior ao primeiro exercício do escopo (R-01 limita
os dados de execução a 2024, 2025 e 2026; a régua para medir um ato de 2024 começa antes dele).

As duas vias são guardadas lado a lado em ``ipca_mensal`` (uma linha por mês e fonte). A conferência usa o IBGE,
que é a fonte oficial do índice, e aponta qualquer mês em que as duas vias divergem.
"""

from __future__ import annotations

import json

MOTOR = "ipca"
TEMPO = 5                       # minutos por rodada: são duas chamadas
IBGE = "IBGE (SIDRA, tabela 1737)"
BCB = "Banco Central (SGS, série 433)"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ipca_mensal (mes TEXT, fonte TEXT, variacao REAL, PRIMARY KEY (mes, fonte));
"""
TABELAS_DO_MOTOR = [("coletas", f"motor = '{MOTOR}' AND ok = 0")]


def url_ibge(desde: str, ate: str) -> str:
    return (f"https://apisidra.ibge.gov.br/values/t/1737/n1/all/v/63/p/"
            f"{desde.replace('-', '')}-{ate.replace('-', '')}")


def url_bcb(desde: str, ate: str) -> str:
    a, m = (int(x) for x in ate.split("-"))
    return ("https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json"
            f"&dataInicial=01/{desde[5:]}/{desde[:4]}&dataFinal=28/{m:02d}/{a:04d}")


def ler_ibge(texto: str) -> dict[str, float]:
    """A resposta do SIDRA: a primeira linha é o cabeçalho; ``D3C`` é o mês (AAAAMM) e ``V`` a variação."""
    saida = {}
    for linha in json.loads(texto)[1:]:
        mes, valor = str(linha.get("D3C") or ""), linha.get("V")
        if len(mes) == 6 and valor not in (None, "", "...", "-"):
            saida[f"{mes[:4]}-{mes[4:]}"] = float(valor)
    return saida


def ler_bcb(texto: str) -> dict[str, float]:
    """A resposta do SGS: ``data`` em DD/MM/AAAA e ``valor`` em texto com ponto decimal."""
    saida = {}
    for linha in json.loads(texto):
        d, valor = str(linha.get("data") or ""), linha.get("valor")
        if len(d) == 10 and valor not in (None, ""):
            saida[f"{d[6:]}-{d[3:5]}"] = float(valor)
    return saida


def motor(ctx) -> dict:
    from .. import escopo
    desde = f"{escopo.primeiro_exercicio() - 1:04d}-01"
    ate = f"{ctx.hoje.year:04d}-{ctx.hoje.month:02d}"
    resumo = {}
    for fonte, url, ler_ in ((IBGE, url_ibge(desde, ate), ler_ibge), (BCB, url_bcb(desde, ate), ler_bcb)):
        lida = ctx.ler(MOTOR, fonte, url, tempo=60)
        if not lida.ok:
            resumo[fonte] = f"falha: {lida.erro}"
            continue
        try:
            serie = ler_(lida.conteudo.decode("utf-8", "replace"))
        except (ValueError, TypeError, AttributeError) as e:
            resumo[fonte] = f"resposta inesperada: {e}"
            continue
        for mes, variacao in serie.items():
            ctx.banco.inserir("ipca_mensal", {"mes": mes, "fonte": fonte, "variacao": variacao})
        resumo[fonte] = len(serie)
    ctx.banco.con.commit()
    return resumo


def serie(con, fonte: str = IBGE) -> dict[str, float]:
    return {m: v for m, v in con.execute("SELECT mes, variacao FROM ipca_mensal WHERE fonte = ?", (fonte,))}


def acumulado(serie_: dict[str, float], fim: str, meses: int = 12) -> float | None:
    """Variação acumulada (%) dos ``meses`` que terminam em ``fim`` (AAAA-MM); None se faltar algum mês."""
    a, m = (int(x) for x in fim.split("-"))
    produto = 1.0
    for _ in range(meses):
        chave = f"{a:04d}-{m:02d}"
        if chave not in serie_:
            return None
        produto *= 1 + serie_[chave] / 100
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return round((produto - 1) * 100, 2)


def mes_anterior(ano: int, mes: int) -> str:
    return f"{ano:04d}-{mes - 1:02d}" if mes > 1 else f"{ano - 1:04d}-12"


def divergencias(con) -> list[tuple[str, float, float]]:
    """Os meses em que o IBGE e o Banco Central publicam variações diferentes."""
    ibge, bcb = serie(con, IBGE), serie(con, BCB)
    return [(m, ibge[m], bcb[m]) for m in sorted(set(ibge) & set(bcb)) if abs(ibge[m] - bcb[m]) > 1e-9]

