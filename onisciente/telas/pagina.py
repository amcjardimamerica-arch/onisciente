"""A casca HTML de cada tela: topo com os recortes, a barra das etapas, os ícones, os dados embutidos e o rodapé.

O conteúdo de cada tela é desenhado no navegador por ``app.js`` a partir dos dados embutidos, para que os
recortes (alvo, período e secretaria) mudem a tela sem ir a servidor nenhum. Os ícones das etapas e das três
condições (conforme, alerta, sem dado) vão uma vez em cada página, como símbolos SVG, e o app.js só os usa.
"""

from __future__ import annotations

from html import escape

from .base import json_seguro

FONTES_GOOGLE = ("https://fonts.googleapis.com/css2?family=Zilla+Slab:wght@600;700&family=IBM+Plex+Sans:"
                 "wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap")

# Os grupos da barra, na ordem do gasto público, e o ícone de cada um.
GRUPOS = (
    ("Início", "inicio"), ("Origem do dinheiro", "origem"), ("Orçamento", "orcamento"),
    ("Contratação", "contratacao"), ("Cruzamento de dados", "cruzamento"), ("Liquidação e pagamento", "pagamento"),
    ("Prestação de contas", "prestacao"), ("Consulta", "consulta"),
)

# O fluxo da navegação (pedido da titular de 03/12/2026: a primeira linha como um fluxograma do sistema, sem
# barra de rolagem lateral, cada etapa identificada com os seus alertas, em todas as telas). Cada etapa: o grupo
# das telas, o que ela confere em poucas palavras. A Consulta fica fora do fluxo, ao pé dele.
FLUXO = (
    ("Início", "O mês em um olhar"),
    ("Origem do dinheiro", "Receita e repasses"),
    ("Orçamento", "Pisos, tetos e previsto"),
    ("Contratação", "Licitação, contrato e preço"),
    ("Cruzamento de dados", "CPF dos sócios e JUCEG"),
    ("Liquidação e pagamento", "Execução e pessoal"),
    ("Prestação de contas", "Contas e transparência"),
)

