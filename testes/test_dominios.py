"""As secretarias pela trilha (Frente D2): domínios ativos, execução, integridade, plano e parecer.

Travas dos requisitos 83, 105, 106, 108, 130, 132, 138, 164 (ativação dos domínios) e 166.

Os testes do banco histórico usam os números de Goiânia (RREO de 2025 e 2026 e a matriz de saldos
contábeis); os do segundo Município usam um banco de fixture montado aqui mesmo, com o esquema do
banco histórico e números inventados, para provar que o parecer sai só da configuração.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from onisciente import RAIZ
from onisciente.config import carregar_alvo, carregar_dominio
from onisciente.nucleo import Selo
from onisciente.rio import parecer_dominio as P
from onisciente.rio import secretarias as S

BANCO = RAIZ / "dados" / "onisciente" / "historico.db"
real = pytest.mark.skipif(not BANCO.exists(), reason="banco histórico ausente")
HOJE = date(2026, 11, 27)
SEIS = ["assistencia", "saude", "educacao", "infraestrutura", "comurg", "administracao"]


def _ultimo_bimestre_no_banco(ate: date) -> tuple[int, int]:
    """O último bimestre do RREO entregue no banco que terminou até ``ate``, lido direto das tabelas.

    03/12/2026: as travas da execução e do parecer por secretaria fixavam o 4º bimestre de 2026, que era o
    último do banco quando foram escritas. A agenda mensal de 03/12/2026 (commit 67bc0a5) coletou o RREO do 5º
    bimestre (entregue no SICONFI em 30/11/2026; 2358 itens, sha256 055afc41...), que termina em 31/10/2026,
    antes de HOJE. O último bimestre passa a vir do banco, pela situação do período e pelos itens presentes.
    """
    from onisciente import partes
    con = partes.conectar_leitura(BANCO)
    try:
        linha = con.execute(
            "select p.exercicio, p.periodo from siconfi_periodos p where p.demonstrativo = 'RREO' and "
            "p.situacao = 'entregue' and p.termina <= ? and exists (select 1 from siconfi_itens i where "
            "i.demonstrativo = 'RREO' and i.exercicio = p.exercicio and i.periodo = p.periodo) "
            "order by p.exercicio desc, p.periodo desc limit 1", (ate.isoformat(),)).fetchone()
    finally:
        con.close()
    assert linha, "nenhum RREO entregue no banco até a data"
    return int(linha[0]), int(linha[1])


# --- Domínios ativos e recortes (108, 164) -----------------------------------------------------------

def test_seis_secretarias_ativas_com_recorte_valido():
    alvo = carregar_alvo()
    assert [d.id for d in alvo.ativos()] == SEIS
    for d in alvo.ativos():
        assert d.ativo and d.recortes, d.id
        assert not d.problemas(), (d.id, d.problemas())
        assert d.funcao in d.funcoes
        q = d.qualidade
        assert q.get("plano") and q.get("norma_do_plano"), d.id


def test_recortes_por_funcao_e_subfuncao():
    alvo = carregar_alvo()
    d = {x.id: x for x in alvo.ativos()}
    assert d["saude"].contem("10") and d["saude"].contem("10", "301") and not d["saude"].contem("12")
    assert d["infraestrutura"].contem("26", "782") and d["infraestrutura"].contem("15", "451")
    assert not d["infraestrutura"].contem("15", "452")
    assert d["comurg"].contem("15", "452") and d["comurg"].contem("17", "512")
    assert not d["comurg"].contem("17", "511") and not d["comurg"].contem("15", "451")


def test_recortes_das_pastas_nao_se_sobrepoem():
    alvo = carregar_alvo()
    amostra = [("10", "301"), ("12", "361"), ("08", "244"), ("04", "122"), ("26", "782"), ("15", "451"),
               ("15", "452"), ("17", "512")]
    for f, s in amostra:
        donos = [d.id for d in alvo.ativos() if d.contem(f, s)]
        assert len(donos) == 1, (f, s, donos)


def test_recorte_invalido_e_apontado(tmp_path):
    arq = tmp_path / "x.toml"
    arq.write_text('id = "x"\nnome = "X"\nativo = true\nfuncao = "10"\nrecorte = ["10.30", "12"]\n',
                   encoding="utf-8")
    assert any("10.30" in p for p in carregar_dominio(arq).problemas())
    arq.write_text('id = "x"\nnome = "X"\nativo = true\nfuncao = "10"\nrecorte = ["12"]\n', encoding="utf-8")
    assert any("função principal 10" in p for p in carregar_dominio(arq).problemas())


# --- Execução por secretaria nas duas vias (105) e margens (22) -------------------------------------

@real
@pytest.mark.parametrize("exercicio,bimestre", [(2025, 3), (2025, 6), (2026, 4)])
def test_execucao_por_secretaria_rreo_igual_a_matriz(exercicio, bimestre):
    con = S.abrir(BANCO)
    try:
        for d in carregar_alvo().ativos():
            ex = S.execucao(con, d, exercicio, bimestre)
            for k in ("autorizado", "empenhado", "liquidado"):
                c = ex.valores[k].certificacao
                assert c.selo is Selo.VERDE and len(c.vias) == 2, (d.id, k, c)
            assert ex.valores["pago"].selo is Selo.AZUL
            assert 0 < ex.v("pago") <= ex.v("liquidado") <= ex.v("empenhado") <= ex.v("autorizado"), d.id
            assert ex.por_fonte and abs(sum(f["pago"] for f in ex.por_fonte) - ex.v("pago")) < 1.0
    finally:
        con.close()


@real
def test_saude_2025_nos_numeros_do_rreo():
    con = S.abrir(BANCO)
    try:
        d = carregar_alvo().dominios["saude"]
        ex = S.execucao(con, d, 2025, 6)
        assert round(ex.v("autorizado")) == 2_379_999_598
        assert round(ex.v("empenhado")) == 2_123_805_780
        assert round(ex.v("liquidado")) == 2_111_242_840
        assert round(ex.v("pago")) == 2_089_005_643
        m = ex.margens
        assert round(m.previsto_nao_empenhado) == 2_379_999_598 - 2_123_805_780
        assert m.pago_sem_vinculo is None   # sem o item a item, a quarta margem não é zero: não se mede
    finally:
        con.close()


@real
def test_execucao_por_secretaria_no_ultimo_bimestre():
    con = S.abrir(BANCO)
    try:
        lista = S.execucao_por_secretaria(con, carregar_alvo().ativos(), HOJE)
        assert [e.dominio.id for e in lista] == SEIS
        # 03/12/2026: era {(2026, 4)}; o último bimestre agora vem do banco (ver _ultimo_bimestre_no_banco).
        assert {(e.exercicio, e.bimestre) for e in lista} == {_ultimo_bimestre_no_banco(HOJE)}
    finally:
        con.close()


def test_margens_sem_vinculo_medido_ficam_sem_medida():
    from onisciente.rio import Margens
    m = Margens(100, 80, 60, 50, None)
    assert m.pago_sem_vinculo is None and m.como_dict()["pago_sem_vinculo"] is None
    assert Margens(100, 80, 60, 50, 20).pago_sem_vinculo == 30


# --- Integridade por secretaria (83) ---------------------------------------------------------------

@real
def test_integridade_por_secretaria():
    con = S.abrir(BANCO)
    try:
        for d in carregar_alvo().ativos():
            ind = S.integridade_da_secretaria(con, d, 2026, 4, HOJE)
            assert ind.coerencia == 1.0, d.id
            assert ind.tempestividade is not None and 0 <= ind.tempestividade <= 1
            assert ind.cobertura is None and ind.vinculo is None and ind.prestacao is None
            assert "item a item" in ind.motivos["cobertura"] and "no prazo" in ind.motivos["tempestividade"]
            assert not ind.completo
    finally:
        con.close()


def test_trilha_da_secretaria_com_eventos_item_a_item():
    from onisciente.conferencias.execucao import EventoDespesa, ContextoTrilha, percursos
    alvo = carregar_alvo()
    ev = [EventoDespesa("empenho", "1", date(2025, 3, 1), "SAUDE", "A", "11222333000181", 100.0, "339039",
                        "1500", "10", "302"),
          EventoDespesa("pagamento", "1", date(2025, 3, 20), "SAUDE", "A", "11222333000181", 100.0, "339039",
                        "1500", "10", "302"),
          EventoDespesa("pagamento", "2", date(2025, 3, 20), "EDUCACAO", "B", "44555666000102", 50.0, "339039",
                        "1500", "12", "361")]
    ctx = ContextoTrilha()
    ctx.contratos["11222333000181"] = [object()]
    cob, vin = S.trilha_da_secretaria(percursos(ev, ctx), ev, alvo.dominios["saude"])
    assert cob == 0.0 and vin == 1.0
    assert S.trilha_da_secretaria(percursos(ev, ctx), ev, alvo.dominios["comurg"]) == (None, None)


# --- Qualidade do plano (106) ---------------------------------------------------------------------

@real
def test_qualidade_do_plano_por_secretaria():
    con = S.abrir(BANCO)
    try:
        q = S.qualidade_do_plano(con, carregar_alvo().dominios["saude"], HOJE)
        assert q.exercicio == 2025 and q.plano == "Plano Municipal de Saúde"
        assert q.aderencia == round(1 - abs(2_379_999_598.12 - 2_063_256_000) / 2_063_256_000, 4)
        assert q.execucao == round(2_111_242_839.69 / 2_379_999_598.12, 4)
        assert 0 < q.nota <= 100
        assert q.valor_indicador is None and "ainda não roda" in q.motivo_indicador
    finally:
        con.close()


def test_ideb_da_rede_municipal_entra_no_plano_de_educacao():
    """Requisito 106: o IDEB da rede municipal, lido da planilha do INEP pelo Chrome da titular (06/12/2026), é o
    indicador de resultado do Plano Municipal de Educação, com a série como o INEP publica; o que ainda não é
    coletado (vagas em creche) segue dito como falta, e a saúde, sem captura, continua sem valor."""
    alvo = carregar_alvo()
    q = alvo.dominios["educacao"].qualidade
    lido = S.indicador_da_captura(q, 2025)
    assert lido["serie"]["anos_iniciais"] == {"2019": "5.9", "2021": "5.9", "2023": "6.5", "2025": "6.6"}
    assert lido["serie"]["anos_finais"]["2025"] == "5.4"
    assert (lido["valor"], lido["ano"]) == (6.6, 2025)
    assert S.indicador_da_captura(q, 2024)["ano"] == 2023          # o último ano divulgado até o exercício
    assert "vagas em creche" in S.motivo_do_indicador(q, lido)
    saude = alvo.dominios["saude"].qualidade
    vazio = S.indicador_da_captura(saude, 2025)
    assert vazio["valor"] is None and "ainda não roda" in S.motivo_do_indicador(saude, vazio)


# --- As contas uma a uma (132) e o rio da pasta (130) ---------------------------------------------

@real
def test_contas_uma_a_uma_nove_maiores_com_quatro_estacoes():
    con = S.abrir(BANCO)
    try:
        d = carregar_alvo().dominios["saude"]
        c = S.contas_uma_a_uma(con, d, 2025, 12)
        saidas = c["matriz"]
        assert len(saidas) == 9
        pagos = [x["estacoes"]["pagamento"] for x in saidas]
        assert pagos == sorted(pagos, reverse=True)
        for x in saidas:
            assert set(x["estacoes"]) == {"empenho", "liquidacao", "ordem_pagamento", "pagamento"}
            assert x["estacoes"]["ordem_pagamento"] is None       # a matriz não traz a ordem
            assert x["estacoes"]["pagamento"] <= x["estacoes"]["liquidacao"] + 0.01
            assert [m["mes"] for m in x["cronologia"]] == sorted(m["mes"] for m in x["cronologia"])
        # 28/11/2026, a despesa do portal chegou na coleta 07e130c: a asserção antiga (item_a_item vazio e
        # "portal" em falta) descrevia o banco sem a execução do portal. Agora as nove saídas item a item
        # são conferidas contra despesa_eventos lida direto, sem passar pelo código das contas. Nada aqui
        # depende de quantos meses chegaram (14 dos 25 na coleta 07e130c): a conta refeita usa os mesmos
        # eventos, e o caso "sem portal" fica no banco montado de test_contas_sem_o_portal_dizem_o_que_falta.
        item = c["item_a_item"]
        assert c["falta"] == ""
        esperado = _item_a_item_pelo_banco(con, d, 2025, 12)
        assert 1 <= len(item) == min(9, len(esperado))
        assert [x["saida"] for x in item] == [x["saida"] for x in esperado[:len(item)]]
        for x, y in zip(item, esperado):
            assert x["origem"] == "portal da transparência, item a item"
            assert set(x["estacoes"]) == {"empenho", "liquidacao", "ordem_pagamento", "pagamento"}
            for estacao in ("empenho", "liquidacao", "pagamento"):
                assert abs(x["estacoes"][estacao] - y[estacao]) < 0.01, (x["saida"], estacao)
            datas = [m["data"] for m in x["cronologia"]]
            assert datas == sorted(datas) and all(dt.startswith("2025-") for dt in datas)
            for estacao in ("empenho", "liquidacao", "pagamento"):     # a cronologia soma as estações
                soma = sum(m["valor"] for m in x["cronologia"] if m["estacao"] == estacao)
                assert abs(soma - x["estacoes"][estacao]) < 0.01
            assert len(x["documento"].replace(".", "").replace("-", "")) != 11     # nunca o CPF inteiro
        pagos = [x["estacoes"]["pagamento"] for x in item]
        assert pagos == sorted(pagos, reverse=True) and pagos[0] > 0
    finally:
        con.close()


def _item_a_item_pelo_banco(con, d, exercicio: int, ate_mes: int) -> list[dict]:
    """As saídas da pasta refeitas de despesa_eventos com SQL e soma simples, pelo credor (o CPF mascarado
    com o nome, porque os seis dígitos do meio não separam duas pessoas)."""
    import unicodedata
    soma: dict[str, dict] = {}
    for doc, credor, tipo, valor, data, funcao, sub in con.execute(
            "select documento, credor, tipo, valor, data, funcao, subfuncao from despesa_eventos "
            "where substr(data, 1, 4) = ? and cast(substr(data, 6, 2) as integer) <= ? and funcao != ''",
            (str(exercicio), ate_mes)):
        if not d.contem(funcao.zfill(2), sub.zfill(3) if sub else None):
            continue
        nome = unicodedata.normalize("NFKD", credor or "").encode("ascii", "ignore").decode()
        chave = f"{doc}|{' '.join(nome.split()).upper()}" if "*" in (doc or "") else (doc or credor)
        linha = soma.setdefault(chave, {"saida": credor, "empenho": 0.0, "liquidacao": 0.0, "pagamento": 0.0})
        if tipo in ("empenho", "liquidacao", "pagamento"):
            linha[tipo] += float(valor or 0.0)
    return sorted(soma.values(), key=lambda r: (-r["pagamento"], -r["liquidacao"], -r["empenho"]))


def test_contas_sem_o_portal_dizem_o_que_falta(tmp_path):
    """O caso que a trava real descrevia antes de 28/11/2026, num banco montado sem despesa_eventos."""
    from onisciente.historico import Banco
    b = Banco(tmp_path / "sem_portal.db")
    try:
        c = S.contas_uma_a_uma(b.con, carregar_alvo().dominios["saude"], 2025, 12)
        assert c["item_a_item"] == [] and "portal" in c["falta"]
    finally:
        b.con.close()


@real
def test_rio_da_secretaria_e_o_realizado_por_fonte():
    con = S.abrir(BANCO)
    try:
        ex = S.execucao(con, carregar_alvo().dominios["educacao"], 2025, 6)
        rio = S.rio_da_secretaria(ex)
        assert abs(rio.total() - ex.v("pago")) < 1.0
        assert all("pago" in a.origem for a in rio.afluentes)
        assert any(a.vinculado for a in rio.afluentes)
    finally:
        con.close()


# --- O parecer de cada secretaria (138, 130) --------------------------------------------------------

@real
def test_parecer_por_secretaria_no_banco(tmp_path):
    resumo = P.gerar_todos(ate=HOJE, saida=tmp_path, hoje=HOJE)
    assert [r["dominio"] for r in resumo] == SEIS
    # 03/12/2026: era "2026-08" (o 4º bimestre); a competência é o fim do último bimestre do RREO no banco,
    # que agora é o 5º (2026-10), coletado pela agenda mensal de 03/12/2026 (ver _ultimo_bimestre_no_banco).
    exercicio, bimestre = _ultimo_bimestre_no_banco(HOJE)
    competencia = f"{exercicio}-{2 * bimestre:02d}"
    for r in resumo:
        assert r["situacao"] == "gerado" and r["competencia"] == competencia
        html = Path(r["html"]).read_text(encoding="utf-8")
        assert "A execução da pasta" in html and "As nove maiores saídas" in html
        assert "Pago no exercício" in html and "Previsto no mês" not in html
        assert P.AVISO_DA_SECAO_4 not in html
        assert "Receita realizada pela soma das espécies" in html   # o Município inteiro vem junto (130)  # decisão do usuário de 28/11/2026: sem a metáfora do rio
        assert (tmp_path / f"panorama_{r['dominio']}_{competencia}.json").exists()
    saude = Path(resumo[1]["html"]).read_text(encoding="utf-8")
    assert "Aplicação mínima em saúde" in saude and "Plano Municipal de Saúde" in saude


def test_inserir_execucao_sem_o_aviso_vai_antes_da_secao_5():
    assert P.inserir_execucao("<h2>4.</h2><h2>5. Preço</h2>", "<b>x</b>") == "<h2>4.</h2><b>x</b>\n<h2>5. Preço</h2>"


# --- O segundo Município só pela configuração (166) -----------------------------------------------

RECORTES = {   # (função, subfunção, nome no RREO): empenhado por mês
    ("10", None, "Saúde"): 1_000.0, ("12", None, "Educação"): 900.0, ("08", None, "Assistência Social"): 100.0,
    ("04", None, "Administração"): 500.0, ("26", None, "Transporte"): 300.0,
    ("15", "451", "Infra-Estrutura Urbana"): 50.0, ("15", "452", "Serviços Urbanos"): 200.0,
    ("17", "512", "Saneamento Básico Urbano"): 20.0,
}


def banco_de_fixture(caminho: Path, *, divergir_administracao: bool = True) -> Path:
    """Um Município inventado: 2025 inteiro na matriz e no RREO (1º e 6º bimestres), entregues no prazo."""
    from onisciente.historico import Banco
    b = Banco(caminho)
    con = b.con
    for m in range(1, 13):
        mes = f"2025-{m:02d}"
        con.execute("insert into msc_meses values (?, 'entregue', 1, ?, '')", (mes, mes))
        con.execute("insert into siconfi_entregas values (2025, 'MSC Agregada', ?, 'M', 'HO', ?, 'P', 'MSC')",
                    (m, f"2025-{m:02d}-20" if m < 12 else "2026-01-20"))
        for (f, s, _n), v in RECORTES.items():
            sub = s or "122"
            for conta, valor in (("622130400", 0.9 * v), ("622130100", 0.1 * v)):
                con.execute("insert into msc_itens values (?, ?, '10131', 2025, '1500', ?, ?, null, '33903900', "
                            "null, null, 'C', ?)", (mes, conta, f, sub, valor))
            if m == 1:
                con.execute("insert into msc_itens values (?, '622110000', '10131', 2025, '1600', ?, ?, null, "
                            "'33903900', null, null, 'C', ?)", (mes, f, sub, 2 * v))
    for per, termina, prazo, meses in ((1, "2025-02-28", "2025-03-30", 2), (6, "2025-12-31", "2026-01-30", 12)):
        con.execute("insert into siconfi_periodos values ('RREO', 2025, ?, ?, ?, ?, 'entregue', 10, 1, '')",
                    (per, f"{per}º bimestre", termina, prazo))
        con.execute("insert into siconfi_entregas values (2025, 'Relatório Resumido de Execução Orçamentária', "
                    "?, 'B', 'HO', ?, 'P', 'RREO')", (per, prazo[:8] + "15"))
        for (f, s, nome), v in RECORTES.items():
            emp = v * meses
            liq = 0.9 * v * meses
            if divergir_administracao and nome == "Administração" and per == 6:
                liq += 1_000.0
            aut = 2 * v + emp
            for coluna, valor in (("DOTAÇÃO INICIAL", 2 * v + 12 * v), ("DOTAÇÃO ATUALIZADA (a)", aut),
                                  ("DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)", emp),
                                  ("DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)", liq)):
                con.execute("insert into siconfi_itens values ('RREO', 2025, ?, 'RREO-Anexo 02', "
                            "'Total das Despesas Exceto Intra-Orçamentárias', ?, '', ?, ?)",
                            (per, coluna, nome, valor))
    con.commit()
    con.close()
    return caminho


@pytest.fixture(scope="module")
def fixture_anapolis(tmp_path_factory):
    return banco_de_fixture(tmp_path_factory.mktemp("anapolis") / "historico.db")


def test_segundo_municipio_so_pela_configuracao(fixture_anapolis, tmp_path):
    alvo = carregar_alvo(RAIZ / "alvos" / "anapolis.toml")
    assert alvo.ibge == 5201108 and alvo.faixa_camara == "III" and alvo.municipio == "Anápolis"
    assert {d.id for d in alvo.ativos()} == set(SEIS)
    assert alvo.dominios["comurg"].nome == "Limpeza urbana"
    resumo = P.gerar_todos(alvo, banco=fixture_anapolis, ate=date(2026, 3, 1), saida=tmp_path,
                           hoje=date(2026, 3, 1))
    assert [r["situacao"] for r in resumo] == ["gerado"] * 6
    assert {r["competencia"] for r in resumo} == {"2025-12"}
    for r in resumo:
        html = Path(r["html"]).read_text(encoding="utf-8")
        assert "Prefeitura de Anápolis" in html and "Goiânia" not in html, r["dominio"]
        assert "A execução da pasta" in html


def test_segundo_municipio_numeros_e_divergencia(fixture_anapolis):
    alvo = carregar_alvo(RAIZ / "alvos" / "anapolis.toml")
    con = S.abrir(fixture_anapolis)
    try:
        saude = S.execucao(con, alvo.dominios["saude"], 2025, 6)
        assert saude.v("empenhado") == pytest.approx(12_000.0)
        assert saude.v("liquidado") == pytest.approx(10_800.0) and saude.v("pago") == pytest.approx(10_800.0)
        assert saude.v("autorizado") == pytest.approx(14_000.0)
        assert all(saude.valores[k].selo is Selo.VERDE for k in ("autorizado", "empenhado", "liquidado"))
        comurg = S.execucao(con, alvo.dominios["comurg"], 2025, 6)
        assert comurg.v("empenhado") == pytest.approx(12 * 220.0)
        adm = S.execucao(con, alvo.dominios["administracao"], 2025, 6)
        assert adm.valores["liquidado"].certificacao.divergencia
        ind = S.integridade_da_secretaria(con, alvo.dominios["administracao"], 2025, 6, date(2026, 3, 1))
        assert ind.coerencia == pytest.approx(5 / 6)
        assert ind.tempestividade == 1.0
        q = S.qualidade_do_plano(con, alvo.dominios["saude"], date(2026, 3, 1))
        assert q.aderencia == 1.0 and q.execucao == round(10_800 / 14_000, 4)
    finally:
        con.close()
    p = P.montar(alvo, alvo.dominios["administracao"], fixture_anapolis, date(2026, 3, 1))
    assert any(f.codigo.startswith("VIAS-ADMINISTRACAO-LIQUIDADO") for f in p.panorama.fichas)
    assert all("Indício, não acusação" in f.como_esta for f in p.panorama.fichas if f.codigo.startswith("VIAS-"))


def test_panorama_da_pasta_leva_execucao_e_banco(fixture_anapolis):
    """Pedido da Frente C: o panorama da pasta define execucao e banco, e o parecer não insere a seção
    da execução por fora (o gerador do parecer a põe uma vez só)."""
    alvo = carregar_alvo(RAIZ / "alvos" / "anapolis.toml")
    p = P.montar(alvo, alvo.dominios["saude"], fixture_anapolis, date(2026, 3, 1))
    assert p.panorama.execucao is p.execucao and p.panorama.banco == fixture_anapolis
    assert p.panorama.contas == p.contas and p.panorama.qualidade is p.qualidade
    html = p.html(hoje=date(2026, 3, 1))
    assert html.count("A execução da pasta") == 1 and P.AVISO_DA_SECAO_4 not in html


# --- A origem do dinheiro de Saúde e Educação na fonte do fundo federal (164) ------------------------

def test_entidade_do_municipio_no_fnde():
    """Só o próprio Município entra na origem da Educação: a Prefeitura e a secretaria municipal, nunca o conselho
    escolar (PDDE, que não passa pelo orçamento) nem a secretaria do Estado com sede na capital."""
    assert S.entidade_do_municipio("PREF MUN DE GOIANIA")
    assert S.entidade_do_municipio("SECRETARIA MUNICIPAL DE EDUCAÇÃO DE GOIÂNIA")
    assert not S.entidade_do_municipio("SECRETARIA DE ESTADO DA EDUCACAO")
    assert not S.entidade_do_municipio("CONSELHO ESCOLAR DA ESCOLA MUNICIPAL JARDIM CURITIBA")
    assert not S.entidade_do_municipio("CONS ESCOLAR DA ESC MUNICIPAL ANA DAS NEVES DE FREITAS")
    assert not S.entidade_do_municipio("CONSELO ESCOLAR OS PIONEIROS DA ESCOLA MUNICIPAL MARIA DA TE")


@real
def test_origem_fns_e_fnde_medida_na_integridade_de_saude_e_educacao():
    """Requisito 164 (fase 4): Saúde e Educação medem a origem do dinheiro nas linhas reais do FNS (repasses_fns) e do
    FNDE (liberacoes_fnde), ao lado do SIAFI e da matriz, e a origem entra na coerência da integridade da pasta.

    Banco de 09/12/2026, exercício de 2025 fechado: as 480 ordens do FNS ao Fundo Municipal de Saúde somam
    R$ 904.049.064,80 líquidos, e a matriz registra R$ 942.569.174,96 nas fontes 1600, 1601, 1604 e 1605; as 68
    liberações do FNDE à Prefeitura somam R$ 77.224.595,71, o mesmo centavo da matriz, mas o SIAFI não traz o FNDE de
    dezembro (R$ 72.616.751,18)."""
    alvo = carregar_alvo()
    con = S.abrir(BANCO)
    try:
        saude = S.origem_da_secretaria(con, alvo.dominios["saude"], 2025, 6)
        assert saude.fundo == "FNS" and saude.nome == "SUS fundo a fundo" and saude.linhas == 480
        vias = {v.fonte.split(",")[0]: v.valor for v in saude.certificacao.vias}
        assert vias["FNS"] == 904_049_064.80 and vias["Matriz de saldos contábeis (o que o Município registrou em SUS "
                                                       "fundo a fundo)"] == 942_569_174.96
        assert saude.certificacao.divergencia and saude.selo is Selo.AZUL and len(saude.bimestres) == 6
        assert saude.detalhe and all("Município" in d for d in saude.detalhe)

        edu = S.origem_da_secretaria(con, alvo.dominios["educacao"], 2025, 6)
        assert edu.fundo == "FNDE" and edu.linhas == 68
        valores = [v.valor for v in edu.certificacao.vias]
        assert valores == [77_224_595.71, 72_616_751.18, 77_224_595.71]
        assert edu.certificacao.divergencia
        assert edu.bimestres[0]["selo"] == Selo.VERDE.value           # jan e fev: FNDE, SIAFI e matriz iguais
        assert sum(b["selo"] == Selo.VERDE.value for b in edu.bimestres) == 4

        assert S.origem_da_secretaria(con, alvo.dominios["assistencia"], 2025, 6) is None   # sem origem_na_fonte
        assert S.origem_da_secretaria(con, alvo.dominios["administracao"], 2025, 6) is None

        # A origem entra na coerência: 18 valores do RREO e da matriz mais os 6 bimestres da origem.
        sem = S.integridade_da_secretaria(con, alvo.dominios["educacao"], 2025, 6, HOJE)
        com = S.integridade_da_secretaria(con, alvo.dominios["educacao"], 2025, 6, HOJE, origem=edu)
        assert sem.coerencia == 1.0 and com.coerencia == pytest.approx(22 / 24)
        assert "origem do dinheiro" in com.motivos["coerencia"] and "4 de 6 bimestres" in com.motivos["coerencia"]
        com_s = S.integridade_da_secretaria(con, alvo.dominios["saude"], 2025, 6, HOJE, origem=saude)
        assert com_s.coerencia == pytest.approx(18 / 24) and com_s.nota < sem.nota
    finally:
        con.close()


@real
def test_origem_vai_ao_parecer_da_pasta_com_ficha_de_indicio():
    alvo = carregar_alvo()
    con = S.abrir(BANCO)
    try:
        ex = S.execucao(con, alvo.dominios["saude"], 2025, 6)
        ex.origem = S.origem_da_secretaria(con, alvo.dominios["saude"], 2025, 6)
    finally:
        con.close()
    html = P.secao_execucao(ex, {}, None)
    assert "A origem do dinheiro da pasta: SUS fundo a fundo" in html and "480 linhas do FNS" in html
    assert ex.como_dict()["origem"]["fundo"] == "FNS"
    [ficha] = P._fichas_da_origem(ex, "2025-12")
    assert ficha.codigo == "ORIGEM-SAUDE-2025-12" and ficha.como_esta.startswith("Indício, não acusação.")


# --- Os indicadores de resultado dos planos coletados (106) ------------------------------------------

DADOS_IND = RAIZ / "testes" / "dados" / "indicadores"


def _coletas():
    from onisciente.coletores import indicadores as I
    return {c["id"]: c for c in I.coletas_do_alvo(carregar_alvo())}


def _zip_do_censo() -> bytes:
    """O zip no leiaute dos microdados do Censo Escolar (pasta dados/, CSV em latin-1 com ;), com o recorte de
    testes/dados/indicadores (leiaute real das colunas, escolas e números inventados)."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("microdados_censo_escolar_2024/leia-me/dicionario.txt", b"dicionario")
        z.writestr("microdados_censo_escolar_2024/dados/microdados_ed_basica_2024.csv",
                   (DADOS_IND / "microdados_ed_basica_2024_recorte.csv").read_bytes())
    return buf.getvalue()


