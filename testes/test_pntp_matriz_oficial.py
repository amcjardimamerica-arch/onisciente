"""Requisito 184: a matriz do PNTP 2026 guardada segue a planilha e a cartilha oficiais da Atricon (24/12/2026).

A planilha "Matriz de Critérios 2026 (Final)" (criterios_pntp_2026.zip, Dados abertos do PNTP) dá a matriz, a
classificação e os itens que não se aplicam a cada critério; a cartilha dá a fundamentação. A matriz comum tem
7 essenciais, 53 obrigatórios e 12 recomendados: o 8.8 (estatais) não conta nela.
"""

from collections import Counter

import yaml

from onisciente import RAIZ

MATRIZ = RAIZ / "regras" / "pntp" / "matriz_2026.yml"


def _matriz() -> dict:
    return yaml.safe_load(MATRIZ.read_text(encoding="utf-8"))


def test_totais_por_matriz_batem_com_a_tabela_oficial():
    m = _matriz()
    conta = Counter((c["matriz"], c["classe"]) for c in m["criterios"])
    for matriz, tot in m["totais_oficiais"].items():
        assert conta[(matriz, "essencial")] == tot["essencial"], matriz
        assert conta[(matriz, "obrigatorio")] == tot["obrigatorio"], matriz
        assert conta[(matriz, "recomendado")] == tot["recomendado"], matriz
    oito_oito = next(c for c in m["criterios"] if c["id"] == "8.8")
    assert oito_oito["matriz"] == "estatais" and "13.303/2016" in oito_oito["fundamentacao"]


def test_cada_criterio_tem_a_fundamentacao_e_os_itens_da_fonte_oficial():
    m = _matriz()
    fontes = {f["id"] for f in m["fontes"]}
    assert {"criterios_2026", "cartilha_oficial_2026"} <= fontes
    assert m["itens_origem"].startswith("criterios_2026") and m["fundamentacao_origem"].startswith("cartilha_oficial_2026")
    assert len(m["criterios"]) == 109
    for c in m["criterios"]:
        assert c.get("fundamentacao"), c["id"]
        assert c["itens"] and set(c["itens"]) <= set("DASGF"), c["id"]
    por_id = {c["id"]: c for c in m["criterios"]}
    assert por_id["2.1"]["itens"] == ["D"] and por_id["10.2"]["itens"] == ["D", "A", "G"]
    assert not any("obrigatório a mais" in p or "54" in p for p in m["pendencias"])
