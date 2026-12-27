"""O que se sabe de cada entidade que recebeu emenda, além do cadastro: o e-mail da base da Receita e o Mapa das OSCs do Ipea.

Pedido do titular de 25/12/2026. O espelho da Receita que o robô consulta um CNPJ por vez não traz o e-mail; a base mensal
traz. A leitura dela é de ``coletores.emendas_contatos``. O Mapa das OSCs traz a área de atuação e as certificações.

Pedido do titular de 26/12/2026: o contato que a própria entidade declarou no espelho da emenda, no processo do SEI da
Prefeitura. A pesquisa pública do SEI pede o código da imagem, então a leitura é feita com ele no navegador e o resultado
fica em ``contatos_espelho.json``: só o contato da entidade, com o processo, o documento e a data de onde saiu.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .. import RAIZ

CONTATOS = RAIZ / "dados" / "onisciente" / "emendas" / "contatos_receita.json"
MAPA = RAIZ / "dados" / "onisciente" / "emendas" / "mapa_oscs.json"
OUTRAS = RAIZ / "dados" / "onisciente" / "emendas" / "contatos_outras_fontes.json"
ESPELHO = RAIZ / "dados" / "onisciente" / "emendas" / "contatos_espelho.json"
PAGINA_DO_SEI = ("https://sei.goiania.go.gov.br/sei/modulos/pesquisa/md_pesq_processo_pesquisar.php"
                 "?acao_externa=protocolo_pesquisar&acao_origem_externa=protocolo_pesquisar&id_orgao_acesso_externo=0")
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


def espelhos() -> dict[str, dict]:
    """CNPJ -> o contato que a entidade declarou no espelho mais novo da emenda dela, no SEI da Prefeitura."""
    return {x["cnpj"]: x for x in _ler(ESPELHO).get("linhas") or []}


def outras_fontes() -> dict[str, dict]:
    """CNPJ -> o contato ou o presidente que outra página pública traz, com o endereço da página (pedido do titular de 26/12/2026:
    completar o que faltou na Receita e no espelho)."""
    return {x["cnpj"]: x for x in _ler(OUTRAS).get("linhas") or []}


def leitura_das_outras() -> dict:
    return {k: v for k, v in _ler(OUTRAS).items() if k != "linhas"}


def consulta_ao_sei() -> dict:
    """Quantos processos foram abertos, quantos têm espelho e o que ficou de fora, com a data da leitura."""
    d = _ler(ESPELHO)
    return {k: v for k, v in d.items() if k != "linhas"}


def _digitos(t) -> str:
    return re.sub(r"\D", "", str(t or ""))


def difere_da_receita(telefones: list[str], email: list[str], da_receita: str, email_da_receita: str) -> list[str]:
    """O que o espelho traz e a Receita traz diferente. Telefone igual é o que termina nos mesmos oito números: a base
    da Receita guarda parte dos celulares sem o nono dígito. Se um dos dois lados está vazio, não há divergência."""
    out = []
    r = {_digitos(t)[-8:] for t in str(da_receita or "").split("/") if _digitos(t)}
    if telefones and r and not r & {_digitos(t)[-8:] for t in telefones}:
        out.append("telefone")
    if email and email_da_receita and email_da_receita.strip().lower() not in {e.lower() for e in email}:
        out.append("e-mail")
    return out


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
