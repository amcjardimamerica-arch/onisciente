"""Requisito 10: as trilhas do Cadê o Queijo ligadas às fichas do Onisciente.

* Rato: os alertas saem do banco da coleta (quadro de sócios da Receita, contratos e itens do PNCP, folha por
  servidor de Goiânia, sanções), e não mais só do arquivo do Cadê o Queijo, vazio no repositório;
* Gato: a norma de cada ficha é conferida no corpus normativo (a lei está lá e o artigo citado está no texto);
* Fogo: o julgamento dominical da competência é ligado às fichas que ele cita.

Coincidência de nome é alerta, nunca confirmação; nomes e documentos vão como as fontes os publicam.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from types import SimpleNamespace

import pytest

from onisciente import RAIZ
from onisciente.conferencias import heranca
from onisciente.nucleo import Verificacao
from onisciente.nucleo.indicios import Familia, emitir

BANCO = RAIZ / "dados" / "onisciente" / "historico.db"


# --- Rato no banco ----------------------------------------------------------------------------------------

def _banco_do_rato() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE contratos_pncp (pncp_id TEXT, mes TEXT, data_assinatura TEXT, orgao_cnpj TEXT, orgao TEXT,
            unidade TEXT, fornecedor_ni TEXT, fornecedor TEXT, objeto TEXT, valor_global REAL, da_pasta INTEGER);
        CREATE TABLE pncp_itens (compra_id TEXT, fornecedor_ni TEXT, fornecedor TEXT, data_resultado TEXT,
            total_resultado REAL);
        CREATE TABLE cnpj_socios (cnpj TEXT, nome TEXT, cpf_cnpj TEXT, identificador TEXT, qualificacao TEXT,
            data_entrada TEXT);
        CREATE TABLE folha_servidores (competencia TEXT, orgao_id TEXT, linha INTEGER, matricula TEXT, nome TEXT,
            admissao TEXT, exoneracao TEXT, cargo TEXT, lotacao TEXT, folha TEXT, tipo_admissao TEXT);
        CREATE TABLE sancoes (cnpj_cpf TEXT, cadastro TEXT);
    """)
    con.executemany("INSERT INTO contratos_pncp VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
        ("C1", "2025-03", "2025-03-10", "1", "SEMAD", "", "11111111000191", "ALFA LTDA", "obra", 1000.0, 0),
        ("C2", "2025-04", "2025-04-10", "1", "SEMAD", "", "22222222000191", "BETA LTDA", "serviço", 500.0, 0),
        ("C3", "2027-01", "2027-01-10", "1", "SEMAD", "", "44444444000191", "DEPOIS LTDA", "x", 1.0, 0)])
    con.execute("INSERT INTO pncp_itens VALUES ('P1', '33333333000191', 'GAMA LTDA', '2025-06-01', 250.0)")
    con.executemany("INSERT INTO cnpj_socios VALUES (?,?,?,?,?,?)", [
        # A1: o mesmo nome de um servidor que está na folha depois do primeiro contrato da Alfa.
        ("11111111000191", "JOSÉ DA SILVA PEREIRA", "***123456**", "PESSOA FISICA", "Sócio-Administrador", "2020-01-01"),
        # Mesmo nome de quem saiu da folha antes do primeiro contrato: fica de fora.
        ("11111111000191", "ANTIGO SERVIDOR", "***000111**", "PESSOA FISICA", "Sócio", "2020-01-01"),
        # A2: sobrenome de família raro (Dellalibera) que só uma pessoa da folha tem.
        ("22222222000191", "MARIA DELLALIBERA", "***654321**", "PESSOA FISICA", "Sócio", "2021-01-01"),
        # Sobrenome comum (Silva) nunca é raro, mesmo que só um servidor o tenha como sobrenome de família.
        ("22222222000191", "PEDRO SILVA", "***777777**", "PESSOA FISICA", "Sócio", "2021-01-01"),
        # A3: a mesma pessoa (nome e dígitos do CPF) em duas empresas; a Gama está no CEIS.
        ("22222222000191", "ANA SÓCIA COMUM", "***999888**", "PESSOA FISICA", "Sócio", "2021-01-01"),
        ("33333333000191", "ANA SÓCIA COMUM", "***999888**", "PESSOA FISICA", "Sócio", "2022-01-01"),
        ("33333333000191", "EMPRESA SÓCIA LTDA", "55555555000191", "PESSOA JURIDICA", "Sócio", "2022-01-01"),
        # Empresa que só contratou depois da data da conferência: não entra.
        ("44444444000191", "JOSÉ DA SILVA PEREIRA", "***123456**", "PESSOA FISICA", "Sócio", "2020-01-01")])
    con.executemany("INSERT INTO folha_servidores VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
        ("2025-01", "4", 1, "100", "JOSE DA SILVA PEREIRA", "2010-01-01", "", "ANALISTA", "SEMAD", "Folha", "EFETIVO"),
        ("2025-05", "4", 1, "100", "JOSE DA SILVA PEREIRA", "2010-01-01", "", "ANALISTA II", "SEMAD", "Folha", "EFETIVO"),
        ("2024-12", "4", 2, "200", "ANTIGO SERVIDOR", "2001-01-01", "", "AUXILIAR", "SEMAD", "Folha", "EFETIVO"),
        ("2025-05", "7", 1, "300", "CARLOS DELLALIBERA", "2015-01-01", "", "PROFESSOR", "SME", "Folha", "EFETIVO"),
        ("2025-05", "7", 2, "400", "JOAO SILVA", "2015-01-01", "", "PROFESSOR", "SME", "Folha", "EFETIVO"),
        ("2025-05", "9", 1, "500", "ANA SOCIA COMUM", "2015-01-01", "", "CONSELHEIRA", "CMAS", "Folha", "JETON")])
    con.execute("INSERT INTO sancoes VALUES ('33333333000191', 'CEIS')")
    return con