# Ícones próprios (24 x 24, traço da cor do texto). Etapas: origem, orçamento, contratação, liquidação,
# pagamento, prestação de contas. Condições: conforme, alerta, sem dado. Verificado por hash: o sinal
# de cerquilha num hexágono, no mesmo traço das condições e com forma própria (nem círculo, nem
# triângulo, nem quadrado). Demais: início, consulta, secretarias e normas.
ICONES = {
    "inicio": '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v10h13V10"/><path d="M10 20v-5h4v5"/>',
    "origem": ('<ellipse cx="12" cy="6" rx="7" ry="2.8"/><path d="M5 6v4.5c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6"/>'
               '<path d="M5 10.5V15c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8v-4.5"/><path d="M12 18v3.5m-2.2-2 2.2 2 2.2-2"/>'),
    "orcamento": ('<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 6.5h8v3H8z"/>'
                  '<path d="M8.5 13h.01M12 13h.01M15.5 13h.01M8.5 16.5h.01M12 16.5h.01M15.5 16.5h.01"/>'),
    "contratacao": ('<path d="M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8z"/>'
                    '<path d="M14 3v5h5"/><path d="M8 12h8M8 15.5h5"/><path d="M13 19c1-1.4 2-1.4 2.6 0 .5-.8 1.2-.9 1.9-.2"/>'),
    "liquidacao": ('<path d="M3.5 7.5 12 3.5l8.5 4v9L12 20.5l-8.5-4z"/><path d="M3.5 7.5 12 11.5l8.5-4M12 11.5v9"/>'
                   '<path d="m7.5 5.5 8.5 4"/>'),
    "pagamento": ('<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.6"/>'
                  '<path d="M6 9.5v5M18 9.5v5"/>'),
    "prestacao": ('<rect x="5" y="4.5" width="14" height="16.5" rx="2"/><path d="M9 4.5V3h6v1.5"/>'
                  '<path d="m8.8 13 2.3 2.3 4.2-4.6"/>'),
    # 03/12/2026: o cruzamento (dois conjuntos que se cortam, com a marca do que confere) e a Junta (o prédio
    # do registro público com o selo).
    "cruzamento": ('<circle cx="9" cy="12" r="5.6"/><circle cx="15" cy="12" r="5.6"/>'
                   '<path d="m10.6 12.1 1.2 1.2 2-2.3"/>'),
    "juceg": ('<path d="M3.5 9 12 4.5 20.5 9"/><path d="M5.5 10v7.5M9.5 10v7.5M14.5 10v7.5M18.5 10v7.5"/>'
              '<path d="M3 20h18"/>'),
    # 24/12/2026: as emendas (a folha indicada por um parlamentar, com a moeda que ela destina).
    "emendas": ('<path d="M5 3.5h9l4 4v5"/><path d="M14 3.5v4h4"/><path d="M5 3.5v17h6.5"/><path d="M8 11h6M8 14.5h3.5"/>'
                '<circle cx="17" cy="17.5" r="4"/><path d="M17 15.6v3.8"/>'),
    # 24/12/2026: o portal da Prefeitura (a janela com as linhas publicadas).
    "portal": ('<rect x="3.5" y="4.5" width="17" height="15" rx="1.6"/><path d="M3.5 8.8h17"/><path d="M6.2 6.7h.01M8.4 6.7h.01"/>'
               '<path d="M7 12.2h10M7 15.6h6.5"/>'),
    "menu": '<path d="M4 7h16M4 12h16M4 17h10"/>',
    "guia": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.2"/>',
    "consulta": '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5.5 5.5"/><path d="M8 10.5h5"/>',
    "secretarias": ('<path d="M4 21V5.5L12 3v18M12 8.5l8 2V21M3 21h18"/>'
                    '<path d="M7 8.5h2M7 12h2M7 15.5h2M15 13.5h2M15 17h2"/>'),
    "normas": ('<path d="M12 4v16M7 20h10M5 7.5h14"/><path d="m6.5 7.5-3 6.5h6zM17.5 7.5l-3 6.5h6z"/>'
               '<path d="M3.5 14a3 1.6 0 0 0 6 0M14.5 14a3 1.6 0 0 0 6 0"/>'),
    # 06/12/2026: os dados sem publicação (o envelope do pedido de acesso à informação).
    "oficio": ('<rect x="3" y="5.5" width="18" height="13" rx="2"/><path d="m3.6 7 8.4 6.2L20.4 7"/>'),
    "conforme": '<circle cx="12" cy="12" r="9"/><path d="m7.8 12.4 2.8 2.8 5.6-6"/>',
    "alerta": '<path d="M12 3.2 21.6 20H2.4z"/><path d="M12 9.5v5M12 17.3v.2"/>',
    "semdado": ('<rect x="3.5" y="3.5" width="17" height="17" rx="3" stroke-dasharray="3.2 2.4"/>'
                '<path d="M9.7 9.6a2.4 2.4 0 1 1 3.3 2.2c-.7.3-1 .8-1 1.5v.5M12 16.6v.2"/>'),
    "hash": ('<path d="M12 2.6 20.2 7.3v9.4L12 21.4l-8.2-4.7V7.3z"/>'
             '<path d="M10.4 8.2 9.2 15.8M14.8 8.2l-1.2 7.6M8.1 10.4h8.3M7.6 13.6h8.3"/>'),
}

RASTREIO_PENDENTE = "rastreio começa na próxima coleta"


