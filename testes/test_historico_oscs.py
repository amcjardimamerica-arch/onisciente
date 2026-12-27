"""O histórico de recursos das entidades (pedido do titular de 27/12/2026): cada real uma vez, na esfera e no tipo certos."""

from __future__ import annotations

import json
import re

import pytest

from onisciente import RAIZ
from onisciente.conferencias import emendas as M
from onisciente.conferencias import historico_oscs as H

ARQ = RAIZ / "docs" / "onisciente" / "app" / H.ARQUIVO
CONHECIDOS = {M.chato(n): n for n in ("Leandro Sena", "Léia Klébia", "Raphael da Saúde", "Kátia Maria", "Dr. Gian", "Romário Policarpo")}


def h(t: str) -> str:
    return M.historico_chato(t)


def test_o_parlamentar_sai_do_empenho_mesmo_escrito_de_outro_jeito():
    t = h("NOTA DE EMPENHO PARA EXECUCAO DA EMENDA 19.13 DO VEREADOR LEANDRO SENA; 20.07 DA VEREADORA LéIA KLEBIA; 27.14 DO VEREADOR RAFAEL DA SAúDEDESTINADA A ACB")
    assert H.autores(t, CONHECIDOS) == ["Leandro Sena", "Léia Klébia", "Raphael da Saúde"]
    assert H.numeros(t, 2025) == ["19.13", "20.07", "27.14"]
    assert H.autores(h("EMENDA PARLAMENTAR INDIVIDUAL DE NATUREZA IMPOSITIVA"), CONHECIDOS) == []
    assert H.autores(h("EPI 11.16 DO VEREADOR ROMARIO POLICARPO DESTINADO A(AO) INSTITUTO X"), CONHECIDOS) == ["Romário Policarpo"]


def test_numero_de_lei_nao_e_numero_de_emenda():
    assert H.numeros(h("EMENDAS PARLAMENTARES MUNICIPAIS Nº 240, 295 E 645 CONFORME ESTABELECIDO NO PROJETO DE LEI Nº 347/2023"), 2024) == ["240", "295", "645"]
    assert H.numeros(h("EMENDA AO PROJETO DE LEI NR. 268/2024 PARA O REPASSE DE R$ 1.500.000,00"), 2025) == []


def test_o_dono_do_numero_vem_dos_empenhos_que_dizem_os_dois():
    um = h("EPI 27.14 DO VEREADOR RAPHAEL DA SAUDE DESTINADO A X")
    assert H.donos_dos_numeros([(2025, um)], CONHECIDOS) == {(2025, "27"): "Raphael da Saúde"}


def test_a_esfera_e_a_de_quem_mandou_o_dinheiro():
    assert H.origem("100", h("EPI 1.26 DO VEREADOR X"), True) == "municipal"
    assert H.origem("102", h("EMENDA PARLAMENTAR Nº 790/2023 DE AUTORIA DO DEPUTADO ESTADUAL Y"), True) == "estadual"
    assert H.origem("281", h("REPASSE DE EMENDA PARLAMENTAR FEDERAL"), True) == "federal"


def test_o_tipo_do_recurso():
    t = lambda o, e, f, x: H.tipo_do_empenho(o, e, f, h(x))
    assert t("SECRETARIA MUNICIPAL DE SAUDE", "339039", "102", "TERMO DE COMPROMISSO - EMENDA PARLAMENTAR IMPOSITIVA") == "emenda"
    assert t("SECRETARIA MUNICIPAL DE SAUDE", "339039", "107", "SERVICOS MEDICOS AMBULATORIAIS") == "contrato"
    assert t("SEDHS", "335043", "250", "CONVENIO COM A INSTITUICAO E A PREFEITURA/SEDHS/FMDCA") == "fia"
    assert t("SECRETARIA MUNICIPAL DE CULTURA", "335041", "234", "PNAB") == "pnab"
    assert t("SECRETARIA MUNICIPAL DE CULTURA", "335041", "278", "PROJETO") == "lpg"
    assert t("SECRETARIA MUNICIPAL DE EDUCACAO", "335041", "101", "TERMO DE COLABORACAO") == "educacao"