def test_rato_no_banco_gera_os_tres_alertas_por_coincidencia_de_nome():
    alertas, resumo = heranca.rato_do_banco(_banco_do_rato(), date(2026, 11, 30))
    por = {a["codigo"]: a for a in alertas}
    assert set(por) == {"VIN-RATO-A1-11111111-JOSE DA SILVA PEREIRA", "VIN-RATO-A2-22222222-MARIA DELLALIBERA",
                        "VIN-RATO-A3-ANA SOCIA COMUM-999888"}
    a1 = por["VIN-RATO-A1-11111111-JOSE DA SILVA PEREIRA"]
    # Os nomes e o documento como as fontes publicam, com o cargo do último mês em que a pessoa está na folha.
    assert "JOSÉ DA SILVA PEREIRA" in a1["descricao"] and "***123456**" in a1["descricao"]
    assert "JOSE DA SILVA PEREIRA (matrícula 100, ANALISTA II, SEMAD" in a1["descricao"]
    assert "não prova que é a mesma pessoa" in a1["descricao"]
    assert a1["fontes"] == {"cnpj": ["11111111000191"], "folha": [("4", "2025-05")]}
    a2 = por["VIN-RATO-A2-22222222-MARIA DELLALIBERA"]
    assert a2["sobrenomes_em_comum"] == ["Dellalibera"] and "CARLOS DELLALIBERA" in a2["descricao"]
    a3 = por["VIN-RATO-A3-ANA SOCIA COMUM-999888"]
    assert a3["gravidade"] == "alta" and "GAMA LTDA consta no CEIS" in a3["descricao"]
    assert resumo["por_tipo"] == {"A1_HOMONIMIA_SOCIO_SERVIDOR": 1, "A2_PARENTESCO_POSSIVEL": 1,
                                  "A3_SOCIO_MULTIEMPRESA": 1}
    fichas = heranca.fichas_do_rato(RAIZ, alertas)
    assert {f.codigo for f in fichas} == set(por)
    assert all(f.familia is Familia.VIN and f.verificacao is Verificacao.INDICIARIO for f in fichas)
    assert {f.gravidade.value for f in fichas if f.codigo.startswith("VIN-RATO-A3")} == {"alta"}


def test_rato_no_banco_respeita_a_data_e_sem_tabelas_nao_roda():
    # Antes do primeiro contrato da Alfa, ninguém da folha estava lá depois dele: nada de A1.
    alertas, _ = heranca.rato_do_banco(_banco_do_rato(), date(2025, 2, 1))
    assert alertas == []
    assert heranca.rato_do_banco(sqlite3.connect(":memory:"), date(2026, 1, 1)) is None


