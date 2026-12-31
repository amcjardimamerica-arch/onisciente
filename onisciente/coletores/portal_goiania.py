"""O portal da transparência da Prefeitura de Goiânia, módulo a módulo, na íntegra.

Até 24/12/2026 o sistema lia do portal só a despesa (``goiania_transweb``) e a folha. Este coletor lê as
outras consultas do mesmo sistema (www10.goiania.go.gov.br/TransWeb/, OutSystems): abre a página, aplica o
filtro de mês e ano com o botão da própria tela e pede a exportação CSV, como faz quem consulta pelo
navegador. O que a fonte publica é gravado inteiro, com todas as colunas e com o nome que ela dá a cada uma.

Metade do portal fica em outro endereço (goiania.nucleogov.com.br) e recusa o robô com HTTP 403. A recusa
não é contornada: o que foi lido na tela, por navegador comum, entra em ``portal/leitura_tela`` com a data e
a marca de leitura de tela (``config/portal_goiania.yml``, ``leitura_de_tela``).

O que não se lê vira falha descrita no índice, nunca zero.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import html as _html
import io
import json
import re
import time
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import yaml

from .. import RAIZ, escopo
from . import goiania_transweb as tw
from .base import Leitura, ler as ler_url

CONFIG = RAIZ / "config" / "portal_goiania.yml"
PASTA = RAIZ / "dados" / "onisciente" / "portal"
MESES = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro",
         "Outubro", "Novembro", "Dezembro")


def carregar_config(caminho: Path = CONFIG) -> dict:
    """A configuração, com ``anos`` acompanhando o calendário: de 2024 ao ano corrente (decisão R-02)."""
    cfg = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    cfg.setdefault("anos", escopo.exercicios())
    return cfg


# --- O CSV do portal ------------------------------------------------------------------------------


def decodificar(conteudo: bytes) -> str:
    """UTF-8 quando é UTF-8; senão a codificação do Windows, que é a do TransWeb."""
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("cp1252", errors="replace")


def ler_csv(conteudo: bytes, *, separador: str = ";", cabecalho: list[str] | None = None, com_html: bool = False) -> tuple[list[str], list[dict]]:
    """As linhas da exportação, com os títulos da fonte. O portal enche os campos com espaços até a largura
    da coluna: só esse enchimento sai. ``cabecalho`` serve para o módulo cujo título vem colado na primeira
    linha de dados (Lista de Sanções): o texto do título é cortado e as colunas são as da configuração."""
    texto = decodificar(conteudo)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    if com_html:                    # a fonte exporta as marcas da página dentro da célula, com o separador no meio
        texto = re.sub(r"</?[a-zA-Z][^>]*>", "", texto)
    if cabecalho:
        cru = re.compile(r"\s*;\s*".join(re.escape(c) for c in cabecalho))
        m = cru.match(texto.lstrip("\ufeff \n"))
        if not m:
            raise ValueError("o título das colunas mudou")
        texto = texto.lstrip("\ufeff \n")[m.end():].lstrip("\n")
        linhas = list(csv.reader(io.StringIO(texto), delimiter=separador))
        titulos = list(cabecalho)
    else:
        linhas = list(csv.reader(io.StringIO(texto), delimiter=separador))
        titulos = [t.strip() for t in linhas.pop(0)] if linhas else []
    saida = []
    for l in linhas:
        if not any(c.strip() for c in l):
            continue
        if len(l) > len(titulos) and all(not c.strip() for c in l[len(titulos):]):
            l = l[:len(titulos)]
        d = {t: re.sub(r"[ \t\xa0]+", " ", c).strip() for t, c in zip(titulos, l)}
        if len(l) > len(titulos):                 # separador dentro do texto: nada se perde
            d["_colunas_a_mais"] = [c.strip() for c in l[len(titulos):]]
        elif len(l) < len(titulos):
            d["_colunas_a_menos"] = len(titulos) - len(l)
        saida.append(d)
    return titulos, saida


# --- A consulta -------------------------------------------------------------------------------------


def _form(conteudo: bytes, campos=("wtselExportar",)) -> tw.Formulario | None:
    for f in tw.formularios(conteudo):
        if f.achar(campos):
            return f
    return None


def _preencher(form: tw.Formulario, filtros: dict[str, str | None]) -> dict[str, str]:
    v = {}
    for campo, texto in filtros.items():
        nome = form.achar([campo])
        if nome is None:
            raise ValueError(f"campo {campo} não achado na página")
        opcoes = form.opcoes.get(nome) or []
        if texto is None:                         # "Todos": a primeira opção
            v[nome] = opcoes[0][0] if opcoes else ""
            continue
        achadas = [o for o, t in opcoes if tw.norm(t) == tw.norm(texto)]
        if not achadas:
            raise ValueError(f"a página não oferece {texto} em {campo}")
        v[nome] = achadas[0]
    return v


def exportar(mod: dict, filtros: dict[str, str | None], *, base: str, ler=ler_url, tempo: int = 180) -> Leitura:
    """Uma exportação: abre a página, aplica os filtros com o botão da tela (OsAjax) e exporta o CSV, tudo
    na mesma sessão. Levanta ValueError quando a página não traz o que a configuração diz."""
    url = urljoin(base, mod["pagina"])
    aberta = ler(url, tempo=tempo)
    if not aberta.ok:
        return aberta
    form = _form(aberta.conteudo)
    if form is None:
        return Leitura(False, url, erro="a página abriu sem o formulário de exportação", http=aberta.http)
    try:
        valores = _preencher(form, filtros)
    except ValueError as e:
        return Leitura(False, url, erro=str(e), http=aberta.http)
    estado = {**form.campos, **valores}
    alvo, evento = None, ""
    if mod.get("botao"):
        achado = form.botao([mod["botao"]])
        alvo = achado[0] if achado else None
    elif mod.get("campo_que_filtra"):
        alvo, evento = form.achar([mod["campo_que_filtra"]]), "Change"
    if (mod.get("botao") or mod.get("campo_que_filtra")) and filtros:
        if alvo is None:
            return Leitura(False, url, erro="o botão da consulta não foi achado", http=aberta.http)
        corpo = form.envio_ajax(valores, alvo, evento=evento)
        resp = ler(url, formulario=corpo, cabecalhos=tw.cabecalhos_osajax(url), tempo=tempo)
        if not resp.ok:
            return Leitura(False, url, erro=f"o filtro não foi aceito: {resp.erro}", http=resp.http)
        estado = {**tw.estado_do_envio(corpo, form)}
        novo = tw.resposta_outsystems(resp.conteudo)
        if novo is None:
            return Leitura(False, url, erro="o filtro voltou sem a resposta esperada", http=resp.http)
        estado.update(novo[1])
    campo = form.achar(["wtselExportar"])
    botao = form.botao(["wtbtnExportar"])
    base_form = tw.Formulario(form.acao, form.metodo, campos=estado, tipos=form.tipos, opcoes=form.opcoes,
                              botoes=form.botoes)
    corpo = base_form.envio({**valores, campo: form.valor_de_opcao(campo, "CSV")}, botao=botao)
    for k in ("__AJAX", "__AJAXEVENT"):
        corpo.pop(k, None)
    corpo["__EVENTTARGET"] = ""
    resp = ler(url, formulario=corpo, tempo=tempo)
    inicio = resp.conteudo[:600].lstrip().lower()
    if resp.ok and (inicio.startswith(b"<!doc") or inicio.startswith(b"<html")):
        return Leitura(False, url, erro="a exportação voltou como página: " + tw.motivo_da_resposta(resp.conteudo),
                       http=resp.http)
    return resp


def recortes(mod: dict, anos: list[int], hoje: date) -> list[tuple[str, dict]]:
    """Os pedidos de um módulo: por mês, por ano ou um só."""
    ca, cm = mod.get("campo_ano"), mod.get("campo_mes")
    if mod["recorte"] == "tudo":
        return [("tudo", {})]
    if mod["recorte"] == "ano":
        return [(str(a), {ca: str(a), **({cm: None} if cm else {})}) for a in anos]
    return [(f"{a}-{m:02d}", {ca: str(a), cm: MESES[m - 1]}) for a in anos for m in range(1, 13)
            if (a, m) <= (hoje.year, hoje.month)]


def _ano(texto: str) -> int | None:
    d = tw.data_br(texto)
    return d.year if d else None


def no_escopo(mod: dict, linha: dict, anos: list[int]) -> bool:
    """O módulo que só exporta tudo de uma vez é recortado aqui: fica a linha em que alguma das datas
    configuradas cai no escopo, ou cuja vigência alcança o primeiro ano dele."""
    datas = mod.get("datas_do_escopo")
    if not datas:
        return True
    lidos = [_ano(linha.get(c, "")) for c in datas]
    if any(a in anos for a in lidos):
        return True
    fim = _ano(linha.get(mod.get("fim_da_vigencia", ""), ""))
    ini = _ano(linha.get(mod.get("inicio_da_vigencia", ""), ""))
    return bool(fim and ini and fim >= min(anos) and ini <= max(anos))


# --- Os documentos por grupo e ano (LRF, orçamento, contabilidade, prestação de contas) ---------------


def opcoes_no_trecho(trecho: str) -> list[tuple[str, str]]:
    return [(_html.unescape(v), _html.unescape(re.sub(r"<[^>]+>", "", t)).strip())
            for v, t in re.findall(r"<option[^>]*value=\"([^\"]*)\"[^>]*>(.*?)(?:</option>|(?=<option)|$)", trecho, re.S)]


def links_no_trecho(trecho: str, url: str) -> list[dict]:
    achados = []
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", trecho, re.S | re.I):
        href = re.search(r"href=[\"']([^\"']+)[\"']", m.group(1))
        texto = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if href:
            achados.append({"titulo": texto, "url": urljoin(url, _html.unescape(href.group(1)))})
    return achados


def documentos(mod: dict, anos: list[int], *, base: str, ler=ler_url, tempo: int = 120, bruto=None) -> tuple[list[dict], list[str]]:
    """A lista de documentos de uma página com Grupo e Ano: escolhe o grupo, lê os anos que ele oferece,
    pesquisa cada ano do escopo e guarda o título e o endereço de cada documento."""
    url = urljoin(base, mod["pagina"])
    aberta = ler(url, tempo=tempo)
    if not aberta.ok:
        return [], [aberta.erro]
    form = _form(aberta.conteudo, ("wtCboGrupo",))
    if form is None:
        return [], ["a página abriu sem o campo de grupo"]
    grupo, ano = form.achar(["wtCboGrupo"]), form.achar([mod["campo_ano"]])
    pesquisar = form.botao(["Pesquisar"])[0]
    docs, falhas = [], []
    estado = dict(form.campos)
    cab = tw.cabecalhos_osajax(url)
    fixos = {x["url"] for x in links_no_trecho(aberta.texto, url)}
    for valor, nome in form.opcoes[grupo]:
        if not nome or tw.norm(nome).startswith(("SELECION", "TODOS")) or tw.norm(nome) in ("-", "GRUPO"):
            continue
        f = tw.Formulario(form.acao, form.metodo, campos=estado, tipos=form.tipos, opcoes=form.opcoes,
                          botoes=form.botoes, ajax=form.ajax)
        corpo = f.envio_ajax({grupo: valor}, grupo, evento="Change")
        r = ler(url, formulario=corpo, cabecalhos=cab, tempo=tempo)
        novo = tw.resposta_outsystems(r.conteudo) if r.ok else None
        if novo is None:
            falhas.append(f"{nome}: o grupo não abriu ({r.erro or 'resposta inesperada'})")
            continue
        if bruto:
            bruto(f"{mod['id']}_grupo_{valor}", novo[0])
        estado = {**tw.estado_do_envio(corpo, form), **novo[1]}
        oferecidos = [(v, t) for v, t in opcoes_no_trecho(novo[0]) if re.fullmatch(r"\d{4}", t)]
        faltam = [a for a in anos if str(a) not in [t for _v, t in oferecidos]]
        if faltam:
            falhas.append(f"{nome}: a página não oferece {', '.join(map(str, faltam))}")
        for v, t in oferecidos:
            if int(t) not in anos:
                continue
            f = tw.Formulario(form.acao, form.metodo, campos=estado, tipos=form.tipos, opcoes=form.opcoes,
                              botoes=form.botoes, ajax=form.ajax)
            corpo = f.envio_ajax({grupo: valor, ano: v}, pesquisar)
            r = ler(url, formulario=corpo, cabecalhos=cab, tempo=tempo)
            novo = tw.resposta_outsystems(r.conteudo) if r.ok else None
            if novo is None:
                falhas.append(f"{nome} {t}: a pesquisa não voltou ({r.erro or 'resposta inesperada'})")
                continue
            if bruto:
                bruto(f"{mod['id']}_{valor}_{t}", novo[0])
            estado = {**tw.estado_do_envio(corpo, form), **novo[1]}
            for x in links_no_trecho(novo[0], url):
                if x["url"] not in fixos and not x["url"].lower().startswith("javascript"):
                    docs.append({"grupo": nome, "ano": int(t), **x})
    return docs, falhas


# --- Gravar ------------------------------------------------------------------------------------------


def gravar_jsonl(caminho: Path, linhas: list[dict]) -> str:
    """JSON por linha, comprimido sempre igual (sem data no cabeçalho do gzip). Devolve o SHA-256."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    corpo = "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in linhas).encode("utf-8")
    dados = gzip.compress(corpo, 9, mtime=0)
    caminho.write_bytes(dados)
    return hashlib.sha256(dados).hexdigest()


