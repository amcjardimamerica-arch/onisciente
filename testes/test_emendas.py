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
    assert ems["1.03"].cnpj == "01619790000150" and "recebedor_diverge" in ems["1.03"].alertas
    assert ems["1.05"].cnpj == "01585595000157"               # o zero do começo, que a planilha da fonte come
    assert not ems["1.04"].cnpj and not ems["1.04"].alertas


def test_no_celular_a_lista_curta_fica_curta_e_o_rotulo_comprido_quebra():
    """24/12/2026: no celular a linha escondida virava cartão (display:block vence o hidden) e o selo de 62 letras
    alargava a página."""
    css = (APP.parent / "app.css").read_text(encoding="utf-8")
    assert ".t.cartoes tr[hidden]{display:none}" in css
    assert ".em-als .selo{white-space:normal}" in css


def _emp(n, valor, doc, credor="X", dia="2026-06-10", anulado=0.0, pago=0.0, hist="", fonte="100", elemento="33504100"):
    return M.Empenho(numero=n, data=dia, valor=valor, documento=doc, credor=credor, elemento=elemento, historico=hist,
                     orgao="", fonte=fonte, sha256="x", anulado=anulado, pago=pago)


def _sancao(tipo="Impedimento/proibição de contratar com prazo determinado", orgao="Prefeitura Municipal de Surubim (PE)",
            ini="2025-12-03", fim="2027-12-03", abr="Em todos os Poderes da Esfera do órgão sancionador", esf="MUNICIPAL",
            cad="CEIS"):
    return {"cadastro": cad, "inicio": ini, "fim": fim, "orgao": orgao, "tipo": tipo, "base": "", "mesmo": True,
            "abrangencia": abr, "esfera": esf, "fundamento": ""}


def _federal(mes="202608"):
    return M.Emenda(id="F-1", esfera="federal", ano=2026, numero="1", autor="A", entidade="B", cnpj=OSC,
                    favorecidos=[{"tipo": "recebido", "cnpj": OSC, "nome": "B", "v": 10.0, "mes": "202608"},
                                 {"tipo": "recebido", "cnpj": ACCG, "nome": "C", "v": 5.0, "mes": mes}])


@pytest.mark.parametrize("sancao, mes, alerta", [
    (_sancao(), "202608", "sancao_registrada"),                                       # de outro município: alcance a conferir
    (_sancao(ini="2026-10-02", fim="2026-12-29"), "202607", None),                    # começou depois do recebimento
    (_sancao(ini="2026-12-02", fim="2027-01-01"), "202612", "sancao_registrada"),     # começou no mesmo mês
    (_sancao(tipo="Multa", cad="CNEP"), "202608", None),                              # multa não impede contratar
    (_sancao(tipo="Publicação extraordinária da decisão condenatória", cad="CNEP"), "202608", None),
    (_sancao(tipo="Suspensão", orgao="Embasa (BA)", abr="No órgão sancionador", esf="ESTADUAL"), "202608", "sancao_registrada"),
    (_sancao(tipo="Declaração de Inidoneidade com prazo determinado", orgao="CGU", abr="Sem Informação"), "202608", "impedida"),
    (_sancao(orgao="CGU", abr="Todas as Esferas em todos os Poderes", esf="FEDERAL"), "202608", "impedida")])
def test_a_sancao_so_e_critica_quando_valia_na_data_e_alcanca_o_repasse(sancao, mes, alerta):
    """24/12/2026: a página nomeia empresas; sanção de outro órgão, de outra data ou multa não é impedimento do repasse.
    E a conferência vale para todos os que receberam, não só para o primeiro."""
    e = _federal(mes)
    M.alertar(e, {}, None, {ACCG: [sancao]})
    assert {"impedida", "sancao_registrada"} & set(e.alertas) == ({alerta} if alerta else set())