def rodape_rastreio(r: dict | None) -> str:
    """O topo da cadeia do rastreio por hash, no rodapé de todas as páginas, e se ela confere. Sem o
    arquivo do rastreio (banco ainda não migrado), a frase cinza de que o rastreio começa na próxima
    coleta, sem erro."""
    r = r or {}
    if not r.get("rastreado"):
        extra = " (o arquivo do rastreio não pôde ser lido nesta geração)" if r.get("erro") else ""
        return (f'<p class="rastreio-cadeia sem" id="rastreio-cadeia">{icone("hash", "hash sem")}'
                f'Rastreio por hash: {RASTREIO_PENDENTE}{extra}.</p>')
    u = r.get("ultima") or {}
    topo, raiz = u.get("hash") or "", u.get("raiz") or ""
    ok = r.get("ok")
    estado = ("a cadeia confere" if ok else
              f"a cadeia não confere ({r.get('problemas', 0)} problema(s); rode python -m onisciente rastreio)")
    quando = (u.get("fim") or u.get("inicio") or "")[:10]
    # Rodada que não selou nada: a raiz seria a do conjunto vazio; a tela diz isso e mostra a raiz da última
    # rodada que selou registros (verificação de 23/12/2026).
    vazia = not ((u.get("respostas") or 0) + (u.get("registros") or 0))
    c = r.get("ultima_com_registros") or {}
    if vazia:
        motivo = {"recorte_escopo": "recorte do escopo sem nada a retirar",
                  "janela": "coleta sem dado novo"}.get(u.get("modo") or "", "sem dado novo")
        selo = f' (não selou nenhum registro: {escape(motivo)})'
        if c.get("raiz"):
            cq = (c.get("fim") or c.get("inicio") or "")[:10]
            selo += (f'; última rodada com registros: {escape(str(c.get("id", "")))}'
                     + (f" de {escape(cq)}" if cq else "")
                     + f', {int(c.get("registros") or 0)} registro(s) e {int(c.get("respostas") or 0)} resposta(s),'
                     f' raiz {_hash_copiavel(c["raiz"], "raiz de Merkle da última rodada com registros")}')
    else:
        selo = f', raiz {_hash_copiavel(raiz, "raiz de Merkle da rodada")}' if raiz else ""
    return (f'<p class="rastreio-cadeia {"ok" if ok else "falha"}" id="rastreio-cadeia" data-confere="{1 if ok else 0}">'
            f'{icone("hash", "hash " + ("ok" if ok else "falha"))}'
            f'Topo da cadeia do rastreio: rodada {escape(str(u.get("id", "")))}'
            + (f" de {escape(quando)}" if quando else "")
            + f', hash {_hash_copiavel(topo, "hash da rodada")}'
            + selo
            + f'; {int(r.get("rodadas") or 0)} rodada(s); <b>{escape(estado)}</b>.</p>')


def _hash_copiavel(h: str, rotulo: str) -> str:
    """O hash curto (12 caracteres) com o completo no ``title`` e um botão que copia o completo."""
    h = h or ""
    return (f'<code class="hash" title="{escape(rotulo)}: {escape(h)}">{escape(h[:12])}</code>'
            f'<button type="button" class="copiar" data-copiar="{escape(h)}" aria-label="Copiar por inteiro: '
            f'{escape(rotulo)}">copiar</button>')


