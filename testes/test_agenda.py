"""Agenda própria: os fluxos do GitHub com relógio, a coleta incremental, a falha do parecer
como falha do sistema, a série desde o começo do escopo (2024-01), o Diário Oficial, a tempestividade e o SQLite."""

import inspect
import json
import re
import sqlite3
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import yaml

from onisciente import RAIZ, agenda, historico, partes, tempo
from onisciente.coletores import base

FLUXOS = RAIZ / ".github" / "workflows"
BANCO_REAL = RAIZ / "dados" / "onisciente" / "historico.db"
CADENCIA = {"diaria": "diario", "precos": "semanal", "mensal": "mensal", "leis": "semanal",
            "serie": "mensal", "parecer": "semanal", "filas": "diario"}
# Comandos do Onisciente que nunca podem ter o erro engolido num fluxo.
COMANDOS = re.compile(r"python\s+-m\s+onisciente(\.agenda\b|\s+(parecer|historico|coletar|diagnostico)\b)")
ENGOLE = re.compile(r"\|\|\s*(true|echo|:|exit\s+0)\b")


def _fluxo(nome: str) -> dict:
    d = yaml.safe_load((FLUXOS / nome).read_text(encoding="utf-8"))
    d["on"] = d.pop(True, d.get("on"))          # o PyYAML lê a chave "on" como verdadeiro
    return d


def _passos(d: dict) -> list[dict]:
    return [p for job in d["jobs"].values() for p in job["steps"]]


def _cadencia(cron: str) -> str:
    _, _, dia, mes, semana = cron.split()
    if dia == "*" and semana == "*":
        return "diario"
    if dia == "*" and mes == "*":
        return "semanal"
    if semana == "*" and mes == "*" and dia != "*":
        return "mensal"
    return "outra"


# --- Os fluxos ---------------------------------------------------------------------------

def test_cada_rodada_tem_fluxo_com_relogio_proprio():
    for nome, rodada in agenda.RODADAS.items():
        assert rodada.fluxo == f"onisciente-agenda-{nome}.yml", nome
        d = _fluxo(rodada.fluxo)
        crons = [c["cron"] for c in d["on"]["schedule"]]
        assert crons, nome
        assert CADENCIA[nome] in {_cadencia(c) for c in crons}, (nome, crons)
        assert "workflow_dispatch" in d["on"]
        comandos = [p.get("run", "") for p in _passos(d)]
        assert any(re.search(rf"python -m onisciente\.agenda {nome}\b", c) for c in comandos), nome


def test_agenda_cobre_os_motores_e_as_fontes_pedidas():
    motores = {nome: {m for g in r.grupos for m in g.motores} for nome, r in agenda.RODADAS.items()}
    assert {"pncp", "pncp_detalhe", "sileg", "querido_diario"} <= motores["diaria"]       # 151, 140
    assert {"siops", "siope", "tesouro", "msc", "siconfi"} <= motores["mensal"]            # 143, 144
    assert "normas" in motores["leis"]                                                    # 94
    precos = agenda.RODADAS["precos"].grupos
    assert any("pncp_detalhe" in g.motores and "precos" in g.reabrir for g in precos)    # 152
    assert {"pncp", "sileg", "siconfi"} <= motores["serie"]                               # 119
    todos = set().union(*motores.values())
    assert todos <= set(historico.MOTORES)
    # Funciona sozinho: nenhum motor fica sem relógio.
    assert set(historico.MOTORES) <= todos, set(historico.MOTORES) - todos
    for r in agenda.RODADAS.values():
        for g in r.grupos:
            assert g.modo in ("janela", "continuar")
            # PNCP e detalhe continuam de onde pararam; os demais somam só a janela.
            assert (g.modo == "continuar") == bool(set(g.motores) & {"pncp", "pncp_detalhe"}), g


def test_fluxos_que_gravam_o_banco_nao_se_atropelam():
    nomes = [r.fluxo for r in agenda.RODADAS.values()] + ["onisciente-historico.yml"]
    for nome in nomes:
        c = _fluxo(nome)["concurrency"]
        assert c == {"group": "onisciente-banco", "cancel-in-progress": False}, nome


def test_coleta_agendada_publica_banco_e_relatorios_e_e_incremental():
    for nome, rodada in agenda.RODADAS.items():
        d = _fluxo(rodada.fluxo)
        passos = _passos(d)
        publicar = [p for p in passos if "git commit" in p.get("run", "")]
        assert len(publicar) == 1, nome
        assert "cancelled()" in publicar[0].get("if", ""), nome     # publica também depois de falha
        assert "relatorios/onisciente" in publicar[0]["run"] and "docs/onisciente" in publicar[0]["run"]
        if nome != "parecer":
            assert "dados/onisciente/historico.db" in publicar[0]["run"], nome
        for p in passos:                       # a agenda nunca refaz o banco do zero
            assert "onisciente historico" not in p.get("run", ""), nome
    historico_yml = _fluxo("onisciente-historico.yml")
    assert set(historico_yml["on"]) == {"workflow_dispatch"}      # a reconstrução só roda à mão


def test_nenhum_fluxo_engole_o_erro_do_parecer_nem_da_coleta():
    vistos = 0
    for arq in sorted(FLUXOS.glob("*.yml")):
        d = _fluxo(arq.name)
        for p in _passos(d):
            run = p.get("run", "")
            if not COMANDOS.search(run):
                continue
            vistos += 1
            assert not p.get("continue-on-error"), (arq.name, p.get("name"))
            for linha in run.splitlines():
                if COMANDOS.search(linha):
                    assert not ENGOLE.search(linha), (arq.name, linha)
    assert vistos >= 8
    parecer = [arq.name for arq in FLUXOS.glob("*.yml")
               if re.search(r"onisciente(\.agenda)? parecer", arq.read_text(encoding="utf-8"))]
    assert parecer == ["onisciente-agenda-parecer.yml"]


