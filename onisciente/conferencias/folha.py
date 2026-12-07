"""Conferências da folha por servidor de Goiânia (motor ``folha_goiania``, lacunas L1 e L2).

Pedido do titular de 03/12/2026 ("Quero o relatório do que falta fazer aqui para buscar os dados que ainda não
tem" e "Seguir a ordem toda"): com a folha por servidor no banco, as regras que só a folha responde deixam de ser
pedido e passam a ser conferidas.

* **PISO-MAGISTERIO** (Lei 11.738/2008, arts. 2º e 5º): o vencimento inicial do magistério, proporcional à
  jornada, não fica abaixo do piso nacional do ano (``config/piso_magisterio.yml``). A planilha dá a carga
  horária mensal (135h = 30 horas semanais, 180h = 40 horas, à razão de 4,5 semanas no mês) e o "Valor
  Salário", que é o vencimento do cargo. O vencimento inicial de cada carga é o menor salário pago aos
  efetivos daquela carga no mês; o que fica abaixo do piso proporcional é indício até a tabela de vencimentos
  confirmar. Os temporários ficam numa nota à parte (o salário deles na planilha às vezes é o de referência).
* **JETON** (LC 335/2021, art. 29): o jeton da JARI e do CADEP é pago por sessão, no valor e no número de
  sessões da lei; acima do teto mensal (valor x sessões) é desconformidade, e o teto pago a todos os
  conselheiros, todo mês, é indício de jeton fixo, sem ligação com as sessões (pede as atas). Jeton em folha de
  13º ou de férias também é indício: jeton não é remuneração mensal.

Os nomes saem como a folha os publica (decisão P-03 da titular, 07/12/2026: todo dado da fonte pública entra
integral, sem ocultar, suprimir ou transformar). Os quadros contam por mês; as fichas dizem quem: o efetivo do
vencimento inicial pago abaixo do piso e cada conselheiro do jeton acima do teto, no teto ou fora da folha mensal.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from .. import RAIZ
from ..nucleo.indicios import Familia, emitir
from ..nucleo.provas import Nivel
from ..nucleo.selos import Selo
from .banco import Base, Linha, Parte, Quadro, moeda

PISOS = RAIZ / "config" / "piso_magisterio.yml"
SEMANAS_NO_MES = 4.5
MAGISTERIO = re.compile(r"\bPROFESSOR|PROFISSIONAL DE EDUCACAO", re.I)
TEMPORARIO = re.compile(r"TEMPO DETERMINADO|TEMPORARI", re.I)
JARI_CADEP = re.compile(r"JARI|CADEP|ENGENHARIA DE TRANSITO|MOBILIDADE", re.I)
MENSAL = "Folha Mensal"


def _sem_acento(t) -> str:
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()


def horas_semanais(carga) -> float | None:
    """'135h Mensal' -> 30; '180h Mensal' -> 40; '30 HORAS' -> 30. Sem número, ``None``."""
    m = re.search(r"(\d+(?:[.,]\d+)?)", str(carga or ""))
    if not m:
        return None
    horas = float(m.group(1).replace(",", "."))
    return round(horas / SEMANAS_NO_MES, 2) if "MENSAL" in _sem_acento(carga) else horas


def pisos(caminho: Path = PISOS) -> dict[int, float]:
    dados = yaml.safe_load(Path(caminho).read_text(encoding="utf-8")) or {}
    return {int(ano): float(v["valor"]) for ano, v in dados.items()}


def piso_proporcional(piso: float, semanais: float) -> float:
    return round(piso * min(semanais / 40.0, 1.0), 2)


def conferir(base: Base) -> Parte:
    parte = Parte()
    if not base.tem("folha_servidores"):
        return parte
    _piso(base, parte)
    _jeton(base, parte)
    return parte


def _linhas(base: Base, onde: str, args=()) -> list[tuple]:
    return base.con.execute(
        "select competencia, orgao_id, cargo, lotacao, folha, tipo_admissao, carga_horaria, salario, proventos, nome "
        f"from folha_servidores where competencia <= ? and {onde}", (base.mes_limite, *args)).fetchall()


# -- piso do magistério --------------------------------------------------------------------------------------

def vencimentos_iniciais(linhas: list[tuple], tabela: dict[int, float]) -> list[dict]:
    """Por mês e jornada, o menor salário dos efetivos do magistério (o vencimento inicial pago) contra o piso
    proporcional, com quantos efetivos ganham abaixo dele e quantos temporários."""
    grupos: dict[tuple[str, float], dict] = {}
    for comp, _orgao, cargo, _lot, folha, tipo, carga, salario, _prov, *resto in linhas:
        nome = resto[0] if resto else None
        if folha != MENSAL or not MAGISTERIO.search(_sem_acento(cargo)) or not salario or salario <= 0:
            continue
        semanais = horas_semanais(carga)
        ano = int(str(comp)[:4])
        if not semanais or ano not in tabela:
            continue
        g = grupos.setdefault((comp, semanais), {"competencia": comp, "semanais": semanais, "efetivos": [],
                                                  "temporarios": []})
        if TEMPORARIO.search(_sem_acento(f"{tipo} {cargo}")):
            g["temporarios"].append(salario)
        else:
            g["efetivos"].append(salario)
            g.setdefault("nomes", []).append((salario, nome or "", cargo or ""))
    saida = []
    for (comp, semanais), g in sorted(grupos.items()):
        piso = piso_proporcional(tabela[int(comp[:4])], semanais)
        menor = min(g.get("nomes") or [], default=None)
        saida.append({**g, "piso": piso, "piso_40h": tabela[int(comp[:4])], "inicial": min(g["efetivos"], default=None),
                      "quem": f"{menor[1]} ({menor[2]})" if menor and menor[1] else None,
                      "abaixo": sum(1 for s in g["efetivos"] if s < piso - 0.01),
                      "temporarios_abaixo": sum(1 for s in g["temporarios"] if s < piso - 0.01),
                      "n": len(g["efetivos"])})
    return saida


def _piso(base: Base, parte: Parte) -> None:
    regra = base.mapa.regra("PISO-MAGISTERIO")
    tabela = pisos()
    meses = vencimentos_iniciais(_linhas(base, "folha = ?", (MENSAL,)), tabela)
    if not meses:
        return
    q = Quadro(4, "Vencimento inicial do magistério contra o piso nacional",
               "Folha por servidor de Goiânia (portal de pessoal da Prefeitura, planilha de cada órgão e mês): o menor "
               "salário pago aos efetivos do magistério em cada jornada, contra o piso nacional proporcional.",
               ["Mês", "Jornada semanal", "Efetivos", "Vencimento inicial pago", "Piso proporcional",
                "Efetivos abaixo do piso"],
               regra=f"PISO-MAGISTERIO: {regra.titulo} ({regra.norma}).")
    ultimos, temporarios = {}, {}
    for m in meses:
        temporarios[(m["competencia"][:4], m["semanais"])] = m["temporarios_abaixo"]
        if m["n"]:
            ultimos[(m["competencia"][:4], m["semanais"])] = m
    if not ultimos:
        return
    for (_ano, _sem), m in sorted(ultimos.items()):
        q.linhas.append(Linha(m["competencia"], [f"{m['semanais']:g} horas", str(m["n"]), moeda(m["inicial"]),
                                                 moeda(m["piso"]), str(m["abaixo"])],
                              Selo.VERMELHO if m["abaixo"] else Selo.AZUL,
                              base.coleta("folha_goiania")))
    q.notas.append("Jornada pela carga mensal da planilha, à razão de 4,5 semanas no mês (135h = 30 horas, 180h = "
                   "40 horas). Uma linha por ano e jornada: o último mês lido. Os pisos e os atos que os fixaram estão "
                   "em config/piso_magisterio.yml.")
    temp = sum(temporarios.values())
    if temp:
        q.notas.append(f"Temporários abaixo do piso proporcional no último mês de cada ano: {temp} (fora da contagem: "
                       "a planilha às vezes traz o salário de referência no lugar do vencimento deles).")
    parte.quadros.append(q)
    por_ano: dict[str, list[dict]] = defaultdict(list)
    for m in meses:
        if m["abaixo"]:
            por_ano[m["competencia"][:4]].append(m)
    for ano, lista in sorted(por_ano.items()):
        ult = max(lista, key=lambda m: (m["competencia"], m["abaixo"]))
        meses_abaixo = sorted({m["competencia"] for m in lista})
        parte.fichas.append(emitir(
            codigo=f"PES-PISO-MAGISTERIO-{ano}",
            familia=Familia.PES,
            titulo="Vencimento inicial do magistério abaixo do piso nacional proporcional",
            gravidade=regra.gravidade,
            como_deveria=(f"{regra.titulo}: em {ano} o piso é {moeda(ult['piso_40h'])} para 40 horas semanais, "
                          f"proporcional à jornada (Lei 11.738/2008, art. 2º, §§ 1º e 3º)."),
            norma=regra.norma,
            como_esta=(f"Em {len(meses_abaixo)} mês(es) de {ano} ({meses_abaixo[0]} a {meses_abaixo[-1]}) o menor "
                       f"vencimento pago a efetivos do magistério ficou abaixo do piso proporcional. Em "
                       f"{ult['competencia']}, jornada de {ult['semanais']:g} horas: vencimento inicial de "
                       f"{moeda(ult['inicial'])} contra {moeda(ult['piso'])}; {ult['abaixo']} de {ult['n']} efetivos "
                       "abaixo do piso." + (f" O vencimento inicial pago é o de {ult['quem']}." if ult.get("quem")
                                            else "")),
            niveis=[Nivel.B],
            providencia=("Pedir à Secretaria de Educação a tabela de vencimentos do magistério de cada ano, com a lei "
                         "que a fixou, e a explicação de como o piso nacional é cumprido (complemento, abono ou "
                         "vencimento)."),
            observacao=("indício, não acusação: o 'Valor Salário' da planilha é lido como o vencimento do cargo; a "
                        "tabela de vencimentos confirma"),
        ))


# -- jeton da JARI e do CADEP --------------------------------------------------------------------------------

def jetons(linhas: list[tuple], valor: float, sessoes: int) -> dict:
    """Os jetons da JARI e do CADEP por mês: quantos conselheiros, quantos no teto, quantos acima e quantos
    pagos em folha que não é a mensal. ``outros`` soma os jetons dos demais colegiados (sem regra no mapa)."""
    teto = round(valor * sessoes, 2)
    meses: dict[str, Counter] = defaultdict(Counter)
    outros: dict[str, Counter] = defaultdict(Counter)
    pessoas: dict[str, dict[str, list]] = {}                     # por mês: quem ficou acima, no teto e fora
    for comp, orgao, _cargo, lot, folha, tipo, _carga, _sal, proventos, *resto in linhas:
        nome = (resto[0] if resto else None) or "nome não publicado"
        if _sem_acento(tipo) != "JETON":
            continue
        if not JARI_CADEP.search(_sem_acento(lot)):
            c = outros[_sem_acento(lot) or f"ORGAO {orgao}"]
            c["conselheiros"] += 1
            c["valor"] += float(proventos or 0)
            continue
        c = meses[comp]
        prov = float(proventos or 0)
        if folha != MENSAL:
            c["fora_da_mensal"] += 1
            c["valor_fora"] += prov
            pessoas.setdefault(comp, {"acima": [], "no_teto": [], "fora": []})["fora"].append((nome, prov, folha))
            continue
        c["conselheiros"] += 1
        c["valor"] += prov
        quem = pessoas.setdefault(comp, {"acima": [], "no_teto": [], "fora": []})
        if prov > teto + 0.01:
            c["acima"] += 1
            c["excesso"] += prov - teto
            quem["acima"].append((nome, prov, folha))
        elif abs(prov - teto) <= 0.01:
            c["no_teto"] += 1
            quem["no_teto"].append((nome, prov, folha))
    return {"teto": teto, "meses": dict(meses), "outros": dict(outros), "pessoas": pessoas}


def _jeton(base: Base, parte: Parte) -> None:
    regra = base.mapa.regra("JETON")
    valor, sessoes = float(regra.valor), int(regra.get("sessoes_por_mes", 0) or 0)
    if not sessoes:
        return
    r = jetons(_linhas(base, "tipo_admissao = 'JETON'"), valor, sessoes)
    if not r["meses"] and not r["outros"]:
        return
    teto = r["teto"]
    q = Quadro(4, "Jeton da JARI e do CADEP por mês",
               "Folha por servidor de Goiânia: os pagamentos com tipo de admissão JETON da JARI e do CADEP "
               "(Secretaria de Engenharia de Trânsito e, antes, Mobilidade).",
               ["Mês", "Conselheiros pagos", "No teto", "Acima do teto", "Total pago", "Jeton em 13º ou férias"],
               regra=f"JETON: {moeda(valor)} por sessão, até {sessoes} sessões no mês (teto de {moeda(teto)}; "
                     f"{regra.norma}).")
    for comp, c in sorted(r["meses"].items()):
        ruim = c["acima"] or c["fora_da_mensal"]
        q.linhas.append(Linha(comp, [str(c["conselheiros"]), str(c["no_teto"]), str(c["acima"]), moeda(c["valor"]),
                                     str(c["fora_da_mensal"])], Selo.VERMELHO if ruim else Selo.AZUL,
                              base.coleta("folha_goiania")))
    for lot, c in sorted(r["outros"].items()):
        q.notas.append(f"Outro colegiado com jeton, sem regra no mapa legal: {lot.title()}, {c['conselheiros']} "
                       f"pagamentos somando {moeda(c['valor'])} no período.")
    parte.quadros.append(q)
    meses, pessoas = r["meses"], r["pessoas"]
    acima = {m: c for m, c in meses.items() if c["acima"]}
    if acima:
        exc = sum(c["excesso"] for c in acima.values())
        parte.fichas.append(emitir(
            codigo=f"PES-JETON-ACIMA-{max(acima)[:4]}", familia=Familia.PES,
            titulo="Jeton da JARI ou do CADEP acima do teto da lei", gravidade=regra.gravidade,
            como_deveria=f"{regra.titulo}: até {sessoes} sessões de {moeda(valor)} no mês ({moeda(teto)}).",
            norma=regra.norma,
            como_esta=(f"{sum(c['acima'] for c in acima.values())} pagamentos acima do teto em {len(acima)} mês(es) "
                       f"({min(acima)} a {max(acima)}), com excesso somado de {moeda(exc)}: "
                       + "; ".join(f"{m}, {n}, {moeda(v)}" for m in sorted(acima)
                                   for n, v, _f in sorted(pessoas.get(m, {}).get("acima", []))) + "."),
            niveis=[Nivel.B],
            providencia="Pedir as atas das sessões e a folha de jetons dos meses apontados, por conselheiro.",
            observacao="valor pago acima do teto da própria lei"))
    cheios = sorted(m for m, c in meses.items() if c["conselheiros"] >= 3 and c["no_teto"] == c["conselheiros"])
    if cheios:
        n = max(meses[m]["conselheiros"] for m in cheios)
        parte.fichas.append(emitir(
            codigo=f"PES-JETON-TETO-{cheios[-1][:4]}", familia=Familia.PES,
            titulo="Todos os conselheiros da JARI e do CADEP recebem o jeton máximo, todo mês",
            gravidade="media",
            como_deveria=(f"{regra.titulo}: o jeton paga a sessão realizada; cada conselheiro recebe pelo número de "
                          f"sessões de que participou, até {sessoes} no mês."),
            norma=regra.norma,
            como_esta=(f"Em {len(cheios)} mês(es) ({cheios[0]} a {cheios[-1]}) todos os conselheiros pagos (até {n} no "
                       f"mês) receberam exatamente o teto de {moeda(teto)}, como se cada um tivesse ido a {sessoes} "
                       f"sessões, todo mês. Em {cheios[-1]}: "
                       + ", ".join(sorted(n for n, _v, _f in pessoas.get(cheios[-1], {}).get("no_teto", []))) + "."),
            niveis=[Nivel.B],
            providencia=("Pedir as atas e as listas de presença das sessões da JARI e do CADEP desses meses e a "
                         "folha de jetons por conselheiro e sessão."),
            observacao="indício, não acusação: o teto pago a todos sugere valor fixo, sem ligação com as sessões"))
    fora = {m: c for m, c in meses.items() if c["fora_da_mensal"]}
    if fora:
        parte.fichas.append(emitir(
            codigo=f"PES-JETON-13-{max(fora)[:4]}", familia=Familia.PES,
            titulo="Jeton pago em folha de 13º, férias ou diferença", gravidade="media",
            como_deveria="O jeton paga a sessão; não gera 13º nem férias.", norma=regra.norma,
            como_esta=(f"{sum(c['fora_da_mensal'] for c in fora.values())} pagamentos de jeton da JARI e do CADEP em "
                       f"folha que não é a mensal, em {len(fora)} mês(es), somando "
                       f"{moeda(sum(c['valor_fora'] for c in fora.values()))}: "
                       + "; ".join(f"{m}, {n}, {moeda(v)} ({f})" for m in sorted(fora)
                                   for n, v, f in sorted(pessoas.get(m, {}).get("fora", []))) + "."),
            niveis=[Nivel.B],
            providencia="Pedir a folha de jetons desses meses com o fundamento de cada pagamento fora da folha mensal.",
            observacao="indício, não acusação"))
