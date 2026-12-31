"""As decisões do titular de 31/12/2026 (R-02, P-04 e A-01) e o banco que desmente as fotos de agosto."""
from __future__ import annotations

import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "cadeoqueijo"))

from onisciente import escopo  # noqa: E402
from onisciente.adaptadores import atualidade  # noqa: E402
from onisciente.coletores import emendas_fontes, motores_federais, portal_goiania  # noqa: E402


def _ler(caminho: str) -> str:
    return (RAIZ / caminho).read_text(encoding="utf-8")


def test_as_tres_decisoes_estao_registradas():
    d = {x["id"]: x for x in yaml.safe_load(_ler("config/decisoes_usuario.yml"))["decisoes"]}
    assert "continua" in d["R-02"]["texto_do_usuario"] and "mascarar" in d["P-04"]["texto_do_usuario"]
    assert "duet" in d["A-01"]["texto_do_usuario"]
    assert not any("janeiro de 2027" in p for p in d["R-01"].get("pendente_do_usuario", []))


# --- R-02: 2027 continua -----------------------------------------------------------------------------------

def test_2027_entra_sem_mexer_em_codigo():
    assert escopo.exercicios(date(2027, 1, 2)) == [2024, 2025, 2026, 2027]
    assert emendas_fontes.anos_do_escopo(date(2027, 1, 2))[-1] == 2027
    assert portal_goiania.carregar_config()["anos"] == escopo.exercicios()


def test_feriados_de_2027_e_os_de_antes_iguais_aos_escritos_a_mao():
    import verifica_mensal as V
    moveis = {2024: ("02-12", "02-13", "03-29", "05-30"), 2025: ("03-03", "03-04", "04-18", "06-19"),
              2026: ("02-16", "02-17", "04-03", "06-04"), 2027: ("02-08", "02-09", "03-26", "05-27")}
    for ano, dias in moveis.items():
        assert V.FERIADOS_GOIANIA[ano] == {f"{ano}-{d}" for d in V._FIXOS + dias}


def test_verificacao_de_janeiro_de_2027_roda_e_a_de_2023_nao(monkeypatch):
    import verifica_mensal as V
    monkeypatch.setattr(V, "eventos_do_banco", lambda c: None)
    monkeypatch.setattr(V, "dias_do_banco", lambda c: set())
    assert V.analisa_mes("2027-01")["competencia"] == "2027-01"
    with pytest.raises(ValueError, match="anterior ao escopo"):
        V.analisa_mes("2023-12")


def test_lei_do_ano_novo_ainda_sem_arquivo_nao_derruba_as_outras(monkeypatch):
    monkeypatch.setattr(emendas_fontes, "anos_do_escopo", lambda hoje=None: (2026, 2027))
    monkeypatch.setattr(emendas_fontes, "lei_da_uniao", lambda ano, t: {"linhas": 1, "pais": [{"ano": ano}], "goias": []})
    monkeypatch.setattr(emendas_fontes, "emendas_do_portal", lambda b: {"arquivo_de": "x"})

    def ler(falta):
        def f(url):
            if str(falta) in url:
                raise OSError("404")
            return b"x"
        return f
    assert [x["ano"] for x in emendas_fontes.ler_uniao(ler(2027))["lei"]["pais"]] == [2026]
    with pytest.raises(OSError):
        emendas_fontes.ler_uniao(ler(2026))          # ano já publicado que falta é falha


def test_transferegov_acha_os_cnpjs_no_banco_principal_quando_a_janela_nasce_vazia(tmp_path):
    p = tmp_path / "historico.db"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE transferencias_federais (favorecido TEXT, tipo_favorecido TEXT)")
    con.execute("INSERT INTO transferencias_federais VALUES ('01.612.092/0001-23', 'Administração Pública Municipal')")
    con.commit()
    con.close()

    class Vazio:
        def consultar(self, sql, args=()):
            return []

    class Ctx:
        banco = Vazio()
        banco_principal = p
    assert motores_federais._cnpjs_da_rodada(Ctx()) == ["01612092000123"]
    Ctx.banco_principal = None
    assert motores_federais._cnpjs_da_rodada(Ctx()) == []


# --- P-04: nenhum texto promete ocultar --------------------------------------------------------------------

def test_nenhum_texto_promete_ocultar_dado_publico():
    assert "nunca aparecem nas telas" not in _ler("README.md")
    assert "suprimidos na ingestão" not in _ler("PERMISSOES.md")
    assert "aparecem sem documento" not in _ler("onisciente/telas/estatico/app.js")