def simbolos() -> str:
    """O conjunto dos ícones, uma vez por página, para ``<use href="#i-nome">``."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" class="simbolos" aria-hidden="true" focusable="false">'
            + "".join(f'<symbol id="i-{nome}" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" '
                      f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{corpo}</g></symbol>'
                      for nome, corpo in ICONES.items()) + "</svg>")


def icone(nome: str, classe: str = "") -> str:
    return (f'<svg class="ic{(" " + classe) if classe else ""}" viewBox="0 0 24 24" aria-hidden="true" '
            f'focusable="false"><use href="#i-{nome}"/></svg>')


# As abas do painel (o modelo de layout da titular de 21/12/2026; decisão L-02 de 22/12/2026: o painel só com o
# desenho novo). São as mesmas da Constelação e Mosaico, que é a entrada (index.html): as seis etapas do gasto e as
# quatro ferramentas. Cada aba leva às telas de detalhe dela, que trazem tudo o que as telas antigas mostravam.
# (id da aba, nome, passo da etapa ou None, ícone, telas de detalhe)
ABAS = (
    ("inicio", "Início", None, "inicio", ("panorama",)),
    ("origem", "Origem", 1, "origem", ("origem",)),
    ("orcamento", "Orçamento", 2, "orcamento", ("pisos", "tempo")),
    ("contratacao", "Contratação", 3, "contratacao", ("licitacao", "empresas", "precos")),
    ("liquidacao", "Liquidação", 4, "liquidacao", ("trilha",)),
    ("pagamento", "Pagamento", 5, "pagamento", ("trilha", "pessoal")),
    ("prestacao", "Prestação", 6, "prestacao", ("contas", "transparencia")),
    ("cruzamento", "Cruzamento", None, "cruzamento", ("grupos", "juceg")),
    # 24/12/2026 (pedido do titular): as emendas parlamentares do ano; como os Dados sem Publicação, não é uma lente da
    # Constelação e leva direto à tela.
    ("emendas", "Emendas", None, "emendas", ("emendas", "entidades")),
    # 24/12/2026 (pedido do titular): as listas inteiras do portal da Prefeitura, também com ligação direta.
    ("portal", "Portais públicos", None, "portal", ("portal",)),
    ("desconf", "Desconformidades", None, "alerta", ("indicios",)),
    ("secretarias", "Secretarias", None, "secretarias", ("secretarias",)),
    ("normas", "Normas", None, "normas", ("leis",)),
    # A aba dos Dados sem Publicação fica ao lado de Desconformidades, Secretarias e Normas (decisão L-01 de
    # 06/12/2026); ela não é uma lente da Constelação, e leva direto à tela dos pedidos e dos ofícios.
    ("sempub", "Dados sem Publicação", None, "oficio", ("sem_publicacao",)),
)
# As abas que não são lente da Constelação: levam direto à tela.
ABA_DIRETA = {"sempub": "sem_publicacao", "emendas": "emendas", "portal": "portal"}
NOME_LONGO = {"inicio": "Início", "origem": "Origem do dinheiro", "orcamento": "Orçamento",
              "contratacao": "Contratação", "liquidacao": "Liquidação", "pagamento": "Pagamento",
              "prestacao": "Prestação de contas", "cruzamento": "Cruzamento de dados",
              "emendas": "Emendas parlamentares", "portal": "Portais públicos", "desconf": "Desconformidades", "secretarias": "Secretarias", "normas": "Normas",
              "sempub": "Dados sem Publicação"}


# O nome curto que cabe no botão do topo e a cor de cada etapa (as mesmas da Constelação: ETC em constelacao.js).
NOME_CURTO = {"sempub": "Sem publicação", "portal": "Portais"}
COR_DA_ETAPA = {"origem": "#0E9FB5", "orcamento": "#6366F1", "contratacao": "#E2580F", "liquidacao": "#8B3FD9",
                "pagamento": "#D6336C", "prestacao": "#B57C05"}


def _destino(aid: str) -> str:
    return f"{ABA_DIRETA[aid]}.html" if aid in ABA_DIRETA else f"index.html#{aid}"


def aba_da_tela(pid: str) -> str:
    """A aba de uma tela de detalhe (a primeira que a lista, na ordem do gasto)."""
    return next((a[0] for a in ABAS if pid in a[4]), "inicio")


def menu_telas(paginas: list[dict], atual: str = "") -> str:
    """O menu Telas do topo: todas as telas de detalhe, por aba, a um clique (o que o fluxo antigo dava)."""
    tit = {p["id"]: p["titulo"] for p in paginas}
    vistas, blocos = set(), []
    for aid, _n, _p, _i, telas in ABAS:
        itens = []
        for t in telas:
            if t not in tit or (aid == "pagamento" and t == "trilha"):
                continue
            vistas.add(t)
            itens.append(f'<a href="{t}.html" data-pagina="{t}"{" aria-current=\"page\"" if t == atual else ""}>'
                         f'{escape(tit[t])}</a>')
        if itens:
            cor = f' style="--c:{COR_DA_ETAPA[aid]}"' if aid in COR_DA_ETAPA else ""
            blocos.append(f'<div{cor}><b><a href="{_destino(aid)}" data-aba="{aid}">{escape(NOME_LONGO[aid])}</a></b>'
                          f'{"".join(itens)}</div>')
    resto = [p for p in paginas if p["id"] not in vistas]
    if resto:
        blocos.append('<div><b>Outras</b>' + "".join(f'<a href="{p["id"]}.html" data-pagina="{p["id"]}">'
                                                    f'{escape(p["titulo"])}</a>' for p in resto) + '</div>')
    return (f'<details class="menu-telas" id="menu-telas"><summary>{icone("menu")}Menu</summary>'
            f'<nav aria-label="Todas as telas de detalhe">{"".join(blocos)}</nav></details>')


def trilha(paginas: list[dict], aba: str) -> str:
    """Os botões do topo, iguais na entrada e nas telas de detalhe: o Início, as seis etapas do gasto como setas
    encaixadas e as ferramentas. Cada um com o ícone, o nome e o total de alertas do recorte."""
    ids = {p["id"] for p in paginas}
    casa, etapas, ferramentas = [], [], []
    for aid, nome, passo, ic, telas in ABAS:
        corrente = ' aria-current="step"' if aid == aba else ""
        num = f'<span class="num">{passo}</span>' if passo else ""
        classe = "tp-etapa" if passo else "casa" if aid == "inicio" else "ferr"
        cor = f' style="--c:{COR_DA_ETAPA[aid]}"' if passo else ""
        botao = (f'<a href="{_destino(aid)}" data-aba="{aid}" data-telas="{" ".join(t for t in telas if t in ids)}"'
                 f'{corrente} class="{classe}"{cor} title="{escape(NOME_LONGO[aid])}"><span class="cima">{num}{icone(ic)}'
                 f'<span class="cnt" data-total="{aid}"></span></span>'
                 f'<span class="rotulo">{escape(NOME_CURTO.get(aid, nome))}</span></a>')
        (etapas if passo else casa if aid == "inicio" else ferramentas).append(botao)
    sep = '<span class="sep" aria-hidden="true"></span>'
    return (f'<nav class="trilha" id="fluxo" aria-label="Trilha do dinheiro e ferramentas">{"".join(casa)}'
            f'<span class="tp-etapas">{"".join(etapas)}</span>{sep}{"".join(ferramentas)}</nav>')


# Os menus do topo fecham ao clicar fora, ao escolher um item e com Esc.
_FECHA_MENUS = ("<script>(function(){var q='.topo details[open]';function f(e){if(e&&!e.target.isConnected)return;document.querySelectorAll(q).forEach("
                "function(d){if(!e||!d.contains(e.target)||(e.target.closest&&e.target.closest('nav a')))d.open=false})}"
                "document.addEventListener('click',f);document.addEventListener('keydown',function(e){if(e.key!=='Escape')"
                "return;var d=document.querySelector(q);if(d){d.open=false;d.querySelector('summary').focus()}})})()</script>")


def topo(paginas: list[dict], aba: str, segunda_linha: str, *, atual: str = "", acoes: str = "") -> str:
    """O topo inteiro (decisão L-03, 31/12/2026): a marca no painel branco, da altura da barra, e à direita as duas
    linhas, os botões e o que é próprio da tela. Uma função só, para a entrada e o detalhe nunca se separarem."""
    return f"""<header class="topo">
  <a class="marca" href="index.html" aria-label="Onisciente: a Constelação e Mosaico, entrada do painel">
    <img src="escudo.webp" alt="" width="240" height="180"><span class="nm">Onisci<span>ente</span></span>
  </a>
  <div class="topo-corpo">
    <div class="topo-nav">{trilha(paginas, aba)}<div class="acoes">{menu_telas(paginas, atual)}{acoes}</div></div>
    {segunda_linha}
  </div>
