"""Máquina do tempo ligada ao banco: a série do previsto e do pago, e a projeção pela média do escopo.

Para cada exercício encerrado no banco (RREO do 6º bimestre): a dotação atualizada e a despesa paga
(RREO Anexo 1, total das despesas). A projeção do exercício corrente aplica à dotação atualizada a
execução média dos exercícios fechados do escopo, até três (``onisciente/tempo.py``, ``anos_da_media``).

Escopo (decisão do usuário, 28/11/2026, R-01: "Quero somente dados de 2024, 2025 e 2026"): antes a média
era sempre de três exercícios e, em 2026, pedia o RREO de 2023. Agora conta só o que é do escopo: em 2026, a
média de 2024 e 2025 é a projeção regular; faltando um exercício do escopo no banco, sai a provisória,
marcada, e a nota pede só o exercício do escopo que falta. A projeção é sempre projeção, com a régua usada,
e nunca vira ficha.
"""

from __future__ import annotations

from .. import escopo, tempo
from ..nucleo.selos import Selo
from .banco import SOMA, Base, Linha, Parte, Quadro, moeda, pct

ANOS = tempo.ANOS_DA_MEDIA       # teto; no escopo, os exercícios fechados desde 2024 (R-01)


def _total(base: Base, exercicio: int, periodo: int, coluna: str) -> float | None:
    v = base.lt.valor(type("P", (), {"demonstrativo": "RREO", "exercicio": exercicio, "periodo": periodo})(),
                      "Anexo 01", "TotalDespesas", coluna)
    return float(v) if v is not None else None


def historico(base: Base) -> list[tempo.Exercicio]:
    saida = []
    for p in base.lt.periodos("RREO"):
        if p.periodo != 6 or p.termina > base.ate:
            continue
        previsto = _total(base, p.exercicio, 6, r"DOTAÇÃO ATUALIZADA.*")
        pago = _total(base, p.exercicio, 6, r"DESPESAS PAGAS ATÉ O BIMESTRE.*")
        if previsto and p.exercicio >= escopo.primeiro_exercicio():
            saida.append(tempo.Exercicio(p.exercicio, previsto, pago))
    return saida


# --- O fogo de domingo contra a série (requisito 122) ------------------------------------------------
# A série mensal é a da matriz de saldos contábeis (MSC), entregue mês a mês ao SICONFI e guardada no banco
# desde 2024-01 (rodada ``serie`` da agenda, ``series.db``): empenhado, liquidado e pago exceto
# intraorçamentários, com as mesmas contas de ``rio/matriz.despesa``. O mês do parecer (a competência, ou o
# último mês entregue até ela) é comparado com a série desde o começo do escopo, nada antes de 2024-01.

ESTACOES_DA_SERIE = (("empenhado", "Empenhado"), ("liquidado", "Liquidado"), ("pago", "Pago"))
_CONTAS_DA_SERIE = (("emp", "62213%"), ("liq3", "6221303%"), ("liq7", "6221307%"), ("pago", "6221304%"))


def serie_mensal(base: Base) -> dict[str, dict[str, float]]:
    """Mês -> empenhado, liquidado e pago do mês (movimento da MSC), dos meses entregues no escopo até ``ate``."""
    if not base.tem("msc_itens"):
        return {}
    comeco = escopo.inicio()
    meses = [m for m in base.meses_msc() if m >= comeco]
    if not meses:
        return {}
    marcas = ",".join("?" for _ in meses)
    soma: dict[str, dict[str, float]] = {}
    for chave, prefixo in _CONTAS_DA_SERIE:
        for mes, v in base.con.execute(
                f"select mes, {SOMA} from msc_itens where conta_contabil like ? and substr(natureza_despesa, 3, 2) "
                f"!= '91' and mes in ({marcas}) group by mes", [prefixo, *meses]):
            soma.setdefault(mes, {})[chave] = v or 0.0
    saida = {}
    for mes in meses:
        s = soma.get(mes)
        if not s or "emp" not in s:
            continue
        pago = s.get("pago", 0.0)
        saida[mes] = {"empenhado": round(s["emp"], 2), "liquidado": round(s.get("liq3", 0.0) + s.get("liq7", 0.0)
                                                                        + pago, 2), "pago": round(pago, 2)}
    return saida


