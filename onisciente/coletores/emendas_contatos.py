"""O e-mail, os telefones e a área de atuação de quem recebeu emenda (pedido do titular de 25/12/2026).

    python -m onisciente.coletores.emendas_contatos --so receita
    python -m onisciente.coletores.emendas_contatos --so mapa

Duas bases públicas, lidas uma vez por mês pelo fluxo ``onisciente-emendas-contatos.yml``, só para os CNPJs que o arquivo
``emendas.json`` do painel já traz:

* a base mensal do CNPJ, da Receita Federal (``Estabelecimentos0..9.zip``): é a única via que traz o e-mail; os espelhos
  que o robô consulta um CNPJ por vez deixam o campo vazio;
* a base geral do Mapa das Organizações da Sociedade Civil, do Ipea: as áreas de atuação de cada entidade.

Leitura que falha não apaga a anterior: o arquivo só é trocado quando a base inteira foi lida.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Iterable

from .. import RAIZ
from . import cnpj as rf

PASTA = RAIZ / "dados" / "onisciente" / "emendas"
EMENDAS = RAIZ / "docs" / "onisciente" / "app" / "emendas.json"
MAPA = "https://mapaosc.ipea.gov.br/"
_BASE_DO_MAPA = re.compile(r"download/(\d{4})(\d\d)(\d\d)_MOSC_baseDivulgacao\.csv")
AREAS = {"Area_Assistencia_social": "Assistência social", "Area_Associacoes_patronais_e_profissionais": "Associações patronais e profissionais",
         "Area_Cultura_e_recreacao": "Cultura, esporte e recreação", "Area_Desenvolvimento_e_defesa_de_direitos_e_interesses": "Desenvolvimento e defesa de direitos",
         "Area_Educacao_e_pesquisa": "Educação e pesquisa", "Area_Outras_atividades_associativas": "Outras atividades associativas",
         "Area_Religiao": "Religião", "Area_Saude": "Saúde"}


def alvo(arq: Path = EMENDAS) -> set[str]:
    """Os CNPJs de quem aparece nas emendas do painel."""
    return {c for c in json.loads(arq.read_text(encoding="utf-8"))["entidades"] if rf.cnpj_valido(c)}


def linha_da_receita(e: dict) -> dict:
    """O contato de um estabelecimento, como a base o traz, com o hash dos campos lidos."""
    tel = [t for t in (rf.telefone(e.get("ddd1"), e.get("telefone1")), rf.telefone(e.get("ddd2"), e.get("telefone2"))) if t]
    x = {"cnpj": rf.so_cnpj(e["cnpj_basico"] + e["cnpj_ordem"] + e["cnpj_dv"]), "email": (e.get("email") or "").strip().lower(), "telefone": ",".join(tel)}
    return x | {"sha256": hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}


def _baixar(url: str, destino: Path, cabecalhos: dict | None = None, vezes: int = 5) -> str:
    """Baixa com novas tentativas: os dois servidores derrubam a conexão quando estão cheios. Devolve o erro, ou vazio."""
    erro = ""
    for n in range(vezes):
        ok, _tam, erro = rf.baixar(url, destino, cabecalhos=cabecalhos)
        if ok:
            return ""
        time.sleep(15 * (n + 1))
    return erro or "sem resposta"


def ler_receita(cnpjs: Iterable[str], pasta: Path, *, juntos: int = 5) -> tuple[str, list[dict], list[str]]:
    """(mês da base, linhas, erros) dos dez arquivos de estabelecimentos."""
    procurados = {c for c in cnpjs}
    raizes, porta, mes = {c[:8] for c in procurados}, None, ""
    for porta in rf.portas():
        texto, _erro = rf.listar(porta)
        if meses := rf.meses_da_listagem(texto):
            mes = meses[-1]
            break
    if not mes:
        return "", [], ["a Receita não respondeu a lista dos meses"]

    def um(i: int) -> tuple[list[dict], str]:
        arq = pasta / f"Estabelecimentos{i}.zip"
        if erro := _baixar(porta.url(mes, arq.name), arq, porta.cabecalhos):
            return [], f"{arq.name}: {erro}"
        try:
            return [x for e in rf.linhas_do_zip(arq, rf.ESTABELECIMENTOS, raizes) if (x := linha_da_receita(e))["cnpj"] in procurados], ""
        finally:
            arq.unlink(missing_ok=True)

    with ThreadPoolExecutor(juntos) as ex:
        lidos = list(ex.map(um, range(10)))
    return mes, sorted((x for ls, _e in lidos for x in ls), key=lambda x: x["cnpj"]), [e for _l, e in lidos if e]


def linhas_do_mapa(linhas: Iterable[dict], cnpjs: Iterable[str]) -> list[dict]:
    """As áreas de atuação de cada CNPJ procurado, na base geral do Ipea."""
    procurados, out = set(cnpjs), {}
    for x in linhas:
        c = re.sub(r"\D", "", x.get("cnpj") or "").zfill(14)
        if c in procurados and (ar := [n for k, n in AREAS.items() if (x.get(k) or "").strip() == "1"]):
            out[c] = {"cnpj": c, "ar": ar}
    return [out[c] for c in sorted(out)]


def ler_mapa(cnpjs: Iterable[str], pasta: Path) -> tuple[str, list[dict], list[str]]:
    from .base import AGENTE
    try:
        with urllib.request.urlopen(urllib.request.Request(MAPA + "base-dados", headers={"User-Agent": AGENTE}), timeout=90) as r:  # noqa: S310
            achado = _BASE_DO_MAPA.search(r.read().decode("utf-8", "replace"))
    except OSError as e:
        return "", [], [f"a página das bases não respondeu: {e}"]
    if not achado:
        return "", [], ["a página não traz mais o arquivo da base geral"]
    arq = pasta / "mapa.csv"
    if erro := _baixar(MAPA + achado[0], arq):
        return "", [], [f"base geral: {erro}"]
    with open(arq, encoding="utf-8", errors="replace", newline="") as f:
        cab = f.readline()
        f.seek(0)
        linhas = linhas_do_mapa(csv.DictReader(f, delimiter=max(";,|\t", key=cab.count)), cnpjs)
    arq.unlink(missing_ok=True)
    return f"{achado[3]}/{achado[2]}/{achado[1]}", linhas, []


def gravar(nome: str, fonte: str, pagina: str, base: str, linhas: list[dict], erros: list[str], pasta: Path = PASTA) -> bool:
    if erros or not linhas:
        print(f"{nome}: mantida a leitura anterior. " + "; ".join(erros or ["nenhuma linha"]))
        return False
    pasta.mkdir(parents=True, exist_ok=True)
    corpo = {"fonte": fonte, "pagina": pagina, "data_base": base, "lida_em": date.today().isoformat(), "linhas": linhas}
    saida = io.StringIO()
    json.dump(corpo, saida, ensure_ascii=False, separators=(",", ":"))
    (pasta / nome).write_text(saida.getvalue() + "\n", encoding="utf-8")
    print(f"{nome}: {len(linhas)} entidades, base de {base}")
    return True


FONTE_RECEITA = "Receita Federal, dados abertos do CNPJ (arquivo mensal)"
FONTE_MAPA = "Mapa das Organizações da Sociedade Civil, do Ipea (base geral)"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="o contato e a área de atuação de quem recebeu emenda")
    p.add_argument("--so", choices=("receita", "mapa"), required=True)
    a = p.parse_args(argv)
    cnpjs = alvo()
    with tempfile.TemporaryDirectory() as tmp:
        if a.so == "receita":
            ok = gravar("contatos_receita.json", FONTE_RECEITA, "https://arquivos.receitafederal.gov.br/", *ler_receita(cnpjs, Path(tmp)))
        else:
            ok = gravar("mapa_oscs.json", FONTE_MAPA, MAPA + "base-dados", *ler_mapa(cnpjs, Path(tmp)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
