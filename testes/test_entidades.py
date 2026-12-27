"""A ficha das entidades que receberam emendas (pedido do titular de 25/12/2026)."""

from __future__ import annotations

import json
import re

import pytest

from onisciente import RAIZ
from onisciente.coletores import emendas_contatos as C
from onisciente.conferencias import emendas as M
from onisciente.conferencias import entidades as N
from onisciente.telas import dados as D
from onisciente.telas import entidades as E
from onisciente.telas import pagina as P

OSC, ACCG = "13592558000155", "01585595000157"
APP = RAIZ / "docs" / "onisciente" / "app"


def _tela() -> dict:
    m = re.search(r'<script type="application/json" id="d-tela">(.*?)</script>', (APP / "entidades.html").read_text(encoding="utf-8"), re.S)
    return json.loads(m[1])


@pytest.fixture(scope="module")
def tela() -> dict:
    return _tela()


def test_a_tela_fica_na_aba_das_emendas():
    assert any(p[0] == "entidades" for p in D.PAGINAS)
    assert next(a for a in P.ABAS if a[0] == "emendas")[4] == ("emendas", "entidades")
    assert P.aba_da_tela("entidades") == "emendas"


def test_a_federal_repartida_nao_fica_inteira_com_o_primeiro():
    def emp(c, v):
        return {"fonte": "uniao", "cnpj": c, "valor": v, "pago": 0.0}
    e = M.Emenda(id="F-1", esfera="federal", ano=2026, numero="1", autor="A", cnpj=OSC, valor=100.0, origem_empenhos=[emp(OSC, 10.0), emp(ACCG, 90.0)],
                 favorecidos=[{"tipo": "recebido", "cnpj": ACCG, "nome": "x", "v": 80.0, "mes": "202608"}])
    assert M.quem_recebeu(e, {}) == {OSC: (10.0, 0), ACCG: (90.0, 80.0)}
    um = M.Emenda(id="F-2", esfera="federal", ano=2026, numero="2", autor="A", cnpj=OSC, valor=100.0, origem_empenhos=[emp(OSC, 60.0), emp(OSC, 40.0)])
    assert M.quem_recebeu(um, {}) == {OSC: (100.0, 0)}
    # Sem empenho lido e com outro recebedor, a emenda inteira não vai para quem a fonte nomeia primeiro.
    outro = M.Emenda(id="F-3", esfera="federal", ano=2026, numero="3", autor="A", cnpj=OSC, valor=100.0,
                     favorecidos=[{"tipo": "recebido", "cnpj": ACCG, "nome": "x", "v": 5.0, "mes": "202608"}])
    assert M.quem_recebeu(outro, {}) == {OSC: (0, 0), ACCG: (0, 5.0)}


def test_cada_entidade_tem_uma_ficha_com_a_parte_dela(tela):
    ents = tela["entidades"]
    assert len({x["c"] for x in ents}) == len(ents) > 700
    for x in ents:
        do_ano = [y for y in x["l"] if y[2] == tela["ano"]]
        assert x.get("no", 0) == len(do_ano)
        assert x.get("v", 0) == pytest.approx(sum(y[6] for y in do_ano), abs=0.02)
        assert x.get("pg", 0) == pytest.approx(sum(y[7] for y in do_ano), abs=0.02)
    t = tela["resumo"]
    assert t["n"] == sum(1 for x in ents if x.get("no")) and t["presidente"] > 0.9 * t["n"]
    # As municipais fecham com o total da lei: cada emenda conta uma vez só.
    municipais = sum(y[6] for x in ents for y in x["l"] if y[1] == "m" and y[2] == tela["ano"])
    assert municipais <= 185_117_062.44 + 1


def test_a_tela_e_o_arquivo_de_dados_dizem_o_mesmo(tela):
    arq = json.loads((APP / "emendas.json").read_text(encoding="utf-8"))
    ids = {e["id"] for e in arq["emendas"]}
    for x in tela["entidades"]:
        a = arq["entidades"][x["c"]]
        assert a["destinado"] == x.get("v", 0) and a["pago_ou_recebido"] == x.get("pg", 0) and set(a["emendas"]) <= ids


