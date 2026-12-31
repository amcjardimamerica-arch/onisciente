"""O empenho na origem, da União e do Estado (pedido do titular de 24/12/2026: quem enviou, data do empenho e objeto)."""

import csv
import io
import json
import zipfile

import pytest
import yaml

from onisciente import RAIZ
from onisciente.coletores import emendas_empenhos as C
from onisciente.conferencias import emendas as M
from onisciente.conferencias import emendas_origem as O

NUMEROS = [{"numero": "815", "autor": "DEP. ALESSANDRO MOREIRA", "cidade": "A DEFINIR", "valor": 1000.0},
           {"numero": "777", "autor": "DEP. DELEGADO EDUARDO PRADO", "cidade": "A DEFINIR", "valor": 5000.0},
           {"numero": "300", "autor": "DEP. AMAURI RIBEIRO", "cidade": "GOIANIA", "valor": 500.0}]


def _x(num, emenda, texto, valor=100.0, data="2026-04-07", cnpj="11111111000111", credor="ASSOCIACAO X", **k):
    return {"empenho": num, "emenda": emenda, "data": data, "valor": valor, "credor": credor, "cnpj": cnpj, "orgao": "1901", "texto": texto, "sha256": "h", **k}


def _lei():
    return {"300": M.Emenda(id="E-300", esfera="estadual", ano=2026, numero="300", autor="DEP. AMAURI RIBEIRO", entidade="ESQUADRAO", cnpj="42876402000102",
                            finalidade="Custeio", valor=500.0, origem="anexo_estadual")}


@pytest.mark.parametrize("texto, esperado", [
    ("Emenda Parlamentar Impositiva número 710.1 município Goiania deputado", "710.1"), ("emenda parlamentar impositiva nº1050.2, de autoria", "1050.2"),
    ("EPI 951-12 repasse", "951.12"), ("emenda parlamentar impositiva número 0703.33 mun. goiânia", "703.33"),
    ("emendas parlamentares impositivas nº 616/2020 e", ""), ("emenda parlamentar do orçamento da união em 2025 nº 4342007", "")])
def test_o_numero_como_o_empenho_do_estado_escreve(texto, esperado):
    assert C.numero_no_texto(texto) == esperado


def test_a_cidade_e_a_primeira_que_o_empenho_cita_e_aparecida_nao_e_goiania():
    assert O.cidade("emenda nº 1 município goiania deputado x objeto show no município de anápolis") == "goiania"
    assert O.cidade("emenda nº 1 município aparecida de goiania/go deputado x") == "outra"
    assert O.cidade("emenda nº 1 de autoria do deputado x", "FUNDO MUNICIPAL DE SAUDE DE GOIANIA") == "goiania"
    assert O.cidade("emenda nº 1 de autoria do deputado x", "SANTA CASA DE CATALAO") == ""


def test_o_objeto_sai_sem_os_numeros_de_parecer():
    assert O.objeto("emenda nº 1 deputado x objeto da emenda custeio de festa popular. conforme manifestação favorável no parecer 40 (862)") == "Custeio de festa popular"
    assert O.objeto("emenda nº 1 deputado x objeto da emenda emenda visa custear a saúde") == "Emenda visa custear a saúde"
    assert O.objeto("emenda nº 1, de autoria do deputado x, para custeio de ação social. epi 1") .startswith("Custeio de ação social")


def test_so_a_parte_de_goiania_entra_na_aba_e_cada_uma_com_a_sua_entidade():
    est = _lei()
    r = O.estado(est, {"numeros": NUMEROS}, {"empenhos": [
        _x("1", "815.1", "emenda 815.1 município goiania deputado alessandro moreira objeto da emenda oficina de música"),
        _x("2", "815.2", "emenda 815.2 município corrente deputado alessandro moreira objeto da emenda passeio", 200.0),
        _x("3", "777", "emenda 777 município goiania deputado delegado eduardo prado objeto da emenda custeio", 50.0, cnpj="22222222000122", credor="A"),
        _x("4", "777", "emenda 777 município goiania deputado delegado eduardo prado objeto da emenda custeio", 60.0, cnpj="33333333000133", credor="B"),
        _x("5", "777", "emenda 777 município parauna deputado delegado eduardo prado objeto da emenda custeio", 70.0, cnpj="44444444000144"),
        _x("6", "815.3", "emenda 815.3 município goiania objeto da emenda sem o nome de quem enviou", 900.0),
        _x("7", "815.4", "emenda 815.4 município goiania deputado alessandro moreira objeto da emenda anulado", 0.0)]})
    novas = {k: e for k, e in est.items() if k != "300"}
    assert set(novas) == {"815.1", "777-22222222000122", "777-33333333000133"}
    assert [e.valor for e in novas.values()] == [100.0, 50.0, 60.0] and novas["815.1"].finalidade == "Oficina de música"
    assert novas["815.1"].autor == "DEP. ALESSANDRO MOREIRA" and len({e.id for e in est.values()}) == 4
    assert r["goiania"] == {"n": 3, "v": 210.0} and r["outras"] == {"n": 2, "v": 270.0} and r["com_destino"] == 480.0 and r["fora"] == 1


