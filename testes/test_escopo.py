"""Travas do escopo: só os exercícios de 2024, 2025 e 2026.

Decisão do usuário, 28/11/2026, 12:10Z (``config/decisoes_usuario.yml``, R-01), nas palavras dele: "Quero
somente dados de 2024, 2025 e 2026". Revoga a série desde 2019.

Cada trava falha se:

* um motor pedir mês ou exercício anterior a 2024 (o alvo, a agenda, o ``historico`` e a linha de comando);
* o banco real guardar linha que se refira a mês, competência ou exercício anterior a 2024 (o recorte não rodou
  ou uma tabela nova entrou sem critério);
* uma tela ou o parecer mostrar mês ou exercício anterior a 2024 (a Máquina do tempo, a média dos exercícios
  fechados, as janelas do PNCP, os alertas dos tribunais);
* o recorte tirar sem rodada própria no rastreio ou deixar a cadeia quebrada.

Uma trava daqui só muda com nova decisão do usuário registrada em ``config/decisoes_usuario.yml``.
"""

from __future__ import annotations

import json
import re
import sqlite3
import tomllib
from datetime import date
from pathlib import Path

import pytest
import yaml

from onisciente import RAIZ, agenda, escopo, historico, partes, rastreio, recorte, tempo

DECISOES = RAIZ / "config" / "decisoes_usuario.yml"
BANCO_REAL = RAIZ / "dados" / "onisciente" / "historico.db"
COMECO = "2024-01"
CHAVES_DE_PERIODO = {"mes", "competencia", "exercicio", "ano", "periodo_mes", "inicio_mes", "mes_ref"}
_MES = re.compile(r"^(\d{4})-(\d{2})$")


def _r01() -> dict:
    decisoes = yaml.safe_load(DECISOES.read_text(encoding="utf-8"))["decisoes"]
    [d] = [d for d in decisoes if d.get("id") == "R-01"]
    return d


# --- A decisão registrada --------------------------------------------------------------------------

def test_decisao_r01_registrada_com_texto_regra_e_travas():
    d = _r01()
    assert d["texto_do_usuario"] == escopo.TEXTO_DA_DECISAO == "Quero somente dados de 2024, 2025 e 2026"
    assert d["data"].startswith("2026-11-28")
    assert "2024" in d["regra"] and d["revoga"] and d["cumprida_em"]
    assert "testes/test_escopo.py" in d["travas"]
    for trava in d["travas_detalhe"]:
        arquivo, _, nome = trava.partition("::")
        assert (RAIZ / arquivo).exists(), trava
        assert nome in globals() and callable(globals()[nome]), trava
    assert escopo.PISO == 2024 and escopo.DECISAO == "R-01"


# --- Nenhum motor pede mês anterior ao escopo ----------------------------------------------------------

