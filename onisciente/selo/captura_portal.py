"""Leitura do portal da transparência feita no navegador (escolha E17).

O portal de Goiânia é um hub WordPress que embute, em iframe, o NucleoGov e os sistemas www10; o dado só
aparece depois do JavaScript. A sondagem do robô lê o HTML cru e procura termos: no hub os termos não
estão e o verificador marcava "não atendido" onde o dado existe. A leitura no navegador (o mesmo que o
avaliador humano do PNTP faz) fica guardada em ``dados/onisciente/capturas/portal_goiania_<data>.json``
com fatos por critério, não notas: onde está, se há dado de fato, a data mais nova, os anos, os
formatos de exportação e os campos de filtro. Daqui saem os itens pelas mesmas regras E04 a E08.

Quando a captura cobre o critério, ela prevalece sobre a sondagem por termos; o resto segue igual.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .. import RAIZ
from .matriz import Criterio

PASTA = RAIZ / "dados" / "onisciente" / "capturas"
ABERTOS = {"csv", "json", "xml", "ods", "txt"}
QUALQUER = ABERTOS | {"pdf", "xls", "xlsx", "doc", "docx", "zip"}
EXIGE_DADO = ("atualidade", "serie_historica", "gravacao", "filtro")


@dataclass(frozen=True)
class Captura:
    lida_em: date
    lida_por: str
    arquivo: str
    criterios: dict[str, dict]


def carregar(pasta: Path = PASTA) -> Captura | None:
    """A captura mais nova do portal, ou ``None`` se não houver."""
    arquivos = sorted(Path(pasta).glob("portal_goiania_*.json"))
    if not arquivos:
        return None
    d = json.loads(arquivos[-1].read_text(encoding="utf-8"))
    return Captura(date.fromisoformat(d["lida_em"]), d.get("lida_por", ""), arquivos[-1].name,
                   {r["criterio"]: r for r in d["criterios"]})


def _data(texto: str | None) -> date | None:
    try:
        return date.fromisoformat(texto) if texto else None
    except ValueError:
        return None


def _atualidade(c: Criterio, reg: dict, leitura: str, lida_em: date) -> bool:
    """E05. Na oficial vale o juízo do leitor sobre o prazo do critério (relatório do último período vencido,
    responsáveis atuais), e na falta dele a data mais nova dentro do prazo; na restritiva, receita e despesa
    (dimensões 3 e 4) precisam de dado com no máximo 7 dias."""
    quando = _data(reg.get("atualizado_em"))
    limite = c.atualidade_dias or 30
    if leitura == "restritiva" and int(c.dimensao) in (3, 4):
        return quando is not None and (lida_em - quando).days <= 7
    if reg.get("atual") is not None:
        return bool(reg["atual"])
    return quando is not None and (lida_em - quando).days <= limite


def itens(c: Criterio, reg: dict, leitura: str, lida_em: date) -> tuple[dict[str, bool | None], list[str]]:
    """Itens do critério pela leitura no navegador, e a nota que explica."""
    nota = [f"lido no navegador em {lida_em:%d/%m/%Y}: {reg.get('obs', '').strip()}".rstrip(": ")]
    if not reg.get("encontrado"):
        return {i: False for i in c.itens}, nota
    tem_dado = bool(reg.get("tem_dado"))
    if leitura == "restritiva" and not tem_dado and any(i in c.itens for i in EXIGE_DADO):
        return {i: False for i in c.itens}, nota + ["a página traz o nome do dado, mas não o dado (E08)"]
    formatos = {f.lower().lstrip(".") for f in reg.get("formatos") or []}
    anos = {int(a) for a in reg.get("anos") or []}
    filtros = int(reg.get("filtros") or 0)
    saida: dict[str, bool | None] = {}
    for i in c.itens:
        if i == "disponibilidade":
            saida[i] = True if leitura == "oficial" else tem_dado or not any(x in c.itens for x in EXIGE_DADO)
        elif i == "atualidade":
            saida[i] = _atualidade(c, reg, leitura, lida_em)
        elif i == "serie_historica":
            y = lida_em.year
            exigidos = {y - 1, y - 2, y - 3} | ({y} if leitura == "restritiva" else set())
            saida[i] = exigidos <= anos
        elif i == "gravacao":
            saida[i] = bool(formatos & (ABERTOS if leitura == "restritiva" else QUALQUER))
        elif i == "filtro":
            saida[i] = filtros >= (2 if leitura == "restritiva" else 1)
        else:
            saida[i] = None
    return saida, nota
