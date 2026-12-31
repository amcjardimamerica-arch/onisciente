"""O banco desmente a foto velha: o que o motor antigo dizia não publicado e o banco já leu.

O Cadê o Queijo gravou em 26 e 27/08/2026 duas fotos do exercício (``dados/nivel_transparencia.json`` e
``relatorios/achados_consolidados_2026.json``). Desde então o banco leu o portal da transparência, a folha por
servidor e o índice do SILEG, mas o parecer seguia repetindo as fotos: "Diário Oficial sem edição desde
29/07/2026", "empenhos não publicados", "folha invisível" (visto em 31/12/2026).

A regra: uma afirmação de que algo **não foi publicado** só vai ao parecer se o banco não tiver a prova do
contrário no mesmo exercício. A prova é contada no banco a cada geração, nunca escrita aqui; sem o banco, ou sem a
linha nele, a afirmação antiga fica, com a data em que foi apurada.
"""

from __future__ import annotations

import sqlite3
import unicodedata
from pathlib import Path

from .. import partes as _partes

_TIPOS = {"empenho": "Empenhos", "liquidacao": "Liquidações", "pagamento": "Pagamentos",
          "ordem_pagamento": "Ordens bancárias"}
FOLHA = "Folha de pagamento por competência"
REPASSES = "Repasses do Fundo Nacional por competência"
DIARIO = "Diário Oficial"

# Achado do exercício -> tudo o que o banco precisa ter para desmenti-lo.
DESMENTE = {
    "PUB-01": (DIARIO,),
    "DES-02": ("Empenhos", "Liquidações", "Pagamentos"),
    "PES-01": (FOLHA,),
}


def _mil(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _linha(con: sqlite3.Connection, sql: str, args: tuple) -> tuple:
    try:
        return con.execute(sql, args).fetchone() or (0, None)
    except sqlite3.OperationalError:          # a tabela ainda não existe neste banco: não há prova
        return 0, None


def _linhas(con: sqlite3.Connection, sql: str, args: tuple) -> list[tuple]:
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.OperationalError:
        return []


def _chato(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").upper()


def provas(banco: Path, ano: str, orgaos: tuple[str, ...]) -> dict[str, str]:
    """O que o banco leu no exercício, item a item, em palavras. ``orgaos`` são os nomes da pasta no portal."""
    if not Path(banco).exists():
        return {}
    saida: dict[str, str] = {}
    con = _partes.conectar_leitura(banco)
    try:
        filtro = " OR ".join("orgao LIKE ?" for _ in orgaos)
        try:
            por_tipo = con.execute(
                f"SELECT tipo, count(*), max(data) FROM despesa_eventos WHERE substr(data, 1, 4) = ? AND ({filtro}) "
                "GROUP BY tipo", (ano, *(f"%{o}%" for o in orgaos))).fetchall() if orgaos else []
        except sqlite3.OperationalError:
            por_tipo = []
        for tipo, n, ultima in por_tipo:
            if tipo in _TIPOS and n:
                saida[_TIPOS[tipo]] = f"{_mil(n)} da pasta no portal da transparência, até {ultima}"
        # A folha é a da pasta: a de outra secretaria não prova que a dela foi publicada (o portal acentua os nomes).
        meses = _linhas(con, "SELECT competencia, orgao FROM folha_planilhas WHERE linhas > 0 AND "
                             "substr(competencia, 1, 4) = ?", (ano,))
        da_pasta = sorted({c for c, o in meses if any(_chato(p) in _chato(o) for p in orgaos)})
        if da_pasta:
            saida[FOLHA] = f"{len(da_pasta)} competência(s) da folha por servidor da pasta, até {da_pasta[-1]}"
        n, ultima = _linha(con, "SELECT count(DISTINCT competencia), max(competencia) FROM repasses_fnas "
                                "WHERE substr(competencia, 1, 4) = ?", (ano,))
        if n:
            saida[REPASSES] = f"{n} competência(s) na planilha do Fundo Nacional, até {ultima}"
        n, ultima = _linha(con, "SELECT count(*), max(data) FROM diario_oficial_dias WHERE edicoes > 0 "
                                "AND substr(data, 1, 4) = ?", (ano,))
        if n:
            saida[DIARIO] = f"{n} dias com edição no índice do SILEG, até {ultima}"
    finally:
        con.close()
    return saida


def desmentido(achado: dict, tem: dict[str, str]) -> str | None:
    """A prova do banco contra um achado do exercício; None quando ele continua de pé."""
    pede = DESMENTE.get(achado.get("codigo", ""))
    if not pede or any(i not in tem for i in pede):
        return None
    if achado["codigo"] == "PUB-01":
        ultima = (achado.get("dados") or {}).get("ultima") or ""
        if not ultima or tem[DIARIO][-10:] <= ultima:      # nenhuma edição depois da que o achado aponta
            return None
    return "; ".join(f"{i}: {tem[i]}" for i in pede)