# --- Coleta incremental com fontes falsas ---------------------------------------------------

class QDFalso:
    """Querido Diário que responde uma edição por mês, com o valor do sufixo dado."""

    def __init__(self, sufixo="a"):
        self.sufixo, self.lidas = sufixo, []

    def __call__(self, url, **_):
        self.lidas.append(url)
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if "queridodiario" in u.netloc:
            corpo = {"total_gazettes": 1, "gazettes": [
                {"date": q["published_since"], "edition": "1", "url": f"https://x/{self.sufixo}.pdf"}]}
            return base.Leitura(True, url, json.dumps(corpo).encode(), http=200)
        return base.Leitura(False, url, erro="HTTP 404", http=404)


def _sem_pausa():
    return dict(dormir=lambda s: None, pausa=0)


def test_janela_soma_ao_banco_sem_refazer_o_que_ficou_fora(tmp_path):
    caminho = tmp_path / "historico.db"
    historico.rodar("2025-01", "2025-03", motores=("querido_diario",), caminho=caminho, hoje=date(2026, 1, 1),
                    ler_url=QDFalso("velho"), **_sem_pausa()).fechar()
    novo = QDFalso("novo")
    grupo = agenda.Grupo(("querido_diario",), janela=2)
    r = agenda.coletar_grupo(grupo, ("2025-03", "2025-04"), caminho=caminho, hoje=date(2026, 1, 1),
                             ler_url=novo, **_sem_pausa())
    assert r["quebrados"] == {}
    pedidos = {parse_qs(urlparse(u).query)["published_since"][0][:7] for u in novo.lidas}
    assert pedidos == {"2025-03", "2025-04"}                    # só a janela foi lida de novo
    banco = historico.Banco.abrir(caminho)
    urls = dict(banco.consultar("SELECT mes, url FROM diario_oficial WHERE fonte = 'querido_diario'"))
    meses = banco.consultar("SELECT mes, COUNT(*) FROM diario_oficial_mes GROUP BY mes ORDER BY mes")
    [(n_coletas,)] = banco.consultar("SELECT COUNT(*) FROM coletas WHERE motor = 'qd' AND mes = '2025-03'")
    assert agenda.intervalo_do_banco(banco) == ("2025-01", "2025-04")
    banco.con.close()
    assert urls == {"2025-01": "https://x/velho.pdf", "2025-02": "https://x/velho.pdf",
                    "2025-03": "https://x/novo.pdf", "2025-04": "https://x/novo.pdf"}
    assert meses == [("2025-01", 1), ("2025-02", 1), ("2025-03", 1), ("2025-04", 1)]   # sem dobrar
    assert n_coletas == 2                                       # as chamadas da janela trocadas, não somadas


def test_fonte_fora_do_ar_na_janela_nao_apaga_o_que_o_banco_ja_tinha(tmp_path):
    caminho = tmp_path / "historico.db"
    historico.rodar("2025-01", "2025-02", motores=("querido_diario",), caminho=caminho, hoje=date(2026, 1, 1),
                    ler_url=QDFalso("velho"), **_sem_pausa()).fechar()

    def fora_do_ar(url, **_):
        return base.Leitura(False, url, erro="URLError: sem rota")
    agenda.coletar_grupo(agenda.Grupo(("querido_diario",), janela=2), ("2025-02", "2025-03"), caminho=caminho,
                         hoje=date(2026, 1, 1), ler_url=fora_do_ar, **_sem_pausa())
    banco = historico.Banco.abrir(caminho)
    meses = dict(banco.consultar("SELECT mes, erro FROM diario_oficial_mes"))
    urls = dict(banco.consultar("SELECT mes, url FROM diario_oficial"))
    falhas = banco.consultar("SELECT COUNT(*) FROM coletas WHERE motor = 'qd' AND mes = '2025-02' AND ok = 0")
    banco.con.close()
    assert meses["2025-02"] is None and urls["2025-02"] == "https://x/velho.pdf"   # o dado bom ficou
    assert "URLError" in meses["2025-03"]                       # mês sem dado antigo: a falha aparece
    assert falhas[0][0] > 0                                     # e a tentativa falha fica registrada


def _pncp_falso(lidas):
    def ler(url, **_):
        lidas.append(url)
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if "pncp" in u.netloc and "contratos" in u.path:
            mes = q["dataInicial"][:6]
            corpo = {"data": [{"numeroControlePNCP": f"K-{mes}", "objetoContrato": "Serviço",
                               "valorGlobal": 1, "dataPublicacaoPncp": f"{mes[:4]}-{mes[4:]}-10"}],
                     "totalPaginas": 1}
            return base.Leitura(True, url, json.dumps(corpo).encode(), http=200)
        if "pncp" in u.netloc:
            return base.Leitura(True, url, b"", http=204)
        return base.Leitura(False, url, erro="HTTP 404", http=404)
    return ler