def ler_jsonl(caminho: Path) -> list[dict]:
    if not caminho.exists():
        return []
    return [json.loads(l) for l in gzip.decompress(caminho.read_bytes()).decode("utf-8").splitlines() if l]


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- A rodada -----------------------------------------------------------------------------------------


def carregar_indice(pasta: Path = PASTA) -> dict:
    p = pasta / "indice.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"modulos": {}, "documentos": {}}


def _arquivo(mod: dict, rotulo: str) -> str:
    return f"{mod['id']}.jsonl.gz" if rotulo == "tudo" else f"{mod['id']}_{rotulo[:4]}.jsonl.gz"


def _a_ler(mod: dict, rots: list[tuple[str, dict]], guardado: dict, hoje: date, completa: bool, releitura: int) -> list:
    """Sem ``completa``, os recortes já lidos não voltam, a não ser os do ano corrente (módulo por ano) e os
    últimos ``releitura`` meses (módulo por mês): o que a fonte ainda pode mudar."""
    if completa:
        return rots
    meses = [r for r, _ in rots][-releitura:]
    fica = []
    for rot, f in rots:
        g = guardado.get(rot)
        novo = not g or g.get("erro")
        # Nos três primeiros meses o ano anterior também volta: a fonte ainda lança e corrige dezembro.
        anos_vivos = {str(hoje.year)} | ({str(hoje.year - 1)} if hoje.month <= 3 else set())
        vivo = rot == "tudo" or rot in anos_vivos or (len(rot) == 7 and rot in meses)
        if novo or vivo:
            fica.append((rot, f))
    return fica


