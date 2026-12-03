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
from .banco import Base, Linha, Parte, Quadro, moeda, pct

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


def conferir(base: Base) -> Parte:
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