def test_cada_pasta_com_indicador_tem_coleta_na_fonte_oficial():
    """Requisito 106: Saúde (APS), Assistência (PAIF no RMA), Comurg (SINISA) e Educação (creche no Censo Escolar)
    dizem no toml onde o motor indicadores lê, e cada coleta tem indicador, fonte e a coluna do valor."""
    c = _coletas()
    assert set(c) == {"aps_cobertura", "paif_rma", "creche_censo_escolar", "residuos_sinisa"}
    assert {c[k]["dominio"] for k in c} == {"saude", "assistencia", "educacao", "comurg"}
    for spec in c.values():
        assert spec["indicador"] and spec["fonte"] and spec["valor"] and spec["municipio"], spec["id"]
        assert spec.get("enderecos") or spec.get("paginas"), spec["id"]
        assert spec.get("captura", "").startswith("dados/onisciente/capturas/"), spec["id"]
    assert c["creche_censo_escolar"]["cobre"] == carregar_alvo().dominios["educacao"].qualidade["pendente"]
    assert "download.inep.gov.br/dados_abertos/microdados_censo_escolar_{ano}.zip" in \
        c["creche_censo_escolar"]["enderecos"][0]


def test_creche_do_censo_escolar_soma_so_a_rede_municipal_de_goiania():
    from onisciente.coletores import indicadores as I
    spec = _coletas()["creche_censo_escolar"]
    tipo, cab, linhas, nota = I.ler_tabela(_zip_do_censo(), spec, 5208707)
    assert tipo.startswith("zip (") and "microdados_ed_basica_2024.csv" in tipo and not nota
    assert len(linhas) == 5                                   # Aparecida de Goiânia fica fora
    guardadas = I.linhas_do_banco(spec, cab, linhas, 2024, "2026-12-09", "url", 2024)
    assert {g["coluna"] for g in guardadas} == {"CO_ENTIDADE", "NO_ENTIDADE", "TP_DEPENDENCIA",
                                                "TP_SITUACAO_FUNCIONAMENTO", "QT_MAT_INF_CRE"}
    # O texto fica como a fonte publicou (latin-1 lido, acento inteiro).
    assert any(g["valor"] == "CENTRO MUNICIPAL DE EDUCAÇÃO INFANTIL JARDIM AMÉRICA" for g in guardadas)
    # A leitura do sistema: só a rede municipal (TP_DEPENDENCIA 3), sem a escola privada nem a estadual.
    assert S.valores_por_ano(spec, guardadas) == {2024: ("2024", 225.0, 2)}


