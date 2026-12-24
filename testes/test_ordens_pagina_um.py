"""Requisito 331: o popup de pagamento é lido da página 1, mesmo quando o portal o abre no meio da lista (24/12/2026).

O portal guarda na sessão a linha em que a lista do popup parou. Na rodada das filas de 24/12/2026, depois dos
popups da folha (centenas de páginas), os seguintes abriam em "751 to 4 of 4 records", sem linha nenhuma, e 4.240
empenhos foram marcados como "sem ordem legível" por engano (amostras em relatorios/onisciente/amostras_popup). O
leitor volta à página 1 pelo link do número 1; as tentativas antigas, sem a marca de leitura da página 1, não contam.
"""

import json
import sqlite3
from datetime import date

from onisciente.coletores import goiania_transweb as G
from onisciente.coletores.base import Leitura

EMP = "20246301006030005"
_UM = ("WebPatterns_wt59_block_wtMainContent_RichWidgets_wt27_block_wtPageNavigator_ctl00_wtLink8",
       "WebPatterns_wt59$block$wtMainContent$RichWidgets_wt27$block$wtPageNavigator$ctl00$wtLink8")
_CAB = ["Liquidação", "Ordem de Pagamento", "Data OP", "Valor OP", "Valor Guia", "Valor Estorno", "Valor Pago",
        "Fonte", "Fonte Detalhada"]


def _linhas(n):
    return "".join(f"<tr><td>{i:04d}2024</td><td>{EMP}{i:04d}</td><td>10/03/2024</td><td>{100 + i},00</td>"
                   f"<td>0,00</td><td>0,00</td><td>{100 + i},00</td><td>100</td><td>15000000</td></tr>"
                   for i in range(1, n + 1))


def _nav(com_um=True):
    um = (f'<a id="{_UM[0]}" class="ListNavigation_PageNumber" onclick="OsAjax(arguments[0] || window.event,'
          f"&#39;{_UM[0]}&#39;,&#39;{_UM[1]}&#39;,&#39;&#39;,&#39;__OSVSTATE,&#39;,&#39;&#39;); return false;\" "
          'href="#">1</a>') if com_um else ""
    return f'<nav class="ListNavigation_Wrapper">{um}<span class="ListNavigation_DisabledNext">next</span></nav>'


def _popup_na_linha_751(com_um=True):
    th = "".join(f"<th>{c}</th>" for c in _CAB)
    return (f'<html><body><form name="WebForm1" method="post" action="PagamentoPopUp.aspx?Empenho={EMP}" '
            'id="WebForm1"><input type="hidden" name="__OSVSTATE" id="__OSVSTATE" value="ESTADO-1" />'
            f'<table id="tabela"><thead><tr>{th}</tr></thead><tbody><tr><td colspan="9">No liqs to show...</td>'
            f'</tr></tbody></table><div id="rodape"><div class="Counter_Message">751 to 4 of 4 records</div>'
            f'{_nav(com_um)}</div></form></body></html>').encode()


def _pagina_um():
    th = "".join(f"<th>{c}</th>" for c in _CAB)
    corpo = {"hidden": {"__OSVSTATE": "ESTADO-2"},
             "outers": {"tabela": {"inner": f"<thead><tr>{th}</tr></thead><tbody>{_linhas(4)}</tbody>"},
                        "rodape": {"inner": f'<div class="Counter_Message">1 to 4 of 4 records</div>{_nav()}'}}}
    return f'<script type="text/javascript">OsJSONUpdate({json.dumps(corpo)});</script>'.encode()


def _config():
    portal = G.carregar_portal("alvos/portais/goiania.toml")
    c = next(c for c in portal.despesas if (c.popups.get("pagamento") or {}).get("confirmado"))
    return c.popups["pagamento"]


def test_popup_aberto_na_linha_751_e_relido_da_pagina_1():
    p = _config()
    pedidos = []

    def ler(url, formulario=None, **_):
        pedidos.append(formulario)
        if formulario is None:
            return Leitura(True, url, _popup_na_linha_751(), http=200)
        assert formulario["__EVENTTARGET"] == _UM[1] and formulario["__OSVSTATE"] == "ESTADO-1"
        return Leitura(True, url, _pagina_um(), http=200)

    pop = G.ler_popup(ler, p["endereco"].format(empenho=EMP), "pagamento", p["colunas"], {"empenho": EMP},
                      extrator=G.ordens_do_popup)
    assert len(pedidos) == 2 and pop.completo and pop.total == 4 and not pop.erro
    assert len(pop.eventos) == 4 and pop.paginas == 1
    assert "1 to 4 of 4 records" in pop.primeira and "751 to" not in pop.primeira


def test_sem_o_link_da_pagina_1_o_popup_nao_conta_como_lido_e_nao_vai_para_o_fim():
    p = _config()

    def ler(url, formulario=None, **_):
        return Leitura(True, url, _popup_na_linha_751(com_um=False), http=200)

    pop = G.ler_popup(ler, p["endereco"].format(empenho=EMP), "pagamento", p["colunas"], {"empenho": EMP},
                      extrator=G.ordens_do_popup)
    assert pop.paginas == 0 and not pop.eventos and "linha 751 de 4" in pop.erro


def test_tentativas_de_antes_da_correcao_nao_contam():
    con = sqlite3.connect(":memory:")
    G.criar_tabelas(con)
    con.execute("insert into ordens_tentativas values ('despesas_favorecido', 'VELHO', '2026-12-24', 'sem ordem legível')")
    G._tentativa(con, "despesas_favorecido", "NOVO", date(2026, 12, 24), "sem ordem legível")
    assert set(G.tentativas_das_ordens("despesas_favorecido", con)) == {"NOVO"}
