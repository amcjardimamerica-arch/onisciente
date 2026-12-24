"""Requisito 106: a planilha de indicadores de resíduos do SINISA de 2024, no formato real (24/12/2026).

A sondagem no GitHub (onisciente/sondagem_arquivos.py) abriu SINISA_RESIDUOS_planilhas_2024.zip, listado na
subpágina "Resultados SINISA 2025": nove planilhas; a de indicadores traz dez linhas de título e legenda, o cabeçalho
com o código do IBGE e os códigos dos indicadores (IFR2002 = despesa de exploração média do manejo de resíduos sólidos
por habitante), uma linha de descrições e uma de unidades. A linha de Goiânia dá 27,31 em IFR2002.
"""

import io
import zipfile

import tomllib
from openpyxl import Workbook

from onisciente import RAIZ
from onisciente.coletores import indicadores as I

SUBPAGINA = ("https://www.gov.br/cidades/pt-br/acesso-a-informacao/acoes-e-programas/saneamento/sinisa/"
             "resultados-sinisa/resultados-sinisa-2025")


def _spec() -> dict:
    d = tomllib.loads((RAIZ / "dominios" / "comurg.toml").read_text(encoding="utf-8"))
    return next(c for c in d["qualidade"]["coleta"] if c["id"] == "residuos_sinisa")


def _zip_real() -> bytes:
    livro = Workbook()
    aba = livro.active
    aba.title = "Planilha_Indicadores_municipais"
    for titulo in ("", "", "Diagnóstico do Manejo de Resíduos Sólidos Urbanos - 2024", "Planilha de Indicadores"):
        aba.append(["", "", titulo])
    for legenda in ("Legenda", "Campos obrigatórios", "Não se aplica", "Campo resultado", "Campo nulo"):
        aba.append([legenda])
    aba.append(["Dados dos Municípios"])
    aba.append(["RESPONDEU AO MÓDULO DE MANEJO DE RESÍDUOS SÓLIDOS 2024", "CÓDIGO DO IBGE", "MUNICÍPIO", "UF",
                "POPULAÇÃO TOTAL", "IFR2001", "IFR2002", "IFR2003"])
    aba.append(["", "", "", "", "", "Despesa de exploração média do serviço de manejo de resíduos sólidos por domicílio",
                "Despesa de exploração média do serviço de manejo de resíduos sólidos por habitante",
                "Despesa de exploração média do serviço de limpeza urbana por habitante"])
    aba.append(["Sim/Não", "Cod_IBGE", "Nom_Mun", "UF", "DFE0001", "R$/domicílio.ano", "R$/habitante.ano",
                "R$/habitante.ano"])
    aba.append(["Sim", "5201405", "Aparecida de Goiânia", "GO", "550925", "1", "2", "3"])
    aba.append(["Sim", "5208707", "Goiânia", "GO", "1494599", "60.18", "27.31", "192.46"])
    planilha = io.BytesIO()
    livro.save(planilha)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as arq:
        arq.writestr("SINISA_RESIDUOS_planilhas_2024/SINISA_RESIDUOS_Informacoes_Formulario_Cobertura_2024.xlsx", b"x")
        arq.writestr("SINISA_RESIDUOS_planilhas_2024/SINISA_RESIDUOS_Indicadores_2024.xlsx", planilha.getvalue())
    return z.getvalue()


def test_subpagina_de_2025_e_a_planilha_real_de_2024_dao_a_linha_de_goiania():
    spec = _spec()
    assert SUBPAGINA in spec["paginas"]
    pagina = '<a href="SINISA_RESIDUOS_planilhas_2024.zip">Planilhas</a><a href="relatorio.pdf">PDF</a>'
    assert I.links_da_pagina(pagina, SUBPAGINA + "/", spec["links"]) == [SUBPAGINA + "/SINISA_RESIDUOS_planilhas_2024.zip"]
    tipo, cab, linhas, nota = I.ler_tabela(_zip_real(), spec, 5208707)
    assert tipo.endswith("SINISA_RESIDUOS_Indicadores_2024.xlsx)"), (tipo, nota)
    assert len(linhas) == 1 and linhas[0]["MUNICÍPIO"] == "Goiânia"
    guardadas = I.linhas_do_banco(spec, cab, linhas, 2024, "2026-12-24", "url", 2024)
    por_coluna = {g["coluna"]: g["valor"] for g in guardadas}
    assert por_coluna["IFR2002"] == "27.31" and por_coluna["IFR2003"] == "192.46"
    assert {g["periodo"] for g in guardadas} == {"2024"}
