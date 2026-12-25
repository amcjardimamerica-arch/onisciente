"""As emendas do Estado pelo sistema de indicações (pedidos do titular de 24 e 25/12/2026)."""

from onisciente import RAIZ
from onisciente.conferencias import emendas as M
from onisciente.conferencias import emendas_origem as O
from onisciente.conferencias import emendas_sislog as S

ANEXO = {"numeros": [{"numero": "10", "autor": "DEP. FULANO", "cidade": "A DEFINIR", "valor": 1000.0}, {"numero": "20", "autor": "DEP. BELTRANA", "cidade": "GOIANIA", "valor": 500.0}],
         "linhas": [{"numero": "20", "autor": "DEP. BELTRANA", "beneficiario": "B", "cnpj": "22222222000122", "objeto": "Custeio", "valor": "500", "sha256": "l", "localizacao": "GOIANIA"}]}


def _l(numero, cnpj="11111111000111", previsto=100.0, na_lei="a definir", **k):
    return {"numero": numero, "na_lei": na_lei, "parlamentar": "FULANO DE TAL", "cnpj": cnpj, "beneficiario": "ENT " + cnpj[:2], "tipo": "Entidade", "local": "GOIANIA",
            "objeto": "Custeio", "previsto": previsto, "situacao": "Quitado", "sha256": "h" + numero, **k}


def _x(num, emenda, cnpj="11111111000111", valor=100.0, pago=100.0, texto="emenda município goiania"):
    return {"empenho": num, "emenda": emenda, "data": "2026-04-07", "valor": valor, "credor": "CREDOR", "cnpj": cnpj, "orgao": "1", "texto": texto, "pago": pago, "sha256": "x"}


def _sis(linhas):
    return {"lida_em": "2026-12-25", "atualizado_em": "2026-12-24T15:06", "linhas": linhas}


def test_o_empenho_que_o_sistema_repete_so_vale_na_emenda_dele():
    sis = _sis([_l("10.1", empenho="1", empenhado=100.0, pago=100.0), _l("10.2", "33333333000133", empenho="1", empenhado=100.0, pago=100.0),
                _l("10.3", "44444444000144", 50.0) | {"local": "ANAPOLIS"}])
    est, c = S.estado(sis, ANEXO, {"empenhos": [_x("1", "10.1")]})
    assert [r["numero"] for r in est["10.1"].origem_empenhos] == ["1"] and est["10.2"].origem_empenhos == []
    assert "não é desta" in est["10.2"].notas[-1] and c["emprestados"] == 1
    assert est["10.1"].autor == "DEP. FULANO" and est["10.1"].valor == 100.0 and est["10.1"].situacao == "Paga pelo Estado"
    assert c["total"] == 1000.0 and c["goiania"] == {"n": 2, "v": 200.0} and c["outras"] == {"n": 1, "v": 50.0} and c["falta"] == 750.0
    assert est["10.3"].cidades == ["Anápolis"] and est["10.3"].lugar == "demais" and c["inteiro"] == {"tudo": 250.0, "goiania": 200.0, "outras": 50.0}


def test_o_empenho_repetido_sem_prova_de_qual_e_nao_entra_em_nenhuma():
    est, _c = S.estado(_sis([_l("10.1", empenho="7", empenhado=100.0), _l("10.2", "33333333000133", empenho="7", empenhado=100.0)]), ANEXO, {})
    assert [e.origem_empenhos for e in est.values()] == [[], []]


def test_o_empenho_so_do_sistema_entra_e_o_que_repete_o_valor_dos_dados_abertos_nao():
    sis = _sis([_l("10.1", empenho="7", empenhado=100.0, pago=100.0, data_empenho="2026-05-01", data_pagamento="2026-05-09"),
                _l("20", "22222222000122", 500.0, "definida", empenho="8", empenhado=500.0, pago=500.0)])
    est, _c = S.estado(sis, ANEXO, {"empenhos": [_x("5", "20", "22222222000122", 500.0, 500.0)]})
    so = est["10.1"].origem_empenhos[0]
    assert (so["numero"], so["data"], so["pago"], so["primeiro"]) == ("7", "2026-05-01", 100.0, "2026-05-09")
    assert [r["numero"] for r in est["20"].origem_empenhos] == ["5"] and "no mesmo valor" in est["20"].notas[-1]


def test_a_compra_do_orgao_do_estado_vai_para_a_parte_dele_e_o_pago_a_mais_vira_ponto_a_conferir():
    sis = _sis([_l("10.4", "55555555000155", 200.0, tipo="Órgãos Estaduais"), _l("10.5")])
    est, c = S.estado(sis, ANEXO, {"empenhos": [_x("1", "10", "99999999000199", 150.0, 150.0), _x("2", "10.5"), _x("3", "10.5")]})
    assert est["10.4"].origem_empenhos[0]["cnpj"] == "99999999000199" and c["sobra"] == []
    assert est["10.5"].alertas == ["estado_pagou_acima"] and "não prova" in M.ALERTAS["estado_pagou_acima"][2]


def test_a_sede_vem_do_cadastro_e_nao_do_local_do_sistema():
    est, _c = S.estado(_sis([_l("10.1"), _l("10.2", "33333333000133"), _l("10.4", "55555555000155", tipo="Órgãos Estaduais"), _l("10.6", "66666666000166")]), ANEXO, {})
    ems = list(est.values())
    S.sedes(ems, {"11111111000111": {"municipio": "GOIANIA"}, "33333333000133": {"municipio": "ANAPOLIS"}, "55555555000155": {"municipio": "GOIANIA"}})
    assert [e.lugar for e in ems] == ["goiania", "fora", "orgao", ""] and ems[1].recorte == "Registrada em Goiânia, com sede em Anápolis"
    assert {k: v["n"] for k, v in S.lugares(ems).items()} == {"goiania": 1, "orgao": 1, "fora": 1, "sem_cadastro": 1}


def test_a_leitura_gravada_fecha_com_a_lei_e_nao_soma_duas_vezes():
    sis, anexo = M._captura("emendas_sislog"), M._captura("emendas_estaduais")
    for x in sis["linhas"]:
        assert M.sha({k: v for k, v in x.items() if k != "sha256"}) == x["sha256"], x["numero"]
    est, c = S.estado(sis, anexo, O.ler("estado"))
    assert len(est) == len(sis["linhas"]) == 2963 and round(sum(e.valor or 0 for e in est.values()), 2) == c["inteiro"]["tudo"] == 567419905.0
    assert c["inteiro"]["goiania"] == 116775801.24
    lei = M.estaduais(anexo)
    da_lei = round(sum(x["previsto"] for x in sis["linhas"] if x["na_lei"] == "definida" and x["local"] == "GOIANIA"), 2)
    assert da_lei == anexo["versoes"][-1]["goiania"]["valor"] and set(lei) <= set(est)
    assert c["total"] == anexo["versoes"][-1]["a_definir"]["valor"] and 0 <= c["falta"] < 0.01 * c["total"]
    numeros = [r["numero"] for e in est.values() for r in e.origem_empenhos]
    assert len(numeros) == len(set(numeros))


def test_a_aba_abre_a_soma_do_estado_pela_sede():
    js = (RAIZ / "onisciente" / "telas" / "estatico" / "app.js").read_text(encoding="utf-8")
    assert "sedesDaEstadual(x.sedes)" in js and "Estadual, entidade de outra cidade" in js and "e.lu === SEDE[s][0].charAt(0)" in js
