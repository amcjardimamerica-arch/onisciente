"""A aba das emendas parlamentares (pedido do titular de 24/12/2026).

O que estes testes guardam: o empenho só se liga à emenda pelo número que ele escreve, confirmado por outro dado; o
dinheiro de cada emenda soma o que a despesa diz; o contato é o da entidade; o que falta vira alerta com o motivo; e as
capturas lidas no navegador batem com os totais que a própria fonte escreve.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from onisciente import RAIZ
from onisciente.conferencias import emendas as M

APP = RAIZ / "onisciente" / "telas" / "estatico" / "app.js"


def _banco(eventos: list[tuple], federais: list[tuple] = (), empresas: list[tuple] = ()) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE despesa_eventos (tipo TEXT, empenho TEXT, data TEXT, orgao TEXT, credor TEXT, documento TEXT,"
                " valor REAL, elemento TEXT, fonte TEXT, historico TEXT, sha256 TEXT)")
    con.executemany("INSERT INTO despesa_eventos VALUES (?,?,?,?,?,?,?,?,?,?,?)", eventos)
    con.execute("CREATE TABLE emendas_municipio (planilha TEXT, emenda TEXT, ano INTEGER, mes TEXT, tipo TEXT, autor TEXT,"
                " cnpj TEXT, nome TEXT, situacao TEXT, objeto TEXT, referencia TEXT, valor_empenhado REAL,"
                " valor_liquidado REAL, valor_pago REAL, valor REAL, json TEXT)")
    con.executemany(f"INSERT INTO emendas_municipio VALUES ({','.join('?' * 16)})", federais)
    con.execute("CREATE TABLE cnpj_empresas (cnpj TEXT, razao TEXT, nome_fantasia TEXT, situacao TEXT, data_situacao TEXT,"
                " motivo TEXT, data_abertura TEXT, natureza TEXT, porte TEXT, cnae_principal TEXT, municipio TEXT, uf TEXT,"
                " endereco TEXT, cep TEXT, telefone TEXT, email TEXT, fonte TEXT, data_base TEXT, consultado_em TEXT)")
    con.executemany(f"INSERT INTO cnpj_empresas VALUES ({','.join('?' * 19)})", empresas)
    return con


OSC, ACCG = "01851947000131", "01585595000157"      # o segundo é um CNPJ válido (Associação de Combate ao Câncer)


def _ev(tipo, emp, valor, hist="", doc=ACCG, credor="ASSOCIACAO DE COMBATE AO CANCER EM GOIAS", fonte="100", dia="2026-05-10"):
    return (tipo, emp, dia, "SECRETARIA MUNICIPAL DE SAUDE", credor, doc, valor, "33504100", fonte, hist, "a" * 64)


PAINEL = {"linhas": [
    {"processo": "1", "emenda": "17.08", "parlamentar": "Juarez Lopes", "instituicao": "HOSPITAL ARAÚJO JORGE", "valor": "100000", "pago": "0", "situacao": "Empenhada", "sha256": "x"},
    {"processo": "2", "emenda": "09.15", "parlamentar": "Dr. Gustavo", "instituicao": "INSTITUTO EFATÁ", "valor": "325000", "pago": "0", "situacao": "Pagamento efetuado", "sha256": "y"},
    {"processo": "-", "emenda": "3.12", "parlamentar": "Bessa", "instituicao": "SECULT", "valor": "50000", "pago": "0", "situacao": "Empenhada", "sha256": "z"},
    {"processo": "", "emenda": "12.23", "parlamentar": "Geverson Abel", "instituicao": "SECULT", "valor": "450000", "pago": "0", "situacao": "Empenhada", "sha256": "w"},
    {"processo": "", "emenda": "30.15", "parlamentar": "Rose Cruvinel", "instituicao": "APAE", "valor": "50000", "pago": "0", "situacao": "Não acatada", "sha256": "v"}]}
LOA = [{"item": "17.08", "vereador": "Juarez Lopes", "objeto": "Custeio do hospital", "valor": 100000.0}]


def _por_numero(r):
    return {e.id: e for e in r["emendas"]}


@pytest.mark.parametrize("texto, esperado", [
    ("EMENDA NR. 31.11 / PARLAMENTAR", "31.11"), ("EMENDA MUNICIPAL N.30.47/2026 DE AUTORIA", "30.47"),
    ("EMENDA IMPOSITIVA PARLAMENTAR 9,15 - VEREADOR", "9.15"), ("EMENDA MUNICIPAL 1708 VEREADOR", "17.08"),
    ("EMENDA MUNICIPAL 613 VEREADOR", "6.13"), ("EMENDA N. 28.35.01-VER EDWARD", "28.35.01"),
])
def test_o_numero_da_emenda_em_cada_forma_que_o_empenho_escreve(texto, esperado):
    assert esperado in [n for n, _i, _f in M.numeros_no_historico(texto)]


def test_o_empenho_so_liga_com_o_numero_e_mais_um_dado():
    con = _banco([
        _ev("empenho", "E1", 100000.0, "EMENDA MUNICIPAL 1708 VEREADOR JUAREZ LOPES"),
        _ev("liquidacao", "E1", 60000.0), _ev("pagamento", "E1", 40000.0, dia="2026-06-01"), _ev("anulacao", "E1", 10000.0),
        # O número existe no painel, e nada mais confirma: fica sem ligação.
        _ev("empenho", "E2", 77.0, "MEDICAO 17.08 DA OBRA, PARLAMENTAR FULANO", credor="CONSTRUTORA X"),
        # A lei de 2025 tem outra emenda 17.08: não é a deste ano.
        _ev("empenho", "E3", 100000.0, "EMENDA NR. 17.08 EXERCICIO FINANCEIRO DE 2025, NATUREZA IMPOSITIVA VEREADOR JUAREZ LOPES"),
    ])
    r = M.conferir(con, painel=PAINEL, loa=LOA, anexo={})
    e = _por_numero(r)["M-17.08"]
    assert e.empenhos == [("E1", 100000.0)] and e.cnpj == ACCG and e.como_cnpj == "credor"
    emp = r["empenhos"]["E1"]
    assert (emp.liquido, emp.liquidado, emp.pago, emp.ultimo_pagamento) == (90000.0, 60000.0, 40000.0, "2026-06-01")
    assert e.finalidade == "Custeio do hospital" and "pago_fora_do_painel" in e.alertas
    assert "M2025-17.08" in _por_numero(r), "a emenda do ano anterior, empenhada em 2026, aparece com o ano dela"


def test_empenho_de_duas_emendas_e_repartido_como_ele_mesmo_escreve():
    con = _banco([_ev("empenho", "E9", 500000.0, "EPI 3.12 VER.BESSA 50.000,00 EPI 12.23 VER.GEVERSON ABEL 450.000,00 PARA EVENTOS",
                      doc="03611949000116", credor="PAZINI")])
    p = _por_numero(M.conferir(con, painel=PAINEL, loa=[], anexo={}))
    assert p["M-3.12"].empenhos == [("E9", 50000.0)] and p["M-12.23"].empenhos == [("E9", 450000.0)]


def test_o_empenho_que_cita_outro_parlamentar_vira_alerta():
    con = _banco([_ev("empenho", "E5", 50000.0, "EMENDA MUNICIPAL N. 30.15 VEREADOR JUAREZ LOPES CRAS")])
    e = _por_numero(M.conferir(con, painel=PAINEL, loa=[], anexo={}))["M-30.15"]
    assert e.empenhos and "autor_diverge" in e.alertas


def test_o_que_falta_vira_alerta_com_motivo():
    r = M.conferir(_banco([]), painel=PAINEL, loa=LOA + [{"item": "8.32", "vereador": "Denício", "objeto": "x", "valor": 1.0}], anexo={})
    p = _por_numero(r)
    assert {"sem_empenho", "sem_cnpj"} <= set(p["M-17.08"].alertas) and "sem_finalidade" not in p["M-17.08"].alertas
    assert "painel_sem_pagamento" in p["M-9.15"].alertas and "sem_finalidade" in p["M-9.15"].alertas
    assert "nao_acatada" in p["M-30.15"].alertas and "sem_empenho" not in p["M-30.15"].alertas
    assert "fora_do_painel" in p["M-8.32"].alertas
    for codigo, (gravidade, titulo, texto) in M.ALERTAS.items():
        assert gravidade in ("critica", "alta", "media", "sem_dado") and titulo and len(texto) > 25, codigo
    usados = {a for e in r["emendas"] for a in e.alertas}
    assert usados <= set(M.ALERTAS)


def test_a_federal_soma_o_que_cada_um_recebeu_sem_contar_o_retrato_antigo():
    fav = lambda v, mes: ("favorecidos", "202671100004", 2026, mes, "Emenda de Bancada", "BANCADA DE GOIAS", ACCG, "ACCG", None, None, None, None, None, None, v, json.dumps([v, mes]))  # noqa: E731
    con = _banco([_ev("empenho", "F1", 200.0, "PARLAMENTAR: BANCADA DO GOIAS / NR. DA EMENDA: 71100004 PROPOSTA FNS:36000792015202600", fonte="182")],
                 [fav(80.0, "202605"), fav(100.0, "202605"), fav(50.0, "202606")])
    e = _por_numero(M.conferir(con, painel={}, loa=[], anexo={}))["F-202671100004"]
    assert e.recebido == 150.0 and e.empenhos == [("F1", 200.0)] and e.ano == 2026


def test_o_contato_e_da_entidade_e_o_robo_busca_quem_recebeu_emenda(monkeypatch):
    from onisciente.telas import emendas as T
    base = [ACCG, "ENTIDADE", "", "ATIVA", "2000-01-01", "", "2000-01-01", "Associação Privada", "", "9430800", "GOIANIA", "GO",
            "RUA 1, 10, CENTRO", "74000000", "6232000000", "contato@entidade.org.br", "Receita", "2026-12-01", "2026-12-24"]
    con = _banco([_ev("empenho", "E1", 100000.0, "EMENDA MUNICIPAL 17.08 VEREADOR JUAREZ LOPES")], empresas=[base])
    cad = M.conferir(con, painel=PAINEL, loa=LOA, anexo={})["cadastros"][ACCG]
    tela = T._entidade(ACCG, cad, [], "x")
    assert tela["te"] == "6232000000" and tela["em"] == "contato@entidade.org.br" and tela["en"].startswith("RUA 1")
    individual = T._entidade(ACCG, {**cad, "natureza": "Empresário (Individual)"}, [], "x")
    assert not {"te", "em", "en"} & set(individual) and individual["ind"] == 1
    # O robô do cadastro recebe quem recebeu emenda; banco sem despesa nem emenda não pede nada.
    assert ACCG in M.cnpjs_das_emendas(con)
    assert M.cnpjs_das_emendas(sqlite3.connect(":memory:")) == []
    motor = (RAIZ / "onisciente" / "coletores" / "motor_cnpj.py").read_text(encoding="utf-8")
    assert "cnpjs_das_emendas(principal" in motor


def test_a_lei_do_orcamento_e_o_painel_batem():
    """As 977 emendas do texto da lei somam o total que o painel da Prefeitura escreve (o painel corta os centavos)."""
    lei = M.emendas_da_lei(M.LOA.read_text(encoding="utf-8"))
    assert len(lei) == 977 and len({M.numero(x["item"]) for x in lei}) == 977
    painel = M._captura("emendas_municipais")
    assert abs(sum(x["valor"] for x in lei) - painel["totais_do_painel"]["valor"]) < 3
    assert len(painel["linhas"]) == painel["totais_do_painel"]["emendas"] == 998
    assert abs(sum(M.reais(x["valor"]) or 0 for x in painel["linhas"]) - painel["totais_do_painel"]["valor"]) < 20
    assert abs(sum(M.reais(x["pago"]) or 0 for x in painel["linhas"]) - painel["totais_do_painel"]["pago"]) < 20


@pytest.mark.parametrize("prefixo", ["emendas_municipais", "emendas_estaduais", "cadastro_emendas"])
def test_cada_linha_da_captura_tem_o_hash_dela(prefixo):
    cap = M._captura(prefixo)
    assert cap["lida_em"] and cap["fonte"] and cap["linhas"]
    for x in cap["linhas"]:
        assert M.sha({k: v for k, v in x.items() if k != "sha256"}) == x["sha256"], x


def test_captura_do_cadastro_nao_leva_contato_de_empresario_individual():
    for x in M._captura("cadastro_emendas")["linhas"]:
        if "individual" in x["natureza"].lower():
            assert not (x["endereco"] or x["telefone"] or x["email"]), x["cnpj"]


def test_a_aba_esta_no_painel_com_os_filtros_e_o_detalhe():
    from onisciente.telas import dados as D
    from onisciente.telas import pagina as P
    assert any(p[0] == "emendas" and p[1] == "Emendas parlamentares" for p in D.PAGINAS)
    assert P.ABA_DIRETA["emendas"] == "emendas" and "emendas" in P.ICONES
    js = APP.read_text(encoding="utf-8")
    assert "T.emendas = function" in js
    for i in ("em-busca", "em-esf", "em-autor", "em-est", "em-org", "em-al", "em-ano", "em-csv"):
        assert f"'{i}'" in js or f'id="{i}"' in js, i


def test_o_cnpj_do_painel_completa_e_o_erro_dele_vira_alerta():
    """24/12/2026: a página Beneficiário do painel publica o CNPJ, parte com erro de digitação."""
    def linha(n, cnpj):
        return {"emenda": n, "parlamentar": "Fulano", "instituicao": "Entidade " + n, "valor": "1000", "pago": "0",
                "situacao": "A empenhar", "processo": "1", "cnpj": cnpj}
    ems = M.municipais({"linhas": [linha("1.01", "01.585.595/0001- 57"), linha("1.02", "17.736.850/000-55"),
                                   linha("1.03", "01.585.595/0001-57"), linha("1.04", ""), linha("1.05", "1585595000157")]}, [])
    emp = M.Empenho(numero="E9", data="2026-05-01", valor=1000.0, documento="01.619.790/0001-50", credor="SANTA CASA",
                    elemento="33504100", historico="", orgao="", fonte="100", sha256="x")
    ems["1.03"].empenhos = [("E9", 1000.0)]
    M.dar_cnpj(list(ems.values()), {"E9": emp}, {})
    assert (ems["1.01"].cnpj, ems["1.01"].como_cnpj) == ("01585595000157", "painel")
    assert not ems["1.02"].cnpj and "cnpj_invalido" in ems["1.02"].alertas and ems["1.02"].cnpj_painel == "17.736.850/000-55"
    assert ems["1.03"].cnpj == "01619790000150" and "cnpj_diverge" in ems["1.03"].alertas
    assert ems["1.05"].cnpj == "01585595000157"               # o zero do começo, que a planilha da fonte come
    assert not ems["1.04"].cnpj and not ems["1.04"].alertas


def test_no_celular_a_lista_curta_fica_curta_e_o_rotulo_comprido_quebra():
    """24/12/2026: no celular a linha escondida virava cartão (display:block vence o hidden) e o selo de 62 letras
    alargava a página."""
    css = (APP.parent / "app.css").read_text(encoding="utf-8")
    assert ".t.cartoes tr[hidden]{display:none}" in css
    assert ".em-als .selo{white-space:normal}" in css
