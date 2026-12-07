"""Motor dos documentos das contratações no PNCP: edital, aviso, termo de referência, estudo técnico e o ato que
autoriza a contratação direta (lacuna L7 do relatório de 03/12/2026, bloco 3 do pedido "Seguir a ordem toda").

O motor ``pncp_arquivos`` lê os documentos do contrato (quem assina). Este lê os da contratação (a compra), que é
onde moram as provas de três conferências de licitação:

- requisito 255 (inexigibilidade de objeto com competição): a carta de exclusividade, a notória especialização e a
  inviabilidade de competição, que só o termo de inexigibilidade, o termo de referência ou o estudo técnico trazem;
- requisito 258 (contratação sem edital ou aviso publicado): a lista de documentos diz se a compra tem edital, aviso
  de contratação direta ou o ato que a autoriza publicado no PNCP, e quando foi publicado (dia e hora);
- requisito 260 (concorrência obrigatória): o termo de referência diz se o serviço de engenharia é comum ou especial.

Para cada contratação do banco (``contratacoes_pncp``) de 2024 a 2026 (decisão do usuário R-01), as maiores
primeiro:

1. lista os documentos: ``GET https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{sequencial}/arquivos``
   (resposta conferida na sondagem p_compras_docs de 03/12/2026);
2. baixa só os que provam algo: termo de referência, estudo técnico, projeto básico, o ato que autoriza a
   contratação direta e todo documento cujo título fale em inexigibilidade, dispensa, exclusividade ou
   justificativa. O edital inteiro não é baixado: basta saber que existe e quando saiu. O endereço é sempre
   montado aqui; o que a resposta informa é só guardado, nunca seguido;
3. grava o hash do arquivo, o tamanho, as páginas e os trechos que falam de exclusividade, inviabilidade de
   competição, notória especialização e engenharia comum ou especial, cada um com o texto ao redor como a fonte
   o publica.

Toda chamada passa pelo ``ctx.ler`` (espera em 429 e 5xx, disjuntor, registro em ``coletas`` com o SHA-256 da
resposta). O motor continua de onde parou. Texto que não sai do PDF fica ``texto_nao_extraido``: falha de leitura
do próprio sistema, nunca culpa do Município.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import pncp_arquivos as _pa

MOTOR = "pncp_compras_arquivos"
TEMPO = 30                       # minutos por rodada; o resto fica para a rodada seguinte
ESCOPO = _pa.ESCOPO
MINIMO_DE_TEXTO = _pa.MINIMO_DE_TEXTO
AO_REDOR = 300                   # caracteres guardados antes e depois de cada trecho achado
TRECHOS_POR_TEMA = 3

LIDO, PENDENTE, FORA_DO_ALVO, INATIVO = "lido", "pendente", "fora_do_alvo", "inativo"
FALHA_LEITURA, TEXTO_NAO_EXTRAIDO = "falha_leitura", "texto_nao_extraido"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pncp_compras_arquivos_listas (compra_id TEXT PRIMARY KEY, orgao_cnpj TEXT, ano INTEGER,
    sequencial INTEGER, url TEXT, http INTEGER, documentos INTEGER, edital_ou_aviso INTEGER,
    primeira_publicacao TEXT, sha256 TEXT, quando TEXT);
CREATE TABLE IF NOT EXISTS pncp_compras_arquivos (compra_id TEXT, sequencial_documento INTEGER, tipo_id INTEGER,
    tipo TEXT, titulo TEXT, data_publicacao TEXT, url TEXT, url_informada TEXT, situacao TEXT, motivo TEXT,
    sha256 TEXT, bytes INTEGER, formato TEXT, paginas INTEGER, texto_caracteres INTEGER, texto_sha256 TEXT,
    temas TEXT, trechos TEXT, quando TEXT, PRIMARY KEY (compra_id, sequencial_documento));
"""
TABELAS_DO_MOTOR = [("coletas", f"motor = '{MOTOR}' AND ok = 0")]