def test_o_empenho_com_outro_deputado_ou_outra_cidade_vira_alerta():
    est = _lei()
    O.estado(est, {"numeros": NUMEROS}, {"empenhos": [
        _x("1", "300", "emenda 300 município anápolis deputado alessandro moreira objeto da emenda show", cnpj="42876402000102")]})
    assert {"autor_diverge", "cidade_diverge"} <= set(est["300"].alertas) and est["300"].finalidade == "Custeio" and est["300"].valor == 500.0


def test_a_data_do_pagamento_nunca_vira_data_do_empenho():
    est = _lei()
    O.estado(est, {"numeros": NUMEROS}, {"empenhos": [
        _x("1", "300", "emenda 300 município goiania deputado amauri ribeiro objeto da emenda x", None, "", pago=500.0, primeiro_pagamento="2026-05-21", ultimo_pagamento="2026-05-21")]})
    e = est["300"]
    assert O.datas(e, {}) == [] and "21/05/2026" in O.por_que_sem_data(e, {}) and "não publica a data" in O.por_que_sem_data(e, {})
    assert O.tres_dados([e], {}) == {"com_parlamentar": 1, "com_data": 0, "com_objeto": 1, "com_os_tres": 0}
    # O que o Estado pagou não entra no empenhado nem no pago do Município.
    assert M.parte(e, {}, "pago") == 0 and M.quem_recebeu(e, {})["11111111000111"] == (0, 500.0)


def test_a_federal_ganha_data_objeto_e_quem_apoiou():
    e = M.Emenda(id="F-1", esfera="federal", ano=2026, numero="202650410002", autor="COM. DE SAUDE")
    b = M.Emenda(id="F-2", esfera="federal", ano=2025, numero="71100004", autor="")
    b.empenhos = [("9", 1.0)]
    emp = M.Empenho("9", "2026-06-19", "", "", "", 1.0, "", "", "PARLAMENTAR:RUBENS OTONI(BANCADA DO GOIAS)/N.DA EMENDA:71100004", "")
    lido = {"autores": {"7110": "BANCADA DE GOIAS"}, "apoio": [{"emenda": e.numero, "documento": "D", "apoiador": "FULANA", "data": ""}],
            "empenhos": [{"emenda": e.numero, "empenho": "2026NE1", "documento": "D", "data": "2026-03-02", "valor": 10.0, "cnpj": "1", "nome": "N", "orgao": "O",
                          "acao": "APOIO A PROJETOS", "plano": "EMENDA DE COMISSAO"}]}
    O.uniao({"a": e, "b": b}, lido, {"9": emp})
    assert (O.datas(e, {}), e.finalidade, e.indicou) == (["2026-03-02"], "Apoio a projetos", ["FULANA"])
    assert b.autor == "BANCADA DE GOIAS" and b.indicou == ["Rubens Otoni"]


def _csv(linhas, sep):
    s = io.StringIO()
    w = csv.DictWriter(s, list(linhas[0]), delimiter=sep)
    w.writeheader()
    w.writerows(linhas)
    return s.getvalue().encode()