def _mes_rotulo(mes: str) -> str:
    nomes = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
    return f"{nomes[int(mes[5:7]) - 1]}/{mes[:4]}"


def _com_variacao(valor: float | None, variacao: float | None) -> str:
    if valor is None:
        return "sem dado"
    if variacao is None:
        return moeda(valor)
    return f"{moeda(valor)} ({'+' if variacao >= 0 else ''}{pct(100 * variacao)})"


def comparar_com_a_serie(base: Base) -> Quadro | None:
    """O quadro do parecer de domingo: o mês da competência contra a série mensal desde 2024-01."""
    serie = serie_mensal(base)
    if not serie:
        return None
    mes = max(serie)
    comeco = escopo.inicio()
    comparacoes = {k: tempo.comparar_com_serie({m: v[k] for m, v in serie.items()}, mes, comeco)
                   for k, _ in ESTACOES_DA_SERIE}
    anos = [x["mes"][:4] for x in comparacoes["pago"]["mesmo_mes"]]
    ate = _mes_rotulo(mes)[:3]
    q = Quadro(4, f"Fogo de domingo: {_mes_rotulo(mes)} contra a série desde {_mes_rotulo(comeco)}",
               "Matriz de saldos contábeis (SICONFI), mês a mês, despesa exceto intraorçamentária: o mês do parecer "
               "contra o mesmo mês de cada ano anterior do escopo, a média, o menor e o maior mês da série antes "
               "dele, a posição na série e o acumulado do ano contra o mesmo período dos anos anteriores. Nada "
               "anterior a 2024 entra (decisão do usuário de 28/11/2026, R-01). Entre parênteses, a variação do "
               "mês (ou do acumulado) do parecer sobre o valor ao lado.",
               ["Estação", _mes_rotulo(mes), *[_mes_rotulo(f"{a}-{mes[5:7]}") for a in anos],
                f"Média mensal ({comparacoes['pago']['meses'] - 1} meses antes)", "Menor e maior mês antes",
                "Posição na série", f"Acumulado jan a {ate}/{mes[:4]}",
                *[f"Acumulado jan a {ate}/{a}" for a in anos]])
    original = base.original_msc(mes)
    for chave, rotulo in ESTACOES_DA_SERIE:
        c = comparacoes[chave]
        faixa = ("sem mês anterior" if c["menor"] is None else
                 f"{moeda(c['menor'][1])} ({_mes_rotulo(c['menor'][0])}) a {moeda(c['maior'][1])} "
                 f"({_mes_rotulo(c['maior'][0])})")
        q.linhas.append(Linha(rotulo, [
            moeda(c["valor"]), *[_com_variacao(x["valor"], x["variacao"]) for x in c["mesmo_mes"]],
            _com_variacao(c["media"], c["variacao_media"]), faixa, f"{c['posicao']}º de {c['meses']}",
            moeda(c["acumulado"]) if c["acumulado"] is not None else "sem dado",
            *[_com_variacao(x["valor"], x["variacao"]) for x in c["acumulados"]]], Selo.AZUL, original))
        if c["fora_da_faixa"]:
            lado = "acima do maior" if c["fora_da_faixa"] == "acima" else "abaixo do menor"
            ref = c["maior"] if c["fora_da_faixa"] == "acima" else c["menor"]
            q.notas.append(f"{rotulo} de {_mes_rotulo(mes)} ({moeda(c['valor'])}) {lado} mês da série desde "
                           f"{_mes_rotulo(comeco)} ({_mes_rotulo(ref[0])}, {moeda(ref[1])}): fora da faixa, a olhar "
                           "no parecer; indício, não acusação.")
    if mes != base.mes_limite:
        q.notas.append(f"A matriz de {_mes_rotulo(base.mes_limite)} ainda não está no banco como entregue: a "
                       f"comparação usa {_mes_rotulo(mes)}, o último mês entregue até a competência.")
    faltam = [m for m in _meses_entre(comeco, mes) if m not in serie]
    if faltam:
        q.notas.append(f"A série tem {len(serie)} mês(es) de {_mes_rotulo(comeco)} a {_mes_rotulo(mes)}; faltam "
                       f"{', '.join(_mes_rotulo(m) for m in faltam)} (a média e a faixa usam os meses que estão no "
                       "banco; o acumulado do ano com mês faltando fica sem dado).")
    return q