# --- A-01: a avaliação é externa ---------------------------------------------------------------------------

def test_o_domingo_so_publica_o_dossie(monkeypatch, tmp_path):
    import avaliacao_dominical as A
    fonte = _ler("cadeoqueijo/avaliacao_dominical.py")
    assert "api.anthropic.com" not in fonte and "ANTHROPIC_API_KEY" not in fonte
    monkeypatch.setattr(A, "RAIZ", tmp_path)
    monkeypatch.setattr(A, "SAIDA", tmp_path / "saida")
    monkeypatch.setattr(sys, "argv", ["x", "2027-01-10"])
    assert A.main() == 0
    texto = (tmp_path / "saida" / "2027-01-10.md").read_text(encoding="utf-8")
    assert "AVALIACAO_EXTERNA" in texto and "Duet" in texto and "PENDENTE" not in texto and "Roteiro" in texto


# --- O banco desmente a foto velha -------------------------------------------------------------------------

def _banco(tmp_path) -> Path:
    p = tmp_path / "b.db"
    con = sqlite3.connect(p)
    con.executescript("""
        CREATE TABLE despesa_eventos (tipo TEXT, data TEXT, orgao TEXT);
        CREATE TABLE folha_planilhas (competencia TEXT, linhas INTEGER);
        CREATE TABLE diario_oficial_dias (data TEXT, edicoes INTEGER);
        INSERT INTO despesa_eventos VALUES ('empenho','2026-09-01','SEC. DE ASSISTENCIA SOCIAL'),
            ('pagamento','2026-09-03','SEC. DE ASSISTENCIA SOCIAL'), ('liquidacao','2026-09-02','SEC. DE SAUDE');
        INSERT INTO folha_planilhas VALUES ('2026-08', 10), ('2026-09', 0);
        INSERT INTO diario_oficial_dias VALUES ('2026-07-29', 1), ('2026-09-10', 1);""")
    con.commit()
    con.close()
    return p


def test_so_o_que_o_banco_tem_no_exercicio_desmente(tmp_path):
    tem = atualidade.provas(_banco(tmp_path), "2026", ("ASSISTENCIA SOCIAL",))
    assert "Empenhos" in tem and "Pagamentos" in tem and "Liquidações" not in tem      # a liquidação é de outra pasta
    assert "1 competência" in tem[atualidade.FOLHA]                                    # mês com zero linha não conta
    assert atualidade.desmentido({"codigo": "DES-02"}, tem) is None                    # falta a liquidação: fica de pé
    assert atualidade.desmentido({"codigo": "PES-01"}, tem)
    assert atualidade.desmentido({"codigo": "PUB-01", "dados": {"ultima": "2026-07-29"}}, tem)
    assert atualidade.desmentido({"codigo": "PUB-01", "dados": {"ultima": "2026-09-10"}}, tem) is None
    assert atualidade.desmentido({"codigo": "REC-01"}, tem) is None
    assert atualidade.provas(tmp_path / "nao_existe.db", "2026", ("X",)) == {}
    assert "Empenhos" not in atualidade.provas(tmp_path / "b.db", "2025", ("ASSISTENCIA SOCIAL",))


def test_parecer_do_ultimo_mes_nao_repete_as_fotos_de_agosto():
    from onisciente.__main__ import competencias_disponiveis
    from onisciente.adaptadores import cadeoqueijo
    p = cadeoqueijo.montar(competencias_disponiveis()[-1])
    assert not {f.codigo for f in p.fichas} & {"PUB-01", "DES-02", "PES-01"}
    faltas = {a.o_que_falta for a in p.ausencias}
    assert not faltas & {"Empenhos", "Liquidações", "Pagamentos", "Ordens bancárias", atualidade.FOLHA}
    assert p.integridade.cobertura and "item a item" in p.integridade.motivos["cobertura"]
    assert any(re.search(r"apurado em \d\d/\d\d/2026", f.observacao or "") for f in p.fichas)


def test_corpus_nao_perde_norma_quando_a_fonte_cai():
    from corpus_build import blocos_anteriores
    sep = "\n\n" + "=" * 78 + "\n# BLOCO: "
    texto = f"# CORPUS{sep}A\n\n\n## [x1] Norma um\nFonte: u\n\nArt. 1º{sep}B\n\n\n## [x2] Norma dois\n\nArt. 2º\n"
    b = blocos_anteriores(texto)
    assert set(b) == {"x1", "x2"} and b["x1"].endswith("Art. 1º") and "BLOCO" not in b["x1"]