def test_nenhum_motor_pede_mes_anterior_ao_escopo(tmp_path, monkeypatch):
    # O alvo: o primeiro exercício é 2024 em todos os alvos.
    for alvo in sorted((RAIZ / "alvos").glob("*.toml")):
        cfg = tomllib.loads(alvo.read_text(encoding="utf-8"))
        if "primeiro_exercicio" in cfg:
            assert int(cfg["primeiro_exercicio"]) >= 2024, alvo.name
    assert escopo.inicio() == COMECO and escopo.primeiro_exercicio() == 2024
    # Mesmo um alvo que peça antes fica no piso da decisão.
    velho = tmp_path / "velho.toml"
    velho.write_text('primeiro_exercicio = 2019\n', encoding="utf-8")
    assert escopo.primeiro_exercicio(velho) == 2024 and escopo.inicio(velho) == COMECO
    # A agenda: a série vai só até 2024-01 e nenhuma janela começa antes.
    assert agenda.INICIO_PADRAO == COMECO and agenda.inicio_da_serie() == COMECO
    pedidos = []
    monkeypatch.setattr(agenda, "coletar_grupo",
                        lambda grupo, intervalo, **kw: pedidos.append((grupo.motores, intervalo)) or {"quebrados": {}})
    for hoje in (date(2024, 1, 10), date(2024, 6, 15), date(2025, 1, 5), date(2026, 11, 28)):
        for nome in agenda.RODADAS:
            if nome != "serie":
                agenda.coletar(nome, caminho=tmp_path / "nao_existe.db", hoje=hoje)
    assert pedidos and all(intervalo[0] >= COMECO for _, intervalo in pedidos), pedidos
    assert any(intervalo[0] == COMECO for _, intervalo in pedidos)   # a janela de junho de 2024 foi cortada
    with pytest.raises(ValueError):
        agenda.coletar("serie", caminho=tmp_path / "nao_existe.db", inicio="2019-01")
    # O historico: o intervalo que começa antes do escopo é recusado antes de qualquer leitura.
    lidos = []
    with pytest.raises(ValueError, match="antes do escopo"):
        historico.rodar("2023-12", "2024-02", motores=("siconfi",), caminho=tmp_path / "h.db",
                        hoje=date(2026, 11, 28), ler_url=lambda url, **kw: lidos.append(url))
    assert not lidos and not (tmp_path / "h.db").exists()
    # A linha de comando: o padrão do --desde é o começo do escopo e antes dele é recusado.
    import onisciente.__main__ as cli
    chamado = []
    monkeypatch.setattr(historico, "rodar", lambda *a, **k: chamado.append(a))
    assert cli.main(["historico", "--desde", "2023-06", "--ate", "2024-02"]) == 2
    assert not chamado
    # Nenhum padrão anterior ao escopo escrito nos lugares que dão o começo da coleta.
    for arquivo in ("onisciente/agenda.py", "onisciente/escopo.py"):
        texto = (RAIZ / arquivo).read_text(encoding="utf-8")
        codigo = "\n".join(l.split("#", 1)[0] for l in texto.splitlines() if not l.lstrip().startswith("#"))
        assert not re.search(r"[\"'](201\d|202[0-3])-\d\d[\"']", codigo), arquivo


# --- O banco não guarda nada anterior ao escopo -----------------------------------------------------

def _banco_com_antes(caminho: Path) -> None:
    """Um banco rastreado com linhas de antes e de dentro do escopo, gravadas numa rodada de coleta."""
    banco = historico.Banco(caminho)
    con = banco.con
    rid = rastreio.abrir_rodada(con, ("teste",), "coleta")
    for ano, valor in ((2023, 10.0), (2025, 20.0)):
        banco.inserir("siconfi_itens", {"demonstrativo": "RREO", "exercicio": ano, "periodo": 6,
                                        "anexo": "RREO-Anexo 01", "rotulo": "", "coluna": "DOTAÇÃO ATUALIZADA (e)",
                                        "cod_conta": "TotalDespesas", "conta": "Total", "valor": valor})
        banco.inserir("repasses_fns", {"ano": ano, "mes": f"{ano}-03", "data": f"{ano}-03-10",
                                       "competencia": f"{ano}-02", "valor_liquido": valor})
    for mes in ("2023-12", "2024-01"):
        banco.inserir("coletas", {"motor": "msc", "alvo": "classe 6 +0", "mes": mes, "url": f"https://x/{mes}",
                                  "ok": 1, "http": 200, "bytes": 1, "sha256": "a" * 64, "quando": "2026-11-28"})
        banco.inserir("msc_meses", {"mes": mes, "situacao": "entregue", "itens": 1})
    for alvo in ("escolha 2023", "escolha 2024"):
        banco.inserir("coletas", {"motor": "siops", "alvo": alvo, "mes": "", "url": f"https://x/{alvo}",
                                  "ok": 1, "http": 200, "bytes": 1, "sha256": "b" * 64, "quando": "2026-11-28"})
    banco.inserir("decisoes_controle", {"tribunal": "TCU", "chave": "A", "ano": 2022, "data": "2022-05-04",
                                        "titulo": "acórdão de outro município", "sobre_goiania": 0})
    banco.inserir("decisoes_controle", {"tribunal": "TCU", "chave": "B", "ano": 2022, "data": "2022-05-04",
                                        "titulo": "acórdão sobre Goiânia", "sobre_goiania": 1})
    banco.inserir("meta", {"chave": "intervalo", "valor": "2023-11 a 2026-11"})
    con.commit()
    rastreio.fechar_rodada(con, rid)
    banco.fechar()