def test_a_emenda_sai_da_transferencia_da_mesma_acao():
    ls = [[500_000.0, "20ZG", "Fomento à Cultura", "MinC", "X"], [337_500.0, "20ZF", "Promoção da Cultura", "MinC", "X"], [900_000.0, "0515", "Dinheiro Direto na Escola", "FNDE", "X"]]
    fora = H._sem_as_emendas(ls, {M.chato("Promoção da Cultura"): 300_000.0, M.chato("Fomento à Cultura"): 500_000.0})
    assert {x[1]: x[0] for x in fora} == {"20ZF": 37_500.0, "0515": 900_000.0}
    # Sem a ação, sai da transferência de mesmo valor, e não da maior.
    assert {x[1]: x[0] for x in H._sem_as_emendas(ls, {"": 337_500.0})} == {"20ZG": 500_000.0, "0515": 900_000.0}


def test_o_objeto_vai_sem_dado_de_pessoa_nem_de_conta():
    s = H.limpo("REPASSE A FULANO CPF 123.456.789-09, AG. 1234-5 CONTA CORRENTE 98765-4, FONE (62) 99999-8888, a@b.com PARA O PROJETO")
    assert not re.search(r"123\.456|1234-5|98765|99999|@", s) and s.endswith("PARA O PROJETO")


def test_as_tres_situacoes_do_ano():
    r = lambda ano, pago, **k: {"repasse": True, "ano_pagamento": ano, "ano": ano, "pago": pago, "empenhado": 10.0, "destinado": 10.0, "esfera": "municipal", "tipo": "emenda"} | k
    a = H._por_ano([r(2024, 5.0), r(2025, None, esfera="federal"), r(2026, 0.0), r(2023, 9.0, repasse=False)])
    assert [(x["ano"], x["situacao"]) for x in a] == [(2024, "recebeu"), (2025, "empenhado"), (2026, "destinado")]
    assert a[0]["recebido"] == 5 and a[1]["letras"] == ["F"] and a[2]["destinado_sem_pagamento"] == 10


@pytest.fixture(scope="module")
def arquivo() -> dict:
    if not ARQ.exists():
        pytest.skip("o arquivo do histórico ainda não foi gerado")
    return json.loads(ARQ.read_text(encoding="utf-8"))


def test_o_total_fecha_por_ano_por_esfera_e_por_tipo(arquivo):
    for e in arquivo["entidades"]:
        t = e["total_recebido"]
        pago = sum(r["pago"] or 0 for r in e["registros"] if r["conta_no_total"])
        for soma in (pago, sum(a["recebido"] for a in e["anos"]), sum(e["por_esfera"].values()), sum(e["por_tipo"].values())):
            assert abs(soma - t) < 0.06, e["nome"]
        ids = [(r["id"], r["ano_do_pagamento"]) for r in e["registros"]]
        assert len(ids) == len(set(ids)), e["nome"]


def test_so_entidade_privada_sem_fins_lucrativos_e_sem_dado_de_pessoa(arquivo):
    es = arquivo["entidades"]
    assert len({e["cnpj"] for e in es}) == len(es) > 700 and all(re.fullmatch(r"\d{14}", e["cnpj"]) for e in es)
    assert not [e["nome"] for e in es if re.match(r"SINDICATO|CONSELHO ESCOLAR|CAIXA ESCOLAR|MUNICIPIO D|FUNDO MUNICIPAL|PREFEITURA", e["nome"])]
    objetos = " ".join(r["objeto"] or "" for e in es for r in e["registros"])
    assert not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\(\d{2}\) ?9?\d{4}-?\d{4}|\S+@\S+\.\w", objetos)


def test_a_cobertura_diz_o_que_nao_foi_lido(arquivo):
    c = {x["fonte"]: x for x in arquivo["cobertura"]}
    for f in ("Lei Rouanet", "Goyazes", "FIA estadual"):
        assert not c[f]["anos_com_pagamento"] and "não lido" in c[f]["falta"]
    assert M.EXERCICIO in c["Despesas da Prefeitura de Goiânia"]["anos_com_pagamento"]


def test_o_historico_tem_todas_as_entidades_da_pagina(arquivo):
    arq = json.loads((ARQ.parent / "emendas.json").read_text(encoding="utf-8"))["entidades"]
    na_lista = {c for c, a in arq.items() if a.get("na_lista") and a["emendas_no_ano"] and (a["destinado"] or a["pago_ou_recebido"])}
    assert na_lista <= {e["cnpj"] for e in arquivo["entidades"]}
