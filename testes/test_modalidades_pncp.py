"""Travas da ampliação do PNCP (frente M, 03/12/2026): todas as modalidades e a data exata da publicação.

Pedido da titular de 01/12/2026: validar se cada contratação pública seguiu licitação e qual a modalidade usada.
O coletor lia o PNCP em quatro modalidades; agora pede todas as da tabela de domínio do PNCP
(``onisciente/pncp_modalidades.py``), continua de onde parou sem refazer as quatro já lidas, guarda a data exata
da publicação do contrato e as datas da contratação, e a conferência do art. 94 usa a data exata quando o banco
a tem. Sem rede: o PNCP responde por um leitor falso (pncp.gov.br é recusado neste ambiente).
"""

from __future__ import annotations

import json
from datetime import date
from urllib.parse import parse_qs, urlparse

from onisciente import agenda, historico, pncp_modalidades, recorte
from onisciente.coletores import base
from onisciente.conferencias import licitacao as L
from onisciente.legal.mapa import carregar as carregar_mapa

IBGE = 5208707
ORGAO = "01393989000103"
MUNICIPAL = {"cnpj": ORGAO, "esferaId": "M", "razaoSocial": "FUNDO MUNICIPAL DE ASSISTENCIA SOCIAL"}
HOJE = date(2026, 12, 3)


def _q(url: str) -> dict:
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def _ok(url: str, corpo) -> base.Leitura:
    return base.Leitura(True, url, json.dumps(corpo).encode(), http=200,
                        original=base.Original(url, "2026-12-03", "a" * 64))


class Pncp:
    """O PNCP falso: anota cada pedido; as listagens vêm de ``contratacoes`` (código → linhas) e ``contratos``."""

    def __init__(self, contratacoes=None, contratos=None, recusar=()):
        self.pedidos: list[tuple] = []
        self.contratacoes = contratacoes or {}
        self.contratos = contratos or []
        self.recusar = set(recusar)

    def __call__(self, url, **_):
        q = _q(url)
        if "contratacoes/publicacao" in url:
            cod = int(q["codigoModalidadeContratacao"])
            self.pedidos.append(("contratacoes", cod, q["dataInicial"][:6]))
            if cod in self.recusar:
                corpo = json.dumps({"message": "codigoModalidadeContratacao inválido"}).encode()
                return base.Leitura(False, url, corpo, erro="HTTP Error 400: Bad Request", http=400)
            linhas = [c for c in self.contratacoes.get(cod, []) if c["dataPublicacaoPncp"][:7].replace("-", "")
                      == q["dataInicial"][:6]]
            if not linhas:
                return base.Leitura(True, url, b"", http=204)
            return _ok(url, {"data": linhas, "totalPaginas": 1})
        self.pedidos.append(("contratos", q["cnpjOrgao"], q["dataInicial"][:6], q["dataFinal"][:6]))
        linhas = [c for c in self.contratos
                  if q["dataInicial"][:6] <= c["dataPublicacaoPncp"][:7].replace("-", "") <= q["dataFinal"][:6]]
        if not linhas:
            return base.Leitura(True, url, b"", http=204)
        return _ok(url, {"data": linhas, "totalPaginas": 1})

    def codigos(self, mes: str | None = None) -> list[int]:
        return [p[1] for p in self.pedidos if p[0] == "contratacoes" and (mes is None or p[2] == mes)]

    def contratos_pedidos(self) -> list[tuple]:
        return [p[1:] for p in self.pedidos if p[0] == "contratos"]


def _ctx(tmp_path, meses, leitor, nome="h.db"):
    banco = historico.Banco(tmp_path / nome)
    return historico.Contexto(banco, meses, HOJE, ler_url=leitor, dormir=lambda s: None, pausa=0)


def _meta(banco) -> dict:
    return dict(banco.consultar("SELECT chave, valor FROM meta"))


def _anterior(banco) -> dict:
    """O que ``historico.rodar`` passa ao motor no ``somar`` (as marcas guardadas no meta)."""
    m = _meta(banco)
    return {"janelas": json.loads(m["pncp_janelas"]), "procura": json.loads(m.get("pncp_procura") or "[]"),
            "procura_modalidades": json.loads(m.get("pncp_procura_modalidades") or "[]"),
            "janelas_datas": json.loads(m.get("pncp_janelas_datas") or "[]"),
            "recusadas": json.loads(m.get("pncp_modalidades_recusadas") or "{}")}


