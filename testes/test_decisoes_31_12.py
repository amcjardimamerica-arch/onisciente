"""As decisões do titular de 31/12/2026 (R-02, P-04 e A-01) e o banco que desmente as fotos de agosto."""
from __future__ import annotations

import re
import sqlite3
import sys
import urllib.error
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
                raise urllib.error.HTTPError(url, 404, "não existe", {}, None)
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
    """Nos textos que o titular e o público leem. O registro do que já foi revogado fica em decisoes_usuario.yml."""
    promessa = re.compile(r"nunca aparecem nas telas|suprimid[oa]s? na ingestão|suprime dados de pessoa|aparecem sem documento"
                          r"|não expõe\s+CPF|não\s+guardo dado de pessoa", re.I)
    for nome in ("README.md", "PERMISSOES.md", "regras/mapa_legal.yml", "onisciente/telas/estatico/app.js",
                 "onisciente/telas/estatico/constelacao/corpo.html"):
        assert not promessa.search(" ".join(_ler(nome).split())), nome


def test_a_letra_unida_do_pdf_nao_desloca_o_nome_nem_o_cargo(monkeypatch, tmp_path):
    """31/12/2026: "ﬁ" vira duas letras em maiúscula; o recorte do texto do Diário andava e o cargo saía cortado."""
    import gzip
    import json
    import captura_servidores as C
    linha = {"texto": "o ﬁnal e o oﬁcio. NOMEAR FULANA DE SOUZA, CPF nº ***.111.222-**, para exercer o cargo de Assessora II, símbolo",
             "data": "2026-01-02", "edicao": "x.pdf"}
    monkeypatch.setattr(C, "PASTA", tmp_path / "s")
    monkeypatch.setattr(C, "TRECHOS", tmp_path)
    with gzip.open(tmp_path / "a.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps(linha))
    C.main()
    [r] = json.loads((tmp_path / "s" / "nomeacoes.json").read_text(encoding="utf-8"))["registros"]
    assert (r["nome_publicado"], r["cargo"]) == ("FULANA DE SOUZA", "Assessora II") and "***.111.222-**" in r["texto_do_ato"]


def test_o_empenho_do_estado_guarda_o_credor_como_foi_publicado():
    fonte = _ler("onisciente/coletores/emendas_empenhos.py")
    assert '"pessoa física" if' not in fonte and '"documento": doc.strip()' in fonte


# --- A-01: a avaliação é externa ---------------------------------------------------------------------------

def test_nenhum_fluxo_nem_script_chama_modelo():
    for f in sorted((RAIZ / ".github" / "workflows").glob("*.yml")):
        t = f.read_text(encoding="utf-8")
        assert "secrets.ANTHROPIC" not in t and "api.anthropic" not in t, f.name
    assert "cron:" not in _ler(".github/workflows/retomada.yml")
    for f in sorted((RAIZ / "cadeoqueijo").glob("*.py")) + sorted((RAIZ / "onisciente").rglob("*.py")):
        t = f.read_text(encoding="utf-8")
        assert not re.search(r"api\.anthropic\.com|^\s*import anthropic|environ[^\n]*ANTHROPIC", t, re.M), f
        compile(t, str(f), "exec")
    import llm
    import roteador_ia
    with pytest.raises(RuntimeError, match="A-01"):
        llm.chamar("validacao", "x")
    assert roteador_ia.chamar("triar_precedente_transparencia", "x") is None


def test_a_pergunta_ao_dossie_sai_para_a_avaliacao_externa(monkeypatch, tmp_path):
    import pergunte_ao_dossie as P
    (tmp_path / "relatorios").mkdir()
    monkeypatch.setattr(P, "RAIZ", tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "Qual o piso?"])
    assert P.main() == 0
    [arq] = (tmp_path / "relatorios" / "perguntas").glob("*.md")
    assert "Qual o piso?" in arq.read_text(encoding="utf-8")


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
        CREATE TABLE folha_planilhas (competencia TEXT, orgao TEXT, linhas INTEGER);
        CREATE TABLE diario_oficial_dias (data TEXT, edicoes INTEGER);
        INSERT INTO despesa_eventos VALUES ('empenho','2026-09-01','SEC. DE ASSISTENCIA SOCIAL'),
            ('pagamento','2026-09-03','SEC. DE ASSISTENCIA SOCIAL'), ('liquidacao','2026-09-02','SEC. DE SAUDE');
        INSERT INTO folha_planilhas VALUES ('2026-08', '509 - ASSISTÊNCIA SOCIAL', 10), ('2026-09', '509 - ASSISTÊNCIA SOCIAL', 0);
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