def test_a_sancao_do_proprio_municipio_alcanca_o_empenho_dele():
    e = M.Emenda(id="M-1", esfera="municipal", ano=2026, numero="1", autor="A", entidade="C", cnpj=ACCG, valor=10.0,
                 empenhos=[("E1", 10.0)])
    M.alertar(e, {"E1": _emp("E1", 10.0, ACCG)}, None, {ACCG: [_sancao(orgao="Prefeitura Municipal de Goiânia (GO)")]})
    assert "impedida" in e.alertas


def test_a_anulacao_do_empenho_repartido_entra_na_parte_de_cada_emenda():
    emps = {"E1": _emp("E1", 500.0, ACCG, anulado=500.0)}
    a = M.Emenda(id="M-1", esfera="municipal", ano=2026, numero="1", autor="A", empenhos=[("E1", 450.0)])
    b = M.Emenda(id="M-2", esfera="municipal", ano=2026, numero="2", autor="A", empenhos=[("E1", 50.0)])
    assert M.parte(a, emps, "anulado") == 450.0 and M.parte(b, emps, "anulado") == 50.0
    assert M.parte(a, emps, "liquido") == M.parte(b, emps, "liquido") == 0.0


def test_o_empenho_federal_respeita_o_ano_e_junta_os_do_mesmo_numero():
    out = {"202671100004": M.Emenda(id="F-202671100004", esfera="federal", ano=2026, numero="202671100004", autor="A",
                                    origem="portal_uniao")}
    emps = {"E1": _emp("E1", 1.0, ACCG, fonte="181", hist="NR. DA EMENDA: 71100004 PROPOSTA FNS:36000792015202500"),
            "E2": _emp("E2", 2.0, ACCG, fonte="181", hist="EMENDA FEDERAL NR. 71100001"),
            "E3": _emp("E3", 3.0, ACCG, fonte="181", hist="EMENDA FEDERAL NR. 71100001")}
    M.federais_no_empenho(out, emps, set())
    assert not out["202671100004"].empenhos and out["202571100004"].empenhos == [("E1", 1.0)]
    assert out["s.a.-71100001"].empenhos == [("E2", 2.0), ("E3", 3.0)]


def test_cada_um_que_recebeu_entra_com_a_sua_parte():
    e = M.Emenda(id="F-1", esfera="federal", ano=2026, numero="1", autor="A", cnpj=OSC, valor=18.0, favorecidos=[
        {"tipo": "parceria", "cnpj": OSC, "nome": "Estado", "v": 12.0}, {"tipo": "parceria", "cnpj": ACCG, "nome": "Fundo", "v": 6.0},
        {"tipo": "recebido", "cnpj": ACCG, "nome": "Fundo", "v": 5.6, "mes": "202608"}])
    assert M.quem_recebeu(e, {}) == {OSC: (12.0, 0), ACCG: (6.0, 5.6)}
    m = M.Emenda(id="M-1", esfera="municipal", ano=2026, numero="1", autor="A", cnpj=OSC, valor=10.0,
                 empenhos=[("E1", 7.0), ("E2", 3.0)])
    assert M.quem_recebeu(m, {"E1": _emp("E1", 7.0, OSC, pago=7.0), "E2": _emp("E2", 3.0, ACCG)}) == {OSC: (7.0, 7.0), ACCG: (3.0, 0)}


def test_empenho_repetido_sem_pagamento_nao_e_pagamento_acima():
    def e():
        return M.Emenda(id="M-4.02", esfera="municipal", ano=2026, numero="4.02", autor="A", entidade="H", cnpj=ACCG,
                        valor=100.0, empenhos=[("E1", 100.0), ("E2", 100.0)])
    a, b = e(), e()
    M.alertar(a, {n: _emp(n, 100.0, ACCG) for n in ("E1", "E2")}, None, {})
    M.alertar(b, {n: _emp(n, 100.0, ACCG, pago=100.0) for n in ("E1", "E2")}, None, {})
    assert "empenho_repetido" in a.alertas and "acima_da_emenda" not in a.alertas
    assert "acima_da_emenda" in b.alertas and "empenho_repetido" not in b.alertas