# --- A tabela num lugar só -----------------------------------------------------------------------------------

def test_tabela_das_modalidades_num_lugar_so_com_a_fonte():
    assert sorted(pncp_modalidades.MODALIDADES) == list(range(1, 15))
    assert pncp_modalidades.TODAS[:4] == (6, 8, 9, 4) == pncp_modalidades.ORIGINAIS
    assert set(pncp_modalidades.TODAS) == set(pncp_modalidades.MODALIDADES)
    assert historico.MODALIDADES_DESCOBERTA == pncp_modalidades.TODAS
    assert historico.MODALIDADE_CODIGO is pncp_modalidades.CODIGO
    assert L.CODIGO_DA_MODALIDADE == pncp_modalidades.CODIGO
    assert "Manual" in pncp_modalidades.__doc__ and "tabela de domínio" in pncp_modalidades.__doc__
    assert pncp_modalidades.codigo("Dispensa") == 8 and pncp_modalidades.codigo("x", "12") == 12
    assert pncp_modalidades.codigo("Modalidade que não existe") is None
    # cada nome da tabela tem lugar na régua da Lei 14.133/2021 (nenhum cai em "Outra")
    assert all(L.modalidade_canonica(n) != L.OUTRA for n in pncp_modalidades.CODIGO)


# --- Todos os códigos pedidos --------------------------------------------------------------------------------

def test_procura_pede_todos_os_codigos_da_tabela(tmp_path):
    pncp = Pncp()
    ctx = _ctx(tmp_path, ["2025-01", "2025-02"], pncp)
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    for mes in ("202501", "202502"):
        assert sorted(pncp.codigos(mes)) == sorted(pncp_modalidades.MODALIDADES)
    m = _meta(ctx.banco)
    assert json.loads(m["pncp_procura"]) == ["2025-01", "2025-02"]
    assert sorted(json.loads(m["pncp_procura_modalidades"])) == sorted(
        f"{mes} m{c}" for mes in ("2025-01", "2025-02") for c in pncp_modalidades.NOVAS)
    # cada resposta tem o hash na coleta
    assert not ctx.banco.consultar("SELECT 1 FROM coletas WHERE motor = 'pncp' AND ok = 1 AND sha256 IS NULL")


# --- A primeira rodada depois da ampliação e as seguintes ---------------------------------------------------------

def _banco_de_antes(tmp_path, meses):
    """Um banco como o real antes da ampliação: as quatro modalidades e os contratos lidos, sem as marcas novas."""
    ctx = _ctx(tmp_path, meses, Pncp(), "antes.db")
    anterior = {"janelas": [{"cnpj": ORGAO, "meses": meses, "lida": True}], "procura": list(meses)}
    return ctx, anterior


def test_primeira_rodada_depois_da_ampliacao_le_so_o_que_falta(tmp_path):
    meses = ["2025-01", "2025-02", "2025-03"]
    ctx, anterior = _banco_de_antes(tmp_path, meses)
    pncp = Pncp()
    ctx.ler_url = pncp
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""}, anterior)
    # as quatro de sempre não são pedidas de novo; as novas, uma vez por mês
    assert not set(pncp.codigos()) & set(pncp_modalidades.ORIGINAIS)
    assert sorted(pncp.codigos()) == sorted(c for _ in meses for c in pncp_modalidades.NOVAS)
    # os contratos já lidos são lidos de novo uma vez, o ano numa consulta, para ganhar a data exata
    assert pncp.contratos_pedidos() == [(ORGAO, "202501", "202503")]
    # a segunda rodada não pede nada: tudo já está marcado
    pncp2 = Pncp()
    ctx.ler_url = pncp2
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""}, _anterior(ctx.banco))
    assert pncp2.pedidos == []


