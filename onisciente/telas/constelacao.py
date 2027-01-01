"""A tela Constelação e Mosaico: a trilha do dinheiro em dois painéis lado a lado.

Pedido da titular de 21/12/2026: implantar o modelo de layout "Onisciente · Constelação e Mosaico" com todas as
configurações e informações dele, e, ao selecionar um órgão, o mosaico da direita mostra todos os contratos
daquele órgão por volume financeiro.

A constelação (à esquerda) mostra as ligações: de que receita veio o dinheiro, de que natureza, em que função foi
empenhado, que secretaria contratou e qual empresa recebeu. O mosaico (à direita) mostra a composição do ponto
escolhido. As abas do topo são as seis etapas do gasto e quatro ferramentas (cruzamento, desconformidades,
secretarias e normas); a faixa de alertas filtra os dois painéis ao mesmo tempo.

Os dados são os mesmos das outras telas, montados por ``telas.montar`` a partir do banco: nada vai à rede e
nenhum dado é alterado (regra P-03 da titular). Os valores vão como a fonte publicou; o navegador só soma e
arredonda para mostrar. A modalidade de cada contrato é a que o PNCP publica para a contratação de origem.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .base import consultar, tabela_existe

ESTATICO = Path(__file__).parent / "estatico" / "constelacao"
# 22/12/2026 (decisão L-02 da titular): a Constelação e Mosaico é a entrada do painel. O endereço antigo
# (constelacao.html) continua valendo e leva à entrada, com a aba que estiver no endereço.
ARQUIVO = "index.html"
ANTIGO = "constelacao.html"

ETAPAS = ("origem", "orcamento", "contratacao", "liquidacao", "pagamento", "prestacao")
GRAVIDADES = {"critica": 0, "alta": 1, "media": 2}
CATEGORIAS = {"livre": 0, "vinculada": 1, "sem_catalogo": 2}

# As modalidades do mosaico, com a cor do modelo. Ordem e cores do modelo de 21/12/2026; uma modalidade que o
# PNCP publique e não esteja aqui entra no fim, com outra cor, pelo nome publicado. Contrato sem a contratação de
# origem no banco fica em "Sem modalidade no PNCP".
MODALIDADES = (
    ("Inexigibilidade", "#E2580F"),
    ("Dispensa", "#F5B82E"),
    ("Pregão eletrônico", "#3B82F6"),
    ("Credenciamento", "#22B8CF"),
    ("Concorrência eletrônica", "#1D4ED8"),
    ("Concorrência presencial", "#818CF8"),
    ("Sem modalidade no PNCP", "#7C879F"),
)
_EXTRAS = ("#A78BFA", "#F472B6", "#34D399", "#FB7185", "#94A3B8", "#FBBF24")

_FONTE = re.compile(r"\bfontes?\s+(?:de recurso\s+)?(\d{4})(?!\d)", re.I)
_CNPJ = re.compile(r"(?<![\d.])(\d{2})\.?(\d{3})\.?(\d{3})/?(\d{4})-?(\d{2})(?![\d])")


def _v(x) -> float:
    """O valor de um número das telas (``{"v": ..., "f": ...}``) ou de um número solto."""
    if isinstance(x, dict):
        x = x.get("v")
    try:
        return float(x or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _meses(*listas) -> list[str]:
    todos = sorted({m for lista in listas for m in lista if re.fullmatch(r"\d{4}-\d{2}", str(m or ""))})
    if not todos:
        return []
    a, b = todos[0], todos[-1]
    out, (y, m) = [], (int(a[:4]), int(a[5:]))
    while f"{y:04d}-{m:02d}" <= b:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _modalidade_do_contrato(con) -> dict[str, str]:
    """contrato → modalidade, como o PNCP publica para a contratação de origem (regra P-03: o nome da fonte; só a
    grafia vira a do modelo, sem o hífen do PNCP: "Pregão - Eletrônico" é "Pregão eletrônico")."""
    if con is None or not tabela_existe(con, "pncp_contratos_detalhe") or not tabela_existe(con, "contratacoes_pncp"):
        return {}
    out = {}
    for pid, mod in consultar(con, (
            "SELECT d.contrato_id, k.modalidade FROM pncp_contratos_detalhe d "
            "JOIN contratacoes_pncp k ON k.pncp_id = d.compra_id")):
        n = re.sub(r"\s+", " ", str(mod or "")).strip()
        if not n:
            continue
        partes = [x.strip() for x in n.split(" - ") if x.strip()]
        out[pid] = partes[0] + (" " + " ".join(x.lower() for x in partes[1:]) if len(partes) > 1 else "")
    return out


def dados(comum: dict, paginas: dict, fichas: list[dict], con=None) -> dict:
    """Os dados da tela, no formato do modelo (chaves curtas, listas em vez de objetos, para a página leve)."""
    origem = paginas.get("origem") or {}
    secretarias_pg = paginas.get("secretarias") or {}
    precos = paginas.get("precos") or {}
    execucao = secretarias_pg.get("execucao") or {}

    contratos = precos.get("contratos") or []
    meses = _meses(origem.get("meses", {}).keys(), [m for fn in execucao.values() for m in fn],
                   [c[1] for c in contratos], comum.get("competencias") or [])
    # Todos os meses que alguma fonte já trouxe (o contrato do PNCP pode ser mais novo que a última competência
    # fiscal; revisão de 22/12/2026), nunca depois do mês em que o site foi gerado.
    hoje = str(comum.get("gerado_em") or "")[:7]
    meses = [m for m in meses if m <= hoje] if hoje else meses
    mi = {m: i for i, m in enumerate(meses)}

    # Secretarias (com a função de governo de cada uma) e os órgãos que contrataram no PNCP.
    secs = comum.get("secretarias") or []
    si = {s["id"]: i for i, s in enumerate(secs)}
    nomes = {s["id"]: s["nome"] for s in secs}

    # Fichas: [etapa, sem dado, gravidade, tema, secretarias, meses, título, família, CNPJs, fontes, texto, código]
    fs = []
    for f in fichas:
        if f.get("tema") == "sistema" or f.get("etapa") not in ETAPAS:
            continue
        cs = f.get("cs") or []
        if cs:
            ms = sorted({mi[c] for c in cs if c in mi})
        else:
            de, ate = f.get("de") or "", f.get("ate") or f.get("de") or ""
            ms = [i for m, i in mi.items() if de <= m <= ate]
        texto = " ".join(str(f.get(k) or "") for k in ("titulo", "como_esta"))
        cnpjs = sorted({"".join(m.groups()) for m in _CNPJ.finditer(texto)} - set(f.get("secretarias") or []))
        fontes = sorted(set(_FONTE.findall(texto)))
        fs.append([ETAPAS.index(f["etapa"]), 1 if f.get("condicao") == "sem_dado" else 0,
                   GRAVIDADES.get(f.get("gravidade"), 2), f.get("tema") or "",
                   [si[s] for s in f.get("secretarias") or [] if s in si], ms, f.get("titulo") or "",
                   f.get("familia") or "", cnpjs, fontes, f.get("como_esta") or "", f.get("codigo") or ""])

    # Contratos: [mês, órgão, fornecedor, documento, valor, objeto, modalidade, contrato, chave da empresa]
    mods = [m for m, _ in MODALIDADES]
    cores = [c for _, c in MODALIDADES]
    modalidade = _modalidade_do_contrato(con)
    orgs: list[str] = []
    oi: dict[str, int] = {}
    cont = []
    for c in contratos:
        pid, mes, orgao, forn, ni, objeto, valor = c[0], c[1], c[2], c[3], c[4], c[5], c[6]
        if mes not in mi:
            continue
        if orgao not in oi:
            oi[orgao] = len(orgs)
            orgs.append(orgao)
        nome_mod = modalidade.get(pid, "Sem modalidade no PNCP")
        if nome_mod not in mods:
            mods.append(nome_mod)
            cores.append(_EXTRAS[(len(mods) - len(MODALIDADES) - 1) % len(_EXTRAS)])
        # A chave da empresa: o documento publicado ou, sem documento, o nome (o documento fica como a fonte publicou).
        cont.append([mi[mes], oi[orgao], forn, ni, _v(valor), objeto, mods.index(nome_mod), pid, ni or f"nome:{forn}"])

    # Receita por espécie e natureza, empenho por natureza e função, e as fontes de recurso, mês a mês.
    rec, emp, fv = {}, {}, {}
    for m, x in (origem.get("meses") or {}).items():
        if m not in mi:
            continue
        k = str(mi[m])
        rec[k] = [[e, CATEGORIAS.get(cat, 2), _v(v)] for e, cat, v in x.get("a") or []]
        emp[k] = [[CATEGORIAS.get(cat, 2), fn, _v(v)] for cat, fn, v in x.get("b") or []]
        fv[k] = [[cd, nm, CATEGORIAS.get(cat, 2), _v(r), _v(e)] for cd, nm, cat, r, e in x.get("fv") or []]

    # Execução por função (empenhado, liquidado e pago), mês a mês.
    X = {}
    for fn, porm in execucao.items():
        if fn == "*":
            continue
        X[fn] = {str(mi[m]): [_v(v.get("emp")), _v(v.get("liq")), _v(v.get("pago"))]
                 for m, v in porm.items() if m in mi and isinstance(v, dict)}

    # Grupos econômicos.
    grupos = []
    for g in (paginas.get("grupos") or {}).get("grupos") or []:
        grupos.append({
            "nome": g.get("nome") or "", "vol": _v(g.get("volume")), "pago": _v(g.get("pago")),
            "m": [[m.get("raiz") or "", m.get("razao") or "", m.get("abertura") or "", _v(m.get("capital")),
                   _v(m.get("contratado")), _v(m.get("pago")), list(m.get("cnpjs") or [])]
                  for m in g.get("membros") or []],
            "l": [[l.get("tipo") or "", l.get("a") or "", l.get("b") or ""] for l in g.get("ligacoes") or []],
            "pag": [[p[1], _v(p[2])] for p in g.get("pagadores") or [] if len(p) >= 3]})

    # Pisos e tetos da competência mais recente que os tem.
    pisos, ref = [], ""
    por_c = (paginas.get("pisos") or {}).get("por_c") or {}
    for c in sorted(por_c, reverse=True):
        medidas = por_c[c].get("medidas") or []
        if medidas:
            ref = c
            for p in medidas:
                pct = p.get("percentual")
                pisos.append([p.get("titulo") or "", None if pct is None else round(_v(pct), 2),
                              _v(p.get("limite")), p.get("tipo") or "", p.get("situacao") or "", p.get("funcao"),
                              p.get("norma") or ""])
            break

    leis = paginas.get("leis") or {}
    regras = [[r.get("id"), r.get("titulo"), r.get("familia"), r.get("funcao"), r.get("norma"), r.get("gravidade")]
              for r in leis.get("regras") or []]
    normas = [[n.get("id"), n.get("area"), n.get("norma"), n.get("assunto"), n.get("parametro"),
               list(n.get("conferencias") or []), bool(n.get("localizada"))] for n in leis.get("normas") or []]

    return {
        "meses": meses,
        "secs": [[s["nome"], s.get("funcao") or ""] for s in secs],
        "funcoes": comum.get("funcoes") or {},
        "fichas": fs,
        "orgs": [nomes.get(o, o) for o in orgs],
        "omap": [si.get(o, -1) for o in orgs],
        "cont": cont,
        "mods": mods,
        "modc": cores,
        "grupos": grupos,
        "esp": [[e.get("nome") or "", e.get("esfera") or ""] for e in origem.get("especies") or []],
        "rec": rec, "emp": emp, "fv": fv, "X": X,
        "pisos": pisos, "pisos_ref": ref,
        "regras": regras, "normas": normas,
        "gerado": comum.get("gerado_em") or "",
        "telas": _telas_das_abas(comum.get("paginas") or []),
    }


def _telas_das_abas(paginas: list[dict]) -> dict[str, list]:
    """As telas de detalhe de cada aba: [id, título, pergunta], na ordem da aba."""
    from .pagina import ABAS
    por_id = {p["id"]: p for p in paginas}
    return {aid: [[t, por_id[t]["titulo"], por_id[t].get("pergunta") or ""] for t in telas if t in por_id]
            for aid, _n, _p, _i, telas in ABAS}


def _consulta(comum: dict | None) -> str:
    """As consultas e documentos que o rodapé das telas antigas trazia, e o topo da cadeia do rastreio. Os
    caminhos são os da pasta do painel (docs/onisciente/app), como no rodapé das telas; onisciente/site.py os
    troca pelos do site publicado (revisão do PR 27)."""
    from .pagina import rodape_rastreio
    itens = (("indicios.html#busca-hash", "Procurar por hash"), ("../index.html", "Pareceres mensais"),
             ("../banco/index.html", "O banco de dados"), ("../ux/estudo_ux.md", "Estudo de UX"),
             ("https://github.com/ctresb/leis", "Acervo de leis"))
    lista = "".join(f'<li><a href="{h}"{" rel=\"noopener\"" if h.startswith("http") else ""}>{n}</a></li>'
                    for h, n in itens)
    return f'<ul class="consulta">{lista}</ul>' + rodape_rastreio((comum or {}).get("rastreio"))


def html(d: dict, comum: dict | None = None) -> str:
    """A página inteira: o desenho do modelo, a biblioteca D3 e os dados embutidos."""
    from .pagina import simbolos, topo
    corpo = (ESTATICO / "corpo.html").read_text(encoding="utf-8")
    # 01/01/2027: o botão Guia saiu da barra (L-05); o texto de ajuda e os documentos abrem por dentro do Menu.
    ajuda = '<div><b>Ajuda</b><a href="#gav" id="abreCons">Como ler o painel, consultas e documentos</a></div>'
    corpo = simbolos() + corpo.replace("<!--TOPO-->", topo(
        (comum or {}).get("paginas") or [], "inicio",
        '<div class="alertas" id="alertas" role="group" aria-label="Filtro dos alertas"></div>', ajuda=ajuda))
    corpo = corpo.replace("<!--CONSULTA-->", _consulta(comum))
    css = ((ESTATICO / "constelacao.css").read_text(encoding="utf-8")
           + (ESTATICO.parent / "topo.css").read_text(encoding="utf-8"))
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    d3 = (ESTATICO / "d3.v7.min.js").read_text(encoding="utf-8")
    dados_js = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (
        '<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>Onisciente · Constelação e Mosaico</title>\n'
        # 23/12/2026: sem o ícone, o navegador pedia /favicon.ico, que não existe, e registrava o erro 404 no
        # console da página inicial; as demais telas já tinham o escudo como ícone.
        '<link rel="icon" href="escudo.webp" type="image/webp">\n'
        '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
        '<link href="https://fonts.googleapis.com/css2?family=Zilla+Slab:wght@500;600;700&family=IBM+Plex+Sans:'
        'wght@400;500;600;700&family=IBM+Plex+Sans+Condensed:wght@500;600;700&family=IBM+Plex+Mono:wght@400;500;600'
        '&display=swap" rel="stylesheet">\n'
        f"<style>\n{css}\n</style>\n</head>\n<body>\n{corpo}\n"
        f"<script>\n{d3}\n</script>\n"
        f'<script>\nconst D={dados_js};\n</script>\n'
        f"<script>\n{js}\n</script>\n</body>\n</html>\n")


def escrever(destino: Path, d: dict, comum: dict | None = None) -> Path:
    arq = Path(destino) / ARQUIVO
    arq.write_text(html(d, comum), encoding="utf-8")
    (Path(destino) / ANTIGO).write_text(
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8"><title>Onisciente</title>'
        '<meta http-equiv="refresh" content="0; url=index.html">'
        '<script>location.replace("index.html"+location.search+location.hash)</script></head>'
        '<body><p><a href="index.html">Abrir a Constelação e Mosaico</a></p></body></html>\n', encoding="utf-8")
    return arq