def test_pncp_continua_e_le_so_os_meses_novos_e_os_reabertos(tmp_path, monkeypatch):
    from onisciente import config
    alvo = config.carregar_alvo()
    monkeypatch.setattr(config, "carregar_alvo", lambda *a, **k: alvo.__class__(
        **{**alvo.__dict__, "pncp_cnpjs": ("11111111000111",)}))
    caminho = tmp_path / "historico.db"
    historico.rodar("2025-01", "2025-03", motores=("pncp",), caminho=caminho, hoje=date(2025, 6, 1),
                    ler_url=_pncp_falso([]), **_sem_pausa()).fechar()
    lidas: list[str] = []
    grupo = agenda.Grupo(("pncp",), janela=2, modo="continuar", reabrir=("meses",))
    agenda.coletar_grupo(grupo, ("2025-03", "2025-04"), caminho=caminho, hoje=date(2025, 6, 1),
                         ler_url=_pncp_falso(lidas), **_sem_pausa())
    meses_lidos = {parse_qs(urlparse(u).query)["dataInicial"][0][:6] for u in lidas}
    assert meses_lidos == {"202503", "202504"}                  # janeiro e fevereiro ficaram como estavam
    banco = historico.Banco.abrir(caminho)
    contratos = {m for (m,) in banco.consultar("SELECT mes FROM contratos_pncp")}
    assert agenda.intervalo_do_banco(banco) == ("2025-01", "2025-04")
    banco.con.close()
    # O ano lido de uma vez na primeira rodada guardou o contrato de janeiro; ficou, sem ser relido.
    assert contratos == {"2025-01", "2025-03", "2025-04"}


def test_reabrir_meses_e_precos_so_tira_a_janela(tmp_path):
    banco = historico.Banco(tmp_path / "h.db")
    agenda._guardar_meta(banco, "pncp_janelas", [{"cnpj": "1", "meses": ["2026-01", "2026-10", "2026-11"],
                                                  "lida": True}, {"cnpj": "2", "meses": ["2026-11"], "lida": True}])
    agenda._guardar_meta(banco, "pncp_procura", ["2026-09", "2026-10", "2026-11"])
    agenda._guardar_meta(banco, "pncp_detalhe_lidos", [
        "cobrancas 1 2026-10", "cobrancas 1 2026-09", "itens 1 2026", "itens 1 2025", "itens 1 2026-10 inteiro",
        "itens 1 2026-03", "amparos 6 2026-11", "compra X", "preco 10 2026-2", "preco 10 2026-1",
        "preco 10 2025-2", "preco 10 2025-1"])
    r = agenda.reabrir_meses(banco, ["2026-10", "2026-11"])
    assert r == {"janelas_reabertas": 3, "detalhe_reaberto": 4}
    assert agenda._meta_json(banco, "pncp_janelas", None) == [{"cnpj": "1", "meses": ["2026-01"], "lida": True}]
    assert agenda._meta_json(banco, "pncp_procura", None) == ["2026-09"]
    assert agenda.reabrir_precos(banco, date(2026, 11, 27)) == 2
    assert sorted(agenda._meta_json(banco, "pncp_detalhe_lidos", None)) == [
        "cobrancas 1 2026-09", "compra X", "itens 1 2025", "itens 1 2026-03", "preco 10 2025-1", "preco 10 2025-2"]
    banco.con.close()


# Trava revista em 28/11/2026 pela decisão do usuário R-01 ("Quero somente dados de 2024, 2025 e 2026",
# config/decisoes_usuario.yml), que revogou a série desde 2019: a série vai para trás só até 2024-01. Antes esta
# trava era test_serie_estende_para_tras_ate_2019 (do banco em 2020-06 até 2019-01).
def test_serie_estende_para_tras_so_ate_o_comeco_do_escopo(tmp_path, monkeypatch):
    assert agenda.inicio_da_serie() == "2024-01"                # primeiro_exercicio do alvo (R-01)
    caminho = tmp_path / "historico.db"
    historico.rodar("2025-06", "2025-08", motores=("querido_diario",), caminho=caminho, hoje=date(2026, 1, 1),
                    ler_url=QDFalso(), **_sem_pausa()).fechar()
    assert agenda.proxima_janela_da_serie(caminho, "2024-01") == ("2024-06", "2025-05")
    monkeypatch.setitem(agenda.RODADAS, "serie", agenda.Rodada(
        "serie", "Série", "teste", 31, (agenda.Grupo(("querido_diario",), janela=12),)))
    for _ in range(2):
        agenda.coletar("serie", caminho=caminho, hoje=date(2026, 1, 1), ler_url=QDFalso(), **_sem_pausa())
    banco = historico.Banco.abrir(caminho)
    assert agenda.intervalo_do_banco(banco) == ("2024-01", "2025-08")
    [(n,)] = banco.consultar("SELECT COUNT(DISTINCT mes) FROM diario_oficial_mes")
    [(primeiro,)] = banco.consultar("SELECT MIN(mes) FROM diario_oficial_mes")
    banco.con.close()
    assert n == 20 and primeiro == "2024-01"                    # 2024-01 a 2025-08, sem buraco e nada antes
    assert agenda.coletar("serie", caminho=caminho, hoje=date(2026, 1, 1), ler_url=QDFalso(),
                          **_sem_pausa())["nota"].startswith("série completa")
    with pytest.raises(ValueError):                             # pedir antes do escopo é recusado
        agenda.coletar("serie", caminho=caminho, hoje=date(2026, 1, 1), inicio="2019-01", ler_url=QDFalso(),
                       **_sem_pausa())