def test_recorte_registra_rodada_propria_e_a_cadeia_continua_integra(tmp_path):
    caminho = tmp_path / "historico.db"
    _banco_com_antes(caminho)
    previa = recorte.recortar(caminho, simular=True)
    assert previa["rodada"] is None and previa["total"] == 6 and previa["meta"] == ["intervalo"]
    assert previa["sai"] == {"siconfi_itens": 1, "repasses_fns": 1, "coletas": 2, "msc_meses": 1,
                             "decisoes_controle": 1}
    assert previa["fronteira"] == {"acórdãos anteriores sobre Goiânia": 1}
    with pytest.raises(ValueError):                         # o recorte é no começo do escopo, nem antes nem depois
        recorte.recortar(caminho, "2023-01")
    with pytest.raises(ValueError):
        recorte.recortar(caminho, "2025-01")
    r = recorte.recortar(caminho, COMECO)
    assert r["rodada"] and r["sai"] == previa["sai"] and len(r["hash"]) == 64
    banco = historico.Banco.abrir(caminho)
    try:
        con = banco.con
        modo, detalhe = con.execute("SELECT modo, detalhe FROM rastreio_rodadas ORDER BY id DESC LIMIT 1").fetchone()
        assert modo == recorte.MODO == "recorte_escopo"
        assert json.loads(detalhe)["decisao"].startswith("R-01") and json.loads(detalhe)["desde"] == COMECO
        v = rastreio.verificar(con)
        assert v["integro"], v
        # P-01 (28/11/2026): o recorte não retira hash do rastreio; os selos das linhas que saíram ficam, marcados
        # como descartados pela rodada recorte_escopo, e a cadeia continua conferindo.
        [(descartados,)] = con.execute("SELECT coalesce(sum(n), 0) FROM rastreio_selos WHERE descartada = ?",
                                       (r["rodada"],)).fetchall()
        assert descartados == r["total"]
        assert con.execute("SELECT count(*) FROM rastreio_retiradas WHERE retirada_por = ?",
                           (r["rodada"],)).fetchone()[0] == 0
        assert con.execute("SELECT min(exercicio) FROM siconfi_itens").fetchone()[0] == 2025
        assert con.execute("SELECT min(mes) FROM msc_meses").fetchone()[0] == COMECO
        assert {a for (a,) in con.execute("SELECT alvo FROM coletas WHERE motor = 'siops'")} == {"escolha 2024"}
        assert dict(con.execute("SELECT chave, valor FROM meta"))["intervalo"] == "2024-01 a 2026-11"
        assert con.execute("SELECT count(*) FROM decisoes_controle").fetchone()[0] == 1   # a fronteira fica
    finally:
        banco.con.close()
    # De novo: nada a tirar, nenhuma rodada nova.
    assert recorte.recortar(caminho)["rodada"] is None


def test_toda_tabela_do_banco_tem_criterio_de_escopo(tmp_path):
    """Tabela nova sem regra de recorte (nem atributo, nem fronteira) faz esta trava falhar."""
    caminho = tmp_path / "historico.db"
    historico.Banco(caminho).fechar()
    con = partes.conectar_leitura(caminho)
    try:
        tabelas = {t for t in recorte._tabelas(con) if t != "meta" and not t.startswith(rastreio.PREFIXO)}
    finally:
        con.close()
    assert tabelas and not (tabelas - recorte.classificadas()), sorted(tabelas - recorte.classificadas())


@pytest.mark.skipif(not BANCO_REAL.exists(), reason="sem o banco real neste checkout")
def test_banco_real_nao_guarda_nada_anterior_ao_escopo():
    """Falha enquanto o recorte não rodar no banco real: python -m onisciente recorte --desde 2024-01."""
    a = recorte.auditar(BANCO_REAL)
    assert a["sem_regra"] == [], f"tabela sem critério de escopo: {a['sem_regra']}"
    assert a["sai"] == {}, (f"o banco guarda {a['total']} linha(s) anteriores a {COMECO}: {a['sai']}; "
                            "rode python -m onisciente recorte --desde 2024-01")
    assert a["meta"] == [], f"meta com período anterior ao escopo: {a['meta']}"
    con = partes.conectar_leitura(BANCO_REAL)
    try:
        intervalo = dict(con.execute("SELECT chave, valor FROM meta")).get("intervalo") or ""
    finally:
        con.close()
    assert intervalo[:7] >= COMECO, intervalo