</header>{_FECHA_MENUS}"""


def telas_da_aba(paginas: list[dict], atual: str) -> tuple[str, str, str]:
    """A aba da tela, o ícone dela e as telas de detalhe que ela tem, em botões."""
    aba = aba_da_tela(atual)
    tit = {p["id"]: p for p in paginas}
    _a, _n, _p, ic, telas = next(a for a in ABAS if a[0] == aba)
    chips = "".join(
        f'<a href="{t}.html" data-pagina="{t}"{" aria-current=\"page\"" if t == atual else ""}>'
        f'<span class="tela-nome">{escape(tit[t]["titulo"])}</span><span class="cont" data-cont="{t}"></span></a>'
        for t in telas if t in tit)
    return aba, ic, chips


_ICONE_DA_CONSULTA = {"indicios": "alerta", "secretarias": "secretarias", "leis": "normas", "sem_publicacao": "oficio"}


def html(pagina: dict, comum: dict, dados: dict, fontes: dict, indice: list, *, versao_estatico: str) -> str:
    """Uma página completa. ``pagina`` é a entrada de ``comum['paginas']``."""
    pid = pagina["id"]
    titulo = f"{pagina['titulo']} · Onisciente"
    aba, ic_aba, chips = telas_da_aba(comum["paginas"], pid)
    alvo = comum["alvo"]
    descricao = f"{pagina['pergunta']}. {alvo['nome']}."
    faixa = f"""<div class="faixa-aba" id="faixa-aba" aria-label="Telas da aba e recorte dos dados">
  <span class="rot">{icone(ic_aba)}{escape(NOME_LONGO[aba])}</span>
  <nav class="telas-aba" aria-label="Telas de detalhe da aba">{chips}</nav>
  <form class="recorte" id="recorte" data-aberto="false" aria-label="Recorte dos dados" onsubmit="return false">
    <p class="resumo-recorte" id="resumo-recorte" aria-live="polite"></p>
    <label>Alvo<select id="sel-alvo" aria-label="Alvo" title="Alvo" name="alvo"></select></label>
    <label>Período<select id="sel-periodo" aria-label="Período" title="Período" name="c"></select></label>
    <label>Secretaria<select id="sel-secretaria" aria-label="Secretaria" title="Secretaria" name="s"></select></label>
    <div class="botoes">
      <button type="button" class="bt" id="bt-recorte" aria-expanded="false" hidden>Recorte</button>
      <button type="button" class="bt primario" id="bt-apresentar" title="Modo apresentação (tecla P)">▶ <span class="longo">Apresentar</span></button>
      <button type="button" class="bt" id="bt-tema" aria-label="Alternar tema claro e escuro">◐</button>
    </div>
  </form>