def test_serie_estende_para_tras_ate_2019(tmp_path, monkeypatch):
    """Nome antigo, mantido só porque config/requisitos_onisciente.yml (#62, #119 e #122) aponta para ele até o
    coordenador aplicar config/requisitos_propostas/r-recorte.yml. Pela decisão do usuário de 28/11/2026 (R-01,
    "Quero somente dados de 2024, 2025 e 2026") a série não vai mais até 2019: confere o mesmo que
    test_serie_estende_para_tras_so_ate_o_comeco_do_escopo (para em 2024-01 e recusa pedir 2019)."""
    test_serie_estende_para_tras_so_ate_o_comeco_do_escopo(tmp_path, monkeypatch)


# --- Falha é falha do sistema --------------------------------------------------------------

def _destinos(tmp_path):
    return dict(estado=tmp_path / "agenda_estado.json", estado_coleta=tmp_path / "coleta.json",
                pagina_destino=tmp_path / "agenda.html")


def test_parecer_que_falha_sai_com_erro_e_deixa_registro_visivel(tmp_path, monkeypatch):
    import onisciente.__main__ as cli

    def quebra(argv=None):
        raise RuntimeError("verificação mensal ilegível")
    monkeypatch.setattr(cli, "main", quebra)
    d = _destinos(tmp_path)
    assert agenda.executar("parecer", **d) == 1
    estado = json.loads(d["estado"].read_text(encoding="utf-8"))["rodadas"]["parecer"]
    assert estado["ok"] is False and "verificação mensal ilegível" in estado["erro"]
    pagina = d["pagina_destino"].read_text(encoding="utf-8")
    assert "falhou" in pagina and "verificação mensal ilegível" in pagina and "—" not in pagina
    fichas = base.fontes_paradas(json.loads(d["estado_coleta"].read_text(encoding="utf-8")), date.today())
    assert [f.codigo for f in fichas] == ["SIS-COLETA-AGENDA-PARECER"]

    monkeypatch.setattr(cli, "main", lambda argv=None: 0)        # o parecer volta: a ficha sai
    assert agenda.executar("parecer", **d) == 0
    assert base.fontes_paradas(json.loads(d["estado_coleta"].read_text(encoding="utf-8")), date.today()) == []


def test_motor_quebrado_deixa_a_rodada_vermelha(tmp_path, monkeypatch):
    def quebra(ctx):
        raise ValueError("formato novo")
    monkeypatch.setattr(historico, "motor_sileg", quebra)
    monkeypatch.setitem(agenda.RODADAS, "diaria", agenda.Rodada(
        "diaria", "Diário", "teste", 1, (agenda.Grupo(("sileg",), janela=1),), fluxo="x.yml"))
    d = _destinos(tmp_path)
    assert agenda.executar("diaria", caminho=tmp_path / "h.db", hoje=date(2026, 11, 27), **d) == 1
    estado = json.loads(d["estado"].read_text(encoding="utf-8"))["rodadas"]["diaria"]
    assert "motor sileg quebrou" in estado["erro"]


# --- Diário Oficial: a via que responde e os dias de publicação ------------------------------

def test_querido_diario_troca_para_a_via_que_responde(tmp_path):
    lidas = []

    def ler(url, **_):
        lidas.append(url)
        if url.startswith(historico.QUERIDO_DIARIO_VIAS[0]):
            return base.Leitura(False, url, erro="URLError: [SSL: SSLV3_ALERT_HANDSHAKE_FAILURE]")
        return QDFalso()(url)
    banco = historico.rodar("2025-01", "2025-02", motores=("querido_diario",), caminho=tmp_path / "h.db",
                            hoje=date(2026, 1, 1), ler_url=ler, **_sem_pausa())
    meses = dict(banco.consultar("SELECT mes, edicoes FROM diario_oficial_mes"))
    via = dict(banco.consultar("SELECT chave, valor FROM meta"))["qd_via"]
    banco.fechar()
    assert meses == {"2025-01": 1, "2025-02": 1}
    assert via == historico.QUERIDO_DIARIO_VIAS[1]
    ruins = [i for i, u in enumerate(lidas) if u.startswith(historico.QUERIDO_DIARIO_VIAS[0])]
    boas = [i for i, u in enumerate(lidas) if u.startswith(historico.QUERIDO_DIARIO_VIAS[1])]
    assert ruins and max(ruins) < min(boas)                     # a via que caiu não é tentada de novo
    assert historico.QUERIDO_DIARIO_VIAS[0] == "https://queridodiario.ok.org.br/api/gazettes"


def test_releitura_do_querido_diario_fora_do_ar_nao_apaga_o_que_ja_foi_lido(tmp_path):
    """07/12/2026: a releitura (--somar) com o Querido Diário fora do ar apagou as 272 edições de 2024. O mês já
    lido fica como estava quando a fonte não responde; quando ela responde, o mês é trocado pelo novo."""
    caminho = tmp_path / "h.db"
    historico.rodar("2025-01", "2025-02", motores=("querido_diario",), caminho=caminho, hoje=date(2026, 1, 1),
                    ler_url=QDFalso(), **_sem_pausa()).fechar()

    def fora(url, **_):
        return base.Leitura(False, url, http=503, erro="HTTP 503")
    banco = historico.rodar("2025-01", "2025-02", motores=("querido_diario",), caminho=caminho,
                            hoje=date(2026, 1, 1), ler_url=fora, somar=True, **_sem_pausa())
    meses = dict(banco.consultar("SELECT mes, edicoes FROM diario_oficial_mes"))
    n = banco.consultar("SELECT count(*) FROM diario_oficial WHERE fonte = 'querido_diario'")[0][0]
    banco.fechar()
    assert meses == {"2025-01": 1, "2025-02": 1} and n == 2