def test_o_painel_que_nomeia_o_proprio_municipio_nao_diverge_do_fundo():
    """CRAS e CREAS são da Prefeitura: o repasse ao fundo de assistência é o caminho normal, não troca de entidade."""
    def ver(entidade, credor):
        e = M.Emenda(id="M-1", esfera="municipal", ano=2026, numero="1", autor="A", entidade=entidade, cnpj_painel="01619790000150",
                     empenhos=[("E1", 5.0)])
        M.dar_cnpj([e], {"E1": _emp("E1", 5.0, ACCG, credor=credor)}, {})
        return set(e.alertas)
    assert not ver("CRAS DA VILA REDENÇÃO", "FUNDO MUNICIPAL DE ASSISTENCIA SOCIAL - FMAS")
    assert ver("ASSOCIAÇÃO VIVA GATO", "INSTITUTO CARAVANA AU MOVEL") == {"recebedor_diverge"}
    assert ver("CRECHE LUIGINA", "CRECHE LUIGINA") == {"cnpj_diverge"}


@pytest.mark.parametrize("entidade, finalidade, razao, esperado", [
    ("SPORT CLUB GOIÂNIA BULLDOGS", "ações desenvolvidas pela Associação de Conselheiros Tutelares - ACETEGO", "", "entidade"),
    ("ASSOCIAÇÃO COMUNIDADE BATISTA - ACB", "Emenda para o GRUPO FUTURO - GESTÃO DE SAÚDE", "", "entidade"),
    ("INCESC - INSTITUTO CIDADÃO DE EDUCAÇÃO, SAÚDE, CULTURA, ESPORTE E LAZER,", "ações de saúde pelo Instituto Base", "", "entidade"),
    ("INSTITUTO LE CHAIM", "Emenda para a Unidade Básica de Saúde - UBS no Parque Atheneu", "", "orgao"),
    # Um sobrenome ou a universidade em comum não faz de duas entidades a mesma
    ("CENTRO EDUCACIONAL INFANTIL MARIA SABINO OLIVEIRA", "reforma do Lar Espírita Canuto de Oliveira", "", "entidade"),
    ("FUNDAÇÃO DE APOIO À PESQUISA DA UFG - FUNAPE", "custeio e apoio ao projeto, Fundação Rádio e Televisão Educativa RTVE - UFG", "", "entidade"),
    # A mesma entidade, escrita de outro jeito
    ("ASSOCIAÇÃO SÓCIO CULTURAL E DESPORTIVA", "através da ASSOCIAÇÃO SOCIOCULTURAL E DESPORTIV DE GOIÁS", "", ""),
    ("FEDERAÇÃO DE KARATÊ GOIANA", "promovido pela FEDERAÇÃO DE KARTÊ GOIANA", "", ""),
    ("INSTITUTO BASE - INSTITUTO BRASILEIRO DE ASSISTÊNCIA SOCIAL, SAÚDE E EDUCAÇÃO",
     "Emenda para o INSTITUTO BRASILEIRO DA ASSISTÊNCIA SOCIAL, SAÚDE E EDUCAÇÃO", "", ""),
    ("ASDOWN", "Emenda para a ASSOCIAÇÃO DOWN", "ASSOCIACAO DOWN DE GOIAS", ""),
    # Quem recebe é a secretaria, que pode comprar para a entidade; e finalidade que não nomeia ninguém
    ("SECULT", "Emenda para a ASSOCIAÇÃO BENEFICENTE PORTAS ABERTAS", "", ""),
    ("INSTITUTO APOIAR", "Emenda para custeio de evento cultural junino na Região Norte", "", ""),
])
def test_a_finalidade_que_cita_outra_entidade_vira_alerta_neutro(entidade, finalidade, razao, esperado):
    e = M.Emenda(id="M-1", esfera="municipal", ano=2026, numero="1", autor="A", entidade=entidade, finalidade=finalidade)
    cad = {"razao": razao} if razao else None
    assert M.finalidade_de_outra(e, {}, cad) == esperado
    M.alertar(e, {}, cad, {})
    assert ("finalidade_outra" in e.alertas) == bool(esperado)
    # Só as municipais: nas outras esferas a finalidade não vem da lista da lei do orçamento de Goiânia.
    e.esfera = "federal"
    assert M.finalidade_de_outra(e, {}, cad) == ""
    texto = M.ALERTAS["finalidade_outra"]
    assert texto[0] == "media" and "remanejamento regular" in texto[2]