# --- Nenhuma tela nem parecer mostra mês ou exercício anterior ao escopo ------------------------------

def _periodos_antigos(valor, caminho="", achados=None):
    achados = [] if achados is None else achados
    if isinstance(valor, dict):
        for k, x in valor.items():
            if k in CHAVES_DE_PERIODO and isinstance(x, (int, str)) and re.match(r"^\d{4}", str(x)) \
                    and int(str(x)[:4]) < 2024:
                achados.append((f"{caminho}.{k}", x))
            elif isinstance(x, str) and _MES.match(x) and x < COMECO:
                achados.append((f"{caminho}.{k}", x))
            _periodos_antigos(x, f"{caminho}.{k}", achados)
    elif isinstance(valor, list):
        for x in valor:
            if isinstance(x, str) and _MES.match(x) and x < COMECO:
                achados.append((f"{caminho}[]", x))
            _periodos_antigos(x, f"{caminho}[]", achados)
    return achados


def _dados_das_telas(site: Path) -> dict[str, dict]:
    out = {}
    for pagina in sorted(site.glob("*.html")):
        html = pagina.read_text(encoding="utf-8")
        for m in re.finditer(r'<script type="application/json" id="([^"]+)">(.*?)</script>', html, re.S):
            out[f"{pagina.stem}#{m.group(1)}"] = json.loads(m.group(2).replace("<\\/", "</"))
    return out


def _com_2023(caminho: Path) -> None:
    """Acrescenta ao banco das telas o que um banco não recortado teria de 2023."""
    con = sqlite3.connect(caminho)
    con.executemany("INSERT INTO siconfi_itens VALUES (?,?,?,?,?,?,?,?,?)", [
        ("RREO", 2023, 6, "RREO-Anexo 01", "", "DOTAÇÃO ATUALIZADA (e)", "TotalDespesas", "Total", 4000.0),
        ("RREO", 2023, 6, "RREO-Anexo 01", "", "DESPESAS PAGAS ATÉ O BIMESTRE (j)", "TotalDespesas", "Total", 3000.0)])
    con.execute("INSERT INTO siconfi_entregas VALUES (2023, 'Relatório Resumido de Execução Orçamentária', 6, 'B', "
                "'HO', '2024-01-30', 'P', 'RREO')")
    con.execute("INSERT INTO msc_meses VALUES ('2023-12', 'entregue', 10, '2024-01-31', '')")
    con.execute("INSERT INTO coletas VALUES ('msc', 'classe 6 +0', '2023-12', 'https://exemplo.gov.br/msc?mes=12', "
                "1, 200, '', 1, 0.1, 10, ?, '2026-11-20T10:00:00')", ("e" * 64,))
    con.commit()
    con.close()


def test_telas_nao_mostram_mes_nem_exercicio_anterior_ao_escopo(tmp_path):
    from test_telas import PANORAMA, _banco

    from onisciente.telas import gerar
    (tmp_path / "banco").mkdir()
    caminho = _banco(tmp_path / "banco" / "historico.db")
    _com_2023(caminho)
    # Mesmo antes do recorte, a Máquina do tempo e as contas começam no escopo.
    antes = tmp_path / "antes"
    gerar(antes, banco=caminho, panoramas={"2026-02": PANORAMA}, hoje=date(2026, 11, 27), entradas={})
    tela = _dados_das_telas(antes)["tempo#d-tela"]
    assert min(a["ano"] for a in tela["anos"]) == 2024, [a["ano"] for a in tela["anos"]]
    for p in tela.get("projecao") or []:
        assert "2023" not in p.get("regua", ""), p
    contas = _dados_das_telas(antes)["contas#d-tela"]
    assert contas.get("primeiro") == 2024
    achados = {k: _periodos_antigos(v, k) for k, v in _dados_das_telas(antes).items()}
    assert not {k: v for k, v in achados.items() if v}, achados    # nem as competências nem as entregas de 2023
    # Com o banco recortado, nenhuma tela mostra mês ou exercício anterior ao escopo.
    assert recorte.recortar(caminho)["total"] >= 4
    depois = tmp_path / "depois"
    gerar(depois, banco=caminho, panoramas={"2026-02": PANORAMA}, hoje=date(2026, 11, 27), entradas={})
    achados = {k: _periodos_antigos(v, k) for k, v in _dados_das_telas(depois).items()}
    achados = {k: v for k, v in achados.items() if v}
    assert not achados, achados


