"""Travas do motor da folha por servidor de Goiânia (lacunas L1 e L2 do relatório de 03/12/2026; pedido do
usuário "Seguir a ordem toda"). As planilhas de teste são respostas reais do portal de pessoal da Prefeitura
(sondagem g_folha6 de 03/12/2026): o jeton da Cultura em 10/2026 e a Educação (órgão 6) sem folha no mês."""
import hashlib
from datetime import date
from pathlib import Path

import pytest

from onisciente import historico, partes, xls_biff
from onisciente.coletores import base, folha_goiania as fg

DADOS = Path(__file__).parent / "dados" / "folha"
JETON = (DADOS / "cultura_jeton_2026_10.xls").read_bytes()
VAZIA = (DADOS / "sme_vazia_2026_10.xls").read_bytes()
PAGINA = (DADOS / "formulario.html").read_bytes()
HOJE = date(2026, 12, 3)


def test_leitor_xls_le_a_planilha_do_portal_sem_dependencia():
    folhas = xls_biff.ler(JETON)
    assert list(folhas) == ["servidores"]
    linhas = folhas["servidores"]
    assert linhas[0][:3] == ["Matrícula", "Nome", "Data de Admissão"] and len(linhas) == 27
    with pytest.raises(xls_biff.PlanilhaInvalida):
        xls_biff.ler(b"<html>nada</html>")


def test_planilha_cortada_com_assinatura_ole2_e_planilha_invalida():
    """Uma resposta cortada que ainda começa com a assinatura OLE2 não para o motor: vira PlanilhaInvalida, que o
    coletor anota como falha e refaz na próxima rodada. Cortada em qualquer ponto, nunca devolve só as primeiras
    linhas como se fosse a planilha inteira."""
    inteira = xls_biff.ler(JETON)
    assert inteira
    for corte in range(40, len(JETON), 97):
        try:
            lida = xls_biff.ler(JETON[:corte])
        except xls_biff.PlanilhaInvalida:
            continue
        assert lida == inteira, corte   # o corte só levou o enchimento do último setor: o dado veio inteiro


def test_planilha_vira_linhas_como_a_fonte_publica():
    linhas = fg.linhas_da_planilha(JETON)
    assert len(linhas) == 26 and {r["tipo_admissao"] for r in linhas} == {"JETON"}
    r = linhas[0]
    assert r["matricula"] == "39610" and r["nome"] == "ADRIANA ALVES FERREIRA GODINHO"
    assert (r["admissao"], r["proventos"], r["liquido"]) == ("2026-08-19", 4534.8, 4534.8)
    assert fg.linhas_da_planilha(VAZIA) == []                      # só o cabeçalho: órgão sem folha no mês
    with pytest.raises(fg.PlanilhaDaFolhaInvalida):
        fg.linhas_da_planilha(PAGINA)                              # a página de volta nunca é "sem folha"
    assert fg.valor("R$\xa05.306,26") == 5306.26 and fg.valor("") is None


def test_formulario_pede_todas_as_folhas_do_mes_pelo_botao_da_planilha():
    texto = PAGINA.decode()
    orgaos = fg.orgaos_do_formulario(texto)
    assert len(orgaos) == 48 and orgaos["7"] == "09 - SECRETARIA MUNICIPAL DE CULTURA" and "" not in orgaos
    f = fg.formulario("7", "2026-10", fg.view_state(texto))
    assert f["employeeSearchForm:reference"] == "10/2026" and f["employeeSearchForm:payrollTypeId"] == ""
    assert f["javax.faces.ViewState"] == "j_id1" and "employeeSearchForm:generateSummaryXLS" in f
    assert fg.meses_a_ler(["2023-12", "2024-01", "2026-12", "2026-11"], HOJE) == ["2026-12", "2026-11", "2024-01"]


def _rodar(tmp_path, respostas, banco=None, meses=("2026-10", "2026-12")):
    b = banco or historico.Banco(tmp_path / "historico.db")
    chamadas = []

    def ler(url, formulario=None, **_):
        chamadas.append(formulario)
        if formulario is None:
            return base.Leitura(True, url, PAGINA, http=200)
        corpo = respostas(formulario["employeeSearchForm:institutions"], formulario["employeeSearchForm:reference"])
        return base.Leitura(True, url, corpo, http=200)

    ctx = historico.Contexto(b, list(meses), HOJE, ler_url=ler, dormir=lambda s: None, pausa=0)
    return b, fg.motor(ctx), chamadas


def _so_cultura(orgao, ref):
    return JETON if (orgao, ref) == ("7", "10/2026") else VAZIA


def test_motor_le_cada_orgao_e_mes_e_guarda_a_prova(tmp_path):
    b, resumo, chamadas = _rodar(tmp_path, _so_cultura)
    assert resumo["lidas"] == 1 and resumo["vazias"] == 95 and resumo["falhas"] == 0 and resumo["linhas"] == 26
    con = b.con
    assert con.execute("SELECT count(*), sum(proventos) FROM folha_servidores").fetchone() == (
        26, pytest.approx(sum(r["proventos"] for r in fg.linhas_da_planilha(JETON))))
    sha, situacao = con.execute("SELECT sha256, situacao FROM folha_planilhas WHERE competencia = '2026-10' "
                                "AND orgao_id = '7'").fetchone()
    assert situacao == "lida" and sha == hashlib.sha256(JETON).hexdigest()
    assert con.execute("SELECT count(*) FROM coletas WHERE motor = 'folha_goiania' AND ok = 1").fetchone()[0] >= 96
    # A folha mora na parte comprimida, um arquivo por mês (o mês que não muda não é regravado).
    b.con.commit()
    assert partes.esquema_da_tabela(con, "folha_servidores") == "folha"
    assert [p.name for p in partes.comprimidos(tmp_path / "historico.db", "folha")] == [
        "folha_servidores_2026-10.jsonl.gz"]
    b.fechar()


def test_motor_continua_de_onde_parou_e_rele_so_os_meses_recentes(tmp_path):
    b, _, _ = _rodar(tmp_path, _so_cultura, meses=("2026-10",))
    _, _, chamadas = _rodar(tmp_path, _so_cultura, banco=b, meses=("2026-10", "2026-11"))
    pedidos = {(f["employeeSearchForm:institutions"], f["employeeSearchForm:reference"]) for f in chamadas if f}
    # 10/2026 já lida e fora dos dois meses recentes (12 e 11/2026): não é pedida de novo.
    assert not [p for p in pedidos if p[1] == "10/2026"] and len([p for p in pedidos if p[1] == "11/2026"]) == 48
    b.fechar()


def test_resposta_que_nao_e_planilha_e_falha_refeita_nunca_orgao_sem_folha(tmp_path):
    b, resumo, chamadas = _rodar(tmp_path, lambda o, r: PAGINA if o == "7" else VAZIA, meses=("2026-10",))
    assert resumo["falhas"] == 1
    assert b.con.execute("SELECT situacao FROM folha_planilhas WHERE orgao_id = '7'").fetchone()[0] == "falha_leitura"
    # A sessão é aberta de novo e o pedido repetido antes de marcar a falha.
    assert sum(1 for f in chamadas if f and f["employeeSearchForm:institutions"] == "7") == 2
    assert b.con.execute("SELECT count(*) FROM coletas WHERE motor = 'folha_goiania' AND ok = 0").fetchone()[0] >= 1
    b.fechar()
