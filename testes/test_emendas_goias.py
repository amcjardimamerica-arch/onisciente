"""As federais do estado inteiro e só as de Goiás (pedido do titular de 25/12/2026)."""

from onisciente import RAIZ
from onisciente.conferencias import emendas as M
from onisciente.conferencias import emendas_goias as G
from onisciente.conferencias import emendas_origem as O
from onisciente.telas import emendas as E


def _g(codigo, autor="FULANO", municipio="Múltiplo", empenhado=100.0, ano=2026):
    return {"ano": ano, "tipo": "individual", "codigo": codigo, "autor": autor, "modalidade": "Emenda Individual", "municipio": municipio, "area": "Saúde", "acao": "CUSTEIO DA SAUDE",
            "empenhado": empenhado}


def _r(codigo, cnpj, municipio, recebido, tipo="individual", natureza="Município", autor="FULANO"):
    return {"ano": 2026, "tipo": tipo, "ano_da_emenda": 2026, "codigo": codigo, "autor": autor, "cnpj": cnpj, "nome": "ENTE " + cnpj[:2], "natureza": natureza, "municipio": municipio,
            "recebido": recebido}


def _sede(codigo, ano=2026):
    return M.Emenda(id=f"F-{codigo}", esfera="federal", ano=ano, numero=codigo, autor="DE LONGE", recorte="Recebida por quem tem sede em Goiânia", recebido=30.0, origem="portal_uniao")


def test_so_ficam_as_federais_de_goias_e_a_de_comissao_so_com_a_parte_daqui():
    fed = {c: _sede(c) for c in ("202611110001", "202622220002")}
    u = {"portal": {"goias": [_g("202611110001", empenhado=70.0), _g("202611110001", empenhado=30.0)], "recebido_em_goias": [
        _r("202611110001", "11111111000111", "ANÁPOLIS", 60.0), _r("202611110001", "22222222000122", "GOIÂNIA", 20.0),
        _r("202650410001", "33333333000133", "TRINDADE", 40.0, "comissao", "Fundo Público da Administração Direta Municipal", "COM. DA SAUDE"),
        _r("202650410001", "44444444000144", "GOIÂNIA", 900.0, "comissao", "Sociedade Empresária Limitada", "COM. DA SAUDE")]}}
    lido = {"autores": {"5041": "COM. DA SAUDE"}, "empenhos": [
        {"emenda": "202650410001", "cnpj": c, "nome": n, "municipio": m, "valor": v, "acao": "INCREMENTO"} for c, n, m, v in
        (("33333333000133", "FUNDO MUNICIPAL DE SAUDE", "TRINDADE", 50.0), ("44444444000144", "LOJA LTDA", "GOIANIA", 900.0))]}
    novo, conta = G.so_goias(fed, u, lido)
    assert set(fed) == {"202611110001", "202650410001"} and conta["fora"] == {"n": 1, "recebido": 30.0}
    a, c = fed["202611110001"], fed["202650410001"]
    assert (a.valor, a.recebido, a.cidades, a.recorte, a.so_sede) == (100.0, 80.0, ["Anápolis", "Goiânia"], "Destinada a Goiás", False)
    assert a.entidade == "ENTE 11, Anápolis e mais 1" and a.cnpj == "11111111000111"
    assert (c.valor, c.recebido, c.cidades) == (50.0, 40.0, ["Trindade"]) and [x["cnpj"] for x in novo["empenhos"]] == ["33333333000133"]
    assert E._municipios(list(fed.values())) == [["Anápolis", 0, 0.0, 0.0, 1, 60.0], ["Trindade", 0, 0.0, 0.0, 1, 40.0], ["Goiânia", 0, 0.0, 0.0, 1, 20.0]]


def test_a_leitura_gravada_fecha_com_o_arquivo_da_uniao():
    u, fed = O.ler("goias", prefixo="uniao"), {}
    _novo, conta = G.so_goias(fed, u, O.ler("uniao"))
    de_2026 = [x for x in u["portal"]["goias"] if x["ano"] == 2026]
    assert conta["lugar"] == {"n": len({x["codigo"] for x in de_2026}), "v": round(sum(x["empenhado"] for x in de_2026), 2)}
    assert all(e.autor and e.finalidade and e.entidade for e in fed.values())


def test_a_aba_filtra_por_municipio_e_nao_tem_mais_o_cartao_de_outros_estados():
    js = (RAIZ / "onisciente" / "telas" / "estatico" / "app.js").read_text(encoding="utf-8")
    assert "sel('em-mun', 'Município'" in js and "data-em-mun" in js and "Federal para Goiás" in js and "federal_sede" not in js
