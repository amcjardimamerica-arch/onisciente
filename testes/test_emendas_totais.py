"""A leitura diária do painel e da União e a conta do que falta (pedidos do titular de 24/12/2026)."""

from __future__ import annotations

import json
from datetime import datetime

import pytest
import yaml

from onisciente import RAIZ
from onisciente.coletores import emendas_estado as S
from onisciente.coletores import emendas_fontes as F
from onisciente.conferencias import emendas as M
from onisciente.conferencias import emendas_totais as T


def _resposta(ds: dict) -> dict:
    return {"results": [{"result": {"data": {"dsr": {"DS": [ds]}}}}]}


def test_a_resposta_comprimida_do_painel_volta_inteira():
    ds = {"IC": True, "ValueDicts": {"D0": ["A", "B"], "D1": ["x"]}, "PH": [{"DM0": [
        {"S": [{"N": "G0", "DN": "D0"}, {"N": "G1", "DN": "D1"}, {"N": "M0"}], "C": [0, 0, "10.5"]},
        {"C": [1, 7], "R": 2}, {"C": [3], "R": 1, "Ø": 2}]}]}
    assert F.ler_dsr(_resposta(ds)) == [["A", "x", "10.5"], ["B", "x", 7], ["B", None, 3]]
    assert F.ler_dsr(_resposta({"IC": True, "PH": [{"DM0": [{"S": [{"N": "M0"}], "M0": "Atualizado"}]}]})) == [["Atualizado"]]


@pytest.mark.parametrize("ds", [{"IC": False, "PH": []}, {}])
def test_resposta_pela_metade_ou_vazia_nao_vale(ds):
    with pytest.raises(F.Leitura):
        F.ler_dsr(_resposta(ds) if ds else {"results": [{"result": {"data": {"dsr": {"DataShapes": ["erro"]}}}}]})


def _linha(n="1.02", valor=100.5, pago=0):
    d = dict.fromkeys(F.COLUNAS.values(), "") | {"emenda": n, "parlamentar": "Fulano", "instituicao": "OSC"}
    return [*(d[c] for c in F.COLUNAS.values()), valor, pago]


def test_o_painel_so_entra_quando_as_linhas_fecham_com_o_total_dele():
    agora = datetime(2026, 12, 24, 21, 30)
    d = F.montar_painel([_linha("10.01"), _linha("2.03", 50)], 150.5, 0, 2, 1, "Atualizado em 24/12/2026 às 20:13", agora)
    assert [x["emenda"] for x in d["linhas"]] == ["2.03", "10.01"] and d["atualizado_em"] == "2026-12-24T20:13"
    assert d["linhas"][1]["valor"] == "100.50" and "robô" in d["lida_por"]
    for total, n in ((150.5, 3), (999.0, 2)):
        with pytest.raises(F.Leitura):
            F.montar_painel([_linha("10.01"), _linha("2.03", 50)], total, 0, n, 1, "", agora)


def test_o_painel_gravado_e_o_que_a_aba_le_e_nao_leva_contato():
    p = M.painel_municipal()
    assert "robô" in p["lida_por"] and len(p["linhas"]) == p["totais_do_painel"]["emendas"]
    for x in p["linhas"]:
        assert M.sha({k: v for k, v in x.items() if k != "sha256"}) == x["sha256"]
    assert not any("contato" in c.lower() or "telefone" in c.lower() for c in F.COLUNAS)


def test_leitura_que_falha_deixa_a_anterior(tmp_path, monkeypatch):
    (tmp_path / "painel_goiania.json").write_text("antes", encoding="utf-8")

    def quebra():
        raise F.Leitura("fora do ar")
    monkeypatch.setattr(F, "LEITURAS", {"painel": ("painel_goiania.json", quebra)})
    assert F.principal(["--pasta", str(tmp_path)]) == 1
    assert (tmp_path / "painel_goiania.json").read_text(encoding="utf-8") == "antes"


def test_o_painel_e_lido_todo_dia_antes_da_rodada_que_refaz_as_telas():
    w = yaml.safe_load((RAIZ / ".github" / "workflows" / "onisciente-emendas.yml").read_text(encoding="utf-8"))
    assert w[True]["schedule"] == [{"cron": "30 0 * * *"}]
    passos = " ".join(str(p.get("run", "")) for p in w["jobs"]["ler"]["steps"])
    assert "--so painel" in passos and "git add dados/onisciente/emendas" in passos and "historico.db" not in passos