def test_paif_do_rma_soma_os_cras_no_ultimo_mes_do_ano():
    from onisciente.coletores import indicadores as I
    spec = _coletas()["paif_rma"]
    tipo, cab, linhas, _nota = I.ler_tabela((DADOS_IND / "rma_cras_2025_recorte.csv").read_bytes(), spec, 5208707)
    assert tipo == "csv" and len(linhas) == 5                 # o código de 6 dígitos do SUAS casa com Goiânia
    guardadas = I.linhas_do_banco(spec, cab, linhas, None, "2026-12-09", "url", 2024)
    assert {g["periodo"] for g in guardadas} == {"2025-11", "2025-12"}      # dezembro de 2023 fica fora do escopo
    assert {g["valor"] for g in guardadas if g["coluna"] == "a1"} >= {"1.210", "975"}
    assert S.valores_por_ano(spec, guardadas) == {2025: ("2025-12", 2185.0, 2)}


def test_rma_sem_coluna_do_cras_soma_cada_linha_e_nao_so_a_ultima():
    """A planilha do RMA de 2024 e 2025 lida em 17/12/2026 não trouxe coluna que case com o CRAS: com a chave do
    Município sozinha, os CRAS de um mês viravam uma célula e a soma ficava com o último (28 famílias em 2025)."""
    from onisciente.coletores import indicadores as I
    spec = _coletas()["paif_rma"]
    csv = ("ibge;mes_referencia;mes;a1;a2\n520870;01-12-2025;12;1.210;3\n520870;01-12-2025;12;975;1\n"
           "520870;01-12-2025;12;28;0\n").encode()
    tipo, cab, linhas, _nota = I.ler_tabela(csv, spec, 5208707)
    assert tipo == "csv" and len(linhas) == 3
    guardadas = I.linhas_do_banco(spec, cab, linhas, None, "2026-12-17", "url", 2024)
    assert len({g["chave"] for g in guardadas}) == 3
    assert S.valores_por_ano(spec, guardadas) == {2025: ("2025-12", 2213.0, 3)}


