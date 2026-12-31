"""O rastreio por hash em partes comprimidas: o que vai ao ramo é ``dados/onisciente/rastreio/*.jsonl.gz``.

Por quê: o ``rastreio.db`` passou de 95 MB em 03/12/2026 (execução 47162831494 da coleta histórica: 160 MB depois
da folha de Goiânia por servidor, em que cada linha tem o seu selo). O GitHub recusa arquivo acima de 100 MiB, e o
hash de 32 bytes de um selo não comprime nem some: o arquivo só cresce. Como as partes comprimidas da despesa e da
folha (``onisciente/partes.py``), o rastreio vai ao ramo em .jsonl.gz e o ``rastreio.db`` passa a ser o SQLite de
trabalho, fora do git, refeito a partir deles quando falta ou está velho. Nada muda para quem lê ou grava: o
``rastreio.anexar`` chama ``refazer_se_preciso`` antes de anexar, e as consultas continuam as mesmas.

Como fica a pasta (ao lado do ``historico.db``; só o banco com esse nome é dividido, como em ``partes.divide``):

- ``esquema.json``: o SQL de criação de cada tabela e índice do rastreio e as colunas, na ordem;
- ``rastreio_selos_0.jsonl.gz`` a ``rastreio_selos_f.jsonl.gz``: os selos, repartidos pelo primeiro dígito
  hexadecimal do hash (o hash é uniforme, então cada arquivo fica com 1/16 do total e todos crescem juntos);
- ``<tabela>.jsonl.gz``: cada uma das outras tabelas (origens, rodadas, retiradas, devoluções, tabelas).

Cada linha é a lista dos valores na ordem das colunas (BLOB como ``{"$hex": ...}``), na ordem da chave da tabela;
o gzip vai sem data nem nome. O mesmo conteúdo dá sempre os mesmos bytes, e um arquivo que não mudou não é
regravado: o git não vê mudança.

De que o ``rastreio.db`` foi feito fica em ``rastreio.db.feito_de.json`` (fora do git): o sha256 de cada .gz. Se
um .gz mudou (um ``git pull`` trouxe outra coleta), o rastreio é refeito; um ``rastreio.db`` gravado depois da
última exportação não é apagado: fica guardado em ``rastreio.db.anterior`` antes de ser refeito.

Exportar: ``python -m onisciente.rastreio_partes exportar dados/onisciente/historico.db`` (os fluxos que publicam
o banco rodam isto antes da guarda de tamanho). ``refazer`` refaz o ``rastreio.db`` a partir da pasta.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

from . import partes

PASTA = "rastreio"
ESQUEMA = "esquema.json"
SELOS = "rastreio_selos"
DIGITOS = "0123456789abcdef"
NIVEL_GZIP = 6
SUFIXO_FEITO_DE = ".feito_de.json"
SUFIXO_ANTERIOR = ".anterior"


# --- Caminhos ----------------------------------------------------------------------------------

def _rastreio_db(principal) -> Path:
    from .rastreio import caminho_do_rastreio
    return caminho_do_rastreio(principal)


def pasta(principal) -> Path:
    """A pasta das partes comprimidas do rastreio (``dados/onisciente/rastreio``)."""
    return Path(principal).with_name(PASTA)


def _feito_de(db: Path) -> Path:
    return db.with_name(db.name + SUFIXO_FEITO_DE)


def arquivos(principal) -> list[Path]:
    """Os arquivos que vão ao ramo: o esquema e os .jsonl.gz."""
    p = pasta(principal)
    if not p.is_dir():
        return []
    return sorted([*p.glob("*.jsonl.gz"), *([p / ESQUEMA] if (p / ESQUEMA).exists() else [])])


def comprimido(principal) -> bool:
    """O rastreio deste banco vai ao ramo em partes (há ``esquema.json`` na pasta)."""
    return partes.divide(principal) and (pasta(principal) / ESQUEMA).exists()


# --- Valores ------------------------------------------------------------------------------------

def _valor(v):
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"$hex": bytes(v).hex()}
    return v


def _de_volta(v):
    if isinstance(v, dict) and set(v) == {"$hex"}:
        return bytes.fromhex(v["$hex"])
    return v


def _linha(valores) -> bytes:
    return (json.dumps([_valor(v) for v in valores], ensure_ascii=False, separators=(",", ":"),
                       allow_nan=True) + "\n").encode("utf-8")


def _sha(arquivo: Path) -> str:
    h = hashlib.sha256()
    with open(arquivo, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


# --- Exportar ------------------------------------------------------------------------------------

def _esquema(con) -> dict:
    tabelas, indices = {}, {}
    for tipo, nome, tabela, sql in con.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name"):
        if tipo == "table":
            info = list(con.execute(f'PRAGMA table_info("{nome}")'))
            chave = [c[1] for c in sorted((c for c in info if c[5]), key=lambda c: c[5])]
            tabelas[nome] = {"sql": sql, "colunas": [c[1] for c in info], "chave": chave}
        elif tipo == "index" and sql:
            indices[nome] = {"tabela": tabela, "sql": sql}
    return {"versao": 1, "tabelas": tabelas, "indices": indices}


def _ordem(t: dict) -> str:
    return ", ".join(f'"{c}"' for c in t["chave"]) if t["chave"] else "rowid"


def _nomes_dos_arquivos(esquema: dict) -> dict[str, list[str]]:
    """Tabela -> os .jsonl.gz em que ela vai."""
    return {nome: ([f"{SELOS}_{d}.jsonl.gz" for d in DIGITOS] if nome == SELOS else [f"{nome}.jsonl.gz"])
            for nome in esquema["tabelas"]}


def _gravar_se_mudou(destino: Path, temporario: Path) -> bool:
    """Põe o temporário no lugar do destino só se os bytes mudaram (o git não vê o que não mudou)."""
    if destino.exists() and destino.stat().st_size == temporario.stat().st_size and _sha(destino) == _sha(temporario):
        temporario.unlink()
        return False
    os.replace(temporario, destino)
    return True


def _abrir_gz(arquivo: Path):
    return gzip.GzipFile(filename="", mode="wb", fileobj=open(arquivo, "wb"), compresslevel=NIVEL_GZIP, mtime=0)


def exportar(principal) -> dict[str, int]:
    """Grava a pasta do rastreio a partir do ``rastreio.db`` (só os arquivos que mudaram) e anota de que ele foi
    feito. Devolve arquivo -> linhas. Sem ``rastreio.db``, nada."""
    if not partes.divide(principal):
        return {}
    db = _rastreio_db(principal)
    if not db.exists():
        return {}
    destino = pasta(principal)
    destino.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    contagem: dict[str, int] = {}
    try:
        esquema = _esquema(con)
        nomes = _nomes_dos_arquivos(esquema)
        for tabela, t in esquema["tabelas"].items():
            temporarios = {n: destino / (n + ".novo") for n in nomes[tabela]}
            saidas = {n: _abrir_gz(p) for n, p in temporarios.items()}
            for n in saidas:
                contagem[n] = 0
            try:
                pos_hash = t["colunas"].index("hash") if tabela == SELOS else None
                cur = con.execute(f'SELECT * FROM "{tabela}" ORDER BY {_ordem(t)}')
                for valores in cur:
                    if pos_hash is None:
                        n = nomes[tabela][0]
                    else:
                        n = f"{SELOS}_{bytes(valores[pos_hash])[:1].hex()[:1] or '0'}.jsonl.gz"
                    saidas[n].write(_linha(valores))
                    contagem[n] += 1
            finally:
                for s in saidas.values():
                    arquivo = s.fileobj
                    s.close()
                    arquivo.close()
            for n, tmp in temporarios.items():
                _gravar_se_mudou(destino / n, tmp)
        tmp = destino / (ESQUEMA + ".novo")
        tmp.write_text(json.dumps(esquema, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        _gravar_se_mudou(destino / ESQUEMA, tmp)
    finally:
        con.close()
    validos = {ESQUEMA, *contagem}
    for velho in destino.glob("*.jsonl.gz"):
        if velho.name not in validos:
            velho.unlink()
    _anotar(principal)
    return contagem


# --- De que foi feito ----------------------------------------------------------------------------

def _anotado(db: Path) -> dict:
    try:
        return json.loads(_feito_de(db).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _situacao(principal, anotado: dict | None = None) -> dict[str, dict]:
    """Arquivo -> {sha256, tamanho, mtime_ns} dos arquivos da pasta. Reaproveita o sha256 anotado quando o
    tamanho e a data do arquivo são os mesmos (não relê 100 MB a cada conexão)."""
    antes = (anotado or {}).get("arquivos", {})
    saida = {}
    for arq in arquivos(principal):
        st = arq.stat()
        a = antes.get(arq.name) or {}
        sha = a.get("sha256") if (a.get("tamanho"), a.get("mtime_ns")) == (st.st_size, st.st_mtime_ns) else None
        saida[arq.name] = {"sha256": sha or _sha(arq), "tamanho": st.st_size, "mtime_ns": st.st_mtime_ns}
    return saida


def _anotar(principal) -> None:
    db = _rastreio_db(principal)
    if not db.exists():
        return
    atual = _situacao(principal, _anotado(db))
    _feito_de(db).write_text(json.dumps({"arquivos": atual, "banco_mtime_ns": db.stat().st_mtime_ns},
                                        sort_keys=True, indent=1) + "\n", encoding="utf-8")


def _shas(situacao: dict) -> dict[str, str]:
    return {n: s["sha256"] for n, s in situacao.items()}


def atualizado(principal) -> bool:
    """O ``rastreio.db`` foi feito (ou exportado) dos .gz que estão na pasta agora."""
    db = _rastreio_db(principal)
    if not db.exists():
        return False
    anotado = _anotado(db)
    if not anotado:
        return False
    return _shas(_situacao(principal, anotado)) == _shas(anotado.get("arquivos", {}))


# --- Refazer -------------------------------------------------------------------------------------

def _ler_gz(arquivo: Path):
    with gzip.open(arquivo, "rt", encoding="utf-8") as f:
        for texto in f:
            if texto.strip():
                yield [_de_volta(v) for v in json.loads(texto)]


def refazer(principal) -> int:
    """Refaz o ``rastreio.db`` a partir da pasta. Um ``rastreio.db`` gravado depois da última exportação fica
    guardado em ``rastreio.db.anterior``. Devolve o número de linhas."""
    p = pasta(principal)
    esquema = json.loads((p / ESQUEMA).read_text(encoding="utf-8"))
    db = _rastreio_db(principal)
    anotado = _anotado(db)
    if db.exists() and (not anotado or db.stat().st_mtime_ns != anotado.get("banco_mtime_ns")):
        os.replace(db, db.with_name(db.name + SUFIXO_ANTERIOR))
    situacao = _situacao(principal, anotado)
    novo = db.with_name(db.name + ".refazendo")
    for sufixo in ("", "-journal"):
        alvo = Path(str(novo) + sufixo)
        if alvo.exists():
            alvo.unlink()
    con = sqlite3.connect(novo)
    total = 0
    try:
        con.execute("PRAGMA journal_mode = OFF")
        con.execute("PRAGMA synchronous = OFF")
        nomes = _nomes_dos_arquivos(esquema)
        for tabela, t in esquema["tabelas"].items():
            con.execute(t["sql"])
            marcas = ", ".join("?" for _ in t["colunas"])
            colunas = ", ".join(f'"{c}"' for c in t["colunas"])
            for n in nomes[tabela]:
                arq = p / n
                if not arq.exists():
                    continue
                lote = []
                for valores in _ler_gz(arq):
                    lote.append(valores)
                    if len(lote) >= 50_000:
                        con.executemany(f'INSERT INTO "{tabela}" ({colunas}) VALUES ({marcas})', lote)
                        total += len(lote)
                        lote = []
                if lote:
                    con.executemany(f'INSERT INTO "{tabela}" ({colunas}) VALUES ({marcas})', lote)
                    total += len(lote)
        for i in esquema.get("indices", {}).values():
            con.execute(i["sql"])
        con.commit()
    finally:
        con.close()
    os.replace(novo, db)
    _feito_de(db).write_text(json.dumps({"arquivos": situacao, "banco_mtime_ns": db.stat().st_mtime_ns},
                                        sort_keys=True, indent=1) + "\n", encoding="utf-8")
    return total


def refazer_se_preciso(principal) -> bool:
    """Antes de anexar o rastreio: refaz o ``rastreio.db`` se ele falta ou se a pasta mudou desde que ele foi
    feito. Um banco sem a pasta (os de teste, a janela da agenda) fica como está."""
    if not principal or not comprimido(principal):
        return False
    if atualizado(principal):
        return False
    with partes.trava(_rastreio_db(principal)):
        if atualizado(principal):
            return False
        refazer(principal)
    return True


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] not in ("exportar", "refazer"):
        print("uso: python -m onisciente.rastreio_partes exportar|refazer dados/onisciente/historico.db",
              file=sys.stderr)
        return 2
    acao, principal = args
    if acao == "exportar":
        contagem = exportar(principal)
        for arq in arquivos(principal):
            print(f"{arq}: {arq.stat().st_size} bytes" + (f", {contagem[arq.name]} linhas" if arq.name in contagem
                                                           else ""))
    else:
        print(f"{refazer(principal)} linhas refeitas em {_rastreio_db(principal)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