def test_retomada_parcial_pede_so_as_modalidades_que_faltam(tmp_path):
    meses = ["2025-01", "2025-02"]
    ctx, anterior = _banco_de_antes(tmp_path, meses)
    anterior["procura_modalidades"] = [f"2025-01 m{c}" for c in pncp_modalidades.NOVAS] + ["2025-02 m1", "2025-02 m2"]
    anterior["janelas_datas"] = [f"{ORGAO} {m}" for m in meses]
    pncp = Pncp()
    ctx.ler_url = pncp
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""}, anterior)
    assert pncp.codigos("202501") == [] and pncp.contratos_pedidos() == []
    assert pncp.codigos("202502") == [c for c in pncp_modalidades.NOVAS if c not in (1, 2)]


def test_rodada_que_para_no_meio_continua_de_onde_parou(tmp_path):
    """O tempo do motor acaba depois de algumas leituras: a próxima rodada pede só o resto, sem repetir."""
    meses = ["2025-01", "2025-02"]
    ctx, anterior = _banco_de_antes(tmp_path, meses)
    anterior["janelas_datas"] = [f"{ORGAO} {m}" for m in meses]
    pncp = Pncp()
    ctx.ler_url = pncp
    ctx.limites["pncp"] = 5                     # só cinco chamadas nesta rodada
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""}, anterior)
    primeira = list(pncp.codigos("202501"))
    assert primeira == list(pncp_modalidades.NOVAS[:5])
    # sem vez, as modalidades novas param sem anotar centenas de leituras "não tentado"
    assert not ctx.banco.consultar("SELECT 1 FROM coletas WHERE motor = 'pncp' AND ok = 0")
    pncp2 = Pncp()
    ctx.ler_url = pncp2
    ctx.limites["pncp"] = 2500
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""}, _anterior(ctx.banco))
    assert pncp2.codigos("202501") == list(pncp_modalidades.NOVAS[5:])
    assert pncp2.codigos("202502") == list(pncp_modalidades.NOVAS)


def test_mes_corrente_e_reaberto_sao_lidos_de_novo_em_todas(tmp_path):
    meses = ["2026-11", "2026-12"]
    ctx, anterior = _banco_de_antes(tmp_path, meses)
    anterior["procura_modalidades"] = [f"{m} m{c}" for m in meses for c in pncp_modalidades.NOVAS]
    anterior["janelas_datas"] = [f"{ORGAO} {m}" for m in meses]
    pncp = Pncp()
    ctx.ler_url = pncp
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""}, anterior)
    assert pncp.codigos("202611") == []
    assert sorted(pncp.codigos("202612")) == sorted(pncp_modalidades.MODALIDADES)   # o mês corrente
    # a agenda reabre os meses da janela também nas marcas novas
    agenda.reabrir_meses(ctx.banco, ["2026-11"])
    m = _meta(ctx.banco)
    assert not [k for k in json.loads(m["pncp_procura_modalidades"]) if k.startswith("2026-11")]
    assert f"{ORGAO} 2026-11" not in json.loads(m["pncp_janelas_datas"])


def test_recorte_tira_das_marcas_novas_os_meses_anteriores_ao_escopo(tmp_path):
    banco = historico.Banco(tmp_path / "h.db")
    banco.inserir("meta", {"chave": "pncp_procura_modalidades", "valor": json.dumps(["2023-12 m7", "2024-01 m7"])})
    banco.inserir("meta", {"chave": "pncp_janelas_datas", "valor": json.dumps([f"{ORGAO} 2023-12", f"{ORGAO} 2024-01"])})
    banco.con.commit()
    novo = recorte._meta_novo(banco.con, "2024-01")
    assert json.loads(novo["pncp_procura_modalidades"]) == ["2024-01 m7"]
    assert json.loads(novo["pncp_janelas_datas"]) == [f"{ORGAO} 2024-01"]
    assert {"pncp_contratacoes_datas", "pncp_contratos_datas"} <= recorte.classificadas()


# --- Código desconhecido tolerado --------------------------------------------------------------------------

