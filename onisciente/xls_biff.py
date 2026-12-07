"""Leitor mínimo de planilha .xls (BIFF8 dentro de OLE2), sem dependência externa.

O portal de pessoal da Prefeitura de Goiânia (BSIT) entrega a folha por servidor como "Gerar XLS" no formato antigo
do Excel. O ambiente de coleta não tem xlrd; este leitor entende só o que essa planilha usa: textos da tabela
compartilhada (SST, com CONTINUE), textos diretos (LABEL), números (NUMBER, RK, MULRK) e as folhas (BOUNDSHEET).
Devolve, por folha, as linhas como listas de valores (texto ou número), exatamente como vieram.
"""
from __future__ import annotations

import struct

_FIM = 0xFFFFFFFE
_LIVRE = 0xFFFFFFFF


class PlanilhaInvalida(ValueError):
    pass


def _fluxo_ole(dados: bytes, nome: str = "Workbook") -> bytes:
    if dados[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise PlanilhaInvalida("não é um arquivo OLE2 (.xls)")
    tam_setor = 1 << struct.unpack_from("<H", dados, 30)[0]
    tam_mini = 1 << struct.unpack_from("<H", dados, 32)[0]
    n_fat, dir_inicio = struct.unpack_from("<II", dados, 44)
    corte_mini, mini_fat_inicio, _n_mini, difat_inicio, _n_difat = struct.unpack_from("<IIIII", dados, 56)

    def setor(i: int) -> bytes:
        ini = (i + 1) * tam_setor
        return dados[ini:ini + tam_setor]

    difat = list(struct.unpack_from("<109I", dados, 76))
    d = difat_inicio
    while d not in (_FIM, _LIVRE) and len(difat) < n_fat + 109:
        bloco = setor(d)
        n = tam_setor // 4 - 1
        difat += list(struct.unpack_from(f"<{n}I", bloco))
        d = struct.unpack_from("<I", bloco, n * 4)[0]
    fat: list[int] = []
    for s in difat[:n_fat]:
        if s in (_FIM, _LIVRE):
            continue
        fat += list(struct.unpack_from(f"<{tam_setor // 4}I", setor(s)))

    def cadeia(inicio: int) -> bytes:
        partes, i, vistos = [], inicio, set()
        while i not in (_FIM, _LIVRE) and i < len(fat) and i not in vistos:
            vistos.add(i)
            partes.append(setor(i))
            i = fat[i]
        return b"".join(partes)

    diretorio = cadeia(dir_inicio)
    entradas = []
    for o in range(0, len(diretorio) - 127, 128):
        e = diretorio[o:o + 128]
        tam_nome = struct.unpack_from("<H", e, 64)[0]
        n = e[:max(tam_nome - 2, 0)].decode("utf-16-le", "replace")
        tipo = e[66]
        inicio, tamanho = struct.unpack_from("<II", e, 116)
        entradas.append((n, tipo, inicio, tamanho))
    raiz = next((e for e in entradas if e[1] == 5), None)
    alvo = next((e for e in entradas if e[1] == 2 and e[0] in (nome, "Book")), None)
    if not alvo:
        raise PlanilhaInvalida("sem o fluxo Workbook")
    _, _, inicio, tamanho = alvo
    if tamanho >= corte_mini or raiz is None:
        return _inteiro(cadeia(inicio), tamanho)
    mini_fat = list(struct.unpack_from(f"<{len(cadeia(mini_fat_inicio)) // 4}I", cadeia(mini_fat_inicio)))
    mini_fluxo = cadeia(raiz[2])
    partes, i, vistos = [], inicio, set()
    while i not in (_FIM, _LIVRE) and i < len(mini_fat):
        if i in vistos:                          # cadeia em círculo: resposta malformada, não um laço sem fim
            raise PlanilhaInvalida("planilha .xls malformada: a cadeia do mini-FAT volta sobre si mesma")
        vistos.add(i)
        partes.append(mini_fluxo[i * tam_mini:(i + 1) * tam_mini])
        i = mini_fat[i]
    return _inteiro(b"".join(partes), tamanho)


def _inteiro(fluxo: bytes, tamanho: int) -> bytes:
    """O fluxo do Workbook tem de vir inteiro: uma resposta cortada daria só as primeiras linhas, sem erro."""
    if len(fluxo) < tamanho:
        raise PlanilhaInvalida(f"planilha .xls cortada: o Workbook declara {tamanho} bytes e vieram {len(fluxo)}")
    return fluxo[:tamanho]


def _registros(fluxo: bytes):
    o = 0
    while o + 4 <= len(fluxo):
        tipo, tam = struct.unpack_from("<HH", fluxo, o)
        if o + 4 + tam > len(fluxo):
            raise PlanilhaInvalida("planilha .xls cortada: um registro passa do fim do Workbook")
        yield tipo, fluxo[o + 4:o + 4 + tam]
        o += 4 + tam


def _rk(v: int) -> float:
    if v & 2:
        n = float(v >> 2 if not v & 0x80000000 else (v >> 2) - (1 << 30))
    else:
        n = struct.unpack("<d", struct.pack("<Q", (v & 0xFFFFFFFC) << 32))[0]
    return n / 100 if v & 1 else n


def _sst(blocos: list[bytes]) -> list[str]:
    """Lê a SST atravessando os CONTINUE: em cada novo bloco, o pedaço de caracteres traz de novo o byte de opções."""
    b, o = 0, 8
    total = struct.unpack_from("<I", blocos[0], 4)[0]
    textos: list[str] = []

    def pegar(n: int) -> bytes:
        nonlocal b, o
        saida = b""
        while n > 0:
            if o >= len(blocos[b]):
                b, o = b + 1, 0
            parte = blocos[b][o:o + n]
            saida += parte
            o += len(parte)
            n -= len(parte)
        return saida

    for _ in range(total):
        if b >= len(blocos) or (b == len(blocos) - 1 and o >= len(blocos[b])):
            break
        if o >= len(blocos[b]):
            b, o = b + 1, 0
        cch = struct.unpack("<H", pegar(2))[0]
        opc = pegar(1)[0]
        runs = struct.unpack("<H", pegar(2))[0] if opc & 8 else 0
        ext = struct.unpack("<I", pegar(4))[0] if opc & 4 else 0
        chars, restam = [], cch
        largo = opc & 1
        while restam:
            if o >= len(blocos[b]):
                b, o = b + 1, 0
                largo = pegar(1)[0] & 1
            cabem = (len(blocos[b]) - o) // (2 if largo else 1)
            n = min(restam, max(cabem, 0))
            if n == 0:
                b, o = b + 1, 0
                largo = pegar(1)[0] & 1
                continue
            bruto = pegar(n * (2 if largo else 1))
            chars.append(bruto.decode("utf-16-le" if largo else "latin-1"))
            restam -= n
        pegar(4 * runs + ext)
        textos.append("".join(chars))
    return textos


def ler(dados: bytes) -> dict[str, list[list]]:
    """Folha -> linhas (cada linha uma lista do tamanho da maior coluna usada; célula vazia é "").

    Uma resposta cortada ou malformada que ainda começa com a assinatura OLE2 faz o ``struct`` falhar no meio da
    leitura: vira ``PlanilhaInvalida``, para o coletor anotar a falha e seguir para o órgão e o mês seguintes."""
    try:
        return _ler(dados)
    except (struct.error, IndexError, KeyError, UnicodeDecodeError) as e:
        raise PlanilhaInvalida(f"planilha .xls cortada ou malformada: {e}") from e


def _ler(dados: bytes) -> dict[str, list[list]]:
    fluxo = _fluxo_ole(dados)
    nomes: list[str] = []
    sst_blocos: list[bytes] = []
    em_sst = False
    for tipo, d in _registros(fluxo):
        if tipo == 0x0085:                       # BOUNDSHEET
            cch, opc = d[6], d[7]
            nomes.append(d[8:8 + cch * (2 if opc & 1 else 1)].decode("utf-16-le" if opc & 1 else "latin-1"))
        if tipo == 0x00FC:
            sst_blocos, em_sst = [d], True
        elif tipo == 0x003C and em_sst:
            sst_blocos.append(d)
        else:
            em_sst = False
    sst = _sst(sst_blocos) if sst_blocos else []

    folhas: dict[str, dict[tuple[int, int], object]] = {}
    atual = -1
    celulas: dict[tuple[int, int], object] = {}
    for tipo, d in _registros(fluxo):
        if tipo == 0x0809:                       # BOF
            tipo_bof = struct.unpack_from("<H", d, 2)[0] if len(d) >= 4 else 0
            if tipo_bof == 0x0010:
                atual += 1
                celulas = folhas.setdefault(nomes[atual] if atual < len(nomes) else f"folha{atual + 1}", {})
            continue
        if atual < 0:
            continue
        if tipo == 0x00FD:                       # LABELSST
            r, c, _x, i = struct.unpack_from("<HHHI", d)
            celulas[(r, c)] = sst[i] if i < len(sst) else ""
        elif tipo == 0x0203:                     # NUMBER
            r, c, _x, v = struct.unpack_from("<HHHd", d)
            celulas[(r, c)] = v
        elif tipo == 0x027E:                     # RK
            r, c, _x, v = struct.unpack_from("<HHHI", d)
            celulas[(r, c)] = _rk(v)
        elif tipo == 0x00BD:                     # MULRK
            r, c0 = struct.unpack_from("<HH", d)
            n = (len(d) - 6) // 6
            for k in range(n):
                _x, v = struct.unpack_from("<HI", d, 4 + 6 * k)
                celulas[(r, c0 + k)] = _rk(v)
        elif tipo == 0x0204:                     # LABEL
            r, c, _x, cch = struct.unpack_from("<HHHH", d)
            opc = d[8]
            bruto = d[9:9 + cch * (2 if opc & 1 else 1)]
            celulas[(r, c)] = bruto.decode("utf-16-le" if opc & 1 else "latin-1")
        elif tipo == 0x0006:                     # FORMULA: só o resultado numérico guardado
            r, c, _x = struct.unpack_from("<HHH", d)
            if d[12:14] != b"\xff\xff":
                celulas[(r, c)] = struct.unpack_from("<d", d, 6)[0]
    saida = {}
    for nome, cel in folhas.items():
        if not cel:
            saida[nome] = []
            continue
        n_lin = max(r for r, _ in cel) + 1
        n_col = max(c for _, c in cel) + 1
        saida[nome] = [[cel.get((r, c), "") for c in range(n_col)] for r in range(n_lin)]
    return saida