def test_a_folha_de_outra_pasta_nao_desmente_a_da_assistencia(tmp_path):
    from onisciente.adaptadores import atualidade
    p = tmp_path / "f.db"
    con = sqlite3.connect(p)
    con.executescript("""CREATE TABLE folha_planilhas (competencia TEXT, orgao TEXT, linhas INTEGER);
        INSERT INTO folha_planilhas VALUES ('2027-01','8 - SAÚDE',9000), ('2027-01','509 - ASSISTÊNCIA SOCIAL',0);""")
    con.commit()
    assert atualidade.FOLHA not in atualidade.provas(p, "2027", ("ASSISTENCIA SOCIAL",))
    con.execute("UPDATE folha_planilhas SET linhas = 5")
    con.commit(); con.close()
    assert atualidade.FOLHA in atualidade.provas(p, "2027", ("ASSISTENCIA SOCIAL",))


# --- A virada do ano nos coletores (revisão de 31/12/2026) -------------------------------------------------

def test_em_janeiro_o_ano_anterior_ainda_volta():
    from onisciente.coletores import portal_goiania as G
    mod, rots = {"id": "x"}, [("2025", {}), ("2026", {}), ("2027", {})]
    guardado = {r: {"lido_em": "2026-12-26"} for r, _ in rots}
    assert [r for r, _ in G._a_ler(mod, rots, guardado, date(2027, 1, 9), False, 3)] == ["2026", "2027"]
    assert [r for r, _ in G._a_ler(mod, rots, guardado, date(2027, 6, 5), False, 3)] == ["2027"]
    assert "last month" in _ler(".github/workflows/mensal-contas-e-leis.yml")


def test_a_uniao_so_tolera_o_arquivo_do_ano_que_ainda_nao_existe(monkeypatch):
    from onisciente.coletores import emendas_fontes as F
    monkeypatch.setattr(F, "anos_do_escopo", lambda *a: (2026, 2027))
    monkeypatch.setattr(F, "lei_da_uniao", lambda ano, t: {"linhas": 1, "pais": [{"ano": ano}], "goias": []})
    monkeypatch.setattr(F, "emendas_do_portal", lambda b: {"arquivo_de": "x"})
    def ler(erro):
        def f(url):
            if url == F.SIOP.format(ano=2027):
                raise erro
            return b"x"
        return f
    ausente = urllib.error.HTTPError("u", 404, "x", {}, None)
    assert [x["ano"] for x in F.ler_uniao(ler(ausente))["lei"]["pais"]] == [2026]
    with pytest.raises(TimeoutError):
        F.ler_uniao(ler(TimeoutError()))
    monkeypatch.setattr(F, "_ultimo_ano_guardado", lambda: 2027)
    with pytest.raises(urllib.error.HTTPError):
        F.ler_uniao(ler(ausente))


def test_o_pagamento_de_2027_da_emenda_de_2026_e_procurado():
    from onisciente.coletores import emendas_empenhos as E
    i = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    pagina = "".join(f'<a href="https://x.go.gov.br/resource/{i}/download/pagamentos_{m}.csv">' for m in ("202612", "202701"))
    assert list(E.recursos(pagina)) == ["12"] and list(E.recursos(pagina, 2027)) == ["01"]


def test_os_grupos_somam_o_exercicio_corrente():
    fonte = _ler("onisciente/conferencias/grupos.py")
    assert "escopo.exercicios()" in fonte
    assert "['2024', '2025', '2026']" not in _ler("onisciente/telas/estatico/app.js")