def resumir(mod: dict, linhas: list[dict]) -> dict:
    """Contagem, soma e distribuição por ano, sem os nomes. Para a lista que a fonte deixou de atualizar e que
    traz o nome de pessoas: republicar o nome diria hoje, como verdade, uma dívida que pode já estar paga."""
    soma, por_ano = 0.0, Counter()
    for x in linhas:
        v = tw.valor_br(x.get(mod["valor"], "")) or 0.0
        soma += v
        por_ano[str(_ano(x.get(mod["data"], "")) or "sem data")] += v
    return {"soma": round(soma, 2), "soma_por_ano_da_divida": {k: round(v, 2) for k, v in sorted(por_ano.items())}}


def coletar_modulo(mod: dict, cfg: dict, indice: dict, *, pasta: Path = PASTA, ler=ler_url, hoje: date | None = None,
                   completa: bool = False, releitura: int = 3, pausa: float = 1.0, diz=print) -> None:
    hoje = hoje or date.today()
    anos = cfg["anos"]
    reg = indice["modulos"].setdefault(mod["id"], {})
    reg.update(nome=mod["nome"], url=urljoin(cfg["base"], mod["pagina"]))
    lidos = reg.setdefault("recortes", {})
    por_arquivo: dict[str, dict[str, list[dict]]] = {}
    for rot, filtros in _a_ler(mod, recortes(mod, mod.get("anos") or anos, hoje), lidos, hoje, completa, releitura):
        t0 = time.monotonic()
        quando = agora()
        try:
            with tw.sessao_de_cookies():
                r = exportar(mod, filtros, base=cfg["base"], ler=ler)
            if not r.ok:
                raise ValueError(r.erro or f"HTTP {r.http}")
            colunas, linhas = ler_csv(r.conteudo, separador=mod.get("separador", ";"), cabecalho=mod.get("cabecalho"),
                                       com_html=bool(mod.get("com_html")))
            if not colunas:
                raise ValueError("a exportação veio vazia, sem nem os títulos das colunas")
        except Exception as e:  # noqa: BLE001 (a falha fica descrita no índice; o que já estava gravado fica)
            anterior = lidos.get(rot, {})
            lidos[rot] = {**anterior, "erro": str(e)[:300], "tentado_em": quando}
            diz(f"{mod['id']} {rot}: FALHA {str(e)[:200]}")
            time.sleep(pausa)
            continue
        sha = hashlib.sha256(r.conteudo).hexdigest()
        iguais = [o for o, g in lidos.items() if o != rot and g.get("sha256") == sha and g.get("lido_em")]
        if iguais and linhas and filtros:
            # Dois períodos com a mesma resposta, byte a byte: o filtro não pegou. Não é dado do período.
            lidos[rot] = {"erro": f"a resposta é igual à de {iguais[0]}: o filtro de período não foi aplicado",
                          "tentado_em": quando}
            diz(f"{mod['id']} {rot}: FALHA filtro não aplicado (igual a {iguais[0]})")
            time.sleep(pausa)
            continue
        dentro = [x for x in linhas if no_escopo(mod, x, anos)]
        fora = 0
        if mod.get("data") and rot != "tudo":
            for x in dentro:
                d = tw.data_br(x.get(mod["data"], ""))
                if d and not d.isoformat().startswith(rot):
                    fora += 1
        for x in dentro:
            x["_recorte"] = rot
        lidos[rot] = {"lido_em": quando, "sha256": sha, "bytes": len(r.conteudo), "linhas_na_fonte": len(linhas),
                      "linhas": len(dentro), **({"com_data_de_outro_periodo": fora} if fora else {})}
        reg["colunas"] = colunas
        if mod.get("so_resumo"):
            lidos[rot]["resumo"] = resumir(mod, dentro)
            diz(f"{mod['id']} {rot}: {len(linhas)} linhas na fonte, só o resumo gravado")
            time.sleep(pausa)
            continue
        por_arquivo.setdefault(_arquivo(mod, rot), {})[rot] = dentro
        diz(f"{mod['id']} {rot}: {len(linhas)} linhas na fonte, {len(dentro)} no escopo, "
            f"{time.monotonic() - t0:.0f} s{f', {fora} com data de outro período' if fora else ''}")
        time.sleep(pausa)
    arquivos = reg.setdefault("arquivos", {})
    for nome, novos in por_arquivo.items():
        ficam = [x for x in ler_jsonl(pasta / nome) if x.get("_recorte") not in novos]
        todas = ficam + [x for rot in novos for x in novos[rot]]
        todas.sort(key=lambda x: x.get("_recorte", ""))
        arquivos[nome] = {"linhas": len(todas), "sha256": gravar_jsonl(pasta / nome, todas)}


