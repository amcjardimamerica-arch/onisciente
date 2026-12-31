"""Construção do corpus normativo — tarefa MENSAL, jamais diária.

Consolida todas as normas num único arquivo estável. É esse arquivo que a
rotina diária lê como prefixo cacheável. Se o prefixo mudar de um byte, o
cache é perdido e o custo decuplica — por isso a atualização é mensal e
deliberada, e a rotina diária nunca busca norma nova.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from cliente_http import ClienteHTTP
from util import (CORPUS, RELATORIOS, agora, carregar_yaml, extrair_texto_pdf,
                  compactar_espacos, gravar_json, log, sha256_bytes)


def _texto_de(conteudo: bytes, tipo: str, destino: Path) -> str:
    if "pdf" in tipo.lower() or destino.suffix.lower() == ".pdf":
        destino.write_bytes(conteudo)
        texto, _ = extrair_texto_pdf(destino)
        return texto
    from bs4 import BeautifulSoup       # só aqui: a conferência do corpus roda sem a biblioteca
    sopa = BeautifulSoup(conteudo.decode("utf-8", errors="ignore"), "html.parser")
    for tag in sopa(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    return compactar_espacos(sopa.get_text("\n"))


def _recortar_artigos(texto: str, artigos: list[str]) -> str:
    """Mantém só os artigos pedidos. A Constituição inteira custaria caro em cache."""
    if not artigos:
        return texto
    blocos = []
    for art in artigos:
        padrao = re.compile(
            rf"(Art\.?\s*{re.escape(art)}\s*[ºo°]?[\s.\-–].{{0,6000}}?)(?=Art\.?\s*\d)",
            re.IGNORECASE | re.DOTALL,
        )
        m = padrao.search(texto)
        if m:
            blocos.append(compactar_espacos(m.group(1)))
        else:
            log.debug("Artigo %s não localizado no recorte", art)
    return "\n\n".join(blocos)


def blocos_anteriores(texto: str) -> dict[str, str]:
    """As normas do corpus já gravado, por id: ``## [id] nome`` até a próxima norma ou bloco."""
    marca = re.compile(r"^## \[([^\]\n]+)\] ", re.M)
    inicios = list(marca.finditer(texto))
    saida = {}
    for i, m in enumerate(inicios):
        fim = inicios[i + 1].start() if i + 1 < len(inicios) else len(texto)
        bloco = re.search(r"\n\n={78}\n# BLOCO: ", texto[m.start():fim])
        saida[m.group(1)] = texto[m.start():m.start() + bloco.start() if bloco else fim].rstrip()
    return saida


def construir() -> dict:
    cfg = carregar_yaml("corpus.yml")
    padrao = carregar_yaml("fontes.yml")["defaults"]
    http = ClienteHTTP(
        user_agent=padrao["user_agent"],
        intervalo=padrao["intervalo_segundos"],
        timeout=padrao["timeout"],
        tentativas=padrao["tentativas"],
    )

    brutos = CORPUS / "brutos"
    brutos.mkdir(parents=True, exist_ok=True)

    # 31/12/2026: uma fonte fora do ar não tira do corpus a norma que já estava nele; o texto anterior fica e a
    # falha segue nas pendências.
    corpus_md = CORPUS / "corpus.md"
    anteriores = blocos_anteriores(corpus_md.read_text(encoding="utf-8")) if corpus_md.exists() else {}
    manifesto_velho = CORPUS / "manifesto.json"
    indice_velho = {i["id"]: i for i in (json.loads(manifesto_velho.read_text(encoding="utf-8")).get("indice") or [])
                    } if manifesto_velho.exists() else {}

    def manter(item) -> None:
        if item["id"] in anteriores:
            partes.append("\n\n" + anteriores[item["id"]] + "\n")
            if item["id"] in indice_velho:
                indice.append(indice_velho[item["id"]])

    partes: list[str] = []
    indice: list[dict] = []
    pendencias: list[str] = []

    for bloco, itens in cfg["blocos"].items():
        partes.append(f"\n\n{'=' * 78}\n# BLOCO: {bloco.upper()}\n{'=' * 78}\n")
        for item in itens:
            url = item.get("url", "")
            if not url or url == "CONFIRMAR":
                pendencias.append(f"- **{item['id']}** — {item['nome']} — URL a confirmar")
                continue

            r = http.obter(url, condicional=False)
            if r.status != 200 or not r.conteudo:
                pendencias.append(
                    f"- **{item['id']}** — {item['nome']} — falha HTTP {r.status} em {url}"
                )
                manter(item)
                continue

            destino = brutos / f"{item['id']}{'.pdf' if url.lower().endswith('.pdf') else '.html'}"
            destino.write_bytes(r.conteudo)
            texto = _texto_de(r.conteudo, r.tipo, destino)
            texto = _recortar_artigos(texto, item.get("recortar_artigos", []))

            if len(texto) < 300:
                pendencias.append(
                    f"- **{item['id']}** — {item['nome']} — texto extraído insuficiente "
                    f"({len(texto)} caracteres)"
                )
                manter(item)
                continue

            partes.append(f"\n\n## [{item['id']}] {item['nome']}\nFonte: {url}\n\n{texto}\n")
            indice.append({
                "id": item["id"],
                "nome": item["nome"],
                "bloco": bloco,
                "url": url,
                "sha256": r.sha256,
                "caracteres": len(texto),
                "critico": item.get("critico", False),
            })
            log.info("Corpus: %s (%d caracteres)", item["id"], len(texto))

    cabecalho = (
        "# CORPUS NORMATIVO — VIGILÂNCIA DO CMASGyn\n"
        f"# Consolidado em {agora().date().isoformat()}\n"
        "# Este bloco é prefixo estável de prompt. Não editar manualmente.\n"
    )
    texto_final = cabecalho + "".join(partes)
    (CORPUS / "corpus.md").write_text(texto_final, encoding="utf-8")

    manifesto = {
        "gerado_em": agora().isoformat(),
        "sha256": sha256_bytes(texto_final.encode("utf-8")),
        "caracteres": len(texto_final),
        "tokens_estimados": len(texto_final) // 3,
        "normas": len(indice),
        "indice": indice,
        "pendencias": len(pendencias),
    }
    gravar_json(CORPUS / "manifesto.json", manifesto)

    if pendencias:
        (RELATORIOS / "corpus_pendencias.md").write_text(
            "# Pendências do corpus normativo\n\n"
            f"Gerado em {agora().date().isoformat()}.\n\n"
            "As normas abaixo não foram incorporadas. O agente não adivinha endereço: "
            "informe a URL em `config/corpus.yml` ou anexe o arquivo em `corpus/brutos/`.\n\n"
            + "\n".join(pendencias) + "\n",
            encoding="utf-8",
        )
        log.warning("%d pendência(s) registrada(s) em relatorios/corpus_pendencias.md",
                    len(pendencias))

    log.info("Corpus com %d normas, ~%d tokens", len(indice), manifesto["tokens_estimados"])
    return manifesto


if __name__ == "__main__":
    m = construir()
    sys.exit(0 if m["normas"] else 1)
