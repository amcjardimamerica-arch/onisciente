"""Travas da equivalência entre a fonte antiga do portal e a fonte nova da STN (lacuna L4, bloco 2 do pedido
"Seguir a ordem toda" de 03/12/2026). A ponte só vale com o histórico do próprio Município a sustentando, e o
código sem ponte continua sem origem, fonte e dotação (a trava antiga segue valendo)."""
import sqlite3
from datetime import date

from onisciente import equivalencia_fontes as E
from onisciente.conferencias import execucao as X
from onisciente.nucleo.estacoes import Estacao


def _banco(linhas):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE despesa_eventos (tipo TEXT, fonte TEXT, historico TEXT, valor REAL, url TEXT, sha256 TEXT)")
    con.executemany("INSERT INTO despesa_eventos VALUES (?, ?, ?, ?, ?, ?)", linhas)
    return con


def _hist(nova):
    return f"PAGAMENTO DE SERVICOS FONTE / CO STN: {nova} 0000"


def test_ponte_so_com_consenso_do_historico_do_municipio():
    linhas = [("empenho", "107", _hist("1600"), 10.0, "u107", "s107")] * 9
    linhas += [("empenho", "107", _hist("1605"), 10.0, "x", "x")]                 # 9 de 10 = 90%: vale
    linhas += [("empenho", "108", _hist("1600"), 1.0, "", "")] * 5
    linhas += [("empenho", "108", _hist("1601"), 1.0, "", "")] * 5                  # meio a meio: fica de fora
    linhas += [("empenho", "207", _hist("1600"), 1.0, "", "")]                      # 2xx nunca vai para 1xxx
    linhas += [("empenho", "100", "SEM CODIGO NOVO", 500.0, "", "")]
    aceitas, disputa = E.do_historico(_banco(linhas))
    assert set(aceitas) == {"107"} and aceitas["107"].nova == "1600" and aceitas["107"].mencoes == 9
    assert aceitas["107"].discordantes == {"1605": 1} and aceitas["107"].exemplo_url == "u107"
    assert disputa == {"108": {"1600": 5, "1601": 5}}
    cob = E.cobertura(_banco(linhas), aceitas)
    assert cob["fracao"] == round(100 / 611, 4) and cob["codigos_sem_ponte"][0] == {"fonte": "100", "empenhado": 500.0}


def test_tabela_oficial_vale_sobre_a_do_historico(tmp_path):
    y = tmp_path / "eq.yml"
    y.write_text("codigos:\n  '107': '1605'\n  '100': '1500'\n", encoding="utf-8")
    con = _banco([("empenho", "107", _hist("1600"), 1.0, "", "")])
    t = E.tabela(con, y)
    assert (t["107"].nova, t["107"].origem) == ("1605", "oficial") and t["100"].nova == "1500"
    assert E.oficial(tmp_path / "nao_existe.yml") == {}


def test_empenho_de_fonte_antiga_com_ponte_acende_origem_fonte_e_dotacao():
    ctx = X.ContextoTrilha(receitas={(2025, "600")}, dotacoes={(2025, "10")}, dotacoes_fonte={(2025, "10", "600")},
                           equivalencia={"107": "1600"})
    def evs(fonte):
        return [X.EventoDespesa(t, "20251", date(2025, 6, 2), "SMS", "HOSPITAL", "11222333000181", 1000.0,
                                "33903900", fonte, "10", "302") for t in ("empenho", "pagamento")]
    assert {Estacao.ORIGEM, Estacao.FONTE, Estacao.DOTACAO} <= X.percursos(evs("107"), ctx)[0].acesas()
    # Código sem ponte segue apagado: a equivalência nunca é palpite.
    assert not X.percursos(evs("100"), ctx)[0].acesas() & {Estacao.ORIGEM, Estacao.FONTE, Estacao.DOTACAO}
    assert X.fonte_nova("1600") == "1600" and X.fonte_nova("107", ctx.equivalencia) == "1600"
    assert X.fonte_nova("100", ctx.equivalencia) == ""


def test_tabela_oficial_do_tcm_go_tem_origem_e_nunca_escolhe_entre_fontes():
    """A tabela do TCM-GO (lida no Chrome do usuário em 06/12/2026) guarda o endereço e o SHA-256 do arquivo; o
    Grupo do código antigo passa inteiro para a fonte nova; e nenhuma especificação com mais de uma fonte da STN
    possível entra como ponte, porque a escolha dependeria do detalhamento que o portal não publica."""
    import yaml
    bruto = yaml.safe_load(E.OFICIAL.read_text(encoding="utf-8"))
    assert bruto["fonte"].startswith("https://www.tcmgo.tc.br/") and len(bruto["sha256"]) == 64
    ambiguas = set(bruto.get("sem_ponte_unica") or {})
    for antiga, nova in (bruto.get("codigos") or {}).items():
        antiga, nova = str(antiga), str(nova)
        assert len(antiga) == 3 and len(nova) == 4 and antiga[0] == nova[0]
        assert antiga[1:] not in ambiguas
    # Os códigos de maior valor sem detalhamento continuam sem ponte.
    assert not {"100", "101", "103", "190"} & set(map(str, bruto["codigos"]))