def test_o_aumento_de_um_vereador_nao_esconde_o_sumico_da_emenda_de_outro():
    """31/12/2026: a 10.07 saiu do painel sem substituta e o total fechava com o aumento da emenda de outro vereador."""
    loa = [{"item": n, "vereador": "A", "objeto": "x", "valor": v} for n, v in (("1.01", 60.0), ("1.02", 40.0), ("2.01", 50.0), ("2.02", 10.0))]
    linha = {"parlamentar": "A", "instituicao": "OSC", "pago": "0", "situacao": ""}
    out = M.municipais({"linhas": [linha | {"emenda": n, "valor": v} for n, v in (("1.01", "60"), ("2.01", "50"), ("2.02", "50"))]}, loa)
    assert not out["1.02"].substituida and "fora_do_painel" in out["1.02"].alertas


def test_a_emenda_que_saiu_do_painel_nao_conta_duas_vezes():
    loa = [{"item": "1.01", "vereador": "A", "objeto": "x", "valor": 60.0}, {"item": "1.02", "vereador": "A", "objeto": "y", "valor": 40.0}]
    linha = {"emenda": "1.01", "parlamentar": "A", "instituicao": "OSC", "pago": "0", "situacao": ""}
    fecha = M.municipais({"linhas": [linha | {"valor": "100"}]}, loa * 1)
    assert fecha["1.02"].substituida and "fora_do_painel" in fecha["1.02"].alertas
    loa[1]["valor"] = 5000.0
    assert not M.municipais({"linhas": [linha | {"valor": "60"}]}, loa)["1.02"].substituida


def test_a_troca_que_o_painel_nao_declara_vira_alerta():
    loa = [{"item": "1.01", "vereador": "A", "objeto": "Emenda para o INSTITUTO LEO MOURA", "valor": 60.0}]
    linha = {"emenda": "1.01", "parlamentar": "A", "instituicao": "ASSOCIACAO FORMANDO AGUIAS", "valor": "60", "pago": "0", "situacao": ""}
    for nota, espera in (("Não houve  redestinação", True), ("Troca de Instituição.", False), ("", False)):
        e = M.municipais({"linhas": [linha | {"redestinacao": nota}]}, loa)["1.01"]
        M.alertar(e, {}, None, {})
        assert "finalidade_outra" in e.alertas and ("troca_nao_declarada" in e.alertas) is espera, nota


def test_a_lei_de_cada_ano_bate_com_o_percentual_da_norma():
    """A conta do percentual sobre a receita que a norma manda usar reproduz a lei: é a prova de que a base está certa."""
    cfg, u = T.carregar()
    n = {f["id"]: {x["a"]: x for x in f["anos"]} for f in T.da_norma(cfg, u)}
    assert abs(n["individual"][2024]["dv"] / n["individual"][2024]["au"] - 1) < 0.001
    for ano, arquivo in ((2025, "loa_2025_lei_11315"), (2026, "loa_2026_lei_11590")):
        x = n["municipio"][ano]
        lei = M.emendas_da_lei((RAIZ / "corpus" / "orcamento" / f"{arquivo}_texto.txt").read_text(encoding="utf-8"))
        assert round(sum(e["valor"] for e in lei), 2) == x["au"] and abs(x["dv"] - x["au"]) < 3000
        base = f"{x['base']:,.2f}".translate(str.maketrans(",.", ".,"))
        assert base in (RAIZ / "corpus" / "orcamento" / f"{arquivo}_anexos.txt").read_text(encoding="utf-8")
    assert "dv" not in n["comissao"][2024], "a norma não fixa percentual para a comissão"
    for f in cfg["fontes"]:
        assert f["norma"] and f["url"].startswith("https://") and f["regra"]