def _meses_entre(inicio: str, fim: str) -> list[str]:
    a, m = int(inicio[:4]), int(inicio[5:7])
    saida = []
    while f"{a:04d}-{m:02d}" <= fim:
        saida.append(f"{a:04d}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return saida


def conferir(base: Base) -> Parte:
    parte = _maquina_do_tempo(base)
    fogo = comparar_com_a_serie(base)
    if fogo is not None:
        parte.quadros.append(fogo)
    return parte


def _maquina_do_tempo(base: Base) -> Parte:
    parte = Parte()
    if not base.tem("siconfi_itens"):
        return parte
    hist = historico(base)
    corrente = base.lt.ultimo("RREO", base.ate)
    if not hist and corrente is None:
        return parte
    q = Quadro(4, "Máquina do tempo: previsto, pago e a projeção do exercício",
               "RREO Anexo 1, total das despesas: dotação atualizada e despesa paga de cada exercício encerrado. A "
               "projeção aplica à dotação atualizada do exercício corrente a execução média dos exercícios "
               "fechados do escopo (2024 em diante), até três; faltando um deles no banco, sai a provisória, marcada.",
               ["Exercício", "Previsto (dotação atualizada)", "Pago", "Execução", "Tipo"])
    for e in hist:
        q.linhas.append(Linha(str(e.ano), [moeda(e.previsto), moeda(e.pago),
                                           pct(100 * e.execucao) if e.execucao is not None else "sem dado", "realizado"],
                              Selo.AZUL, base.original_do_periodo("RREO", e.ano, 6)))
    media = tempo.anos_da_media(corrente.exercicio if corrente is not None else base.ate.year, ANOS)
    tem = {e.ano for e in hist}
    faltam = [a for a in media if a not in tem]
    if corrente is not None and corrente.periodo < 6:
        dotacao = _total(base, corrente.exercicio, corrente.periodo, r"DOTAÇÃO ATUALIZADA.*")
        if dotacao:
            usados = [e for e in hist if e.ano in media]
            [linha] = tempo.projetar(usados, {corrente.exercicio: dotacao}, anos=len(media),
                                     regua=tempo.regua_do_escopo(media))
            regua = linha["regua"]
            if linha.get("projetado") is None and usados:
                [linha] = tempo.projetar(usados, {corrente.exercicio: dotacao}, anos=len(usados))
                regua = (f"provisória: execução média de {', '.join(str(e.ano) for e in usados)} no banco, falta(m) "
                         f"{', '.join(map(str, faltam))} do escopo")
            q.linhas.append(Linha(str(corrente.exercicio), [
                moeda(dotacao), moeda(linha.get("projetado")) if linha.get("projetado") is not None else "sem projeção",
                pct(100 * linha["taxa"]) if linha.get("taxa") is not None else "sem dado", f"projeção ({regua})"],
                Selo.AZUL, base.original_do_periodo("RREO", corrente.exercicio, corrente.periodo)))
    if faltam:
        q.notas.append(f"O banco tem {len(hist)} exercício(s) encerrado(s) do escopo; a projeção pela média dos "
                       f"exercícios fechados do escopo pede o RREO do 6º bimestre de {', '.join(map(str, faltam))}.")
    if len(media) < ANOS:
        q.notas.append(f"A média usa {len(media)} exercício(s) fechado(s), não {ANOS}: o escopo começa em "
                       f"{escopo.primeiro_exercicio()} (decisão do usuário de 28/11/2026, só 2024 em diante).")
    if q.linhas:
        parte.quadros.append(q)
    return parte
