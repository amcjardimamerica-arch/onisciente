"""O portal da transparência da Prefeitura, módulo a módulo (pedido do titular de 24/12/2026).

O que estes testes guardam: a exportação sai com o filtro aplicado e com todas as colunas da fonte; duas respostas
iguais para períodos diferentes não viram dado; a falha fica escrita e não apaga o que já estava lido; a dívida ativa
não republica nome; o que foi lido na tela diz que foi, com a data; e o arquivo gravado bate com o código do índice.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date

import pytest

from onisciente import RAIZ
from onisciente.coletores import portal_goiania as P
from onisciente.coletores.base import Leitura
from onisciente.telas import portal as Q

PAGINA = """<html><form action="X.aspx" method="post">
<input type="hidden" name="__OSVSTATE" value="s0"><input type="hidden" name="__VIEWSTATE" value="">
<select name="a$wtcboMes"><option value="__ossli_00">Todos</option><option value="__ossli_01">Janeiro</option>
<option value="__ossli_03">Março</option></select>
<select name="a$wtcboAno"><option value="2025">2025</option><option value="2026">2026</option></select>
<select name="a$wtselExportar"><option value="__ossli_0">Exportar</option><option value="__ossli_2">CSV</option></select>
<input type="submit" name="a$wt9" value="Buscar"><input type="submit" name="a$wtbtnExportar" value="Exportar"></form></html>"""
MOD = {"id": "x", "nome": "Lista X", "pagina": "X.aspx", "recorte": "ano", "campo_ano": "wtcboAno", "campo_mes": "wtcboMes",
       "botao": "Buscar", "data": "Data", "valor": "Valor"}
CFG = {"base": "https://portal.exemplo/", "anos": [2025, 2026], "modulos": [MOD], "documentos": []}


class Portal:
    """O portal de mentira: guarda o filtro que o Buscar aplicou e exporta só o ano dele."""

    def __init__(self, linhas, *, ignora_filtro=False, cai=()):
        self.linhas, self.ignora, self.cai, self.ano, self.corpos = linhas, ignora_filtro, set(cai), None, []

    def __call__(self, url, *, tempo=60, formulario=None, cabecalhos=None, fonte=""):
        if formulario is None:
            return Leitura(True, url, PAGINA.encode(), http=200)
        self.corpos.append(formulario)
        if "__AJAX" in formulario:
            self.ano = formulario["a$wtcboAno"]
            return Leitura(True, url, ('<script>OsJSONUpdate({"outers":{},"hidden":{"__OSVSTATE":"s1"}})</script>').encode(), http=200)
        assert formulario["__OSVSTATE"] == "s1" and formulario["a$wtselExportar"] == "__ossli_2"
        if self.ano in self.cai:
            return Leitura(False, url, erro="HTTP 500", http=500)
        fica = [l for l in self.linhas if self.ignora or l.split(";")[1].endswith(self.ano)]
        return Leitura(True, url, "\r\n".join(["Nome;Data;Valor"] + fica).encode("cp1252"), http=200)


def _coletar(portal, indice, pasta, **k):
    P.coletar_modulo(MOD, CFG, indice, pasta=pasta, ler=portal, hoje=date(2026, 12, 24), pausa=0, diz=lambda t: None, **k)


def test_exportacao_aplica_o_filtro_e_grava_com_hash(tmp_path):
    ind = {"modulos": {}, "documentos": {}}
    _coletar(Portal(["AÇÃO        ;02/01/2025;10,50", "B;03/02/2026;1.000,00", "C;04/02/2026;2,00"]), ind, tmp_path)
    reg = ind["modulos"]["x"]
    assert [reg["recortes"][a]["linhas"] for a in ("2025", "2026")] == [1, 2] and reg["colunas"] == ["Nome", "Data", "Valor"]
    assert P.ler_jsonl(tmp_path / "x_2025.jsonl.gz") == [{"Nome": "AÇÃO", "Data": "02/01/2025", "Valor": "10,50", "_recorte": "2025"}]
    for nome, a in reg["arquivos"].items():
        assert hashlib.sha256((tmp_path / nome).read_bytes()).hexdigest() == a["sha256"]


def test_filtro_nao_aplicado_nao_vira_dado_do_outro_ano(tmp_path):
    ind = {"modulos": {}, "documentos": {}}
    _coletar(Portal(["A;02/01/2026;1,00"], ignora_filtro=True), ind, tmp_path)
    assert "filtro de período não foi aplicado" in ind["modulos"]["x"]["recortes"]["2026"]["erro"]
    assert list(ind["modulos"]["x"]["arquivos"]) == ["x_2025.jsonl.gz"]


def test_falha_fica_escrita_e_nao_apaga_o_que_ja_estava_lido(tmp_path):
    ind = {"modulos": {}, "documentos": {}}
    ls = ["A;02/01/2025;1,00", "B;02/01/2026;1,00"]
    _coletar(Portal(ls), ind, tmp_path)
    antes = (tmp_path / "x_2026.jsonl.gz").read_bytes()
    _coletar(Portal(ls, cai={"2026"}), ind, tmp_path)
    r = ind["modulos"]["x"]["recortes"]
    assert r["2026"]["erro"] == "HTTP 500" and r["2026"]["linhas"] == 1 and "erro" not in r["2025"]
    assert (tmp_path / "x_2026.jsonl.gz").read_bytes() == antes


def test_titulo_colado_na_primeira_linha_e_separador_no_texto():
    _t, ls = P.ler_csv("Empresa; Orgao; FimACME;SEMAD;2026\r\nB;C;D;;".encode(), cabecalho=["Empresa", "Orgao", "Fim"])
    assert ls[0] == {"Empresa": "ACME", "Orgao": "SEMAD", "Fim": "2026"} and ls[1]["Fim"] == "D"
    _t, ls = P.ler_csv(b"A;B\nx;y;z\n")
    assert ls[0]["_colunas_a_mais"] == ["z"]                    # nada se perde
    _t, ls = P.ler_csv(b"A;B\n<b>x</b><a href='javascript:;' onClick=f('?a=1;b=2');>y</a>;z\n", com_html=True)
    assert ls == [{"A": "xy", "B": "z"}]
    with pytest.raises(ValueError):
        P.ler_csv(b"Outro;Titulo\n", cabecalho=["Empresa", "Orgao"])


def test_so_entra_o_escopo_ou_o_que_segue_em_vigor():
    m = {"datas_do_escopo": ["D"], "inicio_da_vigencia": "I", "fim_da_vigencia": "F"}
    anos = [2024, 2025, 2026]
    assert P.no_escopo(m, {"D": "01/02/2024"}, anos)
    assert P.no_escopo(m, {"D": "01/02/2020", "I": "01/02/2020", "F": "01/02/2025"}, anos)
    assert not P.no_escopo(m, {"D": "01/02/2020", "I": "01/02/2020", "F": "01/02/2022"}, anos)


def test_tela_nao_mostra_o_que_e_anterior_ao_escopo():
    ler = lambda n: json.loads((P.PASTA / "leitura_tela" / f"{n}.json").read_text(encoding="utf-8"))
    r, c, d = ler("renuncia_receita"), ler("convenios_recebidos"), ler("documentos")
    for n, x in (("renuncia_receita", r), ("convenios_recebidos", c), ("documentos", d)):
        Q._so_o_periodo(n, x, 2024)
    assert {l[0] for l in r["linhas"]} == {"2024", "2025"} and len(r["linhas"]) == 14
    assert not any("795501" in l[0] for l in c["linhas"]) and any("970654" in l[0] for l in c["linhas"])
    assert not any("2018 - 2021" in " ".join(l["celulas"]) for p in d["paginas"] for l in p["linhas"])


def test_ordem_dos_pagamentos_real():
    r = Q.ordem_dos_pagamentos()
    assert r["n"] > 99000 and r["com_justificativa"] == 0 and r["tarde"] > 7000 and set(r["por_ano"]) == {"2024", "2025", "2026"}


def test_divida_ativa_nao_republica_nome():
    cfg = P.carregar_config()
    m = next(x for x in cfg["modulos"] if x["id"] == "divida_ativa")
    assert m["so_resumo"] is True
    r = P.resumir(m, [{"RazaoSocial_Nome": "FULANO", "DataDivida": "16/06/1997", "ValorDevido": "3545,66"}])
    assert r == {"soma": 3545.66, "soma_por_ano_da_divida": {"1997": 3545.66}}
    assert not list(P.PASTA.glob("divida_ativa*"))


def test_indice_real_bate_com_os_arquivos():
    ind = P.carregar_indice()
    assert ind["modulos"], "a coleta do portal não está no repositório"
    for mid, reg in ind["modulos"].items():
        for nome, a in (reg.get("arquivos") or {}).items():
            assert hashlib.sha256((P.PASTA / nome).read_bytes()).hexdigest() == a["sha256"], nome
            assert len(P.ler_jsonl(P.PASTA / nome)) == a["linhas"], nome
        for r, g in reg["recortes"].items():
            assert g.get("erro") or (re.fullmatch(r"[0-9a-f]{64}", g["sha256"]) and g["lido_em"]), (mid, r)


def test_leitura_de_tela_diz_que_e_e_quando():
    for nome in Q.TELAS:
        d = json.loads((P.PASTA / "leitura_tela" / f"{nome}.json").read_text(encoding="utf-8"))
        assert d["marca"] == "leitura de tela" and "sem login" in d["lida_por"], nome
        datas = [d["lida_em_utc"]] if "lida_em_utc" in d else [p["lida_em_utc"] for p in d["paginas"]]
        assert all(x.startswith("2026-12-24T") for x in datas), nome
    tc = json.loads((P.PASTA / "leitura_tela" / "tcmgo_contas_irregulares.json").read_text(encoding="utf-8"))
    assert len(tc["linhas"]) == 90 and all(l[0].startswith("GOIANIA") for l in tc["linhas"])
    cv = json.loads((P.PASTA / "leitura_tela" / "convenios_recebidos.json").read_text(encoding="utf-8"))
    assert len(cv["linhas"]) == cv["total_no_paginador"] == 29
    pr = json.loads((P.PASTA / "leitura_tela" / "padrao_remuneratorio.json").read_text(encoding="utf-8"))
    assert len(pr["tabelas"]) == 26 and all(len(l) == len(t["colunas"]) for t in pr["tabelas"] for l in t["linhas"])


def test_alertas_saem_das_proprias_listas():
    telas = {n: {**json.loads((P.PASTA / "leitura_tela" / f"{n}.json").read_text(encoding="utf-8")), "fonte": "f"} for n in Q.TELAS}
    a = {x["t"]: x for x in Q.alertas(telas)}
    assert a["Obra paralisada"]["n"] == 5 and a["Convênio repetido com valores diferentes"]["n"] == 1
    conc = a["Obra dada como concluída com execução parcial"]["l"]
    assert all(l[1] != "99%" for l in conc) and any(l[1] == "66,40%" for l in conc)
    assert a["Obra em execução com o prazo vencido"]["n"] == sum(1 for _ in a["Obra em execução com o prazo vencido"]["l"])


# --- A revisão geral medida na folha (requisito 110) -------------------------------------------------------------------


def _folha(linhas):
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE folha_servidores (competencia TEXT, orgao_id TEXT, matricula TEXT, cargo TEXT, tipo_admissao TEXT,"
                " carga_horaria TEXT, folha TEXT, salario REAL)")
    con.executemany("INSERT INTO folha_servidores VALUES (?,'1',?,?,?,'180h Mensal','Folha Mensal',?)", linhas)
    return con


def test_revisao_geral_medida_na_folha_por_cargo():
    from onisciente.conferencias import revisao_folha as R
    ef, ls = "NOMEADO EFETIVO", []
    for i in range(6):
        ls += [("2026-04", f"a{i}", "ASSISTENTE", ef, 1000.0), ("2026-08", f"a{i}", "ASSISTENTE", ef, 1042.6),
               ("2026-04", f"b{i}", "AGENTE DE SAUDE", ef, 3000.0), ("2026-08", f"b{i}", "AGENTE DE SAUDE", ef, 3000.0),
               ("2026-04", f"c{i}", "APOIO", ef, 1621.0), ("2026-08", f"c{i}", "APOIO", ef, 1604.53)]
    ls += [("2026-04", "z", "ASSISTENTE", "COMISSIONADO", 1.0), ("2026-08", "z", "ASSISTENTE", "COMISSIONADO", 9.0)]
    (m,) = R.medir(_folha(ls), {2026: {"indice": 4.26, "lei": "Lei 11.668/2026", "pago_desde": "2026-07-01"}})
    assert (m["mes_antes"], m["mes_depois"]) == ("2026-04", "2026-08")
    assert m["total"] == {"n": 18, "indice": 6, "acima": 0, "abaixo": 0, "igual": 6, "caiu": 6}
    assert m["quedas"] == [{"cargo": "APOIO", "antes": 1621.0, "depois": 1604.53, "n": 6, "minimo": "Decreto 12.797/2025"}]
    s = {c["cargo"]: R.situacao(c, 4.26) for c in m["cargos"]}
    assert s["ASSISTENTE"] == "indice" and s["AGENTE DE SAUDE"] == "parado"


def test_salario_menor_por_causa_do_minimo_nacional_vem_explicado():
    # 1.538,97 da tabela de setembro de 2025 com 4,26% dá 1.604,53, abaixo dos 1.621,00 do mínimo de 2026.
    assert round(1538.97 * 1.0426, 2) == 1604.53
    from onisciente.conferencias import revisao_folha as R
    ls = [(m, f"d{i}", "OUTRO", "NOMEADO EFETIVO", v) for i in range(6) for m, v in (("2026-04", 2000.0), ("2026-08", 1900.0))]
    (m,) = R.medir(_folha(ls), {2026: {"indice": 4.26, "lei": "Lei 11.668/2026", "pago_desde": "2026-07-01"}})
    assert m["quedas"][0]["minimo"] == ""


def test_folha_real_confirma_a_tabela_publicada_e_o_indice_de_cada_lei():
    import sqlite3
    from onisciente.conferencias import revisao_folha as R
    from onisciente.legal.mapa import carregar
    con = sqlite3.connect(":memory:")
    pasta = RAIZ / "dados" / "onisciente" / "folha"
    meses = ("2024-04", "2024-10", "2025-04", "2025-08", "2025-09", "2025-10", "2026-04", "2026-08")
    if not all((pasta / f"folha_servidores_{m}.jsonl.gz").exists() for m in meses):
        pytest.skip("folha por servidor fora desta cópia do repositório")
    for m in meses:
        ls = P.ler_jsonl(pasta / f"folha_servidores_{m}.jsonl.gz")
        cols = ls[0]["colunas"]
        if m == meses[0]:
            con.execute(f"CREATE TABLE folha_servidores ({','.join(cols)})")
        con.executemany(f"INSERT INTO folha_servidores VALUES ({','.join('?' * len(cols))})", ls[1:])
    ms = {m["ano"]: m for m in R.medir(con, carregar().regra("REVISAO-GERAL-ANUAL").get("revisoes"))}
    assert sorted(ms) == [2024, 2025, 2026]
    for ano, m in ms.items():
        assert m["total"]["indice"] > 7000, ano                      # o índice da lei é a variação de milhares de efetivos
    ps = {p["mes"]: p for p in R.prova_da_tabela(con)}
    assert ps["2025-08"]["iguais"] < 1000 < 10000 < ps["2025-09"]["iguais"]   # a tabela transcrita é a de setembro de 2025
    assert any(q["antes"] == 1621.0 and q["depois"] == 1604.53 and q["minimo"] for q in ms[2026]["quedas"])
