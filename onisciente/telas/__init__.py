"""As telas do Onisciente: um site estático, gerado do banco histórico, para o GitHub Pages.

    python -m onisciente telas            # gera docs/onisciente/app/

Dezesseis páginas (a da licitação e da modalidade, a dos grupos empresariais e a da JUCEG desde 03/12/2026), agrupadas pelas
etapas do gasto público: origem do dinheiro, orçamento, contratação, liquidação,
pagamento e prestação de contas (o estudo de UX em docs/onisciente/ux/estudo_ux.md explica o porquê). Cada
página leva embutidos os dados da sua tela, a tabela das fontes dos números que ela mostra e o índice das
fichas (para os recortes e as contagens por etapa e condição). Nada vai à rede: só o banco e os módulos do
Onisciente.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date
from pathlib import Path

from .. import RAIZ
from ..conferencias import entidades as N, historico_oscs as H
from ..config import carregar_alvo
from ..legal.mapa import carregar as carregar_mapa
from . import dados as D
from . import constelacao as C
from . import originais as og
from .grupos import dados as grupos_da_tela
from . import emendas as E
from . import entidades as EE
from . import portal as Q
from . import juceg as J
from .base import abrir, chaves_de_fonte, pronto_para_tela
from .pagina import html

ESTATICO = Path(__file__).parent / "estatico"
DESTINO = RAIZ / "docs" / "onisciente" / "app"
BANCO = RAIZ / "dados" / "onisciente" / "historico.db"

# Em que tela fica cada tema (as fichas do tema vão embutidas nela).
TEMAS_DA_PAGINA: dict[str, tuple[str, ...]] = {}
for _tema, (_t, _pagina, _a, _d) in D.TEMAS.items():
    TEMAS_DA_PAGINA.setdefault(_pagina, ())
    TEMAS_DA_PAGINA[_pagina] += (_tema,)


def panoramas_dos_relatorios(pasta: Path = RAIZ / "relatorios" / "onisciente") -> dict[str, dict]:
    """Os panoramas já calculados pelo parecer mensal (um JSON por competência)."""
    out = {}
    for arq in sorted(pasta.glob("panorama_*.json")):
        try:
            out[arq.stem.split("_", 1)[1]] = json.loads(arq.read_text(encoding="utf-8"))
        except (ValueError, IndexError):
            continue
    return out


def _versao(*arquivos: Path) -> str:
    h = hashlib.sha256()
    for a in arquivos:
        h.update(a.read_bytes())
    return h.hexdigest()[:10]


def montar(ctx: D.Contexto) -> tuple[dict, dict[str, dict], list[dict]]:
    """Os dados de todas as páginas: (comum, dados por página, índice das fichas)."""
    comum = D.comum(ctx)
    comum["temas"] = {k: {"titulo": t, "pagina": p, "ancora": a, "descricao": d} for k, (t, p, a, d) in D.TEMAS.items()}
    comum["entradas"] = sorted(n for n in ctx.entradas if ctx.entrada(n))
    comum["coletas"] = ctx.coletas()
    origem = D.rio(ctx)
    precos = D.precos(ctx)
    ind = D.indicios(ctx)
    trilha = D.trilha(ctx)
    paginas = {
        "panorama": {"inicio": D.inicio(ctx, origem, precos), "estacoes": D.ESTACOES_TEXTO,
                  "estacoes_da_familia": ind["estacoes_da_familia"],
                  "estacoes_com_documento": D.estacoes_com_documento(trilha)},
        "origem": origem,
        "leis": D.leis(ctx),
        "trilha": trilha,
        "secretarias": D.secretarias_dados(ctx),
        "pisos": D.pisos(ctx),
        "pessoal": D.pessoal(ctx),
        "precos": precos,
        "empresas": D.empresas(ctx),
        "grupos": grupos_da_tela(ctx),
        "licitacao": D.licitacao(ctx),
        "contas": D.contas(ctx),
        "indicios": {"fichas": ind["fichas"], "familias": ind["familias"], "rotulos": ind["rotulos"],
                     "estacoes_da_familia": ind["estacoes_da_familia"], "estacoes": D.ESTACOES_TEXTO},
        "transparencia": D.transparencia(ctx),
        "sem_publicacao": D.sem_publicacao(ctx),
        "tempo": D.tempo(ctx),
    }
    # 03/12/2026: a etapa do cruzamento com a JUCEG e o CPF das empresas (pedido da titular), e as contagens das
    # telas que não seguem o mês (grupos e JUCEG valem de 2024 a 2026) para o fluxo da navegação.
    paginas["juceg"] = J.dados(paginas["grupos"], ctx.entradas.get("procuracoes"),
                               (paginas["empresas"] or {}).get("fornecedores"),
                               oficio=(RAIZ / "relatorios" / "onisciente" / "oficios_procuracoes.txt").exists(),
                               banco_razoes=J.razoes_do_banco(ctx.con, [str(r.get("raiz") or "") for r in
                                                                        paginas["grupos"].get("representacoes") or []]))
    pf, lf = paginas["grupos"].get("por_faixa") or {}, paginas["grupos"].get("laranjas_por_faixa") or {}
    paginas["emendas"] = E.dados(ctx)          # 24/12/2026: as emendas parlamentares do ano (pedido do titular)
    paginas["entidades"] = EE.dados(ctx, paginas["emendas"])    # 25/12/2026: a ficha de cada entidade (pedido do titular)
    paginas["portal"] = Q.dados(ctx)           # 24/12/2026: o que o portal da Prefeitura publica além da despesa e da folha
    comum["fixas"] = {
        "grupos": {"n": int((pf.get("forte") or 0) + (pf.get("medio") or 0) + (lf.get("forte") or 0) + (lf.get("medio") or 0)),
                   "critica": int((pf.get("forte") or 0) + (lf.get("forte") or 0)),
                   "rotulo": "indício(s) forte(s) e médio(s) de parentesco e de laranja, 2024 a 2026"},
        "juceg": J.contagem(paginas["juceg"]),
        "emendas": E.contagem(paginas["emendas"]),
        "portal": Q.contagem(paginas["portal"]),
        # 06/12/2026: os dados a pedir por acesso à informação, na cor do "a confirmar" (ausência de publicação).
        "sem_publicacao": {"n": len(paginas["sem_publicacao"]["pedidos"]), "critica": 0, "semdado": True,
                           "rotulo": "dado(s) sem publicação a pedir por acesso à informação"},
    }
    for pid, temas in TEMAS_DA_PAGINA.items():
        if pid in paginas and pid != "indicios":
            paginas[pid]["fichas"] = [f for f in ind["fichas"] if f["tema"] in temas]
    return comum, paginas, D.indice_das_fichas(ind["fichas"])


def indice_de_hashes(paginas: list[dict], chaves: dict[str, set[str]], originais: og.Originais) -> list[dict]:
    """Os hashes das fontes de todas as páginas, para a busca por hash da tela de indícios (as fichas já vão
    com os seus hashes na própria tela). Cada fonte entra com o hash da resposta (sha256) e, quando o banco
    tem rastreio, com o hash do registro da coleta; ``p`` é a primeira tela, na ordem das etapas, que mostra
    um número dessa fonte."""
    out, vistos = [], set()
    for pg in paginas:
        for chave in sorted(chaves.get(pg["id"], ())):
            o = originais.tabela.get(chave)
            if o is None:
                continue
            for tipo, h in (("resposta", o.sha256), ("registro", o.registro)):
                if not h or (tipo, h, chave) in vistos:
                    continue
                vistos.add((tipo, h, chave))
                d = {"h": h, "t": tipo, "k": chave, "r": o.rotulo, "p": pg["id"]}
                if o.url:
                    d["u"] = o.url
                if tipo == "registro" and o.confere:
                    d["v"] = 1
                out.append(d)
    return out


def gerar(destino: Path = DESTINO, *, banco: Path = BANCO, alvo: str = "goiania",
          panoramas: dict[str, dict] | None = None, brutos: Path | None = None, hoje: date | None = None,
          entradas: dict[str, dict] | None = None) -> list[Path]:
    """Gera o site inteiro em ``destino`` e devolve os arquivos escritos."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    con = abrir(banco)
    try:
        originais = og.Originais(con=con, brutos=Path(brutos) if brutos else None, destino=destino / "originais")
        a = carregar_alvo(RAIZ / "alvos" / f"{alvo}.toml")
        ctx = D.Contexto(con=con, banco=Path(banco), alvo=a, alvo_id=alvo, mapa=carregar_mapa(),
                         originais=originais,
                         panoramas=panoramas if panoramas is not None else panoramas_dos_relatorios(),
                         entradas=entradas if entradas is not None else D.carregar_entradas(),
                         hoje=hoje or date.today(),
                         alvos=[{"id": alvo, "nome": a.nome, "url": "index.html"}])
        comum, paginas, indice = montar(ctx)
        # 21/12/2026: a tela Constelação e Mosaico (modelo de layout da titular), com os mesmos dados das telas.
        constelacao = C.dados(comum, paginas, (paginas.get("indicios") or {}).get("fichas") or [], con)
        # 27/12/2026: o histórico de recursos de cada entidade, por ano, esfera e tipo (pedido do titular, para a tela do Eldorado).
        historico = H.exportar(con, H.dados(con, paginas["emendas"]["emendas"], paginas["entidades"]["todas"], N.mapa())) if "entidades" in paginas else ""
    finally:
        con.close()
    # A tela das entidades mostra só as OSCs, as cooperativas e o Sistema S; o arquivo de dados das emendas leva todas.
    por_entidade = EE.para_o_arquivo({"todas": paginas["entidades"].pop("todas")}) if "entidades" in paginas else {}
    escritos = []
    for nome in ("app.css", "app.js", "escudo.webp"):
        shutil.copyfile(ESTATICO / nome, destino / nome)
        escritos.append(destino / nome)
    versao = _versao(ESTATICO / "app.css", ESTATICO / "app.js")
    chaves_comum = chaves_de_fonte(comum)
    chaves = {p["id"]: chaves_comum | chaves_de_fonte(paginas[p["id"]]) for p in comum["paginas"]}
    if "indicios" in paginas:
        paginas["indicios"]["hashes"] = indice_de_hashes(comum["paginas"], chaves, originais)
    for p in comum["paginas"]:
        dados = pronto_para_tela(paginas[p["id"]])
        fontes = pronto_para_tela(originais.como_dict(chaves_comum | chaves_de_fonte(dados)))
        arq = destino / f"{p['id']}.html"
        arq.write_text(html(p, pronto_para_tela(comum), dados, fontes, indice, versao_estatico=versao), encoding="utf-8")
        escritos.append(arq)
    escritos.append(C.escrever(destino, constelacao, pronto_para_tela(comum)))
    # 24/12/2026: as emendas também como arquivo de dados, para outro sistema do titular (o Farol) ler sempre a última coleta.
    if "emendas" in paginas:
        arq = destino / E.ARQUIVO
        arq.write_text(json.dumps(pronto_para_tela(E.exportar(paginas["emendas"], (hoje or date.today()).isoformat(), por_entidade)),
                                  ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        escritos.append(arq)
    if historico:
        arq = destino / H.ARQUIVO
        arq.write_text(historico, encoding="utf-8")
        escritos.append(arq)
    return escritos
