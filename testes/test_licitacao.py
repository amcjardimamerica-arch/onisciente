"""Travas da licitação e da modalidade de cada contratação (pedido da titular de 01/12/2026).

Fixtures pequenas montam o PNCP e o portal da transparência de Goiânia num banco temporário; um teste roda
no banco real (pulado quando ele não está na máquina). Cada alerta é indício, nunca acusação: a ficha diz
como deveria ser, a providência e a prova (endereço e hash da leitura em que se apoia).
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
import yaml

from onisciente import RAIZ, historico
from onisciente.conferencias import compras
from onisciente.conferencias import licitacao as L
from onisciente.legal.mapa import carregar as carregar_mapa
from onisciente.nucleo.indicios import Verificacao

FMAS = ("01393989000103", "FUNDO MUNICIPAL DE ASSISTENCIA SOCIAL-FMAS")
SMS = ("01234567000100", "SECRETARIA MUNICIPAL DE SAUDE")
URL_PORTAL = "https://www10.goiania.go.gov.br/transweb/Portal_Despesas.aspx"
BANCO_REAL = RAIZ / "dados" / "onisciente" / "historico.db"
PROPOSTA = RAIZ / "config" / "requisitos_propostas" / "l-licitacao.yml"


def _compra(b, pid, mes, mod, orgao, objeto, valor, amparo=None, publicacao=None):
    b.inserir("contratacoes_pncp", {"pncp_id": pid, "mes": mes, "modalidade": mod, "orgao_cnpj": orgao[0],
                                    "orgao": orgao[1], "unidade": orgao[1], "objeto": objeto,
                                    "valor_estimado": valor, "valor_homologado": valor, "situacao": "Divulgada"})
    if amparo is not None:
        b.inserir("pncp_amparos", {"compra_id": pid, "codigo": 0, "nome": amparo,
                                   "data_publicacao": publicacao or mes + "-05"})
    b.inserir("coletas", {"motor": "pncp_detalhe", "alvo": f"compra {pid}", "mes": "", "ok": 1, "http": 200,
                          "url": f"https://pncp.gov.br/api/consulta/v1/orgaos/{orgao[0]}/compras/{pid[-4:]}/1",
                          "sha256": f"{abs(hash(pid)):064d}"[:64], "quando": "2026-12-01T10:00:00"})


def _contrato(b, pid, mes, assinatura, orgao, ni, forn, objeto, valor, compra_id=None):
    b.inserir("contratos_pncp", {"pncp_id": pid, "mes": mes, "data_assinatura": assinatura, "orgao_cnpj": orgao[0],
                                 "orgao": orgao[1], "unidade": orgao[1], "fornecedor_ni": ni, "fornecedor": forn,
                                 "objeto": objeto, "valor_global": valor, "da_pasta": 0})
    if compra_id:
        b.inserir("pncp_contratos_detalhe", {"contrato_id": pid, "compra_id": compra_id, "valor_inicial": valor,
                                             "valor_global": valor})
    b.inserir("coletas", {"motor": "pncp_detalhe", "alvo": f"contrato {pid}", "mes": "", "ok": 1, "http": 200,
                          "url": f"https://pncp.gov.br/api/pncp/v1/orgaos/{orgao[0]}/contratos/{pid[-4:]}/1",
                          "sha256": "c" * 64, "quando": "2026-12-01T10:00:00"})


_N = [0]


def _empenho(b, data, orgao, credor, documento, valor, *, modalidade, licitacao="", elemento="33903900",
             historico_="AQUISICAO DE MATERIAL", pago=0.0, anulado=0.0):
    _N[0] += 1
    num = f"{_N[0]:06d}"
    base = {"empenho": num, "ordem": "", "orgao": orgao, "credor": credor, "documento": documento,
            "elemento": elemento, "fonte": "100", "funcao": "08", "subfuncao": "244", "dotacao": "",
            "historico": historico_, "consulta": "", "url": URL_PORTAL, "sha256": f"{_N[0]:064x}",
            "coletado_em": "2026-12-01T09:00:00", "modalidade": None, "licitacao": None}
    b.inserir("despesa_eventos", {**base, "tipo": "empenho", "data": data, "valor": valor,
                                  "modalidade": modalidade, "licitacao": licitacao})
    if pago:
        b.inserir("despesa_eventos", {**base, "tipo": "pagamento", "ordem": "1", "data": data, "valor": pago})
    if anulado:
        b.inserir("despesa_eventos", {**base, "tipo": "anulacao", "ordem": "2", "data": data, "valor": anulado})
    return num


@pytest.fixture()
def banco(tmp_path: Path):
    b = historico.Banco(tmp_path / "h.db")
    # PNCP: um pregão de alimentação (licitação deserta num item), uma dispensa por valor, uma inexigibilidade de
    # alimentação (objeto que o Município licita), uma dispensa sem amparo, uma pela calamidade, uma pela lei das
    # estatais, uma pelo art. 75, III sem licitação deserta antes e um pregão para obra.
    _compra(b, "01393989000103-1-000001/2025", "2025-02", "Pregão - Eletrônico", FMAS,
            "Aquisição de gêneros alimentícios para os CRAS", 500000.0, "Lei 14.133/2021, Art. 28, I")
    b.inserir("pncp_itens", {"compra_id": "01393989000103-1-000001/2025", "numero_item": 1, "orgao_cnpj": FMAS[0],
                             "situacao": "Deserto", "fornecedor_ni": None})
    b.inserir("pncp_itens", {"compra_id": "01393989000103-1-000001/2025", "numero_item": 2, "orgao_cnpj": FMAS[0],
                             "situacao": "Homologado", "fornecedor_ni": "11111111000111"})
    _compra(b, "01393989000103-1-000002/2025", "2025-03", "Dispensa", FMAS, "Kit lanche para o CREAS", 30000.0,
            "Lei 14.133/2021, Art. 75, II")
    _compra(b, "01393989000103-1-000003/2025", "2025-04", "Inexigibilidade", FMAS,
            "Fornecimento de cestas básicas de alimentos", 900000.0, "Lei 14.133/2021, Art. 74, I")
    _compra(b, "01393989000103-1-000004/2025", "2025-05", "Dispensa", FMAS, "Material de expediente", 20000.0, "")
    _compra(b, "01393989000103-1-000005/2026", "2026-01", "Dispensa", FMAS, "Kits lanche para o desfile", 57000.0,
            "Lei 14.981/2024, Art. 2º")
    _compra(b, "01393989000103-1-000006/2025", "2025-06", "Dispensa", FMAS, "Locação de imóvel para o CRAS",
            300000.0, "Lei 13.303/2016, Art. 29, V")
    _compra(b, "01234567000100-1-000007/2025", "2025-07", "Dispensa", SMS,
            "Adesão à ata de registro de preços de equipamentos de informática", 400000.0,
            "Lei 14.133/2021, Art. 75, III, a")
    _compra(b, "01234567000100-1-000008/2025", "2025-08", "Pregão - Eletrônico", SMS,
            "Execução de obras de engenharia para a construção da UBS Leste", 2000000.0, "Lei 14.133/2021, Art. 28, I")
    # Lacuna L7 (03/12/2026): a lista de documentos do pregão para obra no PNCP tem só o termo de referência.
    b.inserir("pncp_compras_arquivos_listas", {"compra_id": "01234567000100-1-000008/2025", "documentos": 1,
                                               "edital_ou_aviso": 0, "url": "https://pncp.gov.br/api/pncp/v1/orgaos/"
                                               "01234567000100/compras/2025/8/arquivos", "sha256": "c" * 64,
                                               "quando": "2026-12-03T17:00:00+00:00"})
    b.inserir("pncp_compras_arquivos", {"compra_id": "01234567000100-1-000008/2025", "sequencial_documento": 1,
                                        "tipo": "Termo de Referência", "situacao": "lido"})
    _compra(b, "01234567000100-1-000009/2025", "2025-09", "Inexigibilidade", SMS,
            "Credenciamento de clínicas para exames de imagem", 800000.0, "Lei 14.133/2021, Art. 74, IV")
    _compra(b, "01393989000103-1-000010/2023", "2023-10", "Dispensa", FMAS, "Material de limpeza", 10000.0, "")
    # Contratos: o do pregão no prazo; o da inexigibilidade publicado meses depois (contratação direta, 10 dias).
    _contrato(b, "01393989000103-2-000001/2025", "2025-03", "2025-03-03", FMAS, "11111111000111", "Alimentos Bons Ltda",
              "Gêneros alimentícios", 500000.0, "01393989000103-1-000001/2025")
    _contrato(b, "01393989000103-2-000002/2025", "2025-09", "2025-04-10", FMAS, "22222222000122", "Cestas Ltda",
              "Cestas básicas", 900000.0, "01393989000103-1-000003/2025")
    # Portal: empresa com inexigibilidade acima do limite e sem nada no PNCP; empresa abaixo do limite; empresa que o
    # PNCP conhece; licitação de 2025 sem nada no PNCP; contrato citado e pago sem PNCP; duas dispensas de
    # alimentação que somadas passam do limite; uma dispensa grande sozinha; convite em processo de 2026; indenização;
    # repasse de convênio; energia elétrica; processo antigo.
    org = FMAS[1]
    _empenho(b, "2025-05-02", org, "GRAFICA RAPIDA LTDA", "33333333000133", 90000.0,
             modalidade="Inexigibilidade de Licitação", licitacao="000000452025", historico_="SERVICOS GRAFICOS")
    _empenho(b, "2025-05-03", org, "PAPELARIA PEQUENA LTDA", "44444444000144", 9000.0,
             modalidade="Inexigibilidade de Licitação", licitacao="000000462025")
    _empenho(b, "2025-05-04", org, "ALIMENTOS BONS LTDA", "11111111000199", 200000.0,
             modalidade="Dispensa de Licitação", licitacao="000000472025", historico_="AQUISICAO DE LEITE")
    _empenho(b, "2025-06-01", org, "OBRAS GRANDES LTDA", "55555555000155", 1500000.0, modalidade="Pregão",
             licitacao="000000032025", historico_="EMPENHO DO CONTRATO Nº 012/2025 MANUTENCAO", pago=700000.0)
    _empenho(b, "2025-07-01", org, "LANCHES A LTDA", "66666666000166", 40000.0, modalidade="Dispensa de Licitação",
             licitacao="000900102025", historico_="AQUISICAO DE KIT LANCHE PARA EVENTO")
    _empenho(b, "2025-08-01", org, "LANCHES B LTDA", "77777777000177", 35000.0, modalidade="Dispensa de Licitação",
             licitacao="000900112025", historico_="AQUISICAO DE GENEROS ALIMENTICIOS PARA LANCHE")
    _empenho(b, "2025-09-01", org, "LANCHES C LTDA", "88888888000188", 400000.0, modalidade="Dispensa de Licitação",
             licitacao="000900122025", historico_="AQUISICAO DE REFEICOES PARA O ABRIGO")
    _empenho(b, "2026-02-01", org, "ITAU UNIBANCO S.A.", "60701190000104", 5000.0,
             modalidade="Convite para Compras e Serviços", licitacao="000000002026")
    _empenho(b, "2026-03-01", org, "LIMPEZA AGORA LTDA", "99999999000199", 120000.0, elemento="33909300",
             modalidade="Dispensa de Licitação", licitacao="000000012026",
             historico_="INDENIZACAO POR SERVICOS DE LIMPEZA PRESTADOS SEM COBERTURA CONTRATUAL")
    _empenho(b, "2026-03-02", org, "BANCO DO BRASIL SA", "00000000000191", 800000.0,
             modalidade="Outros (Convênios, ajustes, similares, etc.)", licitacao="000000022026",
             historico_="REPASSE DO CONVENIO 12/2025 PNAE")
    _empenho(b, "2026-03-03", org, "EQUATORIAL GOIAS DISTRIBUIDORA DE ENERGIA SA", "01543032000104", 900000.0,
             modalidade="Inexigibilidade de Licitação", licitacao="000000032026",
             historico_="FATURA DE ENERGIA ELETRICA DAS UNIDADES")
    _empenho(b, "2025-03-03", org, "CONSTRUTORA ANTIGA LTDA", "12121212000112", 3000000.0,
             modalidade="Concorrência para Obras e Serviços de Engenharia", licitacao="000000052019")
    _empenho(b, "2023-06-01", org, "ANTES DO ESCOPO LTDA", "13131313000113", 900000.0,
             modalidade="Inexigibilidade de Licitação", licitacao="000000012023")
    b.con.commit()
    return b


@pytest.fixture()
def resultado(banco):
    return L.conferir(banco.con, mapa=carregar_mapa(), desde=2024)


def _tipo(r, tipo):
    return [a for a in r.achados if a.tipo == tipo]


# --- Modalidade e regime -------------------------------------------------------------------------------

def test_modalidade_e_regime_de_cada_contratacao():
    assert L.modalidade_canonica("Pregão - Eletrônico") == L.PREGAO
    assert L.modalidade_canonica("Concorrência para Obras e Serviços de Engenharia") == L.CONCORRENCIA
    assert L.modalidade_canonica("Inexigibilidade", "Credenciamento de clínicas") == L.CREDENCIAMENTO
    assert L.modalidade_canonica("Inexigibilidade de Licitação", "Cestas básicas") == L.INEXIGIBILIDADE
    assert L.modalidade_canonica("Tomada de Preço para Obras e Serviços de Engenharia") == L.TOMADA
    assert L.modalidade_canonica("Convite para Compras e Serviços") == L.CONVITE
    assert L.modalidade_canonica("Regime Diferenciado de Contratações - RDC") == L.RDC
    assert L.modalidade_canonica("Outros (Convênios, ajustes, similares, etc.)") == L.CONVENIOS
    assert L.modalidade_canonica("Não se aplica (Ex.: Despesas com Pessoal)") == L.NAO_SE_APLICA
    assert L.modalidade_canonica("Leilão") == L.LEILAO and L.modalidade_canonica("Concurso") == L.CONCURSO
    assert L.modalidade_canonica("Diálogo Competitivo") == L.DIALOGO
    assert L.ano_do_processo("000900542025") == 2025 and L.ano_do_processo("000000000099") is None
    # O regime pelo ano do processo (portal) e pelo amparo (PNCP).
    assert L.regime(L.PREGAO, ano_processo=2019, fonte="portal") == L.R10520
    assert L.regime(L.CONCORRENCIA, ano_processo=2019, fonte="portal") == L.R8666
    assert L.regime(L.RDC, ano_processo=2018, fonte="portal") == L.R12462
    assert L.regime(L.DISPENSA, ano_processo=2022, fonte="portal") == L.RTRANSICAO
    assert L.regime(L.PREGAO, ano_processo=2025, fonte="portal") == L.R14133
    assert L.regime(L.CONVITE, ano_processo=2026, fonte="portal") == L.REXTINTA
    assert L.regime(L.DISPENSA, amparo="Lei 14.981/2024, Art. 2º") == L.R14981
    assert L.regime(L.DISPENSA, amparo="Lei 13.303/2016, Art. 29, V") == L.R13303
    assert L.regime(L.DISPENSA, fonte="portal") == L.RNAOID
    # Toda modalidade tem a régua da lei, e a ordem cobre todas.
    assert set(L.ORDEM) == set(L.NA_LEI)


def test_amparo_cabe_na_modalidade():
    assert L.amparo_cabe(L.DISPENSA, "Lei 14.133/2021, Art. 75, II")[0]
    assert not L.amparo_cabe(L.DISPENSA, "Lei 14.133/2021, Art. 74, I")[0]
    assert L.amparo_cabe(L.INEXIGIBILIDADE, "Lei 14.133/2021, Art. 74, caput")[0]
    assert not L.amparo_cabe(L.INEXIGIBILIDADE, "Lei 14.133/2021, Art. 75, II")[0]
    assert L.amparo_cabe(L.PREGAO, "Lei 14.133/2021, Art. 28, I")[0]
    assert not L.amparo_cabe(L.PREGAO, "Lei 14.133/2021, Art. 28, II")[0]
    assert L.amparo_cabe(L.CONCORRENCIA, "Lei 14.133/2021, Art. 28, II")[0]
    assert L.artigo_do_amparo("Lei 14.133/2021, Art. 74, III, f") == ("14.133", 74, "III")


def test_dias_uteis_sem_fim_de_semana_nem_feriado():
    assert L._pascoa(2025) == date(2025, 4, 20) and L._pascoa(2026) == date(2026, 4, 5)
    assert date(2025, 3, 4) in L.feriados(2025)            # terça de carnaval
    assert date(2025, 4, 18) in L.feriados(2025)           # sexta-feira santa
    assert date(2025, 10, 24) in L.feriados(2025)          # aniversário de Goiânia
    # de sexta 31/10/2025 a segunda 03/11/2025: o sábado, o domingo e o 2/11 não contam
    assert L.dias_uteis(date(2025, 10, 31), date(2025, 11, 3)) == 1
    assert L.dias_uteis(date(2025, 3, 3), date(2025, 3, 3)) == 0


# --- O quadro --------------------------------------------------------------------------------------------

def test_quadro_por_ano_orgao_e_modalidade(resultado):
    q = {(x["ano"], x["orgao_cnpj"], x["modalidade"]): x for x in resultado.quadro_pncp}
    pregao = q[(2025, FMAS[0], L.PREGAO)]
    assert pregao["contratacoes"] == 1 and pregao["valor"] == 500000.0 and pregao["contratos"] == 1
    assert pregao["regime"] == L.R14133 and pregao["mes"] == "2025-02"
    assert q[(2025, SMS[0], L.CREDENCIAMENTO)]["contratacoes"] == 1
    assert (2023, FMAS[0], L.DISPENSA) not in q                 # fora do escopo 2024 a 2026 (decisão R-01)
    p = {(x["ano"], x["orgao"], x["modalidade"], x["regime"]): x for x in resultado.quadro_portal}
    assert p[(2025, FMAS[1], L.INEXIGIBILIDADE, L.R14133)]["empenhos"] == 2
    assert p[(2025, FMAS[1], L.CONCORRENCIA, L.R8666)]["valor"] == 3000000.0
    assert p[(2026, FMAS[1], L.CONVITE, L.REXTINTA)]["empenhos"] == 1
    # o valor de cada linha do portal traz a prova: o endereço e o hash da linha publicada
    assert all(x["url"] == URL_PORTAL and len(x["sha256"]) == 64 for x in resultado.quadro_portal)
    a = {(x["modalidade"], x["amparo"]): x for x in resultado.quadro_amparos}
    assert not a[(L.DISPENSA, "Lei 13.303/2016, Art. 29, V")]["cabe"]
    assert a[(L.DISPENSA, "não informado")]["contratacoes"] == 1


# --- Os alertas -------------------------------------------------------------------------------------------

def test_despesa_sem_licitacao_acima_do_limite(resultado):
    sem = _tipo(resultado, "sem_licitacao")
    docs = {a.dados["documento"] for a in sem}
    # 90 mil por inexigibilidade e 400 mil por dispensa, nada da empresa no PNCP
    assert docs == {"33333333000133", "88888888000188"}
    a = next(x for x in sem if x.dados["documento"] == "33333333000133")
    assert a.valor == 90000.0 and a.limite == 62725.59 and a.orgao_cnpj == FMAS[0]
    # abaixo do limite, empresa que o PNCP conhece pela raiz do CNPJ, repasse de convênio, energia elétrica,
    # processo anterior a 2024 e empenho de 2023 não viram alerta
    assert "44444444000144" not in docs and "11111111000199" not in docs and "00000000000191" not in docs
    assert "01543032000104" not in docs and "12121212000112" not in docs and "13131313000113" not in docs
    assert resultado.cobertura["despesa_servico_publico_concedido"] == 1
    assert resultado.cobertura["despesa_processo_anterior_a_2024"] == 1


def test_licitacao_e_contrato_sem_publicacao_no_pncp(resultado):
    lic = _tipo(resultado, "licitacao_sem_pncp")
    assert [a.dados["documento"] for a in lic] == ["55555555000155"]
    ct = _tipo(resultado, "contrato_sem_pncp")
    assert len(ct) == 1 and ct[0].dados["contrato"] == "012/2025" and ct[0].valor == 700000.0
    # o contrato do regime antigo (processo de 2019) não é cobrado no PNCP
    assert "12121212000112" not in {a.dados["documento"] for a in lic}


def test_publicacao_no_pncp_fora_do_prazo(resultado):
    pub = _tipo(resultado, "publicacao_atrasada")
    assert len(pub) == 1 and pub[0].mes == "2025-09"
    assert pub[0].dados["contratos"] == ["01393989000103-2-000002/2025"] and pub[0].dados["diretas"] == 1
    assert [x["contrato"] for x in resultado.atrasos] == ["01393989000103-2-000002/2025"]
    assert resultado.atrasos[0]["prazo"] == 10 and resultado.atrasos[0]["atraso"] > 10
    # o prazo vem do mapa legal
    assert L.prazos_do_mapa(carregar_mapa()) == (20, 10)


def test_amparo_fora_ausente_calamidade_e_estatal(resultado):
    assert [a.chave for a in _tipo(resultado, "amparo_ausente")] == ["01393989000103-1-000004/2025"]
    assert [a.chave for a in _tipo(resultado, "calamidade")] == ["01393989000103-1-000005/2026"]
    fora = _tipo(resultado, "amparo_fora")
    assert [a.chave for a in fora] == ["01393989000103-1-000006/2025"] and "13.303" in fora[0].descricao
    # a dispensa de 2023 sem amparo está fora do escopo
    assert "01393989000103-1-000010/2023" not in {a.chave for a in resultado.achados}


def test_dispensa_por_licitacao_deserta_sem_a_licitacao(resultado):
    d = _tipo(resultado, "deserta_sem_licitacao")
    assert [a.chave for a in d] == ["01234567000100-1-000007/2025"] and d[0].dados["adesao"]


def test_inexigibilidade_de_objeto_que_o_municipio_licita(resultado):
    i = _tipo(resultado, "inexigivel_com_concorrencia")
    assert [a.chave for a in i] == ["01393989000103-1-000003/2025"]
    assert i[0].dados["ramo"] == "alimentação"
    # credenciamento (art. 74, IV) não entra
    assert "01234567000100-1-000009/2025" not in {a.chave for a in i}


def test_fracionamento_nas_dispensas_do_portal(resultado):
    f = _tipo(resultado, "fracionamento_despesa")
    assert len(f) == 1
    a = f[0]
    assert a.dados["natureza"] == "alimentação" and a.valor == 75000.0 and a.limite == 62725.59
    # a dispensa de 400 mil, sozinha acima do limite, é de outro inciso e não entra na soma
    assert set(a.dados["processos"]) == {"000900102025", "000900112025"}


def test_modalidade_extinta_e_pregao_para_obra(resultado):
    ex = _tipo(resultado, "modalidade_extinta")
    assert len(ex) == 1 and ex[0].dados["processo"] == "000000002026"
    assert [a.chave for a in _tipo(resultado, "pregao_obra")] == ["01234567000100-1-000008/2025"]


def test_indenizacao_sem_contrato(resultado):
    ind = _tipo(resultado, "indenizacao")
    assert [a.dados["documento"] for a in ind] == ["99999999000199"] and ind[0].valor == 120000.0
    # a indenização não entra também como despesa sem licitação
    assert "99999999000199" not in {a.dados.get("documento") for a in _tipo(resultado, "sem_licitacao")}


def test_cada_alerta_e_indicio_com_norma_providencia_e_prova(resultado):
    assert {a.tipo for a in resultado.achados} == set(L.TITULOS)       # a fixture exercita todos os alertas
    for a in resultado.achados:
        f = L.ficha(a, a.mes)
        assert f is not None and f.verificacao is not Verificacao.CONFIRMADO, a.tipo
        assert re.match(r"PRC-(LIC\d\d|FRAC02)-", f.codigo), f.codigo
        assert f.como_deveria and f.norma and f.providencia and f.como_esta
        assert "Indício, não acusação" in f.observacao
        assert f.custodia and all(o.url and len(o.sha256) == 64 for o in f.custodia), (a.tipo, f.custodia)
        assert int(a.mes[:4]) >= 2024


def test_compras_leva_a_licitacao_e_as_fichas(banco):
    conf = compras.conferir(banco.con)
    assert conf.licitacao is not None and conf.cobertura["licitacao"]["desde"] == L.ano_inicial()
    tipos = conf.por_tipo()
    assert tipos["sem_licitacao"] == 2 and tipos["publicacao_atrasada"] == 1
    a = next(x for x in conf.achados if x.tipo == "calamidade")
    assert compras.ficha(a, a.mes).codigo.startswith("PRC-LIC07-")


def test_mapa_legal_tem_as_regras_da_licitacao():
    m = carregar_mapa()
    assert not m.problemas()
    for rid in ("PUBLICACAO-PNCP", "MODALIDADE-REGIME", "AMPARO-DIRETA", "DISPENSA-LIMITE"):
        r = m.regra(rid)
        assert r.familia == "PRC" and "14.133" in r.norma


def test_tela_da_licitacao_a_dois_cliques_do_inicio():
    from onisciente.telas import dados as D
    pagina = next(p for p in D.PAGINAS if p[0] == "licitacao")
    assert pagina[2] == "Contratação"                       # no menu, no grupo da etapa (um clique)
    etapa = next(e for e in D.ETAPAS if e[0] == "contratacao")
    assert "licitacao" in etapa[4] and D.TEMAS["licitacao"][1] == "licitacao"
    assert D.tema_da_ficha("PRC-LIC01-X", "PRC") == "licitacao"
    assert D.tema_da_ficha("PRC-FRAC02-X", "PRC") == "licitacao"
    assert D.tema_da_ficha("PRC-FRAC01-X", "PRC") == "empresas"
    assert D.condicao_da_ficha("PRC-LIC02-X", "licitacao", L.TITULOS["licitacao_sem_pncp"]) == "sem_dado"


# --- O banco real -------------------------------------------------------------------------------------------

@pytest.mark.skipif(not BANCO_REAL.exists(), reason="banco histórico real ausente nesta máquina")
def test_banco_real_classifica_e_alerta_com_prova():
    from onisciente import partes
    con = partes.conectar_leitura(BANCO_REAL)
    try:
        r = L.conferir(con, mapa=carregar_mapa())
    finally:
        con.close()
    assert r.quadro_pncp and r.quadro_portal and r.quadro_amparos
    assert all(x["ano"] >= r.desde for x in r.quadro_pncp + r.quadro_portal + r.quadro_amparos)
    assert r.cobertura["empenhos_com_modalidade"] == r.cobertura["empenhos_no_escopo"] > 0
    # toda contratação do PNCP no escopo tem modalidade reconhecida
    assert not [x for x in r.quadro_pncp if x["modalidade"] == L.OUTRA and x["contratacoes"]]
    assert r.achados
    for a in r.achados:
        assert int(a.mes[:4]) >= r.desde
        f = L.ficha(a, a.mes)
        assert f.verificacao is not Verificacao.CONFIRMADO
        assert f.custodia and all(o.url.startswith("https://") and o.sha256 for o in f.custodia), (a.tipo, a.chave)
    for x in r.atrasos:
        assert x["atraso"] > x["prazo"]


# --- A proposta de requisitos ----------------------------------------------------------------------------

def test_proposta_l_licitacao_tem_travas_que_existem():
    itens = yaml.safe_load(PROPOSTA.read_text(encoding="utf-8"))
    itens = itens.get("itens", itens) if isinstance(itens, dict) else itens
    assert itens
    for it in itens:
        assert it["situacao"] in ("cumprido", "parcial", "pendente"), it["id"]
        if it["situacao"] == "cumprido":
            assert it.get("trava"), it["id"]
        else:
            assert it.get("falta"), it["id"]
        if it.get("trava"):
            arq, func = it["trava"].split("::")
            texto = (RAIZ / arq).read_text(encoding="utf-8")
            assert re.search(rf"^def {func}\(", texto, re.M), it["trava"]


def test_contrato_sem_detalhe_lido_tem_a_prova_da_pagina_do_mes():
    """03/12/2026: o contrato publicado no mês corrente ainda não tem o detalhe lido; a prova é a página do mês
    do órgão que o trouxe."""
    pagina = {"url": "https://pncp.gov.br/api/consulta/v1/contratos?cnpjOrgao=1", "sha256": "ab", "coletado_em": "x",
              "fonte": "PNCP"}
    coletas = {("contratos 25141524000123 2026-12", "2026-12"): pagina}
    assert L.custodia_do_contrato("25141524000123-2-001081/2026", coletas, "2026-12") == [pagina]
    assert L.custodia_do_contrato("25141524000123-2-001081/2026", coletas) == []
    detalhe = dict(pagina, url="https://pncp.gov.br/api/pncp/v1/orgaos/x/contratos/2026/1081")
    coletas["contrato 25141524000123-2-001081/2026"] = detalhe
    assert L.custodia_do_contrato("25141524000123-2-001081/2026", coletas, "2026-12") == [detalhe]


def test_inexigibilidade_leva_a_justificativa_dos_documentos_e_o_pregao_pelo_termo(banco):
    """Requisitos 255 e 260 (23/12/2026): a inexigibilidade de objeto que o Município licita diz o que os documentos
    da contratação no PNCP alegam (com o trecho da fonte) ou que nenhum documento lido alega; o pregão cujo termo de
    referência declara serviço especial de engenharia vira alerta de concorrência obrigatória."""
    import json
    b = banco
    b.inserir("pncp_compras_arquivos", {"compra_id": "01393989000103-1-000003/2025", "sequencial_documento": 1,
                                        "tipo": "Ato que autoriza a Contratação Direta", "situacao": "lido",
                                        "temas": "exclusividade",
                                        "trechos": json.dumps({"exclusividade": ["a empresa detém a exclusividade "
                                                                                 "na distribuição das cestas"]}),
                                        "url": "https://pncp.gov.br/api/pncp/v1/orgaos/01393989000103/compras/2025/3/"
                                               "arquivos/1", "sha256": "d" * 64})
    _compra(b, "01234567000100-1-000011/2025", "2025-10", "Pregão - Eletrônico", SMS,
            "Contratação de serviços de manutenção predial", 700000.0, "Lei 14.133/2021, Art. 28, I")
    b.inserir("pncp_compras_arquivos", {"compra_id": "01234567000100-1-000011/2025", "sequencial_documento": 1,
                                        "tipo": "Termo de Referência", "situacao": "lido", "temas": "engenharia_especial",
                                        "trechos": json.dumps({"engenharia_especial": ["trata-se de serviço especial "
                                                                                       "de engenharia"]}),
                                        "url": "https://pncp.gov.br/api/pncp/v1/orgaos/01234567000100/compras/2025/11/"
                                               "arquivos/1", "sha256": "e" * 64})
    b.con.commit()
    r = L.conferir(b.con, mapa=carregar_mapa(), desde=2024)
    i = _tipo(r, "inexigivel_com_concorrencia")[0]
    assert i.dados["justificativa"] == ["exclusividade"] and "alegam exclusividade do fornecedor" in i.descricao
    assert "detém a exclusividade" in i.descricao
    # o documento citado vai na custódia da ficha
    assert any(o.get("sha256") == "d" * 64 for o in i.dados["custodia"])
    p_ = {a.chave: a for a in _tipo(r, "pregao_obra")}["01234567000100-1-000011/2025"]
    assert any(o.get("sha256") == "e" * 64 for o in p_.dados["custodia"])
    p = {a.chave: a for a in _tipo(r, "pregao_obra")}
    assert "01234567000100-1-000011/2025" in p and p["01234567000100-1-000011/2025"].dados["pelo_termo"]
    assert "serviço especial de engenharia" in p["01234567000100-1-000011/2025"].descricao
    # sem documento que alegue, a ficha diz que nenhum dos lidos traz a justificativa
    assert L._justificativa({"lidos": 2, "temas": {"obra": "x"}})[0].startswith("; nenhum dos 2 documento(s)")


def test_tema_negado_ou_citacao_da_lei_nao_conta_como_afirmado(banco):
    """Revisão de 23/12/2026: "não se trata de serviço especial de engenharia" e a citação da lei que define o
    serviço especial não fazem o pregão virar alerta; só o termo de referência que afirma o serviço especial."""
    import json
    assert not L.afirma("engenharia_especial", "Não se trata de serviço especial de engenharia, mas comum")
    assert not L.afirma("engenharia_especial", "conforme o art. 6º, XXI, b, serviço especial de engenharia é")
    assert not L.afirma("exclusividade", "não há exclusividade de fornecedor para o objeto")
    # o caso real de 2026: o termo explica as modalidades, não classifica o objeto
    assert not L.afirma("engenharia_especial", "É proibida a utilização do pregão para contratação de serviços "
                                               "técnicos especializados, e de obras e serviços especiais de engenharia")
    assert L.afirma("engenharia_especial", "O objeto é serviço especial de engenharia, pela complexidade")
    # a citação da lei não apaga a afirmação sobre o objeto
    assert L.afirma("engenharia_especial", "Nos termos da Lei 14.133/2021, o objeto desta contratação é serviço "
                                           "especial de engenharia pela sua alta complexidade")
    assert L.afirma("exclusividade", "constituída nos termos do Decreto Lei nº 509, de 20 de março de 1969, detém a "
                                     "exclusividade na execução dos serviços postais")
    # o trecho citado fica centrado na ocorrência aceita, mesmo quando ela está longe do começo
    longo = "x " * 200 + "a contratação se dá por inviabilidade de competição, pois o fornecedor é único"
    pos = L._ocorrencia_afirmada("inviabilidade", longo)
    assert "inviabilidade de competição" in L._centrado(longo, pos)
    b = banco
    _compra(b, "01234567000100-1-000012/2025", "2025-11", "Pregão - Eletrônico", SMS,
            "Contratação de serviços de manutenção elétrica", 600000.0, "Lei 14.133/2021, Art. 28, I")
    b.inserir("pncp_compras_arquivos", {"compra_id": "01234567000100-1-000012/2025", "sequencial_documento": 1,
                                        "tipo": "Termo de Referência", "situacao": "lido", "temas": "engenharia_especial",
                                        "trechos": json.dumps({"engenharia_especial": ["Não se trata de serviço "
                                                                                       "especial de engenharia"]}),
                                        "url": "https://pncp.gov.br/api/pncp/v1/orgaos/01234567000100/compras/2025/12/"
                                               "arquivos/1", "sha256": "f" * 64})
    b.con.commit()
    r = L.conferir(b.con, mapa=carregar_mapa(), desde=2024)
    assert "01234567000100-1-000012/2025" not in {a.chave for a in _tipo(r, "pregao_obra")}
    # um edital anterior que afirma o tema não esconde o mesmo tema no termo de referência que vem depois
    _compra(b, "01234567000100-1-000013/2025", "2025-12", "Pregão - Eletrônico", SMS,
            "Contratação de serviços de manutenção hidráulica", 500000.0, "Lei 14.133/2021, Art. 28, I")
    for seq, tipo in ((1, "Edital"), (2, "Termo de Referência")):
        b.inserir("pncp_compras_arquivos", {"compra_id": "01234567000100-1-000013/2025", "sequencial_documento": seq,
                                            "tipo": tipo, "situacao": "lido", "temas": "engenharia_especial",
                                            "trechos": json.dumps({"engenharia_especial": ["o objeto é serviço "
                                                                                           "especial de engenharia"]}),
                                            "url": f"https://pncp.gov.br/api/pncp/v1/orgaos/01234567000100/compras/"
                                                   f"2025/13/arquivos/{seq}", "sha256": "a" * 64})
    b.con.commit()
    r = L.conferir(b.con, mapa=carregar_mapa(), desde=2024)
    assert "01234567000100-1-000013/2025" in {a.chave for a in _tipo(r, "pregao_obra")}