def coletar_documentos(mod: dict, cfg: dict, indice: dict, *, ler=ler_url, diz=print) -> None:
    quando = agora()
    reg = indice["documentos"].setdefault(mod["id"], {})
    reg.update(nome=mod["nome"], url=urljoin(cfg["base"], mod["pagina"]))
    try:
        with tw.sessao_de_cookies():
            docs, falhas = documentos(mod, cfg["anos"], base=cfg["base"], ler=ler)
    except Exception as e:  # noqa: BLE001
        docs, falhas = [], [repr(e)[:300]]
    reg["avisos"] = falhas
    if docs:
        vistos, unicos = set(), []
        for d in docs:
            if (d["grupo"], d["ano"], d["url"]) not in vistos:
                vistos.add((d["grupo"], d["ano"], d["url"]))
                unicos.append(d)
        reg.update(lido_em=quando, itens=unicos)
        reg.pop("erro", None)
    else:
        reg.update(erro="nenhum documento lido", tentado_em=quando)
    diz(f"{mod['id']}: {len(docs)} documentos; {'; '.join(falhas)[:400]}")


def rodar(so: list[str] | None = None, *, completa: bool = False, pasta: Path = PASTA, ler=ler_url, diz=print) -> dict:
    cfg = carregar_config()
    indice = carregar_indice(pasta)
    pasta.mkdir(parents=True, exist_ok=True)

    def salvar():
        indice["atualizado_em"] = agora()
        (pasta / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    for m in cfg["modulos"]:
        if not so or m["id"] in so:
            coletar_modulo(m, cfg, indice, pasta=pasta, ler=ler, completa=completa, diz=diz)
            salvar()
    for m in cfg["documentos"]:
        if not so or m["id"] in so:
            coletar_documentos(m, cfg, indice, ler=ler, diz=diz)
            salvar()
    return indice


def main(argv: list[str] | None = None) -> int:
    import argparse
    p = argparse.ArgumentParser(description="Lê o portal da transparência da Prefeitura de Goiânia, módulo a módulo.")
    p.add_argument("--modulos", default="", help="ids separados por vírgula; vazio lê todos")
    p.add_argument("--completa", action="store_true", help="relê todos os períodos do escopo")
    a = p.parse_args(argv)
    ind = rodar([x.strip() for x in a.modulos.split(",") if x.strip()], completa=a.completa,
                diz=lambda t: print(t, flush=True))
    erros = [f"{m} {r}" for m, reg in ind["modulos"].items() for r, g in reg.get("recortes", {}).items() if g.get("erro")]
    print(f"{len(erros)} períodos com falha registrada" + (": " + ", ".join(erros[:20]) if erros else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