def test_o_mes_trocado_nao_apaga_o_que_ja_foi_lido(monkeypatch):
    """25/12/2026: o arquivo Empenhos do Estado passou a trazer pagamentos. A tabela lida certa antes continua valendo."""
    i = "0" * 35
    pagina = "".join(f'"https://dadosabertos.go.gov.br/dataset/x/resource/{i}{n}/download/e_2026{m}.csv"' for n, m in ((1, "01"), (2, "02")))
    texto = "emenda parlamentar impositiva número 815.1 município goiania deputado alessandro moreira objeto da emenda x"
    emp = [{"SALDO_EMPENHADO": "10,00", "RAZAO_SOCIAL_CREDOR": "A", "DATA_EMPENHO": "05/01/2026", "CODG_ORGAO": "1901", "CPF_CNPJ": "11.111.111/0001-11",
            "NUMR_EMPENHO": f"2026190100{k:06d}", "NUMR_PROCESSO_EMPENHO": "1", "DESCRICAO_EMPENHO": texto} for k in range(1000)]
    pag = [{"VALR_OP": "10.00", "DATA_COMPLETA": "2026-02-09", "NUMR_EMPENHO": f"2026190100{k:06d}", "DESCRICAO": texto, "NOME_CREDOR": "A", "CODG_ORGAO": "1901",
            "CPF_CNPJ_CREDOR": "11111111000111"} for k in (0, 5000)]

    def ler(trocado):
        def f(url):
            if "/dataset/empenhos" in url or "/dataset/pagamentos" in url and "resource" not in url:
                return pagina.encode()
            if "/dump/" in url:
                return _csv(emp, ",") if url.endswith("1") and not trocado else b""
            return _csv(pag, ";")
        return f
    a = C.ler_estado({}, ler(False))
    assert a["meses"]["empenhos"] == {"01": "lido", "02": "o arquivo traz pagamentos no lugar"} and len(a["empenhos"]) == 1001
    um, so_pago = a["empenhos"][0], a["empenhos"][-1]
    assert (um["data"], um["valor"], um["primeiro_pagamento"]) == ("2026-01-05", 10.0, "2026-02-09")
    assert so_pago["data"] == "" and so_pago["valor"] is None and so_pago["pago"] == 20.0      # dois meses com a mesma ordem no teste
    b = C.ler_estado(json.loads(json.dumps(a)), ler(True))
    assert b["meses"]["empenhos"]["01"] == "lido" and b["empenhos"][0]["data"] == "2026-01-05" and len(b["empenhos"]) == 1001


def test_o_arquivo_da_uniao_guarda_a_pessoa_fisica_como_publicada():
    cab = ["Código da Emenda", "Nome do Autor da Emenda", "Código do Autor da Emenda", "Fase da despesa", "Município Favorecido", "Tipo Favorecido",
           "Código IBGE do município de aplicação do recurso", "Ação", "Plano Orçamentário", "Código Documento", "Data Documento", "Valor Empenhado",
           "Código favorecido", "Favorecido", "Órgão Superior"]
    base = ["202671100001", "BANCADA DE GOIAS", "7110", "Empenho", "GOIANIA", "Entidades Sem Fins Lucrativos", "", "CUSTEIO", "CUSTEIO", "2570012026NE000001",
            "02/03/2026", "1.000,50", "11.111.111/0001-11", "HOSPITAL", "Saúde"]
    fis = base[:5] + ["Pessoa Fisica"] + base[6:]
    s = io.StringIO()
    csv.writer(s, delimiter=";").writerows([cab, base, fis, *[[*base[:3], "Pagamento", *base[4:]]] * 1000])
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("a.csv", s.getvalue().encode("cp1252"))
    docs, autores = C.documentos_da_uniao(z.getvalue())
    pf = [x for x in docs if x.get("pessoa_fisica")]
    assert len(pf) == 1 and pf[0]["cnpj"] == "" and pf[0]["documento_do_favorecido"] == base[12] and pf[0]["nome"] == "HOSPITAL"
    docs = [x for x in docs if not x.get("pessoa_fisica")]
    assert len(docs) == 1 and docs[0]["data"] == "2026-03-02" and docs[0]["valor"] == 1000.5 and docs[0]["empenho"] == "2026NE000001" and docs[0]["plano"] == ""
    assert autores == {"7110": "BANCADA DE GOIAS"}


def test_as_leituras_gravadas_fecham_com_a_lista_da_lei():
    anexo, lido = M._captura("emendas_estaduais"), O.ler("estado")
    assert round(sum(x["valor"] for x in anexo["numeros"]), 2) == anexo["versoes"][-1]["total"]["valor"]
    r = O.estado(M.estaduais(anexo), anexo, lido)
    assert r["total"] == anexo["versoes"][-1]["a_definir"]["valor"] and r["com_destino"] <= r["total"]
    assert r["fora"] < 0.02 * r["empenhos"] and r["goiania"]["v"] < r["outras"]["v"]
    assert not any("*" in x["cnpj"] for x in lido["empenhos"])


def test_os_empenhos_na_origem_sao_lidos_com_a_uniao_no_sabado():
    passos = yaml.safe_load((RAIZ / ".github" / "workflows" / "onisciente-emendas.yml").read_text(encoding="utf-8"))["jobs"]["ler"]["steps"]
    p = next(x for x in passos if "emendas_empenhos" in str(x.get("run")))
    assert "date -u +%u" in p["run"] and "cancelled()" in p["if"]


def test_a_linha_da_lista_mostra_os_tres_dados():
    js = (RAIZ / "onisciente" / "telas" / "estatico" / "app.js").read_text(encoding="utf-8")
    linha = js[js.index("function linhaDaLista(e)"):js.index("function passo(ok")]
    for t in ("<i>Enviou</i>", "quemEnviou(e", "<i>Empenho</i>", "textoDias(e", "objetos(e)"):
        assert t in linha, t