def test_o_quadro_nao_soma_goias_na_cidade_nem_autorizado_com_pago():
    d = json.loads((RAIZ / "docs" / "onisciente" / "app" / "emendas.json").read_text(encoding="utf-8"))
    q = d["quadro"]
    assert [g["a"] for g in q["goias"]] == [2024, 2025, 2026]
    for g in q["goias"]:
        assert g["uniao"] == round(sum(x.get("au", 0) for x in g["l"] if x["e"] == "f"), 2)
        assert next(x for x in g["l"] if x["t"] == "União, de comissão").get("au") is None
    mun, est, fed = q["levantado"]
    # 31/12/2026: a Prefeitura mudou o valor de três emendas no painel; a diferença pode existir, desde que pequena e dita.
    dif = abs(mun["of"] - mun["ab"])
    assert dif < 0.001 * mun["of"] and ("arredondamento" if dif < 5 else "valores de emendas foram mudados") in mun["p"]
    assert 0 <= est["of"] - est["ab"] < 0.001 * est["of"]
    # 30/12/2026: a União passou a marcar em Goiás mais do que a lei autorizou com esse lugar; o texto tem de dizer qual é o caso.
    assert ("ainda não empenhou" in fed["p"]) == (fed["ab"] <= fed["of"]) and ("passa do autorizado" in fed["p"]) == (fed["ab"] > fed["of"])
    assert not {x[3] for x in q["lista"]} <= {e.get("numero") for e in d["emendas"]}, "as de 2024 e 2025 ficam só no quadro"
    assert d["resumo"]["municipal"]["valor"] == mun["ab"]


# A lista do Estado (24/12/2026): cada atualização vem inteira, e a soma fecha com o subtotal do documento
def _cel(n, benef, local, valor, cnpj="11.111.111/0001-11"):
    return (2, "2850", ["DEP. FULANO", n, benef, cnpj, "Saúde", "Custeio", local, "03", valor])


def test_a_lista_do_estado_so_vale_quando_fecha_com_o_subtotal_dela():
    corpo = [(2, "2850", ["AUTOR", "NÚMERO", *[""] * 7]), _cel("7", "OSC", "GOIANIA", "R$ 1.000,50"), _cel("8", "A DEFINIR", "A DEFINIR", "2.000,00")]
    fim = (2, "2850", [""] * 8 + ["3.000,50"])
    ls = S.linhas([*corpo, fim])
    assert [x["valor"] for x in ls] == ["1000.50", "2000.00"] and ls[0]["unidade"].startswith("2850 - Fundo Estadual")
    assert S.retrato(ls)["a_definir"] == {"linhas": 1, "valor": 2000.0} and S.retrato(ls)["goiania"]["valor"] == 1000.5
    for ruim in ([*corpo, (2, "2850", [""] * 8 + ["3.000,00"])], corpo):
        with pytest.raises(S.Leitura):
            S.linhas(ruim)


def test_o_que_mudou_para_goiania_entre_duas_listas():
    def lista(*cs):
        return S.linhas([*cs, (2, "2850", [""] * 8 + [f"{len(cs)}.000,00"])])
    antes = lista(_cel("1", "A", "GOIANIA", "1.000,00"), _cel("2", "B", "GOIANIA", "1.000,00"), _cel("3", "C", "IPORA", "1.000,00"), _cel("4", "D", "GOIANIA", "1.000,00"))
    agora = lista(_cel("1", "Z", "GOIANIA", "1.000,00", "2"), _cel("2", "B", "JATAI", "1.000,00"), _cel("3", "C", "GOIANIA", "1.000,00"), _cel("4", "D.", "GOIANIA", "1.000,00"))
    m = {x["numero"]: x for x in S.mudancas(antes, agora)}
    assert {n: x["tipo"] for n, x in m.items()} == {"1": "trocou", "2": "saiu", "3": "entrou"}
    assert m["1"]["antes"]["beneficiario"] == "A" and m["2"]["agora"]["localizacao"] == "JATAI" and m["3"]["antes"]["localizacao"] == "IPORA"


def test_a_captura_do_estado_e_a_lista_mais_nova_e_fecha_com_a_lei():
    c = M._captura("emendas_estaduais")
    autorizado = next(f for f in T.carregar()[0]["fontes"] if f["id"] == "estado")["anos"][2026]["autorizado"]
    assert [v["data"] for v in c["versoes"]] == sorted(v["data"] for v in S.VERSOES.values())
    for v in c["versoes"]:
        assert v["total"]["valor"] == autorizado == round(sum(v[k]["valor"] for k in ("a_definir", "goiania", "outras")), 2)
    ultima = c["versoes"][-1]
    assert ultima["goiania"] == {"linhas": len(c["linhas"]), "valor": round(sum(float(x["valor"]) for x in c["linhas"]), 2)}
    assert {x["url"] for x in c["linhas"]} == {ultima["url"]}
    saiu = {x["numero"] for x in c["mudancas"] if x["tipo"] == "saiu"}
    assert saiu and not saiu & {x["numero"] for x in c["linhas"]}