# O que se baixa: pelo tipo que o PNCP dá ao documento, ou pelo título que o órgão escreveu.
TIPOS_BAIXADOS = re.compile(r"TERMO DE REFER|ESTUDO TECNICO|PROJETO BASICO|AUTORIZA A CONTRATACAO DIRETA")
TITULOS_BAIXADOS = re.compile(r"INEXIGIB|DISPENSA|EXCLUSIV|JUSTIFICATIVA|NOTORIA|TERMO DE REFER|ESTUDO TECNICO")
# O que conta como edital ou aviso publicado (art. 54 e art. 72, parágrafo único, da Lei 14.133/2021).
EDITAL_OU_AVISO = re.compile(r"EDITAL|AVISO|AUTORIZA A CONTRATACAO DIRETA")

TEMAS = {
    "exclusividade": re.compile(r"EXCLUSIVIDADE|FORNECEDOR EXCLUSIVO|REPRESENTANTE EXCLUSIVO|COMERCIALIZACAO EXCLUSIVA"),
    "inviabilidade": re.compile(r"INVIABILIDADE DE COMPETI"),
    "notoria_especializacao": re.compile(r"NOTORIA ESPECIALIZACAO"),
    "engenharia_comum": re.compile(r"SERVICOS? COMU(?:M|NS) DE ENGENHARIA"),
    "engenharia_especial": re.compile(r"SERVICOS? ESPECIA(?:L|IS) DE ENGENHARIA"),
    "obra": re.compile(r"\bOBRAS? DE ENGENHARIA\b|\bEXECUCAO DE OBRAS?\b"),
}


@dataclass(frozen=True)
class CompraAlvo:
    id: str
    mes: str
    modalidade: str
    valor: float


def url_lista(compra_id: str) -> str | None:
    p = _pa.id_do_contrato(compra_id)        # o mesmo formato: cnpj-1-sequencial/ano
    return f"{_pa.PNCP_API}orgaos/{p[0]}/compras/{p[1]}/{p[2]}/arquivos" if p else None


def url_arquivo(compra_id: str, sequencial_documento: int) -> str | None:
    base = url_lista(compra_id)
    return f"{base}/{int(sequencial_documento)}" if base else None


def baixa(tipo: str, titulo: str) -> bool:
    return bool(TIPOS_BAIXADOS.search(_pa._sem_acento(tipo or ""))
                or TITULOS_BAIXADOS.search(_pa._sem_acento(titulo or "")))


def e_edital_ou_aviso(tipo: str) -> bool:
    return bool(EDITAL_OU_AVISO.search(_pa._sem_acento(tipo or "")))


def compras_no_escopo(con, escopo: tuple[int, int] = ESCOPO) -> list[CompraAlvo]:
    try:
        linhas = con.execute("SELECT pncp_id, COALESCE(mes, ''), COALESCE(modalidade, ''), "
                             "COALESCE(valor_homologado, valor_estimado, 0) FROM contratacoes_pncp").fetchall()
    except Exception:  # noqa: BLE001 (banco sem o motor do PNCP)
        return []
    saida = []
    for pid, mes, modalidade, valor in linhas:
        p = _pa.id_do_contrato(pid)
        if not p or not escopo[0] <= p[1] <= escopo[1]:
            continue
        saida.append(CompraAlvo(pid, (mes or str(p[1]))[:7], modalidade, float(valor or 0)))
    return sorted(saida, key=lambda c: (-c.valor, c.id))


def trechos(texto: str) -> dict[str, list[str]]:
    """Por tema, até três trechos do texto como a fonte o publica, com o que está ao redor."""
    plano = _pa._sem_acento(texto or "")       # o mesmo comprimento: as posições valem no original
    plano = re.sub(r"\s", " ", plano)
    saida: dict[str, list[str]] = {}
    for tema, rx in TEMAS.items():
        achados, fim_anterior = [], -1
        for m in rx.finditer(plano):
            if m.start() < fim_anterior:
                continue
            ini, fim = max(0, m.start() - AO_REDOR), min(len(texto), m.end() + AO_REDOR)
            achados.append(re.sub(r"\s+", " ", texto[ini:fim]).strip())
            fim_anterior = fim
            if len(achados) >= TRECHOS_POR_TEMA:
                break
        if achados:
            saida[tema] = achados
    return saida