def test_codigo_que_o_pncp_recusa_nao_prende_a_procura(tmp_path):
    estranha = {"numeroControlePNCP": f"{ORGAO}-1-000099/2025", "dataPublicacaoPncp": "2025-01-10T09:00:00",
                "modalidadeId": 99, "modalidadeNome": "Modalidade Nova do PNCP", "orgaoEntidade": MUNICIPAL,
                "objetoCompra": "Serviço novo", "valorTotalEstimado": 1000.0}
    pncp = Pncp(contratacoes={7: [estranha]}, recusar={14})
    ctx = _ctx(tmp_path, ["2025-01", "2025-02"], pncp)
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    assert pncp.codigos().count(14) == 1            # recusado no primeiro mês, não pedido de novo na rodada
    m = _meta(ctx.banco)
    assert {"2025-01 m14", "2025-02 m14"} <= set(json.loads(m["pncp_procura_modalidades"]))
    recusadas = json.loads(m["pncp_modalidades_recusadas"])
    assert list(recusadas) == ["14"] and "400" in recusadas["14"]["erro"]
    assert json.loads(m["pncp_procura"]) == ["2025-01", "2025-02"]
    # a recusa fica na coleta, com o hash da resposta
    [(ok, http, sha)] = ctx.banco.consultar("SELECT ok, http, sha256 FROM coletas WHERE alvo = 'contratacoes m14'")
    assert (ok, http) == (0, 400) and sha
    # a modalidade fora da tabela fica como a fonte publica, e a conferência não quebra
    assert ctx.banco.consultar("SELECT modalidade FROM contratacoes_pncp") == [("Modalidade Nova do PNCP",)]
    assert ctx.banco.consultar("SELECT modalidade_id, modalidade FROM pncp_contratacoes_datas") == [
        (99, "Modalidade Nova do PNCP")]
    r = L.conferir(ctx.banco.con, mapa=carregar_mapa(), desde=2024)
    assert [x["modalidade"] for x in r.quadro_pncp] == [L.OUTRA]
    assert r.cobertura["modalidades_recusadas_pelo_pncp"] == ["14 Inaplicabilidade da Licitação"]


def test_recusa_de_uma_das_quatro_de_sempre_continua_falha(tmp_path):
    pncp = Pncp(recusar={6})
    ctx = _ctx(tmp_path, ["2025-01"], pncp)
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    m = _meta(ctx.banco)
    assert json.loads(m["pncp_procura"]) == []                     # o mês fica para ser lido de novo
    assert json.loads(m["pncp_modalidades_recusadas"]) == {}


# --- A data exata no art. 94 -------------------------------------------------------------------------------

COMPRA = f"{ORGAO}-1-000050/2025"
CONTRATO = f"{ORGAO}-2-000050/2025"


def _pncp_com_presencial() -> Pncp:
    """Um pregão presencial (código 7, que o coletor não lia) e o contrato dele, assinado em 01/04/2025 e publicado
    em 20/05/2025: pelo mês, o atraso mínimo cabe nos 20 dias úteis; pela data exata, passa."""
    presencial = {"numeroControlePNCP": COMPRA, "dataPublicacaoPncp": "2025-03-10T08:30:00", "modalidadeId": 7,
                  "modalidadeNome": "Pregão - Presencial", "orgaoEntidade": MUNICIPAL,
                  "objetoCompra": "Aquisição de cestas básicas", "valorTotalEstimado": 500000.0,
                  "valorTotalHomologado": 480000.0, "situacaoCompraNome": "Divulgada no PNCP",
                  "dataAberturaProposta": "2025-03-25T09:00:00", "dataEncerramentoProposta": "2025-03-25T12:00:00",
                  "tipoInstrumentoConvocatorioNome": "Edital",
                  "amparoLegal": {"codigo": 2, "nome": "Lei 14.133/2021, Art. 28, I", "descricao": "pregão"}}
    contrato = {"numeroControlePNCP": CONTRATO, "numeroControlePncpCompra": COMPRA,
                "dataPublicacaoPncp": "2025-05-20T16:45:12", "dataAssinatura": "2025-04-01",
                "orgaoEntidade": MUNICIPAL, "niFornecedor": "11111111000111",
                "nomeRazaoSocialFornecedor": "Cestas Boas Ltda", "objetoContrato": "Cestas básicas",
                "valorGlobal": 480000.0}
    return Pncp(contratacoes={7: [presencial]}, contratos=[contrato])