def test_cobertura_da_aps_em_json_e_residuos_do_sinisa_em_planilha(tmp_path):
    import io
    from openpyxl import Workbook
    from onisciente.coletores import indicadores as I
    c = _coletas()
    aps = c["aps_cobertura"]
    tipo, cab, linhas, _ = I.ler_tabela((DADOS_IND / "aps_cobertura_recorte.json").read_bytes(), aps, 5208707)
    assert tipo == "json" and len(linhas) == 3
    g = I.linhas_do_banco(aps, cab, linhas, None, "2026-12-09", "url", 2024)
    assert S.valores_por_ano(aps, g) == {2024: ("2024-12", 71.52, 1), 2025: ("2025-12", 74.05, 1)}

    livro = Workbook()
    aba = livro.active
    aba.append(["SINISA 2025 - Resíduos sólidos - indicadores (ano de referência 2024)"])
    aba.append([])
    aba.append(["Código do IBGE", "Município", "UF", "Ano de referência",
                "Despesa per capita com manejo de RSU em relação à população urbana (R$/hab)"])
    aba.append([5208707, "Goiânia", "GO", 2024, 210.37])
    aba.append([5201405, "Aparecida de Goiânia", "GO", 2024, 150.0])
    buf = io.BytesIO()
    livro.save(buf)
    res = c["residuos_sinisa"]
    tipo, cab, linhas, _ = I.ler_tabela(buf.getvalue(), res, 5208707)
    assert tipo == "xlsx" and len(linhas) == 1
    g = I.linhas_do_banco(res, cab, linhas, 2025, "2026-12-09", "url", 2024)
    assert S.valores_por_ano(res, g) == {2024: ("2024", 210.37, 1)}       # o ano de referência, não o da página
    assert I.formato(b"<!DOCTYPE html><html>") == "html"
    assert I.ler_tabela(b"<html><body>app</body></html>", res, 5208707)[3] == "a resposta é uma página, não a tabela"
    pagina = ('<a href="/cidades/arquivos/SINISA_2025_Residuos_Solidos_Indicadores.xlsx">RSU</a>'
              '<a href="/cidades/arquivos/SINISA_2025_Agua.xlsx">Água</a>')
    assert I.links_da_pagina(pagina, "https://www.gov.br/cidades/x", res["links"]) == [
        "https://www.gov.br/cidades/arquivos/SINISA_2025_Residuos_Solidos_Indicadores.xlsx"]