def test_sileg_conta_os_dias_de_publicacao_no_coletor(tmp_path):
    ids = ["./do_20261103_000001.pdf", "./do_20261103_000002_suplemento.pdf", "./do_20261104_000003.pdf",
           "./do_20261110_000004.pdf"]

    def ler(url, **_):
        q = parse_qs(urlparse(url).query)
        docs = [{"id": i} for i in ids] if q.get("fl") else []
        n = len(ids) if "attr_content" not in q["q"][0] else 1
        return base.Leitura(True, url, json.dumps({"response": {"numFound": n, "docs": docs}}).encode(), http=200)
    banco = historico.rodar("2026-11", "2026-11", motores=("sileg",), caminho=tmp_path / "h.db",
                            hoje=date(2026, 11, 27), ler_url=ler, **_sem_pausa())
    dias = banco.consultar("SELECT data, edicoes FROM diario_oficial_dias ORDER BY data")
    assert dias == [("2026-11-03", 2), ("2026-11-04", 1), ("2026-11-10", 1)]
    assert tempo.dias_com_diario(banco, "2026-11") == 3
    pub = tempo.publicacao_do_mes(banco, "2026-11")
    assert pub["dias_uteis"] == 21 and pub["razao"] == round(3 / 21, 4)
    banco.fechar()


# --- Tempestividade: o prazo legal de cada documento ------------------------------------------

def test_prazo_legal_de_cada_documento():
    assert tempo.prazo_legal("RREO", 2025, 6)[0] == date(2026, 1, 30)
    assert tempo.prazo_legal("RGF", 2025, 3) == (date(2026, 1, 30), "Lei Complementar 101/2000, art. 55, § 2º")
    assert tempo.prazo_legal("DCA", 2025, 1)[0] == date(2026, 4, 30)
    assert tempo.prazo_legal("MSC", 2025, 12)[0] == date(2026, 1, 31)
    assert tempo.prazo_legal("MSC", 2026, 1)[0] == date(2026, 2, 28)
    assert tempo.prazo_legal("SIOPS", 2026, 1)[0] == date(2026, 3, 30)


def test_tempestividade_medida_no_banco_real(tmp_path):
    copia = tmp_path / "historico.db"
    # 28/11/2026, divisão do banco em partes: a cópia leva as partes (sem elas a abertura criaria partes vazias).
    partes.copiar_banco(BANCO_REAL, copia, rastreio=True)   # com o rastreio: sem ele a abertura sela tudo de novo
    banco = historico.Banco.abrir(copia)
    dia = date(2026, 11, 27)
    itens = {i["rotulo"]: i for i in tempo.tempestividade_dos_documentos(banco, dia)}
    # Trava revista em 03/12/2026: o banco andou. A agenda mensal de 03/12/2026 (commit 67bc0a5) coletou o
    # extrato do SICONFI com a entrega do RREO 2026, 5º bimestre, em 2026-11-30T18:35:18Z (o último dia do
    # prazo), e o próprio RREO (2358 itens, coleta de 2026-12-03T11:15:28 com sha256 055afc41...). Antes dela o
    # banco não tinha essa entrega, e o item saía "ainda no prazo"; agora a entrega está no extrato e sai
    # "no prazo". A trava continua a medir as duas regras: (1) com o banco como está, a situação de cada
    # entrega é a que a lei dá à data do extrato, lida aqui direto da tabela; (2) com o banco como estava no
    # dia da medida (as entregas posteriores ao dia escondidas só na leitura, sem mexer no banco), o período
    # vencido sem entrega e com o prazo ainda aberto sai "ainda no prazo".
    entregas_rreo = banco.consultar(
        "SELECT status, substr(data_status, 1, 10) FROM siconfi_entregas WHERE exercicio = 2026 AND periodo = 5 "
        "AND entregavel = 'Relatório Resumido de Execução Orçamentária'")

    class _BancoNoDia:
        """O banco como estava no dia: as entregas com data posterior ficam fora da leitura."""

        def consultar(self, sql, *args):
            linhas = banco.consultar(sql, *args)
            if "FROM siconfi_entregas" in sql:
                return [l for l in linhas if not tempo._data(l[4]) or tempo._data(l[4]) <= dia]
            if "FROM externos_periodos" in sql:
                return [l for l in linhas if not tempo._data(l[2]) or tempo._data(l[2]) <= dia]
            return linhas

    no_dia = {i["rotulo"]: i for i in tempo.tempestividade_dos_documentos(_BancoNoDia(), dia)}
    banco.con.close()
    assert itens["RREO 2025, 1º bimestre"]["situacao"] == "no prazo"
    rgf = itens["RGF 2025, 3º quadrimestre"]
    assert (rgf["situacao"], rgf["dias_de_atraso"], rgf["prazo"]) == ("atrasado", 1, "2026-01-30")
    assert itens["RREO 2024, 1º bimestre"]["situacao"] == "não medida"     # só a data da retificação
    assert itens["MSC 2024-01"]["situacao"] == "não medida"                # reenvio em lote
    assert itens["DCA 2024"]["situacao"] == "no prazo"
    # (1) RREO 2026, 5º bimestre: prazo de 30 dias após o bimestre (LRF, art. 52), contra a data do extrato.
    quinto = itens["RREO 2026, 5º bimestre"]
    assert quinto["prazo"] == "2026-11-30"
    assert entregas_rreo, "o extrato coletado em 03/12/2026 traz a entrega do 5º bimestre de 2026"
    entregue = max(d for _, d in entregas_rreo)
    if any(str(s or "").upper() == "RE" for s, _ in entregas_rreo):
        esperado = "não medida"
    else:
        esperado = "no prazo" if entregue <= quinto["prazo"] else "atrasado"
    assert (quinto["situacao"], quinto["entregue_em"]) == (esperado, entregue)
    # (2) No dia da medida a entrega ainda não existia: vencido o bimestre, sem entrega e no prazo.
    antes = no_dia["RREO 2026, 5º bimestre"]
    assert (antes["situacao"], antes["entregue_em"], antes["prazo"]) == ("ainda no prazo", None, "2026-11-30")
    assert no_dia["RREO 2025, 1º bimestre"]["situacao"] == "no prazo"   # o passado não muda com a leitura
    assert 0 < tempo.indice_de_tempestividade(list(itens.values())) < 1
    assert 0 < tempo.indice_de_tempestividade(list(no_dia.values())) < 1