def test_conferir_junta_o_banco_e_o_arquivo_sem_repetir_e_leva_os_originais(tmp_path):
    (tmp_path / "referencias" / "vinculos").mkdir(parents=True)
    (tmp_path / "referencias" / "vinculos" / "alertas.json").write_text(json.dumps({"alertas": [
        {"tipo": "A1_HOMONIMIA_SOCIO_SERVIDOR", "socio": "José da Silva Pereira", "empresa": "Alfa Ltda"},
        {"tipo": "A1_HOMONIMIA_SOCIO_SERVIDOR", "socio": "Beltrano", "empresa": "Empresa Y"}]}), encoding="utf-8")
    from onisciente.nucleo.custodia import Original
    pedidas = []

    def coleta(motor, alvo):
        pedidas.append((motor, alvo))
        return Original(url=f"https://exemplo/{motor}/{alvo}", coletado_em="2026-12-01", sha256="ab" * 32)

    base = SimpleNamespace(con=_banco_do_rato(), ate=date(2026, 11, 30), raiz=tmp_path, coleta=coleta)
    parte = heranca.conferir(base)
    codigos = [f.codigo for f in parte.fichas]
    # O A1 do arquivo é o mesmo do banco (mesma pessoa, mesma empresa): fica um só, o do banco.
    assert "VIN-RATO-A1-11111111-JOSE DA SILVA PEREIRA" in codigos and "VIN-RATO-001" not in codigos
    assert "VIN-RATO-002" in codigos                                     # Beltrano só no arquivo: fica
    assert len(parte.rato) == len(parte.fichas) == 4
    a1 = next(f for f in parte.fichas if f.codigo.startswith("VIN-RATO-A1"))
    assert {o.url for o in a1.custodia} == {"https://exemplo/cnpj/11111111000191",
                                           "https://exemplo/folha_goiania/4:2025-05"}
    assert any("Trilha do Rato no banco" in n for n in parte.notas)


def test_a1_do_rato_no_banco_e_cruzamento_de_empresas_viram_um_so():
    alertas, _ = heranca.rato_do_banco(_banco_do_rato(), date(2026, 11, 30))
    rato = heranca.fichas_do_rato(RAIZ, alertas)
    emp = emitir(codigo="EMP-SERV01-C1-JOSE DA SILVA PEREIRA", familia=Familia.VIN, titulo="Sócio servidor",
                 gravidade="alta", como_deveria="d", norma="Lei 14.133/2021, art. 14, IV",
                 como_esta="JOSE DA SILVA PEREIRA (Sócio-Administrador) da contratada ALFA LTDA (CNPJ 1) tem o mesmo "
                           "nome de servidor.", niveis=["C"], por_coincidencia_de_nome=True)
    saida = heranca.unificar_socio_servidor(rato + [emp], RAIZ, alertas)
    codigos = [f.codigo for f in saida]
    assert "VIN-RATO-A1-11111111-JOSE DA SILVA PEREIRA" not in codigos
    [unica] = [f for f in saida if f.codigo.startswith("EMP-SERV01-")]
    assert heranca.RATO_BANCO in unica.como_esta and heranca.EMPRESAS in unica.como_esta
    assert unica.verificacao is not Verificacao.CONFIRMADO
    # Com a lista vazia (o Rato rodou e não achou nada), não volta a ler o arquivo.
    assert heranca.unificar_socio_servidor([emp], RAIZ, []) == [emp]


@pytest.mark.skipif(not BANCO.exists(), reason="banco histórico ausente")
def test_rato_no_banco_real_tem_os_tres_alertas_e_nenhum_confirmado():
    from onisciente.fiscal import Leitor
    lt = Leitor(BANCO)
    try:
        alertas, resumo = heranca.rato_do_banco(lt.con, date(2026, 11, 30))
    finally:
        lt.fechar()
    assert resumo["empresas_com_socios"] > 1000 and resumo["servidores"] > 50000
    assert all(resumo["por_tipo"][t] > 0 for t in heranca.TIPOS_RATO)
    assert len({a["codigo"] for a in alertas}) == len(alertas)
    fichas = heranca.fichas_do_rato(RAIZ, alertas)
    assert fichas and all(f.verificacao is Verificacao.INDICIARIO for f in fichas)


# --- Gato -------------------------------------------------------------------------------------------------

def test_gato_le_a_citacao_lei_por_lei_e_artigo_por_artigo():
    assert heranca.citacoes("Lei 14.133/2021, arts. 9º, § 1º e 14, IV; Lei Orgânica de Goiânia, art. 29") == [
        (("LEI", 14133, 2021), "Lei 14.133/2021", [9, 14]), ((), "Lei Orgânica de Goiânia", [])]
    assert heranca.citacoes("LC 101/2000, art. 48; Constituição, art. 37")[0][0] == ("LC", 101, 2000)
    assert heranca.citacoes("Constituição, art. 37")[0] == (("CF",), "Constituição", [37])


