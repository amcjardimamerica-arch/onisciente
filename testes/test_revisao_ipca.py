"""Travas do IPCA e da revisão geral anual contra a inflação (lacuna L20; pedido do titular "Seguir a ordem toda",
03/12/2026).

As respostas são as reais do IBGE e do Banco Central (sondagem h_bloco6, 03/12/2026), e a data-base é a do
Executivo: 1º de maio (LC 335/2021, art. 78, lida no Sileg pela sondagem h_bloco6b)."""
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from onisciente.coletores import ipca
from onisciente.conferencias import banco, pessoal
from onisciente.fiscal import Leitor
from onisciente.historico import ESQUEMA
from onisciente.legal.mapa import carregar
from onisciente.nucleo import Selo
from onisciente.nucleo.selos import Verificacao

SONDAGEM = Path(__file__).resolve().parent.parent / "relatorios" / "onisciente" / "sondagem"


def _corpo(prefixo: str, inicio: str) -> str:
    [arquivo] = SONDAGEM.glob(prefixo + "*.txt")
    texto = arquivo.read_text(encoding="utf-8")
    return texto[texto.index(inicio):]


IBGE = ipca.ler_ibge(_corpo("h_bloco6__apisidra-ibge", "[\n"))
BCB = ipca.ler_bcb(_corpo("h_bloco6__api-bcb", "[{"))


def test_as_duas_vias_do_ipca_concordam_e_acumulam_como_o_ibge_publica():
    assert IBGE["2022-01"] == 0.54 and len(IBGE) >= 46
    assert {m: v for m, v in BCB.items() if m in IBGE} == {m: v for m, v in IBGE.items() if m in BCB}
    assert ipca.acumulado(IBGE, "2024-04") == 3.69       # o índice da Lei 11.248/2024
    assert ipca.acumulado(IBGE, "2025-04") == 5.53
    assert ipca.acumulado(IBGE, "2024-12") == 4.83       # o índice da Lei 11.479/2025 é o do ano civil
    assert ipca.acumulado(IBGE, "2019-04") is None       # mês faltando não vira zero
    assert ipca.mes_anterior(2025, 5) == "2025-04" and ipca.mes_anterior(2025, 1) == "2024-12"


def test_enderecos_das_duas_vias():
    assert ipca.url_ibge("2023-01", "2026-11").endswith("/p/202301-202611")
    assert "dataInicial=01/01/2023" in ipca.url_bcb("2023-01", "2026-11")


def _base(tmp_path, com_ipca=True):
    caminho = tmp_path / "h.db"
    con = sqlite3.connect(caminho)
    con.executescript(ESQUEMA)
    if com_ipca:
        con.executemany("insert into ipca_mensal values (?,?,?)",
                        [(m, ipca.IBGE, v) for m, v in IBGE.items()] + [(m, ipca.BCB, v) for m, v in BCB.items()])
    con.commit()
    con.close()
    return banco.Base(Leitor(caminho), date(2026, 10, 31), carregar(), tmp_path)


def test_revisao_contra_o_ipca_ate_abril(tmp_path):
    parte = banco.Parte()
    pessoal._revisao(_base(tmp_path), parte)
    [q] = [q for q in parte.quadros if q.titulo.startswith("Revisão geral anual")]
    linhas = {l.rotulo: l for l in q.linhas}
    assert q.colunas[3] == "IPCA 12 meses até abril"
    assert linhas["2024"].valores[1:3] == ["3,69%", "3,69%"]
    assert linhas["2025"].valores[1:3] == ["4,83%", "5,53%"] and linhas["2025"].selo is Selo.VERMELHO
    assert linhas["2026"].valores[1:3] == ["4,26%", "4,39%"] and linhas["2026"].selo is Selo.VERMELHO
    fichas = {f.codigo: f for f in parte.fichas}
    f25 = fichas["PES-REVISAO-2025"]
    assert "4.83% contra inflação de 5.53%" in f25.como_esta and "magistério" in f25.como_esta
    assert "4 meses depois da data-base de 1º de maio" in f25.como_esta
    assert "PES-REVISAO-2026" in fichas and "2 meses depois" in fichas["PES-REVISAO-2026"].como_esta
    assert all(f.verificacao is Verificacao.INDICIARIO for f in parte.fichas)
    assert not q.notas                                   # IBGE e Banco Central iguais: nenhuma divergência
    assert any("Tabelas de vencimento" in a.o_que_falta for a in parte.ausencias)


def test_sem_ipca_no_banco_so_a_distincao_entre_carreiras(tmp_path):
    parte = banco.Parte()
    pessoal._revisao(_base(tmp_path, com_ipca=False), parte)
    [q] = [q for q in parte.quadros if q.titulo.startswith("Revisão geral anual")]
    assert all(l.valores[2] == "não está no banco" for l in q.linhas)
    assert "PES-REVISAO-2026" not in {f.codigo for f in parte.fichas}   # 2026 não excluiu carreira
    assert {"PES-REVISAO-2024", "PES-REVISAO-2025"} <= {f.codigo for f in parte.fichas}


@pytest.mark.parametrize("texto", ["[]", '[{"NC": "x"}]'])
def test_resposta_vazia_do_ibge_nao_inventa_mes(texto):
    assert ipca.ler_ibge(texto) == {}
