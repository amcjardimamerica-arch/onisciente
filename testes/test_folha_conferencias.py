"""Travas das conferências da folha por servidor (onisciente/conferencias/folha.py): piso do magistério e jeton
da JARI e do CADEP (lacunas L1 e L2; pedido do titular "Seguir a ordem toda", 03/12/2026).

Os valores são os da folha real: a planilha da Engenharia de Trânsito de 10/2026 (sondagem g_folha7, 27
conselheiros a R$ 5.293,86) e o vencimento de R$ 2.777,86 do Profissional de Educação II em 135h mensais
(FUNDEB e FMDE de 10/2026, sondagem g_folha8)."""
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from onisciente.coletores import folha_goiania as fg
from onisciente.conferencias import banco, folha
from onisciente.fiscal import Leitor
from onisciente.historico import ESQUEMA
from onisciente.legal.mapa import carregar
from onisciente.nucleo import Selo

DADOS = Path(__file__).parent / "dados" / "folha"
JARI = fg.linhas_da_planilha((DADOS / "jari_cadep_jeton_2026_10.xls").read_bytes())
PE2 = "PROFISSIONAL DE EDUCAÇÃO II - PEDAGOGO/CURSO NORMAL SUPERIOR"
EFETIVO = "NOMEADO EFETIVO E ESTAVEL (CONCURSADO)"


def _banco(tmp_path, linhas):
    caminho = tmp_path / "h.db"
    con = sqlite3.connect(caminho)
    con.executescript(ESQUEMA)
    con.executescript(fg.ESQUEMA)
    con.executemany("insert into folha_servidores (competencia, orgao_id, linha, matricula, nome, cargo, lotacao, "
                    "folha, tipo_admissao, carga_horaria, salario, proventos) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(c, o, i, str(i), f"PESSOA {i}", cargo, lot, fl, tipo, carga, sal, prov)
                     for i, (c, o, cargo, lot, fl, tipo, carga, sal, prov) in enumerate(linhas, 1)])
    con.commit()
    con.close()
    return banco.Base(Leitor(caminho), date(2026, 10, 31), carregar(), tmp_path)


def test_jornada_pela_carga_mensal_e_piso_proporcional():
    assert folha.horas_semanais("135h Mensal") == 30 and folha.horas_semanais("180h Mensal") == 40
    assert folha.horas_semanais("30 HORAS") == 30 and folha.horas_semanais("") is None
    p = folha.pisos()
    assert p[2024] == 4580.57 and p[2025] == 4867.77 and p[2026] == 5130.63
    assert folha.piso_proporcional(5130.63, 30) == 3847.97
    assert folha.piso_proporcional(5130.63, 44) == 5130.63              # acima de 40 horas o piso não sobe


def test_vencimento_inicial_do_magisterio_abaixo_do_piso_vira_indicio_sem_nome(tmp_path):
    linhas = [("2026-10", "25", PE2, "ESCOLA X", "Folha Mensal", EFETIVO, "135h Mensal", 2777.86, 3500.0),
              ("2026-10", "25", PE2, "ESCOLA X", "Folha Mensal", EFETIVO, "135h Mensal", 4000.0, 4800.0),
              ("2026-10", "27", "Profissional de Educação II - Pedagogia - temporário", "ESCOLA Y", "Folha Mensal",
               "PROFESSOR CONTRATO POR TEMPO DETERMINADO", "180h Mensal", 1591.32, 3000.0),
              ("2026-10", "25", "AGENTE DE APOIO EDUCACIONAL", "ESCOLA X", "Folha Mensal", EFETIVO, "180h Mensal",
               1600.0, 1600.0),
              ("2026-10", "25", PE2, "ESCOLA X", "Folha Décimo Terceiro", EFETIVO, "135h Mensal", 100.0, 100.0)]
    parte = folha.conferir(_banco(tmp_path, linhas))
    [q] = [q for q in parte.quadros if q.titulo.startswith("Vencimento inicial do magistério")]
    [l] = q.linhas
    assert l.rotulo == "2026-10" and l.valores[:5] == ["30 horas", "2", "R$ 2.777,86", "R$ 3.847,97", "1"]
    assert l.selo is Selo.VERMELHO
    [f] = [f for f in parte.fichas if f.codigo == "PES-PISO-MAGISTERIO-2026"]
    assert "R$ 2.777,86" in f.como_esta and "1 de 2 efetivos" in f.como_esta
    texto = " ".join([f.como_esta, f.titulo, *(n for n in q.notas)])
    assert "PESSOA" not in texto                                        # nome da folha não vai ao parecer
    assert any("Temporários abaixo" in n for n in q.notas)


def test_magisterio_no_piso_nao_vira_ficha(tmp_path):
    linhas = [("2026-10", "25", PE2, "ESCOLA X", "Folha Mensal", EFETIVO, "135h Mensal", 3847.97, 3847.97)]
    parte = folha.conferir(_banco(tmp_path, linhas))
    assert not [f for f in parte.fichas if f.codigo.startswith("PES-PISO")]


def test_jeton_da_jari_e_do_cadep_no_teto_todo_mes_e_acima_do_teto(tmp_path):
    assert len(JARI) == 27 and {r["proventos"] for r in JARI} == {5293.86}
    linhas = [("2026-10", "111", r["cargo"], r["lotacao"], r["folha"], r["tipo_admissao"], r["carga_horaria"],
               r["salario"], r["proventos"]) for r in JARI]
    linhas += [("2026-09", "111", "JETON", "GERENCIA JARI / CADEP", "Folha Mensal", "JETON", "180h Mensal",
                1591.32, 5293.86)] * 3
    linhas += [("2026-08", "111", "JETON", "GERENCIA JARI / CADEP", "Folha Mensal", "JETON", "180h Mensal",
                1591.32, 5400.0),
               ("2026-08", "111", "JETON", "GERENCIA JARI / CADEP", "Folha Décimo Terceiro", "JETON", "180h Mensal",
                1591.32, 5293.86),
               ("2026-10", "7", "JETON", "SECRETARIA MUNICIPAL DE CULTURA", "Folha Mensal", "JETON", "180h Mensal",
                1591.32, 4534.8)]
    parte = folha.conferir(_banco(tmp_path, linhas))
    [q] = [q for q in parte.quadros if q.titulo.startswith("Jeton da JARI")]
    por_mes = {l.rotulo: l.valores for l in q.linhas}
    assert por_mes["2026-10"][:3] == ["27", "27", "0"] and por_mes["2026-08"][2] == "1"
    assert any("Cultura" in n for n in q.notas)                         # o outro colegiado fica em nota
    fichas = {f.codigo: f for f in parte.fichas}
    assert "R$ 106,14" in fichas["PES-JETON-ACIMA-2026"].como_esta      # 5.400,00 - 5.293,86
    teto = fichas["PES-JETON-TETO-2026"]
    assert "2026-09 a 2026-10" in teto.como_esta and "66 sessões" in teto.como_esta
    assert "PES-JETON-13-2026" in fichas
    assert not any("PESSOA" in f.como_esta for f in parte.fichas)


def test_sem_folha_no_banco_nada_muda(tmp_path):
    caminho = tmp_path / "h.db"
    con = sqlite3.connect(caminho)
    con.executescript(ESQUEMA)
    con.close()
    parte = folha.conferir(banco.Base(Leitor(caminho), date(2026, 10, 31), carregar(), tmp_path))
    assert not parte.quadros and not parte.fichas
