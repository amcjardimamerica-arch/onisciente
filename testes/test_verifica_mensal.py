"""Verificação mensal do Cadê o Queijo de 2024 a 2026 (verificação geral de 23/12/2026, requisito 324)."""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "cadeoqueijo"))

import verifica_mensal as V  # noqa: E402


def test_feriados_de_cada_exercicio_com_o_20_de_novembro():
    for ano in (2024, 2025, 2026):
        assert f"{ano}-11-20" in V.FERIADOS_GOIANIA[ano] and f"{ano}-10-24" in V.FERIADOS_GOIANIA[ano]
    assert "2024-02-13" in V.FERIADOS_GOIANIA[2024] and "2025-03-04" in V.FERIADOS_GOIANIA[2025]


def test_mes_de_2024_usa_o_portal_e_o_sileg_e_diz_o_que_nao_aplicou(monkeypatch):
    """Um mês de 2024 com execução publicada no portal e o Diário em todos os dias úteis (pelo SILEG) não vira
    "nenhum evento localizado" nem "dias sem edição"; a receita mensal, que só existe para 2026, é declarada como
    não aplicada, com o motivo."""
    monkeypatch.setattr(V, "eventos_do_banco", lambda c: {"empenho": 42, "liquidacao": 101, "pagamento": 121})
    monkeypatch.setattr(V, "dias_do_banco", lambda c: set(V.dias_uteis_do_mes(2024, 6)))
    r = V.analisa_mes("2024-06")
    codigos = {a["codigo"] for a in r["achados"]}
    assert "EXE-M-2024-06" not in codigos and "PUB-M-2024-06" not in codigos
    assert r["execucao_do_mes"]["fonte"].startswith("banco do Onisciente")
    assert set(r["nao_aplicados"]) == {"REC-M", "IGD-M"} and "REC-M" not in r["parametros_aplicados"]
    # As duas vias do Diário ficam separadas, para o parecer compará-las (a tempestividade não pesa quando divergem).
    pub = r["publicacao_do_mes"]
    assert pub["dias_com_edicao_sileg"] == pub["dias_uteis"] and pub["dias_com_edicao"] <= pub["dias_com_edicao_somados"]


def test_pagamento_publicado_no_portal_derruba_o_achado_de_execucao_sem_pagamento(monkeypatch):
    """A trilha antiga (só o Diário Oficial) sem liquidação nem pagamento no mês não basta: com o portal
    publicando liquidação e pagamento da pasta, não há achado; sem o portal, o achado crítico continua."""
    monkeypatch.setattr(V, "dias_do_banco", lambda c: set())
    monkeypatch.setattr(V, "eventos_do_banco", lambda c: {"empenho": 25, "liquidacao": 38, "pagamento": 31})
    assert not any(a["codigo"] == "EXE-M-2026-03" for a in V.analisa_mes("2026-03")["achados"])
    monkeypatch.setattr(V, "eventos_do_banco", lambda c: None)
    assert any(a["codigo"] == "EXE-M-2026-03" and a["severidade"] == "critica"
               for a in V.analisa_mes("2026-03")["achados"])


def test_competencia_fora_do_escopo_e_recusada():
    import pytest
    with pytest.raises(ValueError):
        V.analisa_mes("2023-12")
