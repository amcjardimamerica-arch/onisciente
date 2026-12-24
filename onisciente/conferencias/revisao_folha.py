"""A revisão geral anual medida na folha, cargo por cargo (requisito 110).

A Prefeitura publica uma tabela de vencimentos só, a de setembro de 2025 (Padrão Remuneratório, lida na tela em
24/12/2026), sem a de antes e a de depois de cada lei. A folha por servidor responde o que a tabela não diz: o
"Valor Salário" de cada matrícula em abril (o mês antes da data-base) e depois do último mês em que a lei mandou
pagar. A variação é comparada com o índice da lei, servidor a servidor, e contada por cargo.

Só entra quem é efetivo, está nas duas folhas mensais, no mesmo cargo e na mesma jornada. A progressão na carreira soma
ao índice e aparece como variação maior; quem ficou com o mesmo salário pode estar em cargo com piso próprio, afastado
ou recebendo valor fixo: é indício a conferir, não acusação. A tabela publicada serve de prova: em setembro de 2025 o
salário da folha passa a coincidir, até o centavo, com os valores dela.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .. import RAIZ
from ..coletores.goiania_transweb import valor_br

TABELAS = RAIZ / "dados" / "onisciente" / "portal" / "leitura_tela" / "padrao_remuneratorio.json"
MENSAL = "Folha Mensal"
TOLERANCIA = 0.011            # a folha arredonda ao centavo: o índice volta com até um centésimo de diferença
# O portal paga como "Valor Salário" o mínimo nacional quando o vencimento da tabela é menor que ele. Quando a revisão
# põe o vencimento perto do mínimo, o campo volta a trazer o da tabela, e a variação sai negativa sem corte de verdade.
MINIMO_NACIONAL = {2026: (1621.00, "Decreto 12.797/2025")}
MINIMO = 5                    # cargo com menos servidores que isto entra só no total


def _mais_um_mes(m: str) -> str:
    a, n = int(m[:4]), int(m[5:7]) + 1
    return f"{a + (n > 12):04d}-{(n - 1) % 12 + 1:02d}"


def _mes(con, competencia: str) -> dict[tuple[str, str], tuple]:
    """matrícula -> (cargo, jornada, salário) dos efetivos com uma linha só na folha mensal do mês."""
    d: dict[tuple[str, str], tuple | None] = {}
    for org, mat, cargo, tipo, carga, sal in con.execute(
            "SELECT orgao_id, matricula, cargo, tipo_admissao, carga_horaria, salario FROM folha_servidores "
            "WHERE competencia = ? AND folha = ?", (competencia, MENSAL)):
        k = (org, mat)
        d[k] = None if k in d else (cargo, carga, sal, "EFETIVO" in str(tipo or "").upper())
    return {k: v for k, v in d.items() if v and v[3] and v[2]}


def medir(con, revisoes: dict, *, primeiro: int = 2024, ate: str = "9999-12") -> list[dict]:
    """Uma medição por lei de revisão do escopo que tem as duas folhas no banco."""
    tem = {c for (c,) in con.execute("SELECT DISTINCT competencia FROM folha_servidores")}
    saida = []
    for ano in sorted(int(a) for a in revisoes):
        r = revisoes[ano] if ano in revisoes else revisoes[str(ano)]
        if ano < primeiro or not r.get("pago_desde"):
            continue
        antes, depois = f"{ano}-04", _mais_um_mes(str(r["pago_desde"])[:7])
        if antes not in tem or depois not in tem or depois > ate:
            continue
        a, b = _mes(con, antes), _mes(con, depois)
        por: dict[str, Counter] = defaultdict(Counter)
        quedas: Counter = Counter()
        for k, y in b.items():
            x = a.get(k)
            if x and x[:2] == y[:2]:
                por[y[0]][round((y[2] / x[2] - 1) * 100, 2)] += 1
                if y[2] < x[2] - 0.005:
                    quedas[(y[0], round(x[2], 2), round(y[2], 2))] += 1
        ind = float(r["indice"])
        cargos = []
        for cargo, v in por.items():
            n, (moda, quantos) = sum(v.values()), v.most_common(1)[0]
            certo = sum(q for p, q in v.items() if abs(p - ind) <= TOLERANCIA)
            cargos.append({"cargo": cargo, "n": n, "indice": certo, "acima": sum(q for p, q in v.items() if p > ind + TOLERANCIA),
                           "abaixo": sum(q for p, q in v.items() if 0 < p < ind - TOLERANCIA),
                           "igual": sum(q for p, q in v.items() if p == 0), "caiu": sum(q for p, q in v.items() if p < 0),
                           "moda": moda, "moda_n": quantos})
        cargos.sort(key=lambda c: -c["n"])
        total = {k: sum(c[k] for c in cargos) for k in ("n", "indice", "acima", "abaixo", "igual", "caiu")}
        saida.append({"ano": ano, "lei": r.get("lei", ""), "indice": ind, "mes_antes": antes, "mes_depois": depois, "total": total,
                      "cargos": [c for c in cargos if c["n"] >= MINIMO], "excluidas": list(r.get("excluidas") or []),
                      "quedas": [{"cargo": c, "antes": x, "depois": y, "n": n,
                                  "minimo": MINIMO_NACIONAL[ano][1] if x == MINIMO_NACIONAL.get(ano, (None,))[0] else ""} for (c, x, y), n in quedas.most_common() if n >= MINIMO]})
    return saida


def situacao(c: dict, indice: float) -> str:
    """O que aconteceu com a maior parte do cargo: ``indice``, ``outro`` (um índice próprio) ou ``parado``."""
    if abs(c["moda"] - indice) <= TOLERANCIA:
        return "indice"
    return "parado" if c["moda"] == 0 else "outro"


def prova_da_tabela(con, caminho: Path = TABELAS) -> list[dict]:
    """Quantos efetivos têm, em cada mês, o salário igual a um valor da tabela publicada: o salto no mês da tabela
    confere, ao mesmo tempo, a transcrição dela e a folha."""
    if not Path(caminho).exists():
        return []
    vals = {round(v, 2) for t in json.loads(Path(caminho).read_text(encoding="utf-8"))["tabelas"]
            for l in t["linhas"] for c in l if (v := valor_br(c)) and v > 500}
    tem = {c for (c,) in con.execute("SELECT DISTINCT competencia FROM folha_servidores")}
    out = []
    for m in ("2025-08", "2025-09", "2025-10"):
        if m in tem:
            d = _mes(con, m)
            out.append({"mes": m, "n": len(d), "iguais": sum(round(x[2], 2) in vals for x in d.values())})
    return out