def test_maquina_do_tempo_usa_os_exercicios_fechados_do_escopo():
    """A média de três exercícios fechados passa a ser a média dos fechados do escopo, até três."""
    assert tempo.anos_da_media(2026, 3) == [2024, 2025]
    assert tempo.anos_da_media(2025, 3) == [2024]
    assert tempo.anos_da_media(2024, 3) == []
    assert tempo.anos_da_media(2028, 3) == [2025, 2026, 2027]
    assert "2024 e 2025" in tempo.regua_do_escopo([2024, 2025])
    assert escopo.exercicios_fechados(date(2026, 11, 28)) == [2024, 2025]


def test_alertas_dos_tribunais_so_no_escopo_e_o_retrato_da_lista_continua_cruzado():
    from onisciente.conferencias import federais
    con = sqlite3.connect(":memory:")
    con.executescript(historico.ESQUEMA)
    con.execute("CREATE TABLE IF NOT EXISTS cnpj_socios (cnpj TEXT, nome TEXT, qualificacao TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS cnpj_empresas (cnpj TEXT, razao TEXT)")
    for chave, data in (("A", "2023-05-04"), ("B", "2025-05-04")):
        con.execute("INSERT INTO decisoes_controle (tribunal, chave, numero, ano, data, tipo, titulo, sumario, url, "
                    "processo, sobre_goiania) VALUES ('TCU', ?, 1, ?, ?, 'Acórdão', 'Contas julgadas irregulares', "
                    "'Débito imputado ao gestor de Goiânia', '', '', 1)", (chave, int(data[:4]), data))
    for proc, data in (("1/18", "2018-11-20"), ("2/25", "2025-03-10")):
        con.execute("INSERT INTO contas_irregulares_tcm (lista, municipio, entidade, responsavel, processo, exercicio, "
                    "transito, url, data_julgamento, tipo_lista) VALUES ('contas', 'GOIANIA', 'Prefeitura', "
                    "'FULANO DE TAL', ?, '2017', '', '', ?, 'debito')", (proc, data))
    con.execute("INSERT INTO cnpj_socios VALUES ('12345678000199', 'FULANO DE TAL', 'Sócio')")
    con.execute("INSERT INTO cnpj_empresas VALUES ('12345678000199', 'EMPRESA LTDA')")
    out = federais.ConferenciasFederais()
    federais._decisoes(con, date(2026, 10, 31), None, out)
    federais._contas_irregulares(con, date(2026, 10, 31), out)
    meses = {(a.tipo, a.mes) for a in out.alertas}
    assert all(m >= COMECO for _, m in meses), meses
    assert ("decisao_controle", "2025-05") in meses and ("contas_irregulares_tcm", "2025-03") in meses
    socio = [a for a in out.alertas if a.tipo == "socio_com_contas_irregulares"]
    assert socio and "1/18" in socio[0].descricao                # o retrato vigente continua no cruzamento


def test_proposta_de_requisitos_do_recorte_tem_trava_que_existe():
    itens = yaml.safe_load((RAIZ / "config" / "requisitos_propostas" / "r-recorte.yml").read_text(encoding="utf-8"))
    assert {i["id"] for i in itens} >= {62, 119, 120, 121, 122}
    for i in itens:
        assert i["situacao"] in ("cumprido", "parcial", "ausente") and i["evidencia"].strip(), i["id"]
        if i["situacao"] != "cumprido":
            assert i["falta"].strip(), i["id"]
        assert "2019" not in i.get("requisito_proposto", ""), i["id"]
        arquivo, _, funcao = i["trava"].partition("::")
        assert f"def {funcao}(" in (RAIZ / arquivo).read_text(encoding="utf-8"), i["id"]