# --- Arquitetura: o SQLite atende (requisito 156) -------------------------------------------

def test_banco_sem_limite_de_tamanho_pela_decisao_b01():
    """Decisão B-01 da titular (07/12/2026, 10:01Z): o banco tem o tamanho que os dados completos pedirem. Falha se a
    decisão sair do registro ou se um limite de tamanho do banco inteiro voltar a esta trava sem nova decisão."""
    import yaml
    registro = yaml.safe_load((RAIZ / "config" / "decisoes_usuario.yml").read_text(encoding="utf-8"))
    b01 = next(d for d in registro["decisoes"] if d["id"] == "B-01")
    assert "tamanho necessário" in b01["texto_do_usuario"]
    assert "sem perda" in b01["regra"] and "100 MiB" in b01["regra"]
    assert "500 MB" in b01["revoga"][0]["o_que"]
    assert "2026-12-07: o banco não tem limite de tamanho" in (RAIZ / "docs" / "onisciente" / "decisoes.md").read_text(encoding="utf-8")
    fonte = inspect.getsource(test_sqlite_atende_o_tamanho_e_a_consulta_de_referencia)
    assert "st_size" not in fonte and "1024 * 1024" not in fonte


def test_sqlite_atende_o_tamanho_e_a_consulta_de_referencia():
    """Decisão em docs/onisciente/decisoes.md: revê-la se a consulta de referência passar de 2 segundos.
    O limite de 500 MB do banco foi revogado pela titular em 07/12/2026 (config/decisoes_usuario.yml, B-01): o
    banco tem o tamanho que os dados completos pedirem."""
    # 28/11/2026, divisão do banco em partes (onisciente/partes.py): precos_referencia, sancoes, as séries e a
    # despesa saíram do historico.db para arquivos anexados; a consulta de referência passa pela conexão que
    # anexa as partes. Sem limite de tamanho do banco desde a decisão B-01 (07/12/2026).
    from onisciente import partes
    con = partes.conectar_leitura(BANCO_REAL)
    inicio = time.perf_counter()
    linhas = con.execute(
        "SELECT i.catalogo, substr(COALESCE(i.data_resultado, i.data_inclusao), 1, 7), COUNT(*), "
        "AVG(i.unitario_resultado), (SELECT AVG(p.preco) FROM precos_referencia p WHERE p.catalogo = i.catalogo) "
        "FROM pncp_itens i WHERE i.catalogo IS NOT NULL AND i.unitario_resultado IS NOT NULL GROUP BY 1, 2"
    ).fetchall()
    segundos = time.perf_counter() - inicio
    con.close()
    assert len(linhas) > 1000
    assert segundos < 2.0, segundos
    assert "requisito 156" in (RAIZ / "docs" / "onisciente" / "decisoes.md").read_text(encoding="utf-8")


# --- Requisito 122: o fogo de domingo compara com a série desde 2024-01 (09/12/2026) -------------------------

def test_comparacao_com_a_serie_usa_so_o_escopo_e_nao_soma_ano_incompleto():
    from onisciente import tempo
    serie = {"2023-10": 9_999.0, "2023-12": 1.0}                                 # antes do escopo: não entra
    serie.update({f"2024-{m:02d}": 100.0 for m in range(1, 13)})
    serie.update({f"2025-{m:02d}": 120.0 for m in range(1, 13) if m != 3})      # 2025-03 não entregue
    serie.update({"2026-01": 130.0, "2026-02": 130.0, "2026-03": 200.0})
    c = tempo.comparar_com_serie(serie, "2026-03", "2024-01")
    assert c["inicio"] == "2024-01" and c["meses"] == 26                         # 12 + 11 + 3, nada de 2023
    assert [(x["mes"], x["valor"]) for x in c["mesmo_mes"]] == [("2025-03", None), ("2024-03", 100.0)]
    assert c["mesmo_mes"][1]["variacao"] == pytest.approx(1.0)
    assert c["maior"] == ("2026-02", 130.0) and c["menor"] == ("2024-01", 100.0) and c["fora_da_faixa"] == "acima"
    assert c["posicao"] == 1 and c["acumulado"] == 460.0
    assert [(x["ano"], x["valor"]) for x in c["acumulados"]] == [("2025", None), ("2024", 300.0)]   # 2025 sem março
    assert tempo.comparar_com_serie(serie, "2023-10", "2024-01") is None


def _rotulo_mes(d) -> str:
    return ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")[d.month - 1] + f"/{d.year}"


