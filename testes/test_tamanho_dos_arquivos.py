"""Trava: nenhum arquivo versionado passa de 95 MB, e o rastreio.db não vai ao ramo.

O GitHub recusa arquivo acima de 100 MiB, e um envio recusado perde a rodada inteira. Por decisão do
titular de 06/12/2026 (docs/onisciente/decisoes.md), o rastreio vai ao ramo comprimido em partes e o
rastreio.db é o SQLite de trabalho, fora do git. Esta trava confere todo arquivo do índice do git, e não só
os bancos: qualquer arquivo que chegar a 95 MB faz o teste falhar antes do envio.
"""
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
LIMITE = 95_000_000


def _indice():
    saida = subprocess.run(["git", "ls-files", "-s", "-z"], cwd=RAIZ, check=True, capture_output=True).stdout
    for registro in saida.split(b"\0"):
        if registro:
            info, nome = registro.split(b"\t", 1)
            yield info.split()[1].decode(), nome.decode("utf-8")


def test_nenhum_arquivo_versionado_passa_de_95_mb():
    itens = list(_indice())
    assert itens
    pedido = "\n".join(obj for obj, _ in itens) + "\n"
    saida = subprocess.run(["git", "cat-file", "--batch-check=%(objectname) %(objectsize)"], cwd=RAIZ, check=True,
                           input=pedido.encode(), capture_output=True).stdout.decode().split("\n")
    tamanhos = {}
    for linha in saida:
        partes = linha.split()
        if len(partes) == 2 and partes[1].isdigit():
            tamanhos[partes[0]] = int(partes[1])
    grandes = sorted(f"{nome} ({tamanhos[obj]} bytes)" for obj, nome in itens if tamanhos.get(obj, 0) > LIMITE)
    assert not grandes, grandes
    # E o que está no disco para ser enviado (o arquivo versionado como está agora).
    no_disco = sorted(nome for _, nome in itens
                      if (RAIZ / nome).is_file() and (RAIZ / nome).stat().st_size > LIMITE)
    assert not no_disco, no_disco


def test_o_rastreio_db_fica_fora_do_git():
    nomes = {nome for _, nome in _indice()}
    assert "dados/onisciente/rastreio.db" not in nomes
    ignorado = subprocess.run(["git", "check-ignore", "-q", "dados/onisciente/rastreio.db"], cwd=RAIZ)
    assert ignorado.returncode == 0