class _CtxFalso:
    """O contexto do motor sem rede: cada endereço devolve o recorte de testes/dados/indicadores ou HTTP 404."""

    def __init__(self, banco, hoje, respostas):
        self.banco, self.hoje, self.respostas, self.lidas = banco, hoje, respostas, []

    def ler(self, motor, alvo, url, **kw):
        from onisciente.coletores.base import Leitura, Original
        self.lidas.append(url)
        if url in self.respostas:
            return Leitura(True, url, self.respostas[url], original=Original(url=url, coletado_em="2026-12-09",
                                                                              sha256="abc", fonte=alvo), http=200)
        return Leitura(False, url, erro="HTTP 404", http=404)


def test_motor_indicadores_grava_e_a_qualidade_le_so_o_que_se_leu_ate_a_data(tmp_path):
    """O motor da agenda mensal guarda as linhas e os arquivos; a qualidade do plano lê só o que se leu até a data do
    parecer (o de 27/11/2026, antes da primeira coleta, continua dizendo que a coleta ainda não roda)."""
    from onisciente.coletores import indicadores as I
    from onisciente.historico import Banco
    alvo = carregar_alvo()
    url = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2024.zip"
    pagina_rma = _coletas()["paif_rma"]["paginas"][0]
    rma = "https://redesuas.mds.gov.br/censosuas/2025/RMA-novo/RMA_CRAS_2025.csv"
    banco = Banco(tmp_path / "h.db")
    ctx = _CtxFalso(banco, date(2026, 12, 9), {
        url: _zip_do_censo(), pagina_rma: f'<a href="{rma}">RMA CRAS 2025</a>'.encode(),
        rma: (DADOS_IND / "rma_cras_2025_recorte.csv").read_bytes()})
    resumo = I.motor(ctx, alvo)
    assert resumo["creche_censo_escolar"] == {"arquivos": 1, "linhas": 5, "falhas": 2}     # 2025 e 2026: 404
    assert resumo["paif_rma"]["linhas"] == 5 and rma in ctx.lidas
    assert resumo["aps_cobertura"]["linhas"] == 0                     # as páginas não listam arquivo
    con = banco.con
    assert con.execute("select ok, linhas, formato from indicadores_arquivos where url = ?", (url,)).fetchone()[:2] \
        == (1, 5)
    nota = con.execute("select nota from indicadores_arquivos where indicador = 'creche_censo_escolar' and ano = 2025"
                       ).fetchone()[0]
    assert nota == "HTTP 404"
    banco.con.commit()

    edu = alvo.dominios["educacao"].qualidade
    spec = _coletas()["creche_censo_escolar"]
    lido = S.indicador_coletado(con, spec, 2025, date(2026, 12, 10), raiz=tmp_path)
    assert (lido["valor"], lido["ano"], lido["serie"]) == (225.0, 2024,
                                                           {"matrículas em creche na rede municipal": {"2024": "225"}})
    antes = S.indicador_coletado(con, spec, 2025, date(2026, 11, 27), raiz=tmp_path)
    assert antes["valor"] is None and not antes["tentada"] and "ainda não roda" in antes["motivo"]
    paif = S.indicador_coletado(con, _coletas()["paif_rma"], 2025, date(2026, 12, 10), raiz=tmp_path)
    assert (paif["valor"], paif["periodo"]) == (2185.0, "2025-12")
    aps = S.indicador_coletado(con, _coletas()["aps_cobertura"], 2025, date(2026, 12, 10), raiz=tmp_path)
    assert aps["valor"] is None and aps["tentada"] and "não veio na coleta" in aps["motivo"]
    assert edu["pendente"] == "vagas em creche"
    banco.fechar()