@pytest.mark.skipif(not BANCO_REAL.exists(), reason="banco histórico ausente")
def test_parecer_de_domingo_compara_a_competencia_com_a_serie_desde_2024():
    """No banco real (matriz de saldos de 2024-01 a 2026-10): o parecer de outubro de 2026 traz o mês contra
    outubro de 2025 e de 2024, a média, a faixa e a posição na série de 34 meses e os acumulados de janeiro a
    outubro; o de novembro (matriz ainda no prazo) compara outubro e diz por quê."""
    from onisciente.conferencias import banco, serie
    from onisciente.fiscal import Leitor
    from onisciente.legal.mapa import carregar
    from onisciente.parecer import html
    mapa = carregar()
    lt = Leitor(BANCO_REAL)
    try:
        q = serie.comparar_com_a_serie(banco.Base(lt, date(2026, 10, 31), mapa))
        de_novembro = serie.comparar_com_a_serie(banco.Base(lt, date(2026, 11, 30), mapa))
        parte = serie.conferir(banco.Base(lt, date(2026, 10, 31), mapa))
    finally:
        lt.fechar()
    assert q.secao == 4 and q.titulo == "Fogo de domingo: out/2026 contra a série desde jan/2024"
    assert q.colunas[1:4] == ["out/2026", "out/2025", "out/2024"] and "Posição na série" in q.colunas
    assert not any("2023" in c for c in q.colunas)
    pago = next(x for x in q.linhas if x.rotulo == "Pago")
    celula = dict(zip(q.colunas[1:], pago.valores))                  # a primeira coluna é o rótulo da linha
    assert pago.valores[:3] == ["R$ 856.621.737,79", "R$ 743.470.321,34 (+15,2%)", "R$ 745.218.152,92 (+14,9%)"]
    assert celula["Posição na série"] == "4º de 34"
    assert celula["Acumulado jan a out/2026"] == "R$ 8.187.552.885,50"
    assert celula["Acumulado jan a out/2025"] == "R$ 6.931.723.319,26 (+18,1%)"
    assert pago.original and pago.original.sha256 and "me_referencia=10" in pago.original.url
    # O mês ainda no prazo: a comparação usa o último mês entregue e diz por quê. Decisão da titular de 22/12/2026,
    # 23h03 ("Qualquer ordem já está autorizado a entregar ela", em resposta à pergunta de atualizar esta trava):
    # a coleta mensal de 22/12 trouxe a matriz de nov/2026, e a trava passa a acompanhar o mês sozinha, conferindo
    # o primeiro mês depois do último entregue no banco. Revoga a conferência fixa em nov/2026.
    assert de_novembro.titulo.startswith("Fogo de domingo: ")
    lt = Leitor(BANCO_REAL)
    try:
        ate, entregue = date(2026, 11, 30), None
        for _ in range(24):
            r = serie.comparar_com_a_serie(banco.Base(lt, ate, mapa))
            if not r.titulo.startswith(f"Fogo de domingo: {_rotulo_mes(ate)} "):
                break
            entregue = ate
            ate = (ate.replace(day=1) + timedelta(days=62)).replace(day=1) - timedelta(days=1)
        else:
            pytest.fail("nenhum mês ainda no prazo nos próximos 24 meses")
    finally:
        lt.fechar()
    anterior = entregue or (ate.replace(day=1) - timedelta(days=1))
    assert r.titulo.startswith(f"Fogo de domingo: {_rotulo_mes(anterior)} "), r.titulo
    assert any(f"{_rotulo_mes(ate)} ainda não está no banco como entregue" in n for n in r.notas), r.notas
    # A Máquina do tempo continua sendo o primeiro quadro; o fogo de domingo vem logo depois, no parecer.
    assert [x.titulo[:17] for x in parte.quadros] == ["Máquina do tempo:", "Fogo de domingo: "]
    assert "Fogo de domingo: out/2026" in html._quadro(q) and "R$ 856.621.737,79" in html._quadro(q)


def test_o_painel_se_refaz_sozinho_em_toda_agenda_e_o_parecer_refaz_o_exercicio(tmp_path, monkeypatch):
    """Requisito 318 (verificação de 23/12/2026): o painel publicado não depende de geração à mão. Toda agenda de
    coleta refaz as telas com o banco da rodada antes de publicar, e a agenda do parecer refaz os pareceres de
    todo o exercício (um panorama antigo não fica com os dados de quando foi gerado) e depois as telas."""
    import yaml as _yaml
    import onisciente.__main__ as cli
    for w in ("diaria", "leis", "mensal", "precos", "serie"):
        fluxo = _yaml.safe_load((RAIZ / ".github" / "workflows" / f"onisciente-agenda-{w}.yml").read_text(encoding="utf-8"))
        passos = [s.get("run", "") for s in fluxo["jobs"]["agenda"]["steps"]]
        nomes = [s.get("name", "") for s in fluxo["jobs"]["agenda"]["steps"]]
        i = passos.index("python -m onisciente telas")
        assert i < nomes.index("Publicar banco, relatórios e páginas"), w
        assert "Atualizar o painel publicado" in nomes, w
    chamadas = []
    monkeypatch.setattr(cli, "main", lambda argv=None: chamadas.append(argv) or 0)
    assert agenda.executar("parecer", **_destinos(tmp_path)) == 0
    assert chamadas == [["parecer", "--todas"], ["telas"]]


def test_rodada_da_janela_leva_o_banco_principal_pedido(tmp_path, monkeypatch):
    """Revisão de 23/12/2026: a rodada em janela passa ao motor o banco principal que a agenda recebeu, e não o banco
    padrão do repositório; o motor das ordens lê a fila dele."""
    from onisciente import agenda, historico
    visto = {}

    def falso(desde, ate, **kw):
        visto.update(kw)
        raise RuntimeError("parar aqui")
    monkeypatch.setattr(historico, "rodar", falso)
    principal = tmp_path / "meu.db"
    try:
        agenda.coletar_grupo(agenda.Grupo(("execucao_goiania",), janela=2), ("2026-11", "2026-12"),
                             caminho=principal, hoje=date(2026, 12, 23))
    except RuntimeError:
        pass
    assert visto["banco_principal"] == principal


