"""O que se sabe de cada entidade que recebeu emenda, além do cadastro: o e-mail da base da Receita e o Mapa das OSCs do Ipea.

Pedido do titular de 25/12/2026. O espelho da Receita que o robô consulta um CNPJ por vez não traz o e-mail; a base mensal
traz. A leitura dela é de ``coletores.emendas_contatos``. O Mapa das OSCs traz a área de atuação e as certificações.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .. import RAIZ

CONTATOS = RAIZ / "dados" / "onisciente" / "emendas" / "contatos_receita.json"
MAPA = RAIZ / "dados" / "onisciente" / "emendas" / "mapa_oscs.json"
PAGINA_DO_MAPA = "https://mapaosc.ipea.gov.br/base-dados"


@lru_cache(maxsize=4)
def _ler(arq: Path) -> dict:
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def chato(texto) -> str:
    from .emendas import chato as c
    return c(texto)


def contatos() -> dict[str, dict]:
    """CNPJ -> o e-mail e os telefones que a base mensal da Receita traz."""
    return {x["cnpj"]: x for x in _ler(CONTATOS).get("linhas") or []}


def contato_lido_em() -> str:
    b = str(_ler(CONTATOS).get("data_base") or "")
    return f"{b[5:7]}/{b[:4]}" if b else ""


def _dia(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def cebas() -> dict[str, list[str]]:
    """CNPJ -> o certificado de entidade beneficente, com a vigência da última lista que os ministérios publicaram no Mapa.

    A lista é de 04/12/2024: a vigência que já acabou aparece como tal, porque a renovação posterior não está publicada nela."""
    from .emendas import _captura
    c = _captura("cebas")
    out: dict[str, list[str]] = {}
    for x in c.get("linhas") or []:
        out.setdefault(x["cnpj"], []).append(f"CEBAS da {x['area']}, até {_dia(x['ate'])} na lista de {_dia(c['data_base'])}")
    return out


def mapa() -> dict[str, dict]:
    """CNPJ -> {ar: áreas de atuação, ce: certificações}, como o Ipea publica."""
    out = {x["cnpj"]: {"ar": x["ar"]} for x in _ler(MAPA).get("linhas") or []}
    for c, ce in cebas().items():
        out.setdefault(c, {})["ce"] = ce
    return out


def mapa_lido_em() -> str:
    return str(_ler(MAPA).get("data_base") or "")