</div>"""
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titulo)}</title>
<meta name="description" content="{escape(descricao)}">
<link rel="icon" href="escudo.webp" type="image/webp">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTES_GOOGLE}">
<link rel="stylesheet" href="app.css?v={versao_estatico}">
<link rel="stylesheet" href="topo.css?v={versao_estatico}">
<script>try{{var t=localStorage.getItem('onisciente.tema');if(t)document.documentElement.dataset.theme=t}}catch(e){{}}</script>
</head>
<body data-pagina="{pid}">
{simbolos()}
<a class="pular" href="#conteudo">Pular para o conteúdo</a>
{topo(comum["paginas"], aba, faixa, atual=pid)}
<main id="conteudo" class="wrap" tabindex="-1">
  <header class="cabeca">
    <div>
      <p class="grupo-tela">{icone(_ICONE_DO_GRUPO.get(pagina["grupo"], "consulta"))}{escape(pagina["grupo"])}</p>
      <h1>{escape(pagina["titulo"])}</h1>
      <p class="pergunta">{escape(pagina["pergunta"])}.</p>
    </div>
    <p class="onde" id="onde" aria-live="polite"></p>
  </header>
  <div class="tela" id="tela"><p class="carregando">Montando a tela…</p></div>
  <noscript><p>Esta tela é desenhada no navegador a partir dos dados embutidos na própria página. Ative o
  JavaScript para ver os números, os recortes e a origem de cada dado.</p></noscript>
  <nav class="caminho" id="caminho" aria-label="Tela anterior e próxima, na ordem das etapas"></nav>
</main>
<footer class="rodape">
  <div class="wrap">
    <div>
      <p><b>Onisciente</b>, conferência da prestação de contas, etapa por etapa do gasto público. Cada número mostra a
      sua fonte ao passar o mouse ou tocar; o clique abre o original guardado. Alerta é indício, não acusação.</p>
      <p class="nota" id="gerado"></p>
      {rodape_rastreio(comum.get("rastreio"))}
    </div>
    <ul id="links-rodape">
      <li><a href="index.html">Constelação e Mosaico</a></li>
      <li><a href="../index.html">Pareceres mensais</a></li>
      <li><a href="../banco/index.html">O banco de dados</a></li>
      <li><a href="indicios.html#busca-hash">Procurar por hash</a></li>
      <li><a href="../ux/estudo_ux.md">Estudo de UX</a></li>
      <li><a href="https://github.com/ctresb/leis" rel="noopener">Acervo de leis</a></li>
    </ul>
  </div>
</footer>
<button type="button" class="ao-topo" id="ao-topo" data-visivel="false" aria-label="Voltar ao topo da página" title="Voltar ao topo"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 19V5M5 12l7-7 7 7" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
<div id="dica" role="tooltip" hidden></div>
<div class="palco" id="palco" aria-live="polite"><span class="fonte-tela" id="palco-tela"></span>
<span><span class="contador" id="palco-cont"></span> <button type="button" id="palco-sair">Sair (Esc)</button></span></div>
<script type="application/json" id="d-comum">{json_seguro(comum)}</script>
<script type="application/json" id="d-indice">{json_seguro(indice)}</script>
<script type="application/json" id="d-fontes">{json_seguro(fontes)}</script>
<script type="application/json" id="d-tela">{json_seguro(dados)}</script>
<script src="app.js?v={versao_estatico}"></script>
</body>
</html>
"""


_ICONE_DO_GRUPO = dict(GRUPOS)