def test_fila_com_pendencia_dois_dias_sem_avanco_vira_ficha_e_aparece_na_agenda(tmp_path):
    """As ordens ficaram em 461 de 10/12 a 24/12/2026 com a rodada verde: o avanço de cada fila é registrado a
    cada rodada, e a fila com pendência que passa dois dias sem avançar vira ficha de falha do sistema."""
    from datetime import date as _date
    from onisciente import progresso
    estado = tmp_path / "coleta.json"
    estado.write_text(json.dumps({"fontes": {"x": {"ultimo_sucesso": "2026-12-20T00:00:00+00:00"}}}), encoding="utf-8")
    b = historico.Banco(tmp_path / "h.db")
    b.con.execute("create table if not exists cnpj_empresas (cnpj text primary key)")
    b.con.commit()
    b.con.close()
    medidas = iter([{"cadastro_cnpj": {"pendentes": 5, "feitos": 10}},
                    {"cadastro_cnpj": {"pendentes": 5, "feitos": 10}},
                    {"cadastro_cnpj": {"pendentes": 5, "feitos": 10}},
                    {"cadastro_cnpj": {"pendentes": 3, "feitos": 12}}])
    original = progresso.medir
    progresso.medir = lambda con: next(medidas)
    try:
        progresso.registrar(tmp_path / "h.db", _date(2026, 12, 20), caminho=estado)
        progresso.registrar(tmp_path / "h.db", _date(2026, 12, 21), caminho=estado)
        e = json.loads(estado.read_text(encoding="utf-8"))
        assert e["fontes"]["x"]["ultimo_sucesso"]          # o estado das fontes fica como estava
        assert progresso.paradas(e, _date(2026, 12, 21)) == []          # um dia só: ainda não acusa
        progresso.registrar(tmp_path / "h.db", _date(2026, 12, 22), caminho=estado)
        e = json.loads(estado.read_text(encoding="utf-8"))
        [p] = progresso.paradas(e, _date(2026, 12, 22))
        assert p["fila"] == "cadastro_cnpj" and p["dias"] == 2 and p["feitos"] == 10 and p["pendentes"] == 5
        [f] = progresso.fichas(e, _date(2026, 12, 22))
        assert f.codigo == "SIS-PROGRESSO-CADASTRO_CNPJ" and f.gravidade.value == "alta"
        assert "parada há 2 dias" in agenda.pagina({"rodadas": {}}, _date(2026, 12, 22), e)
        # o retrato do mesmo dia é trocado, e a fila que voltou a andar sai do alarme
        progresso.registrar(tmp_path / "h.db", _date(2026, 12, 22), caminho=estado)
        e = json.loads(estado.read_text(encoding="utf-8"))
        assert [x["dia"] for x in e["progresso"]["cadastro_cnpj"]] == ["2026-12-20", "2026-12-21", "2026-12-22"]
        assert progresso.paradas(e, _date(2026, 12, 22)) == [] and progresso.fichas(e, _date(2026, 12, 22)) == []
    finally:
        progresso.medir = original


def test_filas_das_ordens_e_do_cnpj_rodam_a_cada_quatro_horas_ate_acabar(tmp_path, monkeypatch):
    """24/12/2026, pedido do titular ("Faça as coletas até finalizar"): a rodada das filas liga só os popups das
    ordens e o cadastro de CNPJ, seis vezes por dia, e guarda amostras do popup sem ordem legível para conferir."""
    from types import SimpleNamespace
    from onisciente.coletores import goiania_transweb as G
    r = agenda.RODADAS["filas"]
    assert [g.motores for g in r.grupos] == [("ordens_goiania",), ("cnpj",)]
    assert all(g.modo == "janela" for g in r.grupos)
    crons = [c["cron"] for c in _fluxo(r.fluxo)["on"]["schedule"]]
    assert crons and len(crons[0].split()[1].split(",")) == 6
    monkeypatch.setenv("ONISCIENTE_AMOSTRAS", str(tmp_path / "amostras"))
    n = 0
    for i in range(5):
        n = G._guardar_amostra(f"2026E{i}", SimpleNamespace(primeira=b"<html>sem ordem</html>"), n)
    assert n == G.AMOSTRAS_POR_RODADA and len(list((tmp_path / "amostras").glob("*.html"))) == 3


def test_a_rodada_diaria_rele_a_despesa_no_tamanho_que_o_alvo_pede():
    """O pagamento chega no mês do empenho: a janela da agenda não pode ser menor que a releitura pedida no portal.

    Visto em 24/12/2026: com janela de 2 meses, os empenhos de janeiro a outubro ficaram com o pago de 03/12."""
    import tomllib
    portal = tomllib.loads((RAIZ / "alvos" / "portais" / "goiania.toml").read_text(encoding="utf-8"))

    def achar(x):
        if isinstance(x, dict):
            return ([x["releitura"]] if "releitura" in x else []) + [n for v in x.values() for n in achar(v)]
        return [n for v in x for n in achar(v)] if isinstance(x, list) else []
    pedida = max(achar(portal))
    [grupo] = [g for g in agenda.RODADAS["diaria"].grupos if g.motores == ("execucao_goiania",)]
    assert pedida == 12 and grupo.janela >= pedida