def test_gato_confere_a_norma_da_ficha_no_corpus_normativo():
    import hashlib
    corpus = heranca.corpus_do_gato(RAIZ)
    lei = corpus[("LEI", 14133, 2021)]
    assert lei.sha256 == hashlib.sha256((RAIZ / lei.arquivo).read_bytes()).hexdigest()
    assert lei.url.startswith("https://www.planalto.gov.br/") and lei.tem_artigo(14) and not lei.tem_artigo(9999)
    f = emitir(codigo="PRC-X", familia=Familia.PRC, titulo="t", gravidade="media", como_deveria="d",
               norma="Lei 14.133/2021, art. 14, IV; Lei Orgânica de Goiânia, art. 29; Lei 4.320/1964, art. 9999",
               como_esta="e", niveis=["B"], observacao="Indício, não acusação")
    g = emitir(codigo="PRC-Y", familia=Familia.PRC, titulo="t", gravidade="media", como_deveria="d",
               norma="Constituição, art. 37", como_esta="e", niveis=["B"])
    r = heranca.aplicar_gato([f, g], corpus)
    assert f.observacao.startswith("Indício, não acusação. " + heranca.MARCA_GATO)
    assert f"Lei 14.133/2021, art. 14 (sha256 {lei.sha256[:12]})" in f.observacao
    assert r.conferidas == 1 and r.em_parte == 1
    assert r.fora == {"Lei Orgânica de Goiânia": 1} and r.sem_artigo == {"Lei 4.320/1964, art. 9999": 1}
    assert "Lei Orgânica de Goiânia" in r.nota() and "art. 9999" in r.nota()
    antes = f.observacao
    heranca.aplicar_gato([f], corpus)
    assert f.observacao == antes                                          # idempotente


# --- Fogo -------------------------------------------------------------------------------------------------

def test_fogo_liga_o_julgamento_dominical_da_competencia_as_fichas(tmp_path):
    pasta = tmp_path / "relatorios" / "avaliacao_dominical"
    pasta.mkdir(parents=True)
    (pasta / "2026-11-29.md").write_text("# Avaliação dominical\n\nCompetência consolidada neste domingo: nenhuma "
                                         "(domingo comum)\n\nAVALIACAO_PENDENTE_DE_MODELO [PUB-01|CONFIRMADO]",
                                         encoding="utf-8")
    (pasta / "2026-12-06.md").write_text("# Avaliação dominical\n\nCompetência consolidada neste domingo: 2026-11 · x"
                                         "\n\nJuízo: [PUB-01|CONFIRMADO] e VIN-RATO-A1-1-X piorou.", encoding="utf-8")
    j = heranca.julgamento_da_competencia(tmp_path, "2026-11")
    assert j.dia == date(2026, 12, 6) and j.consolida == "2026-11" and j.julgado
    assert heranca.julgamento_da_competencia(tmp_path, "2026-10") is None
    feitas = [emitir(codigo=c, familia=Familia.SIS, titulo="t", gravidade="alta", como_deveria="d", norma="n",
                     como_esta="e", niveis=["B"]) for c in ("PUB-01", "PUB-012", "VIN-RATO-A1-1-X")]
    assert heranca.aplicar_fogo(feitas, j) == 2
    assert heranca.MARCA_FOGO in feitas[0].observacao and "06/12/2026" in feitas[0].observacao
    assert "julgado pelo modelo" in feitas[0].observacao and not feitas[1].observacao
    assert "2 fichas" in heranca.nota_do_fogo(j, "2026-11", 2)
    # Sem consolidação, o último domingo dentro da competência, com a situação pendente.
    j2 = heranca.julgamento_da_competencia(tmp_path, "2026-12")
    assert j2.dia == date(2026, 12, 6)
    j3 = heranca.julgamentos(tmp_path)[0]
    assert not j3.julgado and "pendente de modelo" in j3.situacao


def test_panorama_completo_leva_mato_gato_e_fogo_nas_fichas():
    from onisciente.panorama import Panorama
    from onisciente.rio.afluentes import Rio
    f = emitir(codigo="PUB-01", familia=Familia.SIS, titulo="Diário Oficial sem edição", gravidade="critica",
               como_deveria="d", norma="Lei 12.527/2011, art. 8º", como_esta="e", niveis=["B"])
    p = Panorama(competencia="2026-11", alvo="Outro Município", dominio="d", rio=Rio("2026-11"), fichas=[f])
    p.completar(raiz=RAIZ)
    assert heranca.MARCA_GATO in f.observacao and "Lei 12.527/2011, art. 8" in f.observacao
    assert any(n.startswith("Trilha do Gato") for n in p.notas)
    assert any(n.startswith("Trilha do Fogo") for n in p.notas)
    if heranca.julgamento_da_competencia(RAIZ, "2026-11") is not None:
        assert heranca.MARCA_FOGO in f.observacao                        # PUB-01 está no julgamento de 06/12