def test_contrato_guarda_a_data_exata_e_a_contratacao_as_datas(tmp_path):
    ctx = _ctx(tmp_path, ["2025-03", "2025-04", "2025-05"], _pncp_com_presencial())
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    assert ctx.banco.consultar("SELECT mes FROM contratos_pncp") == [("2025-05",)]   # como sempre, o mês
    assert ctx.banco.consultar("SELECT contrato_id, compra_id, data_publicacao FROM pncp_contratos_datas") == [
        (CONTRATO, COMPRA, "2025-05-20T16:45:12")]                                  # como a fonte publica
    assert ctx.banco.consultar(
        "SELECT modalidade_id, instrumento, data_publicacao, data_abertura_proposta FROM pncp_contratacoes_datas") == [
        (7, "Edital", "2025-03-10T08:30:00", "2025-03-25T09:00:00")]
    assert ctx.banco.consultar("SELECT nome FROM pncp_amparos") == [("Lei 14.133/2021, Art. 28, I",)]


def test_art_94_usa_a_data_exata_quando_o_banco_a_tem(tmp_path):
    ctx = _ctx(tmp_path, ["2025-03", "2025-04", "2025-05"], _pncp_com_presencial())
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    r = L.conferir(ctx.banco.con, mapa=carregar_mapa(), desde=2024)
    # o contrato chega à contratação pela listagem (sem o detalhe), e ela está no banco pela modalidade nova
    assert r.cobertura["contratos_sem_a_contratacao_no_banco"] == 0
    assert r.cobertura["contratos_com_publicacao_exata"] == 1
    assert [x["contrato"] for x in r.atrasos] == [CONTRATO]
    x = r.atrasos[0]
    assert x["exata"] and x["publicacao"] == "2025-05-20" and x["prazo"] == 20
    assert x["atraso"] == L.dias_uteis(date(2025, 4, 1), date(2025, 5, 20)) > 20
    # pelo mês (a medida de antes), o mesmo contrato não passaria do prazo
    assert L.dias_uteis(date(2025, 4, 1), date(2025, 5, 1)) <= 20
    [a] = [a for a in r.achados if a.tipo == "publicacao_atrasada"]
    assert "publicado em 20/05/2025" in a.descricao and a.dados["exatos"] == 1
    assert "Pregão - Presencial" in r.cobertura["modalidades_lidas_no_pncp"]


def test_sem_a_data_exata_vale_o_mes(tmp_path):
    ctx = _ctx(tmp_path, ["2025-03", "2025-04", "2025-05"], _pncp_com_presencial())
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    ctx.banco.con.execute("UPDATE pncp_contratos_datas SET data_publicacao = NULL")
    r = L.conferir(ctx.banco.con, mapa=carregar_mapa(), desde=2024)
    assert r.cobertura["contratos_com_publicacao_exata"] == 0 and r.atrasos == []


def test_contrato_de_contratacao_anterior_ao_escopo_e_contado_a_parte(tmp_path):
    pncp = _pncp_com_presencial()
    pncp.contratos[0]["numeroControlePncpCompra"] = f"{ORGAO}-1-000007/2023"
    ctx = _ctx(tmp_path, ["2025-03", "2025-04", "2025-05"], pncp)
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    r = L.conferir(ctx.banco.con, mapa=carregar_mapa(), desde=2024)
    assert r.cobertura["contratos_de_contratacao_anterior_ao_escopo"] == 1
    assert r.cobertura["contratos_sem_a_contratacao_no_banco"] == 0


def test_cobertura_diz_quantos_meses_ja_tem_todas_as_modalidades(tmp_path):
    ctx = _ctx(tmp_path, ["2025-01", "2025-02"], Pncp())
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: ""})
    ctx.banco.inserir("meta", {"chave": "intervalo", "valor": "2025-01 a 2025-03"})
    c = L.procura_das_modalidades(ctx.banco.con, 2024)
    assert c == {"modalidades_pedidas_ao_pncp": 14, "meses_com_todas_as_modalidades": 2,
                 "meses_sem_todas_as_modalidades": 1, "modalidades_recusadas_pelo_pncp": []}