def test_captura_do_chrome_entra_pelo_mesmo_formato_de_linha(tmp_path):
    import json
    spec = {**_coletas()["aps_cobertura"], "captura": "capturas/aps_goiania_*.json"}
    (tmp_path / "capturas").mkdir()
    (tmp_path / "capturas" / "aps_goiania_2026-12-12.json").write_text(json.dumps({
        "fonte": "relatórios públicos da APS", "lida_em": "2026-12-12", "lida_por": "Chrome da titular",
        "linhas": [{"periodo": "202512", "chave": "520870", "pcCoberturaAps": "74,05"}]}), encoding="utf-8")
    con = S.abrir(BANCO) if BANCO.exists() else None
    import sqlite3
    con = con or sqlite3.connect(":memory:")
    try:
        assert S.indicador_coletado(con, spec, 2025, date(2026, 12, 12), raiz=tmp_path)["valor"] == 74.05
        assert S.indicador_coletado(con, spec, 2025, date(2026, 12, 11), raiz=tmp_path)["valor"] is None
    finally:
        con.close()


def test_agenda_mensal_liga_o_motor_dos_indicadores():
    """O motor indicadores roda na agenda mensal (onisciente-agenda-mensal.yml), que instala o openpyxl."""
    from onisciente import agenda, historico, recorte
    assert "indicadores" in historico.MOTORES
    grupos = [g for g in agenda.RODADAS["mensal"].grupos if "indicadores" in g.motores]
    assert grupos and grupos[0].modo == "janela"
    assert agenda.RODADAS["mensal"].fluxo == "onisciente-agenda-mensal.yml"
    fluxo = (RAIZ / ".github" / "workflows" / "onisciente-agenda-mensal.yml").read_text(encoding="utf-8")
    assert "openpyxl" in fluxo and "python -m onisciente.agenda mensal" in fluxo
    assert {"indicadores_linhas", "indicadores_arquivos"} <= recorte.classificadas()