def _agora() -> str:
    return _pa._agora()


def listar(ctx, c: CompraAlvo) -> bool:
    con, url = ctx.banco.con, url_lista(c.id)
    leitura = ctx.ler(MOTOR, f"lista {c.id}", url, mes=c.mes, tempo=60)
    if not leitura.ok and not _pa._nenhum(leitura):
        return False
    itens = [] if _pa._nenhum(leitura) or not (leitura.conteudo or b"").strip() else _pa._json(leitura.conteudo)
    if isinstance(itens, dict):
        itens = itens.get("data") or itens.get("documentos") or itens.get("items")
    if not isinstance(itens, list):
        ctx.banco.inserir("coletas", {
            "motor": MOTOR, "alvo": f"lista {c.id}"[:80], "mes": c.mes, "url": url, "ok": 0, "http": leitura.http,
            "erro": "formato: a lista de documentos não é uma lista JSON", "tentativas": 0, "segundos": 0,
            "bytes": len(leitura.conteudo or b""),
            "sha256": hashlib.sha256(leitura.conteudo or b"").hexdigest(), "quando": _agora()})
        return False
    p = _pa.id_do_contrato(c.id)
    edital, datas = 0, []
    for d in itens:
        if not isinstance(d, dict):
            continue
        try:
            n = int(d.get("sequencialDocumento"))
        except (TypeError, ValueError):
            continue
        tipo, titulo = str(d.get("tipoDocumentoNome") or ""), str(d.get("titulo") or "")
        ativo = d.get("statusAtivo") is not False
        data = str(d.get("dataPublicacaoPncp") or "") or None
        if ativo and e_edital_ou_aviso(tipo):
            edital = 1
        if ativo and data:
            datas.append(data)
        situacao = INATIVO if not ativo else PENDENTE if baixa(tipo, titulo) else FORA_DO_ALVO
        antigo = con.execute("SELECT situacao FROM pncp_compras_arquivos WHERE compra_id = ? AND "
                             "sequencial_documento = ?", (c.id, n)).fetchone()
        if antigo and antigo[0] in (LIDO, TEXTO_NAO_EXTRAIDO) and situacao == PENDENTE:
            continue
        try:
            tipo_id = int(d.get("tipoDocumentoId"))
        except (TypeError, ValueError):
            tipo_id = None
        ctx.banco.inserir("pncp_compras_arquivos", {
            "compra_id": c.id, "sequencial_documento": n, "tipo_id": tipo_id, "tipo": tipo, "titulo": titulo,
            "data_publicacao": data, "url": url_arquivo(c.id, n),
            "url_informada": str(d.get("url") or d.get("uri") or "") or None, "situacao": situacao,
            "quando": _agora()})
    ctx.banco.inserir("pncp_compras_arquivos_listas", {
        "compra_id": c.id, "orgao_cnpj": p[0], "ano": p[1], "sequencial": p[2], "url": url, "http": leitura.http,
        "documentos": len(itens), "edital_ou_aviso": edital, "primeira_publicacao": min(datas) if datas else None,
        "sha256": hashlib.sha256(leitura.conteudo or b"").hexdigest(), "quando": _agora()})
    return True