def test_ano_com_cpf_mascarado_e_lido_de_novo_primeiro(tmp_path):
    """Decisão P da titular (28/11/2026): o dado como a fonte publica. Um contrato guardado com o CPF mascarado pelo
    sistema põe o seu ano na frente da leitura com a data exata, e a leitura grava o documento inteiro da fonte."""
    outro = "01414465000151"
    meses = ["2024-04", "2025-04"]
    ctx, anterior = _banco_de_antes(tmp_path, meses)
    anterior["janelas"].append({"cnpj": outro, "meses": meses, "lida": True})
    anterior["procura_modalidades"] = [f"{m} m{c}" for m in meses for c in pncp_modalidades.NOVAS]
    ctx.banco.inserir("contratos_pncp", {"pncp_id": f"{outro}-2-000001/2024", "mes": "2024-04", "orgao_cnpj": outro,
                                         "fornecedor_ni": "***.450.701-**", "fornecedor": "FULANA"})
    contrato = {"numeroControlePNCP": f"{outro}-2-000001/2024", "dataPublicacaoPncp": "2024-04-25T12:58:10",
                "dataAssinatura": "2024-03-05", "niFornecedor": "12345070159", "nomeRazaoSocialFornecedor": "FULANA",
                "orgaoEntidade": {"cnpj": outro, "razaoSocial": "SECRETARIA MUNICIPAL DE FINANCAS"}}
    pncp = Pncp(contratos=[contrato])
    ctx.ler_url = pncp
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: "FUNDO MUNICIPAL DE ASSISTENCIA SOCIAL", outro: ""}, anterior)
    pedidos = pncp.contratos_pedidos()
    assert pedidos[0] == (outro, "202404", "202404")          # o ano mascarado antes do órgão da pasta
    assert ctx.banco.consultar("SELECT fornecedor_ni FROM contratos_pncp WHERE pncp_id = ?",
                               f"{outro}-2-000001/2024") == [("12345070159",)]
    assert historico._anos_pncp_mascarados(ctx.banco) == set()


def test_mes_ja_lido_com_a_data_e_cpf_mascarado_e_lido_de_novo(tmp_path):
    """Decisão P da titular (03/12/2026, CPF nunca mascarado): depois da releitura ficaram três contratos do PNCP com
    ***.NNN.NNN-** num mês que a rodada anterior já marcara como lido com a data exata (2024-04 e 2024-09); a API
    publica o CPF inteiro (sondagem p_mascara de 03/12/2026). O mês mascarado perde a marca e é lido de novo."""
    outro = "01414465000151"
    meses = ["2024-04", "2025-04"]
    ctx, anterior = _banco_de_antes(tmp_path, meses)
    anterior["janelas"].append({"cnpj": outro, "meses": meses, "lida": True})
    anterior["janelas_datas"] = [f"{c} {m}" for c in (ORGAO, outro) for m in meses]
    anterior["procura_modalidades"] = [f"{m} m{c}" for m in meses for c in pncp_modalidades.NOVAS]
    ctx.banco.inserir("contratos_pncp", {"pncp_id": f"{outro}-2-000001/2024", "mes": "2024-04", "orgao_cnpj": outro,
                                         "fornecedor_ni": "***.450.701-**", "fornecedor": "FULANA"})
    contrato = {"numeroControlePNCP": f"{outro}-2-000001/2024", "dataPublicacaoPncp": "2024-04-25T12:58:10",
                "dataAssinatura": "2024-03-05", "niFornecedor": "12345070159", "nomeRazaoSocialFornecedor": "FULANA",
                "orgaoEntidade": {"cnpj": outro, "razaoSocial": "SECRETARIA MUNICIPAL DE FINANCAS"}}
    pncp = Pncp(contratos=[contrato])
    ctx.ler_url = pncp
    historico.motor_pncp(ctx, IBGE, "Goiânia", {ORGAO: "FUNDO MUNICIPAL DE ASSISTENCIA SOCIAL", outro: ""}, anterior)
    assert pncp.contratos_pedidos() == [(outro, "202404", "202404")]   # só o mês mascarado volta à fonte
    assert ctx.banco.consultar("SELECT fornecedor_ni FROM contratos_pncp WHERE pncp_id = ?",
                               f"{outro}-2-000001/2024") == [("12345070159",)]
    assert historico._meses_pncp_mascarados(ctx.banco) == set()