def test_releitura_do_indicador_troca_o_periodo_e_guarda_a_versao_do_parecer_antigo(tmp_path):
    """Cada leitura é uma versão do período: a releitura que tirou uma escola não soma a célula velha, e o parecer
    de antes dela continua com o valor que se lia na sua data (achados da revisão do PR 21)."""
    import sqlite3
    from onisciente.coletores import indicadores as I
    con = sqlite3.connect(":memory:")
    con.executescript(I.ESQUEMA)
    spec = {"id": "teste", "indicador": "matrículas", "fonte": "Censo", "valor": "QT", "agregar": "soma"}
    linhas = [("2024", "A", "100", "2026-12-01"), ("2024", "B", "200", "2026-12-01"), ("2024", "A", "110", "2027-01-05")]
    for per, chave, v, lida in linhas:
        con.execute("insert into indicadores_linhas values (?, 2024, ?, ?, 'QT', ?, ?, 'u')", ("teste", per, chave, v, lida))
    assert S.indicador_coletado(con, spec, 2025, date(2026, 12, 31), raiz=tmp_path)["valor"] == 300.0
    assert S.indicador_coletado(con, spec, 2025, date(2027, 1, 10), raiz=tmp_path)["valor"] == 110.0
    con.close()


def test_banco_com_a_chave_antiga_dos_indicadores_e_refeito_com_as_mesmas_linhas(tmp_path):
    """O banco criado antes da versão por leitura (chave sem lida_em) ganha a chave nova ao abrir, sem perder linha
    (revisão do PR 22)."""
    import shutil, sqlite3
    from onisciente.historico import Banco
    origem = Banco(tmp_path / "h.db")
    origem.fechar()
    con = sqlite3.connect(tmp_path / "h.db")
    con.execute("DROP TABLE indicadores_linhas")
    con.execute("CREATE TABLE indicadores_linhas (indicador TEXT, ano INTEGER, periodo TEXT, chave TEXT, coluna TEXT, "
                "valor TEXT, lida_em TEXT, origem TEXT, PRIMARY KEY (indicador, periodo, chave, coluna))")
    con.execute("INSERT INTO indicadores_linhas VALUES ('t', 2024, '2024', 'A', 'QT', '100', '2026-12-01', 'u')")
    con.commit(); con.close()
    b = Banco.abrir(tmp_path / "h.db")
    sql = b.con.execute("select sql from sqlite_master where name = 'indicadores_linhas'").fetchone()[0]
    assert "coluna, lida_em)" in sql
    assert b.con.execute("select valor, lida_em from indicadores_linhas").fetchall() == [("100", "2026-12-01")]
    b.con.execute("INSERT INTO indicadores_linhas VALUES ('t', 2024, '2024', 'A', 'QT', '110', '2027-01-05', 'u')")
    assert b.con.execute("select count(*) from indicadores_linhas").fetchone()[0] == 2
    b.fechar()