def test_a_lista_tem_oscs_cooperativas_e_sistema_s_e_o_arquivo_de_dados_segue_com_todas(tela):
    """Pedidos do titular de 27/12/2026: "Remova sindicatos também" e, depois, "Volte as cooperativas e sistema S"."""
    assert tela["entidades"] and {x["t"] for x in tela["entidades"]} == set(E.NA_LISTA) and "todas" not in tela
    assert not any(re.match(r"SINDICATO|CONSELHO ESCOLAR|CAIXA ESCOLAR|MUNICIPIO D|FUNDO MUNICIPAL", x.get("r") or x["n"]) for x in tela["entidades"])
    fora = dict(tela["fora"])
    assert fora["órgãos públicos"] > 500 and fora["sindicatos"] > 20 and fora["conselhos escolares e unidades executoras de órgão público"] > 200
    assert not {"cooperativas", "serviços sociais autônomos"} & set(fora)
    arq = json.loads((APP / "emendas.json").read_text(encoding="utf-8"))["entidades"]
    assert {c for c, a in arq.items() if a.get("na_lista")} == {x["c"] for x in tela["entidades"]}
    assert {a["tipo"] for a in arq.values() if a.get("tipo")} >= {E.TIPOS["pub"], E.TIPOS["sin"], E.TIPOS["esc"]}
    em = json.loads(re.search(r'<script type="application/json" id="d-tela">(.*?)</script>', (APP / "emendas.html").read_text(encoding="utf-8"), re.S)[1])
    assert {c for c, x in em["entidades"].items() if x.get("oc")} == {x["c"] for x in tela["entidades"]}


def test_o_tipo_vem_da_natureza_e_o_conselho_escolar_sai_a_parte():
    assert E.tipo("Associacao Privada", "SINDICATO RURAL DE IPORA") == "sin"            # registrado como associação, segue sindicato
    assert E.tipo("Cooperativa", "COOPERATIVA SOCIAL DE TRABALHO PARA AUTISTA") == "osc" and E.tipo("Cooperativa", "X") == "coo"
    assert E.tipo("Servico Social Autonomo", "SENAC") == "ssa" and E.tipo("Organizacao Social (OS)", "X") == E.tipo("Organizacao Religiosa", "X") == "osc"
    assert E.tipo("Associacao Privada", "CONSELHO TOBIAS BARRETO", "COLEGIO ESTADUAL OZIEL ALVES PEREIRA") == "esc"
    assert E.tipo("Associacao Privada", "COLEGIO ALICERCE") == E.tipo("Associacao Privada", "CONSELHO COMUNITARIO DE SEGURANCA") == "osc"
    assert E.tipo("Associacao Privada", "ASSOCIACAO DOS MORADORES") == "osc"
    assert E.tipo("Associacao Privada", "CONSELHO ESCOLAR NAZIR SAFATLE") == E.tipo("Associacao Privada", "CONS ESC X") == "esc"
    assert E.tipo("Entidade Sindical", "FEDERACAO DOS TRABALHADORES") == "sin"
    assert E.tipo("Fundo Publico da Administracao Direta Municipal", "FMS") == E.tipo("Municipio", "X") == E.tipo("Autarquia Federal", "X") == "pub"
    assert E.tipo("Fundacao Publica de Direito Publico Municipal", "X") == "pub" and E.tipo("Fundacao Privada", "X") == "osc"
    assert E.tipo("Sociedade Empresaria Limitada", "X") == "emp" and E.tipo("", "X") == "nd"


def test_o_email_da_base_completa_o_cadastro_sem_trocar_o_que_ja_havia(monkeypatch):
    monkeypatch.setattr(M, "_capturas", lambda p, *a: iter([{"linhas": [{"cnpj": OSC, "razao": "A", "telefone": "6232000000", "email": ""}]}]) if p == "cadastro_emendas" else iter([]))
    monkeypatch.setattr(N, "contatos", lambda: {OSC: {"cnpj": OSC, "email": "a@b.org", "telefone": "6299999999"}})
    c = M.cadastros(None, [OSC])[OSC]
    assert c["email"] == "a@b.org" and c["telefone"] == "6232000000"


def test_o_mapa_das_oscs_so_traz_a_area_marcada():
    linhas = [{"cnpj": "1585595000157", "Area_Saude": "1", "Area_Religiao": "0"}, {"cnpj": OSC, "Area_Saude": "0"}, {"cnpj": "99999999000191", "Area_Saude": "1"}]
    assert C.linhas_do_mapa(linhas, {OSC, ACCG}) == [{"cnpj": ACCG, "ar": ["Saúde"]}]


def test_leitura_que_falha_nao_apaga_a_anterior(tmp_path):
    assert C.gravar("x.json", "f", "p", "2026-12", [{"cnpj": OSC}], [], tmp_path)
    antes = (tmp_path / "x.json").read_text(encoding="utf-8")
    assert not C.gravar("x.json", "f", "p", "2027-01", [{"cnpj": ACCG}], ["Estabelecimentos3.zip: HTTP 503"], tmp_path)
    assert not C.gravar("x.json", "f", "p", "2027-01", [], [], tmp_path)
    assert (tmp_path / "x.json").read_text(encoding="utf-8") == antes


def test_o_certificado_diz_a_data_da_lista():
    assert N.cebas() and all("na lista de 04/12/2024" in t and "até" in t for ts in N.cebas().values() for t in ts)