def baixar(ctx, c: CompraAlvo, linha: dict, pasta: Path | None) -> bool:
    url = url_arquivo(c.id, linha["sequencial_documento"])
    leitura = ctx.ler(MOTOR, f"arquivo {c.id} {linha['sequencial_documento']}", url, mes=c.mes, tempo=120)
    novo = {**linha, "url": url, "quando": _agora()}
    if not leitura.ok:
        ctx.banco.inserir("pncp_compras_arquivos", {**novo, "situacao": FALHA_LEITURA,
                                                    "motivo": (leitura.erro or "sem resposta")[:200]})
        return False
    conteudo = leitura.conteudo or b""
    sha = hashlib.sha256(conteudo).hexdigest()
    novo.update(sha256=sha, bytes=len(conteudo))
    if len(conteudo) > _pa.MAIOR_ARQUIVO:
        ctx.banco.inserir("pncp_compras_arquivos", {**novo, "situacao": TEXTO_NAO_EXTRAIDO,
                                                    "motivo": "arquivo maior que 30 MB: não lido"})
        return True
    ext = _pa.extrair(conteudo)
    if pasta is not None and ext.formato in ("pdf", "zip"):
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            destino = pasta / f"{sha}.{ext.formato}"
            if not destino.exists():
                destino.write_bytes(conteudo)
        except OSError:
            pass
    texto = ext.texto or ""
    novo.update(formato=ext.formato, paginas=ext.paginas, texto_caracteres=len(texto),
                texto_sha256=hashlib.sha256(texto.encode("utf-8")).hexdigest() if texto else None)
    if len(texto.strip()) < MINIMO_DE_TEXTO:
        novo.update(situacao=TEXTO_NAO_EXTRAIDO,
                    motivo=(ext.erro or "o PDF não tem camada de texto (imagem digitalizada); o robô não faz OCR")[:200])
    else:
        t = trechos(texto)
        novo.update(situacao=LIDO, motivo=ext.erro[:200] or None, temas=",".join(sorted(t)) or None,
                    trechos=json.dumps(t, ensure_ascii=False) if t else None)
    ctx.banco.inserir("pncp_compras_arquivos", novo)
    return True


def pasta_do_banco(banco) -> Path | None:
    caminho = getattr(banco, "caminho", None)
    return Path(caminho).parent / "pncp_compras_arquivos" \
        if isinstance(caminho, (str, Path)) and str(caminho) != ":memory:" else None


def _tempo_acabou(ctx) -> bool:
    return ctx.fim_do_motor is not None and time.monotonic() > ctx.fim_do_motor


def motor(ctx, *, pasta: Path | None = None) -> dict:
    """Lista os documentos das contratações de 2024 a 2026 e baixa os que provam algo, de onde parou."""
    con = ctx.banco.con
    pasta = pasta if pasta is not None else pasta_do_banco(ctx.banco)
    con.executescript(ESQUEMA)
    compras = compras_no_escopo(con)
    por_id = {c.id: c for c in compras}
    resumo = {"compras": len(compras), "listadas": 0, "baixados": 0, "falhas": 0}
    pausa, ctx.pausa = ctx.pausa, min(ctx.pausa, 0.3)
    try:
        listadas = {i for (i,) in con.execute("SELECT compra_id FROM pncp_compras_arquivos_listas")}
        faltam = [c for c in compras if c.id not in listadas]
        bloco = max(1, ctx.paralelo * 4)
        for i in range(0, len(faltam), bloco):
            if _tempo_acabou(ctx):
                break
            parte = faltam[i:i + bloco]
            ctx.antecipar(MOTOR, [url_lista(c.id) for c in parte])
            for c in parte:
                resumo["listadas"] += int(listar(ctx, c))
            con.commit()
        cur = con.execute("SELECT * FROM pncp_compras_arquivos WHERE situacao IN (?, ?) ORDER BY compra_id, "
                          "sequencial_documento", (PENDENTE, FALHA_LEITURA))
        nomes = [d[0] for d in cur.description]
        pendentes = [dict(zip(nomes, r)) for r in cur.fetchall() if r[0] in por_id]
        pendentes.sort(key=lambda d: (-por_id[d["compra_id"]].valor, d["compra_id"], d["sequencial_documento"]))
        for i in range(0, len(pendentes), bloco):
            if _tempo_acabou(ctx):
                break
            parte = pendentes[i:i + bloco]
            ctx.antecipar(MOTOR, [url_arquivo(d["compra_id"], d["sequencial_documento"]) for d in parte], tempo=120)
            for d in parte:
                if baixar(ctx, por_id[d["compra_id"]], d, pasta):
                    resumo["baixados"] += 1
                else:
                    resumo["falhas"] += 1
            con.commit()
    finally:
        ctx.pausa = pausa
    ctx.banco.inserir("meta", {"chave": MOTOR, "valor": json.dumps(resumo, ensure_ascii=False)})
    con.commit()
    return resumo
