"""Pessoal: o dinheiro que a lei manda pagar, conferido no banco (família PES).

Com a matriz de saldos contábeis, mês a mês e por natureza da despesa:

* **Salário, provento e contribuição liquidados e não pagos em dois fechamentos seguidos.** A
  liquidação e o pagamento da folha caem no mesmo mês; o que fica liquidado e não pago no fim de um
  mês e continua no fim do seguinte passou do dia 5 (folha de ativos e inativos, Lei Orgânica,
  art. 30) ou do dia 20 (regime próprio e FGTS). É indício, com o valor estimado devido.
* **Aposentadorias.** O liquidado no ano pela matriz contra o RREO Anexo 4 (duas vias), e o mês em
  que a folha de inativos cai abaixo da mediana dos meses anteriores.
* **Revisão geral anual.** As leis de revisão contra a Constituição: carreira de fora é distinção.

O que só a folha publicada responde (piso do magistério, quinquênio, jeton, dia exato do
pagamento, valor devido por servidor) roda assim mesmo: a falta vira ausência dirigida ao órgão
que tem o documento, com o ofício pronto.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from statistics import median

from .. import escopo
from .. import partes as _partes
from ..coletores import ipca as _ipca
from ..nucleo.ausencias import Ausencia
from ..nucleo.custodia import Original
from ..nucleo.indicios import Familia, emitir
from ..nucleo.provas import Nivel
from ..nucleo.selos import Selo, Verificacao, Via, selar
from .banco import EDUCACAO, PREVIDENCIA, SEMAD, SOMA, Base, Linha, Parte, Quadro, moeda, pct
from . import revisao_folha
from .devidos import RevisaoGeral, conferir_revisao_geral

# grupo: (naturezas da despesa, regra do mapa, dia do mês seguinte, rótulo)
GRUPOS = {
    "ativos": (("319011", "319004", "319016"), "FOLHA-DIA-5", "vencimentos e salários dos ativos"),
    "inativos": (("319001", "319003"), "FOLHA-DIA-5", "aposentadorias e pensões"),
    "rpps": (("319113",), "PREVIDENCIA-DIA-20", "contribuição patronal ao regime próprio"),
    "patronal": (("319013",), "FGTS-DIA-20", "FGTS e contribuições patronais"),
}


def _filtro(naturezas: tuple[str, ...]) -> tuple[str, list[str]]:
    return "(" + " or ".join("natureza_despesa like ?" for _ in naturezas) + ")", [n + "%" for n in naturezas]


def saldos_mensais(base: Base, naturezas: tuple[str, ...], meses: list[str]) -> dict[str, tuple[float, float]]:
    """{mês: (liquidado no mês, saldo liquidado e não pago no fim do mês)} dentro de cada exercício."""
    if not meses:
        return {}
    filtro, args = _filtro(naturezas)
    marcas = ",".join("?" for _ in meses)
    mov3 = dict(base.con.execute(
        f"select mes, {SOMA} from msc_itens where conta_contabil like '6221303%' and {filtro} "
        f"and mes in ({marcas}) group by mes", [*args, *meses]))
    liq = dict(base.con.execute(
        f"select mes, {SOMA} from msc_itens where (conta_contabil like '6221303%' or conta_contabil like '6221304%' "
        f"or conta_contabil like '6221307%') and {filtro} and mes in ({marcas}) group by mes", [*args, *meses]))
    saida, saldo, ano = {}, 0.0, None
    for m in meses:
        if m[:4] != ano:
            ano, saldo = m[:4], 0.0
        saldo += mov3.get(m) or 0.0
        saida[m] = (round(liq.get(m) or 0.0, 2), round(saldo, 2))
    return saida


def persistentes(serie: dict[str, tuple[float, float]], tolerado: float) -> list[tuple[str, float]]:
    """Meses cujo saldo liquidado e não pago continua no fim do mês seguinte, no mesmo exercício.

    O valor certo de atraso é o menor dos dois saldos: até ele, o que estava liquidado no primeiro
    fechamento continuava sem pagamento no segundo.
    """
    meses = sorted(serie)
    saida = []
    for a, b in zip(meses, meses[1:]):
        if a[:4] != b[:4]:
            continue
        atraso = min(serie[a][1], serie[b][1])
        if atraso > tolerado:
            saida.append((b, round(atraso, 2)))
    return saida


def _quedas(serie: dict[str, tuple[float, float]], queda: float, janela: int) -> list[tuple[str, float, float]]:
    meses = sorted(serie)
    saida = []
    for i, m in enumerate(meses):
        anteriores = [serie[x][0] for x in meses[max(0, i - janela):i] if serie[x][0] > 0]
        if len(anteriores) < 3:
            continue
        ref = median(anteriores)
        if ref > 0 and serie[m][0] < ref * (1 - queda / 100.0):
            saida.append((m, serie[m][0], ref))
    return saida


def _aposentadorias_rreo(base: Base, exercicio: int, periodo: int) -> float | None:
    linhas = base.con.execute(
        "select valor from siconfi_itens where demonstrativo = 'RREO' and exercicio = ? and periodo = ? "
        "and anexo = 'RREO-Anexo 04' and cod_conta like 'DespesasPrevidenciariasExcetoIntraOrcamentariasAposentadorias%' "
        "and coluna like 'DESPESAS LIQUIDADAS AT%'", (exercicio, periodo)).fetchall()
    return sum(float(v or 0.0) for (v,) in linhas) if linhas else None


def conferir(base: Base) -> Parte:
    parte = Parte()
    meses = base.meses_msc()
    if base.tem("msc_itens") and meses:
        _atrasos(base, meses, parte)
        _aposentadorias(base, meses, parte)
    _revisao(base, parte)
    _dia_do_pagamento(base, parte)
    _ausencias(base, parte)
    return parte


def _atrasos(base: Base, meses: list[str], parte: Parte) -> None:
    q = Quadro(4, "Pessoal liquidado e não pago no fechamento de cada mês",
               "Matriz de saldos contábeis, contas 6.2.2.1.3.03 (liquidado a pagar) e .04 (pago), por natureza. "
               "Saldo que continua no fim do mês seguinte passou do dia do pagamento.",
               ["Grupo", "Último mês", "Liquidado no mês", "Saldo não pago no fim do mês", "Meses com atraso certo",
                "Valor devido estimado"],
               regra="FOLHA-DIA-5, PREVIDENCIA-DIA-20 e FGTS-DIA-20: saldo tolerado de um real em dois fechamentos.")
    devido_total = 0.0
    for chave, (naturezas, regra_id, rotulo) in GRUPOS.items():
        regra = base.mapa.regra(regra_id)
        tolerado = float(regra.get("saldo_tolerado", 1.0))
        serie = saldos_mensais(base, naturezas, meses)
        if not serie:
            continue
        ult = max(serie)
        atrasos = persistentes(serie, tolerado)
        atual = atrasos[-1][1] if atrasos and atrasos[-1][0] == ult else 0.0
        devido_total += atual
        q.linhas.append(Linha(rotulo, [ult, moeda(serie[ult][0]), moeda(serie[ult][1]), str(len(atrasos)),
                                       moeda(atual)], Selo.AZUL, base.original_msc(ult)))
        if not atrasos:
            continue
        dia = int(regra.valor or 5)
        maior = max(atrasos, key=lambda x: x[1])
        lista = "; ".join(f"{m}: {moeda(v)}" for m, v in atrasos[-6:])
        parte.fichas.append(emitir(
            codigo=f"PES-ATRASO-{chave.upper()}-{ult[:4]}",
            familia=Familia.PES,
            titulo=f"{rotulo.capitalize()} liquidados e não pagos depois do dia {dia}",
            gravidade=regra.gravidade,
            como_deveria=f"{regra.titulo}: o que se liquida num mês é pago até o dia {dia} do seguinte.",
            norma=regra.norma,
            como_esta=(f"Saldo liquidado e não pago em dois fechamentos seguidos em {len(atrasos)} mês(es); maior "
                       f"valor em {maior[0]} ({moeda(maior[1])}). Últimos: {lista}. Valor devido estimado no fim de "
                       f"{ult}: {moeda(atual)}."),
            niveis=[Nivel.B],
            providencia=("Pedir as datas de crédito da folha e dos repasses de cada competência e o demonstrativo dos "
                         "encargos de atraso (juros e atualização) pagos."),
            observacao="indício, não acusação",
        ))
    q.notas.append(f"Valor devido estimado hoje, somados os grupos: {moeda(devido_total)}. A estimativa por servidor "
                   "depende da folha publicada.")
    if q.linhas:
        parte.quadros.append(q)


@dataclass(frozen=True)
class PagamentoTardio:
    """Um pagamento da folha (ordem na despesa de Goiânia) depois do dia do mês seguinte à liquidação."""
    empenho: str
    liquidado_em: date
    pago_em: date
    limite: date
    orgao: str
    credor: str
    pessoa_fisica: bool
    valor: float
    elemento: str
    url: str
    sha256: str

    @property
    def dias(self) -> int:
        return (self.pago_em - self.limite).days


def _limite(liquidado: date, dia: int) -> date:
    ano, mes = (liquidado.year + 1, 1) if liquidado.month == 12 else (liquidado.year, liquidado.month + 1)
    return date(ano, mes, dia)


def pagamentos_tardios(eventos: list[tuple], naturezas: tuple[str, ...], dia: int) -> tuple[int, list[PagamentoTardio]]:
    """Cada pagamento da folha confrontado com a liquidação que ele paga (a última do mesmo empenho até a data do
    pagamento): o que se liquida num mês é pago até o ``dia`` do seguinte. ``eventos`` são linhas (tipo, empenho,
    data, órgão, credor, documento, valor, elemento, url, sha256) da despesa de Goiânia. Devolve o número de
    pagamentos conferidos e os que passaram do dia."""
    liquidacoes: dict[str, list[date]] = {}
    pagamentos = []
    for tipo, emp, dia_txt, orgao, credor, doc, valor, elem, url, sha in eventos:
        if not str(elem or "").startswith(naturezas):
            continue
        try:
            d = date.fromisoformat(dia_txt)
        except (TypeError, ValueError):
            continue
        if tipo == "liquidacao":
            liquidacoes.setdefault(emp, []).append(d)
        elif tipo == "pagamento":
            pagamentos.append((emp, d, orgao or "", credor or "", doc or "", float(valor or 0.0), elem, url or "",
                               sha or ""))
    conferidos, tardios = 0, []
    for emp, d, orgao, credor, doc, valor, elem, url, sha in pagamentos:
        antes = [x for x in liquidacoes.get(emp, []) if x <= d]
        if not antes:
            continue
        conferidos += 1
        liquidado = max(antes)
        limite = _limite(liquidado, dia)
        if d > limite:
            tardios.append(PagamentoTardio(emp, liquidado, d, limite, orgao, credor, len(doc) == 11, valor, elem,
                                           url, sha))
    return conferidos, sorted(tardios, key=lambda t: (t.pago_em, t.empenho))


def _dia_do_pagamento(base: Base, parte: Parte) -> None:
    """FOLHA-DIA-5 pela data de cada pagamento da folha publicada na despesa de Goiânia (ordem de pagamento ao
    banco da folha ou ao servidor), contra a liquidação do mesmo empenho. A data da ordem é o primeiro dia em que
    o crédito pode cair: a ordem depois do dia 5 é crédito depois do dia 5."""
    if not _partes.tem_tabela(base.con, "despesa_eventos"):
        return
    eventos = base.con.execute(
        "select tipo, empenho, data, orgao, credor, documento, valor, elemento, url, sha256 from despesa_eventos "
        "where tipo in ('liquidacao', 'pagamento') and data <= ?", (base.ate.isoformat(),)).fetchall()
    regra = base.mapa.regra("FOLHA-DIA-5")
    dia = int(regra.valor or 5)
    naturezas = GRUPOS["ativos"][0] + GRUPOS["inativos"][0]
    conferidos, tardios = pagamentos_tardios(eventos, naturezas, dia)
    if not conferidos:
        return
    q = Quadro(4, f"Folha paga depois do dia {dia} do mês seguinte à liquidação",
               "Despesa de Goiânia (Portal da Transparência), evento a evento: cada pagamento de vencimentos, "
               "aposentadorias e pensões contra a liquidação do mesmo empenho que ele paga.",
               ["Pago em", "Órgão", "Liquidado em", "Prazo", "Dias de atraso", "Valor", "Credor"],
               regra=f"FOLHA-DIA-5: o liquidado num mês é pago até o dia {dia} do seguinte ({regra.norma}).")
    for t in tardios:
        credor = "pagamento direto a servidor ou beneficiário" if t.pessoa_fisica else t.credor
        q.linhas.append(Linha(t.empenho, [t.pago_em.isoformat(), t.orgao, t.liquidado_em.isoformat(),
                                          t.limite.isoformat(), str(t.dias), moeda(t.valor), credor], Selo.AZUL,
                              Original(url=t.url, coletado_em="", sha256=t.sha256,
                                       fonte=f"despesa de Goiânia: empenho {t.empenho}")))
    q.notas.append(f"{conferidos} pagamentos da folha conferidos; {len(tardios)} depois do prazo, somando "
                   f"{moeda(sum(t.valor for t in tardios))}. A competência é a do mês da liquidação; a data do "
                   "crédito em conta não é publicada, e a da ordem é o dia mais cedo em que ele pode cair.")
    parte.quadros.append(q)
    if not tardios:
        return
    por_orgao: dict[str, float] = {}
    for t in tardios:
        por_orgao[t.orgao] = por_orgao.get(t.orgao, 0.0) + t.valor
    lista = "; ".join(f"{o}: {moeda(v)}" for o, v in sorted(por_orgao.items(), key=lambda x: -x[1]))
    maior = max(tardios, key=lambda t: t.valor)
    parte.fichas.append(emitir(
        codigo=f"PES-FOLHA-DIA-{dia}-PAGO-{tardios[-1].pago_em.year}",
        familia=Familia.PES,
        titulo=f"Folha paga depois do dia {dia} do mês seguinte",
        gravidade=regra.gravidade,
        como_deveria=f"{regra.titulo}: o que se liquida num mês é pago até o dia {dia} do seguinte.",
        norma=regra.norma,
        como_esta=(f"{len(tardios)} de {conferidos} pagamentos da folha saíram depois do prazo, somando "
                   f"{moeda(sum(t.valor for t in tardios))} ({lista}). O maior: empenho {maior.empenho}, liquidado em "
                   f"{maior.liquidado_em:%d/%m/%Y} e pago em {maior.pago_em:%d/%m/%Y} ({maior.dias} dias depois do "
                   f"prazo, {moeda(maior.valor)})."),
        niveis=[Nivel.B],
        providencia=("Pedir a data de crédito em conta de cada uma dessas folhas e o demonstrativo dos encargos de "
                     "atraso pagos aos servidores e beneficiários."),
        observacao="indício, não acusação: a data publicada é a da ordem de pagamento",
    ))


def _aposentadorias(base: Base, meses: list[str], parte: Parte) -> None:
    regra = base.mapa.regra("APOSENTADORIAS")
    tol = float(regra.valor or 1.0) / 100.0
    serie = saldos_mensais(base, ("319001",), meses)
    rreo = base.lt.ultimo("RREO", base.ate)
    q = Quadro(4, "Aposentadorias: o liquidado nas duas vias e mês a mês",
               "Via 1: RREO Anexo 4 (aposentadorias dos planos previdenciário e financeiro). Via 2: matriz de "
               "saldos contábeis, natureza 3.1.90.01, somada no exercício até o bimestre.",
               ["Período", "RREO Anexo 4", "Matriz", "Resultado"],
               regra=f"APOSENTADORIAS: vias em {regra.valor:g}%; queda mensal acima de "
                     f"{regra.get('queda_mensal_maxima', 5.0):g}% da mediana dos meses anteriores.")
    if rreo is not None:
        via1 = _aposentadorias_rreo(base, rreo.exercicio, rreo.periodo)
        doano = [m for m in serie if m.startswith(f"{rreo.exercicio}-") and m <= f"{rreo.termina:%Y-%m}"]
        via2 = round(sum(serie[m][0] for m in doano), 2) if len(doano) == 2 * rreo.periodo else None
        cert = selar([Via("RREO Anexo 4", via1), Via("matriz de saldos contábeis", via2)], tolerancia=tol)
        if cert.selo is not None:
            parte.certificacoes.append(cert)
            q.linhas.append(Linha(rreo.rotulo, [moeda(via1), moeda(via2) if via2 is not None else "matriz incompleta",
                                                "divergem" if cert.divergencia else "iguais"], cert.selo,
                                  base.original_do_periodo("RREO", rreo.exercicio, rreo.periodo)))
            if cert.divergencia:
                parte.fichas.append(emitir(
                    codigo=f"PES-APOSENTADORIAS-VIAS-{rreo.exercicio}-{rreo.periodo}",
                    familia=Familia.PES,
                    titulo="Aposentadorias: o RREO e a matriz de saldos contábeis divergem",
                    gravidade=regra.gravidade,
                    como_deveria=f"O mesmo valor nas duas entregas, dentro de {regra.valor:g}%.",
                    norma=regra.norma,
                    como_esta=f"{rreo.rotulo}: RREO {moeda(via1)}; matriz {moeda(via2)}.",
                    niveis=[Nivel.B],
                    providencia="Pedir a conciliação entre o RREO e a matriz e a folha de inativos do período.",
                ))
    quedas = _quedas(serie, float(regra.get("queda_mensal_maxima", 5.0)), int(regra.get("meses_de_referencia", 6)))
    for m, v, ref in quedas[-6:]:
        q.linhas.append(Linha(f"{m}: queda", [moeda(ref) + " (mediana)", moeda(v), pct(100 * (v / ref - 1))],
                              Selo.AZUL, base.original_msc(m)))
    if quedas:
        ult = quedas[-1]
        parte.fichas.append(emitir(
            codigo=f"PES-APOSENTADORIAS-QUEDA-{ult[0][:4]}",
            familia=Familia.PES,
            titulo="Folha de aposentadorias abaixo da mediana dos meses anteriores",
            gravidade=regra.gravidade,
            como_deveria=(f"Provento é pago todo mês; a folha de inativos não cai mais de "
                          f"{regra.get('queda_mensal_maxima', 5.0):g}% abaixo da mediana dos meses anteriores "
                          "(limiar do mapa legal)."),
            norma=regra.norma,
            como_esta="; ".join(f"{m}: {moeda(v)} contra mediana de {moeda(r)}" for m, v, r in quedas[-6:]) + ".",
            niveis=[Nivel.B],
            providencia="Pedir a folha de inativos dos meses apontados e a relação de benefícios suspensos ou adiados.",
            observacao="indício, não acusação",
        ))
    if q.linhas:
        parte.quadros.append(q)


_MESES = ("dezembro", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
          "outubro", "novembro", "dezembro")


def _mes_ano(dia: str) -> str:
    return f"{_MESES[int(dia[5:7])]} de {dia[:4]}"


def _meses_entre(inicio: str, fim: str) -> int:
    a1, m1 = (int(x) for x in inicio.split("-"))
    a2, m2 = (int(x) for x in fim.split("-"))
    return (a2 - a1) * 12 + (m2 - m1)


def _quadro_da_folha(medidas: list[dict], regra) -> Quadro:
    """A revisão geral medida na folha: a que servidores efetivos o índice da lei chegou."""
    q = Quadro(4, "Revisão geral anual na folha: a quem o índice chegou",
               "O salário de cada efetivo em abril e depois do pagamento da revisão, no mesmo cargo e na mesma jornada.",
               ["Lei", "Índice", "Comparados", "Receberam o índice", "Mais que o índice", "Menos que o índice", "Mesmo salário",
                "Salário menor"], regra=f"REVISAO-GERAL-ANUAL: {regra.get('justificativa', '')}")
    for m in medidas:
        t = m["total"]
        q.linhas.append(Linha(str(m["ano"]), [m["lei"], pct(m["indice"], 2), *(str(t[k]) for k in
                                              ("n", "indice", "acima", "abaixo", "igual", "caiu"))],
                              Selo.VERMELHO if any(not d["minimo"] for d in m["quedas"]) else Selo.AZUL))
        fora = [c["cargo"] for c in m["cargos"] if revisao_folha.situacao(c, m["indice"]) == "parado"]
        if fora:
            q.notas.append(f"{m['ano']}: a maioria ficou com o mesmo salário em {', '.join(fora[:6])}. Cargo com piso nacional "
                           "próprio tem outra data de reajuste; é indício a conferir, não acusação.")
        for d in m["quedas"]:
            q.notas.append(f"{m['ano']}: {d['n']} servidores em {d['cargo']} passaram de {moeda(d['antes'])} para "
                           f"{moeda(d['depois'])} de salário do cargo; " +
                           (f"o valor de antes é o mínimo nacional ({d['minimo']}) e o de depois é o vencimento da tabela, já "
                            "com a revisão e menor que o mínimo. A garantia do mínimo vale para o total recebido (Súmula "
                            "Vinculante 16 do STF)." if d["minimo"] else "o total recebido pode ter outras parcelas."))
    return q


def _revisao(base: Base, parte: Parte) -> None:
    regra = base.mapa.regra("REVISAO-GERAL-ANUAL")
    revisoes = regra.get("revisoes") or {}
    mes_base = int(regra.get("data_base_mes") or 5)
    norma_base = regra.get("data_base_norma") or "data-base"
    # Lacuna L20 (03/12/2026): com o IPCA no banco, o índice de cada lei vai contra a inflação dos doze meses
    # que antecedem a data-base (IBGE; o Banco Central é a segunda via).
    serie = _ipca.serie(base.con) if base.tem("ipca_mensal") else {}
    rotulo_ipca = f"IPCA 12 meses até {_MESES[mes_base - 1 or 12]}"
    q = Quadro(4, "Revisão geral anual: índice, inflação e carreiras alcançadas",
               (f"As leis de revisão do Executivo, contra o IPCA dos doze meses antes da data-base de 1º de "
                f"{_MESES[mes_base]} ({norma_base}), pelo IBGE." if serie else
                "As leis de revisão do Executivo. A inflação do período entra quando o IPCA estiver no banco."),
               ["Ano", "Lei", "Índice", rotulo_ipca, "Pago desde", "Carreiras de fora"],
               regra=f"REVISAO-GERAL-ANUAL: {regra.get('justificativa', '')}")
    for ano in sorted(revisoes):
        # Escopo (decisão do usuário, 28/11/2026, R-01): revisão anterior a 2024 não entra.
        if int(ano) > base.ate.year or int(ano) < escopo.primeiro_exercicio():
            continue
        r = revisoes[ano]
        excl = tuple(r.get("excluidas") or ())
        indice = float(r["indice"])
        inflacao = _ipca.acumulado(serie, _ipca.mes_anterior(int(ano), mes_base)) if serie else None
        pago = str(r.get("pago_desde") or "")
        atraso = _meses_entre(f"{int(ano):04d}-{mes_base:02d}", pago[:7]) if pago else 0
        perda = inflacao is not None and indice + 1e-9 < inflacao
        selo = Selo.VERMELHO if (perda or excl) else (Selo.VERDE if inflacao is not None else Selo.AZUL)
        q.linhas.append(Linha(str(ano), [r.get("lei", ""), pct(indice, 2),
                                         pct(inflacao, 2) if inflacao is not None else "não está no banco",
                                         _mes_ano(pago) if pago else "não informado", ", ".join(excl) or "nenhuma"],
                              selo))
        ficha = conferir_revisao_geral(RevisaoGeral(int(ano), indice, inflacao if inflacao is not None else indice,
                                                    r.get("lei", ""), excl))
        if ficha is not None:
            if atraso > 0:
                ficha.como_esta = (ficha.como_esta.rstrip(".") + f"; paga a partir de {_mes_ano(pago)}, {atraso} "
                                   f"{'mês' if atraso == 1 else 'meses'} depois da data-base de 1º de "
                                   f"{_MESES[mes_base]} ({norma_base}).")
            # Uma via para a distinção (o texto da lei: a exclusão pode ter motivo próprio, como o piso da
            # carreira) e o STF não obriga a repor a inflação inteira (Tema 19): a ficha fica indiciária.
            ficha.verificacao = Verificacao.INDICIARIO
            ficha.observacao = ("indício, não acusação; a inflação é o IPCA do IBGE dos doze meses antes da "
                                "data-base" if inflacao is not None else
                                "indício, não acusação; a comparação com o IPCA depende da série de inflação, "
                                "que não está no banco")
            parte.fichas.append(ficha)
    if serie:
        divergentes = _ipca.divergencias(base.con)
        if divergentes:
            q.notas.append("IBGE e Banco Central divergem em " + ", ".join(m for m, _, _ in divergentes[:6])
                           + "; vale o IBGE, fonte oficial do índice.")
    if q.linhas:
        parte.quadros.append(q)
        if base.tem("folha_servidores"):
            # 24/12/2026: a folha por servidor responde a que cargos a revisão chegou; a tabela de cada data deixa
            # de ser condição (o portal publica a de setembro de 2025, lida na tela).
            medidas = revisao_folha.medir(base.con, revisoes, primeiro=escopo.primeiro_exercicio(), ate=base.mes_limite)
            if medidas:
                parte.quadros.append(_quadro_da_folha(medidas, regra))
                return
        parte.ausencias.append(Ausencia(
            o_que_falta="Tabelas de vencimento de cada carreira antes e depois de cada revisão geral",
            conferencia_impedida="saber se a revisão chegou a todas as carreiras e qual a perda de quem ficou de fora",
            onde_deveria_estar="Portal da Transparência de Goiânia, pessoal (estrutura remuneratória)",
            fundamento="CF, art. 37, X; Lei 9.262/2013, art. 7º, § 3º; Lei 12.527/2011, art. 8º",
            periodo=f"{max(int(min(revisoes)), escopo.primeiro_exercicio())} a {base.ate.year}", orgao=SEMAD, bloco="Pessoal e diárias"))


# Documento que só a folha responde: (o que falta, conferência impedida, órgão, regra)
FOLHA = (
    ("Folha do magistério com o vencimento inicial de cada nível e a jornada",
     "conferir o vencimento inicial do magistério contra o piso nacional (PISO-MAGISTERIO)", EDUCACAO,
     "Lei 11.738/2008, arts. 2º e 5º"),
    ("Folha com o adicional por tempo de serviço (quinquênio) e a data de admissão de cada cargo",
     "conferir se cada quinquênio completado foi pago no mês devido (QUINQUENIO)", SEMAD,
     "Lei Orgânica, art. 28, VI e § 2º"),
    ("Folha de jetons da JARI e do CADEP com as atas das sessões do mês",
     "conferir o valor por sessão e o número de sessões pagas (JETON)", SEMAD, "LC 335/2021, art. 29"),
    ("Data de crédito da folha de ativos e inativos de cada competência",
     "conferir o dia exato do pagamento contra o dia 5 (FOLHA-DIA-5)", SEMAD, "Lei Orgânica, art. 30"),
    ("Comprovantes de repasse das contribuições ao regime próprio com a data de cada um",
     "conferir o dia exato do repasse contra o dia 20 (PREVIDENCIA-DIA-20)", PREVIDENCIA, "LC 312/2018 e LC 336/2021"),
    ("Guias de recolhimento do FGTS dos empregados celetistas com a data de pagamento",
     "conferir o dia exato do depósito contra o dia 20 (FGTS-DIA-20)", SEMAD, "Lei 8.036/1990, art. 15"),
    ("Folha de pagamento por competência, com matrícula, cargo e valor de cada servidor",
     "estimar o valor devido a cada carreira pela folha (VALOR-DEVIDO)", SEMAD, "Lei Orgânica, art. 30"),
)


def _ausencias(base: Base, parte: Parte) -> None:
    for falta, impedida, orgao, norma in FOLHA:
        parte.ausencias.append(Ausencia(
            o_que_falta=falta, conferencia_impedida=impedida,
            onde_deveria_estar="Portal da Transparência de Goiânia, pessoal (folha de pagamento)",
            fundamento=f"{norma}; Lei 12.527/2011, art. 8º; Lei 9.262/2013, art. 7º, § 3º; Lei 8.902/2010",
            periodo=f"exercício {base.ate.year}", orgao=orgao, bloco="Pessoal e diárias"))