def test_a_aba_das_entidades_nao_mostra_contador_de_indicios():
    """A tela não tem fichas de indício: o zero ao lado do nome parecia dizer que ninguém recebeu."""
    js = (RAIZ / "onisciente/telas/estatico/app.js").read_text(encoding="utf-8")
    assert "'entidades'" in js.split("var SEM_CONTA = [", 1)[1].split("]", 1)[0]


# --- o contato do espelho da emenda, no SEI da Prefeitura (pedido do titular de 26/12/2026) ---------------------------

def test_o_contato_do_espelho_traz_de_onde_saiu():
    d = json.loads(N.ESPELHO.read_text(encoding="utf-8"))
    ls = d["linhas"]
    assert len({x["cnpj"] for x in ls}) == len(ls) == d["entidades_com_contato"] > 250
    assert d["processos_com_espelho"] <= d["processos_abertos"]
    for x in ls:
        assert re.fullmatch(r"\d{14}", x["cnpj"]) and re.fullmatch(r"\d\d\.\d+\.\d{9}-\d", x["processo"]) and re.fullmatch(r"\d{7,9}", x["documento"])
        assert re.fullmatch(r"202[5-7]-\d\d-\d\d", x["data"])
        assert x["telefones"] or x["emails"]
        assert all(re.fullmatch(r"[1-9]\d(?:9?\d{8})", t) for t in x["telefones"])
        assert all(re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", e) and e == e.lower() for e in x["emails"])


def test_o_espelho_nao_publica_dado_particular():
    t = N.ESPELHO.read_text(encoding="utf-8")
    assert not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d\d\b", t)                    # CPF
    assert not re.search(r"\bOAB\b|ag[eê]ncia|conta corrente", t, re.I)          # advogado e banco


def test_a_divergencia_com_a_receita():
    assert N.difere_da_receita(["62999782925"], [], "(62) 9978-2925", "") == []          # o nono dígito que falta na Receita
    assert N.difere_da_receita(["62999782925"], ["a@x.org"], "62 32911032", "b@x.org") == ["telefone", "e-mail"]
    assert N.difere_da_receita(["62999782925"], ["a@x.org"], "", "") == []               # a Receita não traz: não é divergência


def test_a_ficha_mostra_o_espelho(tela):
    com = [x for x in tela["entidades"] if x.get("es")]
    assert len(com) > 200 and all(x["es"]["p"] and x["es"]["d"] and x["es"]["dt"] for x in com)
    t = tela["resumo"]
    assert t["espelho"] > 200 and t["telefone"] >= sum(1 for x in com if x.get("no") and x["es"].get("te"))
    arq = json.loads((APP / "emendas.json").read_text(encoding="utf-8"))["entidades"]
    for x in com[:40]:
        assert arq[x["c"]]["contato_no_espelho"]["processo_sei"] == x["es"]["p"]


def test_cada_fonte_da_tela_abre_o_original(tela):
    m = re.search(r'<script type="application/json" id="d-fontes">(.*?)</script>', (APP / "entidades.html").read_text(encoding="utf-8"), re.S)
    fontes = json.loads(m[1])
    assert set(tela["chaves"].values()) <= set(fontes)
    assert fontes[tela["chaves"]["espelho"]]["u"].startswith("https://sei.goiania.go.gov.br/")


# --- o contato que outra página pública traz (pedido do titular de 26/12/2026: completar o que faltou) -----------------

def test_o_contato_de_outra_fonte_diz_a_pagina():
    d = json.loads(N.OUTRAS.read_text(encoding="utf-8"))
    ls = d["linhas"]
    assert len({x["cnpj"] for x in ls}) == len(ls) == d["entidades"] > 200
    for x in ls:
        assert re.fullmatch(r"\d{14}", x["cnpj"]) and (x["telefones"] or x["emails"] or x.get("presidente"))
        assert not (x["telefones"] or x["emails"]) or (x["fonte"] and re.match(r"https?://", x["pagina"]))
        assert all(re.fullmatch(r"[1-9]\d(?:9?\d{8})", t) for t in x["telefones"])
        assert all(re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", e) and e == e.lower() for e in x["emails"])
        assert not x.get("presidente") or x["presidente"]["pagina"].startswith("https://")
    assert not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d\d\b", N.OUTRAS.read_text(encoding="utf-8"))


def test_a_ficha_mostra_o_contato_de_outra_fonte(tela):
    ts = [x for x in tela["entidades"] if x.get("no")]
    sem = [x for x in ts if not any(o.get("te") or o.get("em") for o in (x, x.get("es", {}), x.get("of", {})))]
    assert sum(1 for x in ts if x.get("of")) > 20 and len(sem) < 25
    arq = json.loads((APP / "emendas.json").read_text(encoding="utf-8"))["entidades"]
    for x in [x for x in ts if x.get("of", {}).get("u")][:40]:
        assert arq[x["c"]]["contato_em_outra_fonte"]["pagina"] == x["of"]["u"]