def test_o_credor_do_empenho_citado_na_finalidade_basta():
    """23.02: o painel nomeia uma entidade, e o empenho já está no nome da que a lei cita."""
    e = M.Emenda(id="M-1", esfera="municipal", ano=2026, numero="1", autor="A", entidade="ASSOCIAÇÃO COMUNIDADE BATISTA - ACB",
                 finalidade="recursos repassados a ASSOCIAÇÃO S.O.S. VIDAS", empenhos=[("E1", 5.0)])
    assert M.finalidade_de_outra(e, {"E1": _emp("E1", 5.0, ACCG, credor="ASSOCIACAO S.O.S. VIDAS")}, None) == ""
    assert M.finalidade_de_outra(e, {"E1": _emp("E1", 5.0, ACCG, credor="ASSOCIACAO COMUNIDADE BATISTA")}, None) == "entidade"


def test_as_federais_pagas_so_a_quem_tem_sede_aqui_ficam_a_parte():
    e = _federal()
    e.recorte = "Recebida por quem tem sede em Goiânia"
    assert e.so_sede
    e.recorte = "Destinada a Goiânia"
    assert not e.so_sede
    js = APP.read_text(encoding="utf-8")
    assert "federal_destino" in js and "federal_sede" in js and "Federal paga a quem tem sede aqui" in js


def test_os_telefones_do_cadastro_saem_separados():
    from onisciente.telas.emendas import telefones
    assert telefones("6232437000,6232437188") == "6232437000 / 6232437188"
    assert telefones("6281153691,000000000000") == "6281153691" and telefones("(62) 3519-1646") == "(62) 3519-1646"


def test_o_arquivo_de_dados_diz_o_mesmo_que_a_aba():
    """O arquivo que outro sistema lê (24/12/2026) sai da própria aba: mesma lista, mesmos valores, entidade inteira."""
    import re
    from onisciente.telas import emendas as E
    app = RAIZ / "docs" / "onisciente" / "app"
    aba = json.loads(re.search(r'<script[^>]*id="d-tela"[^>]*>(.*?)</script>', (app / "emendas.html").read_text(encoding="utf-8"), re.S)[1])
    arq = json.loads((app / E.ARQUIVO).read_text(encoding="utf-8"))
    assert arq["resumo"] == aba["resumo"] and len(arq["emendas"]) == len(aba["emendas"])
    do_ano = [e for e in arq["emendas"] if e.get("ano") == arq["exercicio"]]
    for grupo in ("municipal", "estadual"):
        meu = [e for e in do_ano if e["esfera"] == grupo]
        assert len(meu) == arq["resumo"][grupo]["n"]
        assert round(sum(e.get("valor", 0) for e in meu if not e.get("fora_da_soma")), 2) == arq["resumo"][grupo]["valor"]
    sede = [e for e in do_ano if e["grupo"] == "sede"]
    assert len(sede) == arq["resumo"]["federal_sede"]["n"] and all(e["esfera"] == "federal" for e in sede)
    assert {e["cnpj"] for e in arq["emendas"] if e.get("cnpj")} <= set(arq["entidades"])
    assert set().union(*(e.get("alertas", []) for e in arq["emendas"])) <= set(arq["alertas"])
