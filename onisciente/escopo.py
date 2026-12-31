"""O escopo do Onisciente: os exercícios de 2024 em diante.

Decisão do usuário, 28/11/2026, 12:10Z (``config/decisoes_usuario.yml``, R-01), nas palavras dele:
"Quero somente dados de 2024, 2025 e 2026". Substitui a série histórica desde 2019.

O começo do escopo vem do ``primeiro_exercicio`` do alvo (``alvos/*.toml``), como sempre veio, com um
piso: a decisão. Um alvo que pedir ano anterior ao piso fica no piso (a trava em ``testes/test_escopo.py``
também falha). Quem precisa do começo lê daqui: a agenda (a série e cada janela), o ``historico`` (o
intervalo dos motores e o padrão do ``--desde``), o recorte do banco, a Máquina do tempo e a projeção.

O escopo não tem fim: em 31/12/2026 o usuário decidiu que 2027 continua (``config/decisoes_usuario.yml``, R-02).
Quem precisa da lista de exercícios lê ``exercicios()``, que acompanha o calendário; nenhum módulo escreve os anos.
"""

from __future__ import annotations

import re
import tomllib
from datetime import date
from pathlib import Path

from . import RAIZ

PISO = 2024                       # decisão R-01 do usuário (28/11/2026)
DECISAO = "R-01"
TEXTO_DA_DECISAO = "Quero somente dados de 2024, 2025 e 2026"
ALVO_PADRAO = RAIZ / "alvos" / "goiania.toml"
_MES = re.compile(r"^\d{4}-\d{2}$")


def primeiro_exercicio(alvo: Path | None = None) -> int:
    """O primeiro exercício do escopo: o ``primeiro_exercicio`` do alvo, nunca antes do piso da decisão."""
    try:
        ano = int(tomllib.loads(Path(alvo or ALVO_PADRAO).read_text(encoding="utf-8")).get("primeiro_exercicio"))
    except (OSError, TypeError, ValueError):
        return PISO
    return max(ano, PISO)


def inicio(alvo: Path | None = None) -> str:
    """O primeiro mês do escopo (``AAAA-MM``): janeiro do primeiro exercício."""
    return f"{primeiro_exercicio(alvo):04d}-01"


def exercicios(hoje: date | None = None, alvo: Path | None = None) -> list[int]:
    """Os exercícios do escopo até o ano corrente (decisão R-02: 2027 entra em janeiro, sem mexer em código)."""
    comeco = primeiro_exercicio(alvo)
    return list(range(comeco, max(comeco, (hoje or date.today()).year) + 1))


def no_escopo(mes_ou_ano, alvo: Path | None = None) -> bool:
    """Se um mês (``AAAA-MM``), um dia (``AAAA-MM-DD``) ou um ano está no escopo."""
    texto = str(mes_ou_ano)
    if not re.match(r"^\d{4}", texto):
        return True               # sem ano legível não é período: quem chama decide
    return int(texto[:4]) >= primeiro_exercicio(alvo)


def limitar(desde: str, ate: str, alvo: Path | None = None) -> tuple[str, str] | None:
    """O intervalo cortado no começo do escopo; None quando ele termina antes do escopo."""
    comeco = inicio(alvo)
    if ate < comeco:
        return None
    return max(desde, comeco), ate


def exercicios_fechados(ate: date, alvo: Path | None = None) -> list[int]:
    """Os exercícios do escopo já encerrados em ``ate`` (os que podem ter RREO do 6º bimestre)."""
    return list(range(primeiro_exercicio(alvo), ate.year))


def validar_mes(mes: str) -> str:
    if not _MES.match(mes or ""):
        raise ValueError(f"mês no formato AAAA-MM: {mes!r}")
    return mes
