"""As respostas cruas das coletas (os "brutos") levadas ao painel publicado, para a dica abrir o original.

Cada rodada da agenda (``.github/workflows/onisciente-agenda-*.yml``) e a coleta histórica guardam as respostas
cruas que leram num artefato da execução (``actions/upload-artifact``, nome terminado em ``-brutos``). O fluxo de
publicação do painel (``publicar-painel.yml``) baixa os artefatos mais recentes de cada um (``baixar``) e monta o
site com ``--brutos`` (``onisciente.site``): cada número cuja fonte tem impressão digital (``h``, o sha256 que o
banco registrou da resposta) ganha a cópia da resposta ao lado da página, e o clique da dica abre a cópia
(``c: 1``), só quando o sha256 do arquivo bate com o do banco (``publicar_copias``). Resposta que não bate, que
não está em nenhum artefato ou que passa de ``LIMITE_COPIA`` fica como estava: o clique abre o endereço lido.

O endereço lido continua na fonte, em ``o``, para quem quiser conferir a cópia com a fonte de hoje.

Uso no fluxo:
    python -m onisciente.brutos baixar --destino "$RUNNER_TEMP/brutos"     (GH_TOKEN e GITHUB_REPOSITORY)
    python -m onisciente.site --saida _site --brutos "$RUNNER_TEMP/brutos"
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FLUXOS = RAIZ / ".github" / "workflows"
API = "https://api.github.com"
SUFIXO = "-brutos"
# O mesmo limite das telas (onisciente/telas/originais.py, LIMITE_COPIA): resposta maior fica só com o endereço.
LIMITE_COPIA = 2_000_000
POR_NOME = 7                       # execuções guardadas de cada artefato (a retenção é de 14 dias)
LIMITE_ARTEFATO = 600_000_000      # bytes: artefato maior (uma coleta histórica inteira) não é baixado
PASTA_COPIAS = "originais"
_FONTES = re.compile(r'(<script type="application/json" id="d-fontes">)(.*?)(</script>)', re.S)
_TELA = re.compile(r'(<script type="application/json" id="d-tela">)(.*?)(</script>)', re.S)


# --- Quais artefatos -------------------------------------------------------------------------------------

def nomes_dos_artefatos(fluxos: Path = FLUXOS) -> list[str]:
    """Os nomes dos artefatos de respostas cruas que os fluxos da coleta guardam (``upload-artifact`` com
    nome terminado em ``-brutos``), lidos dos próprios fluxos: fluxo novo da agenda entra sozinho."""
    nomes: set[str] = set()
    for arq in sorted(Path(fluxos).glob("*.yml")):
        texto = arq.read_text(encoding="utf-8")
        for bloco in re.split(r"\n\s*-\s+(?=name:|uses:|id:|if:|run:)", texto):
            if "actions/upload-artifact" not in bloco:
                continue
            m = re.search(r"\n\s+name:\s*['\"]?([A-Za-z0-9._-]+" + re.escape(SUFIXO) + r")['\"]?\s*$", bloco, re.M)
            if m:
                nomes.add(m.group(1))
    return sorted(nomes)


def escolher(artefatos: list[dict], nomes: list[str], *, por_nome: int = POR_NOME,
             limite: int = LIMITE_ARTEFATO) -> list[dict]:
    """Dos artefatos que a API lista, os que vale baixar: os de nome conhecido, não expirados, até ``limite``
    bytes, os ``por_nome`` mais recentes de cada nome, do mais antigo ao mais recente (o mais recente é
    extraído por último, e um arquivo de mesmo nome fica com a versão dele)."""
    por: dict[str, list[dict]] = {}
    for a in artefatos:
        if a.get("name") not in nomes or a.get("expired") or int(a.get("size_in_bytes") or 0) > limite:
            continue
        por.setdefault(a["name"], []).append(a)
    saida: list[dict] = []
    for nome in sorted(por):
        lista = sorted(por[nome], key=lambda a: (a.get("created_at") or "", a.get("id") or 0), reverse=True)
        saida += lista[:por_nome]
    return sorted(saida, key=lambda a: (a.get("created_at") or "", a.get("id") or 0))


# --- Baixar (só no fluxo, com rede) ---------------------------------------------------------------------

class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):   # noqa: D401 - interface do urllib
        return None


def _pedir(url: str, token: str) -> bytes:
    """GET na API do GitHub. O download de um artefato responde 302 para um endereço assinado de outro
    servidor, que recusa o cabeçalho de autorização: o redirecionamento é seguido à mão, sem ele."""
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "Accept": "application/vnd.github+json",
                                               "X-GitHub-Api-Version": "2022-11-28",
                                               "User-Agent": "onisciente-publicar-painel"})
    abrir = urllib.request.build_opener(_SemRedirecionar)
    try:
        with abrir.open(req, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            destino = e.headers["Location"]
            mesmo = urllib.parse.urlparse(destino).netloc == urllib.parse.urlparse(url).netloc
            novo = urllib.request.Request(destino, headers={"User-Agent": "onisciente-publicar-painel",
                                                            **({"Authorization": f"Bearer {token}"} if mesmo else {})})
            with urllib.request.urlopen(novo, timeout=600) as r:
                return r.read()
        raise


def listar(repo: str, token: str, nome: str) -> list[dict]:
    url = f"{API}/repos/{repo}/actions/artifacts?per_page=100&name={urllib.parse.quote(nome)}"
    return list(json.loads(_pedir(url, token)).get("artifacts") or [])


def extrair(conteudo: bytes, destino: Path) -> int:
    """Extrai o zip de um artefato em ``destino`` (sem subpastas: a resposta crua tem nome plano). Devolve
    quantos arquivos saíram."""
    destino.mkdir(parents=True, exist_ok=True)
    n = 0
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            nome = Path(info.filename).name
            if not nome or nome.startswith("."):
                continue
            with z.open(info) as origem, open(destino / nome, "wb") as alvo:
                shutil.copyfileobj(origem, alvo)
            n += 1
    return n


def baixar(destino: Path, repo: str, token: str, nomes: list[str] | None = None, *,
           por_nome: int = POR_NOME) -> dict:
    """Baixa e extrai os artefatos de respostas cruas mais recentes em ``destino``. Falha de um artefato não
    para os outros: fica anotada no resumo, e a página sai assim mesmo (só sem aquelas cópias)."""
    nomes = nomes if nomes is not None else nomes_dos_artefatos()
    resumo: dict = {"nomes": nomes, "baixados": [], "falhas": [], "arquivos": 0}
    todos: list[dict] = []
    for nome in nomes:
        try:
            todos += listar(repo, token, nome)
        except Exception as e:  # noqa: BLE001 - a publicação segue sem os originais daquele fluxo
            resumo["falhas"].append(f"{nome}: {e}")
    for a in escolher(todos, nomes, por_nome=por_nome):
        try:
            n = extrair(_pedir(a["archive_download_url"], token), Path(destino))
        except Exception as e:  # noqa: BLE001
            resumo["falhas"].append(f"{a.get('name')} ({a.get('id')}): {e}")
            continue
        resumo["baixados"].append({"nome": a.get("name"), "id": a.get("id"), "criado": a.get("created_at"),
                                   "arquivos": n})
        resumo["arquivos"] += n
    return resumo


# --- Publicar as cópias que batem --------------------------------------------------------------------------

def indice_por_hash(pasta: Path, limite: int = LIMITE_COPIA) -> dict[str, Path]:
    """sha256 -> arquivo, para as respostas cruas de até ``limite`` bytes."""
    saida: dict[str, Path] = {}
    if not pasta or not Path(pasta).is_dir():
        return saida
    for arq in sorted(Path(pasta).rglob("*")):
        if arq.is_file() and arq.stat().st_size <= limite:
            saida.setdefault(hashlib.sha256(arq.read_bytes()).hexdigest(), arq)
    return saida


def _json_seguro(obj) -> str:
    # O mesmo de onisciente/telas/base.py (json_seguro), sem importar as telas inteiras no fluxo leve.
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def publicar_copias(site: Path, brutos: Path, *, prefixo: str = PASTA_COPIAS + "/") -> dict:
    """Leva ao site as cópias das respostas cruas cujo sha256 bate com a impressão digital de uma fonte.

    Em cada página do painel (os ``.html`` da raiz do site), a fonte com ``h`` igual ao sha256 de uma resposta
    crua passa a abrir a cópia (``u`` = ``originais/<sha256>``, ``c`` = 1) e guarda o endereço lido em ``o``. A
    cópia é gravada uma vez em ``originais/``. Fonte sem resposta que bata fica como estava."""
    site = Path(site)
    indice = indice_por_hash(brutos)
    resumo = {"respostas": len(indice), "copias": 0, "fontes": 0, "paginas": 0}
    if not indice:
        return resumo
    copiadas: set[str] = set()

    def copia(h: str) -> str:
        if h not in copiadas:
            (site / PASTA_COPIAS).mkdir(parents=True, exist_ok=True)
            alvo = site / PASTA_COPIAS / h
            if not alvo.exists():
                shutil.copyfile(indice[h], alvo)
            copiadas.add(h)
        return prefixo + h

    for pagina in sorted(site.glob("*.html")):
        texto = pagina.read_text(encoding="utf-8")
        mudou = False

        def fontes(m: re.Match) -> str:
            nonlocal mudou
            dados = json.loads(m.group(2))
            for f in dados.values():
                h = f.get("h") if isinstance(f, dict) else None
                if not h or h not in indice or f.get("c"):
                    continue
                if f.get("u"):
                    f["o"] = f["u"]
                f["u"], f["c"] = copia(h), 1
                resumo["fontes"] += 1
                mudou = True
            return m.group(1) + _json_seguro(dados) + m.group(3)

        def tela(m: re.Match) -> str:
            nonlocal mudou
            dados = json.loads(m.group(2))
            for e in ((dados.get("hashes") or []) if isinstance(dados, dict) else []):
                if e.get("t") == "resposta" and e.get("h") in indice:
                    e["u"] = copia(e["h"])
                    mudou = True
            return m.group(1) + _json_seguro(dados) + m.group(3)

        novo = _TELA.sub(tela, _FONTES.sub(fontes, texto))
        if mudou:
            pagina.write_text(novo, encoding="utf-8")
            resumo["paginas"] += 1
    resumo["copias"] = len(copiadas)
    return resumo


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m onisciente.brutos", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("baixar", help="baixa os artefatos de respostas cruas mais recentes (precisa de GH_TOKEN)")
    b.add_argument("--destino", type=Path, required=True)
    b.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    b.add_argument("--por-nome", type=int, default=POR_NOME)
    sub.add_parser("nomes", help="lista os artefatos de respostas cruas que os fluxos guardam")
    a = ap.parse_args(argv)
    if a.cmd == "nomes":
        print("\n".join(nomes_dos_artefatos()))
        return 0
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not (token and a.repo):
        print("Sem GH_TOKEN ou repositório: nenhuma resposta crua baixada; o painel sai só com os endereços lidos.",
              file=sys.stderr)
        Path(a.destino).mkdir(parents=True, exist_ok=True)
        return 0
    r = baixar(a.destino, a.repo, token, por_nome=a.por_nome)
    print(f"{len(r['baixados'])} artefato(s) de respostas cruas baixado(s) ({r['arquivos']} arquivos) em {a.destino}"
          + (f"; falhas: {'; '.join(r['falhas'])}" if r["falhas"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
