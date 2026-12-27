/* Onisciente: as telas. Desenha cada tela a partir dos dados embutidos na página.
   Toda conta que depende do recorte (período e secretaria) está nas funções puras de L, que os testes
   rodam no Node; o resto é desenho. Nenhum número é desenhado sem a chave da sua fonte. */
(function () {
  'use strict';

  // ===========================================================================================
  // L: lógica pura (sem página). Exportada para os testes.
  // ===========================================================================================
  var L = {};
  var MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro',
    'outubro', 'novembro', 'dezembro'];
  var CURTOS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  var NF2 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var NF1 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  var NF0 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });

  L.brl = function (v) { return 'R$ ' + NF2.format(v); };
  L.brlCurto = function (v) {
    var a = Math.abs(v);
    if (a >= 1e9) return 'R$ ' + NF1.format(v / 1e9) + ' bi';
    if (a >= 1e6) return 'R$ ' + NF1.format(v / 1e6) + ' mi';
    if (a >= 1e4) return 'R$ ' + NF0.format(v / 1e3) + ' mil';
    return L.brl(v);
  };
  L.pct = function (v) { return NF2.format(v) + '%'; };
  L.int = function (v) { return NF0.format(v); };
  L.mes = function (c) { if (!c) return ''; var p = c.split('-'); return MESES[+p[1] - 1] + ' de ' + p[0]; };
  L.mesCurto = function (c) { var p = c.split('-'); return CURTOS[+p[1] - 1] + '/' + p[0].slice(2); };
  L.menos = function (c, n) {
    var p = c.split('-'), t = (+p[0]) * 12 + (+p[1] - 1) - n;
    return Math.floor(t / 12) + '-' + ('0' + (t % 12 + 1)).slice(-2);
  };
  L.data = function (iso) { if (!iso) return ''; var p = iso.slice(0, 10).split('-'); return p[2] + '/' + p[1] + '/' + p[0]; };

  // --- fichas e recortes ---------------------------------------------------------------------
  function g(fi, curto, longo) { return fi[curto] !== undefined ? fi[curto] : fi[longo]; }
  L.periodoDa = function (fi) {
    var cs = fi.cs;
    if (cs && cs.length) return [cs[0], cs[cs.length - 1]];
    return [fi.de || '0000-00', fi.ate || fi.de || '9999-99'];
  };
  L.ativa = function (fi, c) {
    if (fi.cs && fi.cs.length) return fi.cs.indexOf(c) >= 0;
    var p = L.periodoDa(fi);
    return p[0] <= c && c <= p[1];
  };
  L.noPeriodo = function (fi, de, ate) { var p = L.periodoDa(fi); return p[0] <= ate && p[1] >= de; };
  L.daSecretaria = function (fi, s) { return !s || (g(fi, 's', 'secretarias') || []).indexOf(s) >= 0; };
  L.filtrar = function (lista, f) {
    f = f || {};
    var texto = (f.texto || '').toLowerCase();
    return lista.filter(function (fi) {
      if (!L.daSecretaria(fi, f.s)) return false;
      if (f.de || f.ate) { if (!L.noPeriodo(fi, f.de || '0000-00', f.ate || '9999-99')) return false; }
      else if (f.c && !L.ativa(fi, f.c)) return false;
      if (f.familias && f.familias.length && f.familias.indexOf(g(fi, 'f', 'familia')) < 0) return false;
      if (f.gravidades && f.gravidades.length && f.gravidades.indexOf(g(fi, 'g', 'gravidade')) < 0) return false;
      if (f.temas && f.temas.length && f.temas.indexOf(g(fi, 't', 'tema')) < 0) return false;
      if (f.etapas && f.etapas.length && f.etapas.indexOf(L.etapa(fi)) < 0) return false;
      if (f.condicoes && f.condicoes.length && f.condicoes.indexOf(L.condicao(fi)) < 0) return false;
      if (f.estacao && f.estacoesDaFamilia) {
        var est = f.estacoesDaFamilia[g(fi, 'f', 'familia')] || [];
        if (est.indexOf(+f.estacao) < 0) return false;
      }
      if (texto) {
        var alvo = [fi.codigo || fi.k, fi.titulo, fi.como_esta, fi.norma].join(' ').toLowerCase();
        if (alvo.indexOf(texto) < 0) return false;
      }
      return true;
    });
  };
  // A condição de cada ficha (alerta ou sem dado) e a etapa do gasto público em que ela cai.
  L.condicao = function (fi) { return g(fi, 'cd', 'condicao') || 'alerta'; };
  L.etapa = function (fi) { return g(fi, 'e', 'etapa') || ''; };
  L.contar = function (indice, c, s) {
    var out = {};
    L.filtrar(indice, { c: c, s: s }).forEach(function (fi) {
      var t = out[fi.t] || (out[fi.t] = { n: 0, critica: 0, alta: 0, media: 0, alerta: 0, sem_dado: 0 });
      t.n++; t[fi.g] = (t[fi.g] || 0) + 1; t[L.condicao(fi)]++;
    });
    return out;
  };
  // Cada etapa com as três condições: conforme (estação da etapa com documento publicado no mês e tema da
  // etapa sem ficha no recorte), alerta (ficha de indício, com a gravidade) e sem dado (ficha de ausência).
  L.contarEtapas = function (indice, c, s, etapas, comDocumento) {
    var cont = L.contar(indice, c, s), doc = (comDocumento || {})[c] || [], out = {};
    (etapas || []).forEach(function (e) {
      var x = { conforme: 0, alerta: 0, sem_dado: 0, critica: 0, alta: 0, media: 0, n: 0 };
      e.estacoes.forEach(function (n) { if (doc.indexOf(n) >= 0) x.conforme++; });
      e.temas.forEach(function (t) {
        var y = cont[t];
        if (!y) { x.conforme++; return; }
        x.alerta += y.alerta; x.sem_dado += y.sem_dado; x.n += y.n;
        x.critica += y.critica || 0; x.alta += y.alta || 0; x.media += y.media || 0;
      });
      out[e.id] = x;
    });
    return out;
  };
  L.contarPagina = function (contagem, temas, pagina) {
    var r = { n: 0, critica: 0 };
    Object.keys(contagem).forEach(function (t) {
      if (pagina === 'panorama' || pagina === 'indicios' || (temas[t] && temas[t].pagina === pagina)) {
        r.n += contagem[t].n; r.critica += contagem[t].critica || 0;
      }
    });
    return r;
  };

  // 03/12/2026: o fluxo das etapas. A contagem de uma tela: a do recorte pelas fichas, ou a fixa das telas que
  // não seguem o mês (grupos e JUCEG, de 2024 a 2026). A etapa soma as suas telas e leva a pior condição.
  L.contarTela = function (contagem, temas, pagina, fixas) {
    var f = fixas && fixas[pagina];
    if (f) return { n: f.n || 0, critica: f.critica || 0, semdado: f.semdado ? (f.n || 0) : 0, rotulo: f.rotulo || '' };
    var r = L.contarPagina(contagem, temas, pagina);
    return { n: r.n, critica: r.critica, semdado: 0, rotulo: '' };
  };
  // 03/12/2026, pedido da titular: a seta de voltar ao topo aparece só em página de rolagem grande (mais de duas
  // telas de altura) e depois de rolar uma tela inteira; no alto da página ela some.
  L.mostrarTopo = function (rolado, altoPagina, altoJanela) {
    return altoJanela > 0 && altoPagina > altoJanela * 2 && rolado > altoJanela;
  };
  L.estadoEtapa = function (rs) {
    var t = { n: 0, critica: 0, semdado: 0 };
    rs.forEach(function (r) { t.n += r.n; t.critica += r.critica; t.semdado += r.semdado; });
    t.estado = t.critica ? 'critica' : (t.n > t.semdado ? 'alerta' : (t.semdado ? 'semdado' : 'ok'));
    return t;
  };

  // --- origem do dinheiro: receita por espécie, fonte e empenho por função ---------------------
  L.mesesDoAno = function (meses, c) {
    return Object.keys(meses).filter(function (m) { return m.slice(0, 4) === c.slice(0, 4) && m <= c; }).sort();
  };
  var CLASSES = { vinculada: 'Vinculada', livre: 'Livre', sem_catalogo: 'Sem catálogo' };
  // Pontos omissos da auditoria do selo no fluxo (config/pontos_omissos.yml): devolve, por nó de receita do
  // desenho, os pontos que deixam aquela entrada sem a despesa (ou a apresentação) exigida. A espécie pequena
  // que o desenho juntou em "Demais receitas" leva a marca para esse nó. Só marca; nenhum valor muda.
  L.omissosNoFluxo = function (dados, g) {
    var out = {}, pontos = ((dados.omissos || {}).fluxo) || [];
    pontos.forEach(function (p) {
      p.especies.forEach(function (i) {
        // só a espécie que o fluxo juntou em "Demais receitas" passa a marca a esse nó; a que não tem receita no
        // recorte (ou no modo escolhido) não marca nada.
        var id = g.nos['a' + i] ? 'a' + i : (g.nos.aoutras && (g.juntadas || []).indexOf(String(i)) >= 0 ? 'aoutras' : null);
        if (!id) return;
        if (!out[id]) out[id] = [];
        if (out[id].indexOf(p) < 0) out[id].push(p);
      });
    });
    return out;
  };
  // Fontes com receita no ano e nenhum empenho apresentado nos mesmos meses: a receita sem a respectiva despesa.
  // Com o filtro de recurso (livre ou vinculado), só as fontes dessa classe, como no fluxo desenhado acima.
  L.fontesSemDespesa = function (dados, c, modo) {
    var r = {}, e = {}, nome = {};
    modo = modo || 'todo';
    L.mesesDoAno(dados.meses, c).forEach(function (m) {
      (dados.meses[m].fv || []).forEach(function (x) { if (modo !== 'todo' && x[2] !== modo) return; r[x[0]] = (r[x[0]] || 0) + x[3]; e[x[0]] = (e[x[0]] || 0) + x[4]; nome[x[0]] = x[1]; });
    });
    return Object.keys(r).filter(function (f) { return r[f] > 0.005 && !(e[f] > 0.005); })
      .map(function (f) { return { fonte: f, nome: nome[f], receita: r[f] }; })
      .sort(function (a, b) { return b.receita - a.receita; });
  };
  L.somarRio = function (dados, c, modo, funcao, nomesFuncao) {
    modo = modo || 'todo';
    var ms = L.mesesDoAno(dados.meses, c), ai = {}, bf = {};
    ms.forEach(function (m) {
      dados.meses[m].a.forEach(function (x) {
        if (modo !== 'todo' && x[1] !== modo) return;
        var k = x[0] + '|' + x[1]; ai[k] = (ai[k] || 0) + x[2];
      });
      dados.meses[m].b.forEach(function (x) {
        if (modo !== 'todo' && x[0] !== modo) return;
        var k = x[0] + '|' + x[1]; bf[k] = (bf[k] || 0) + x[2];
      });
    });
    var links = [], entra = {}, sai = {}, af = {}, fz = {};
    Object.keys(ai).forEach(function (k) {
      var v = ai[k]; if (v <= 0.005) return;
      var p = k.split('|'); af[p[0]] = (af[p[0]] || 0) + v; entra[p[1]] = (entra[p[1]] || 0) + v;
      links.push({ de: 'a' + p[0], para: 'l' + p[1], v: v, cl: p[1] });
    });
    // as espécies pequenas viram "Demais receitas"
    var ordemAf = Object.keys(af).sort(function (x, y) { return af[y] - af[x]; });
    var manterAf = {}; ordemAf.slice(0, 11).forEach(function (i) { manterAf[i] = 1; });
    var fozLinks = [];
    Object.keys(bf).forEach(function (k) {
      var v = bf[k]; if (v <= 0.005) return;
      var p = k.split('|'); sai[p[0]] = (sai[p[0]] || 0) + v;
      var destino = (!funcao || p[1] === funcao) ? p[1] : 'demais';
      fz[destino] = (fz[destino] || 0) + v;
      fozLinks.push({ de: 'l' + p[0], para: 'f' + destino, v: v, cl: p[0] });
    });
    var ordemFz = Object.keys(fz).filter(function (f) { return f !== 'demais'; }).sort(function (x, y) { return fz[y] - fz[x]; });
    var manterFz = {}; ordemFz.slice(0, funcao ? 1 : 11).forEach(function (f) { manterFz[f] = 1; });
    function junta(lista) {
      var m = {};
      lista.forEach(function (l) { var k = l.de + '>' + l.para + '>' + l.cl; if (m[k]) m[k].v += l.v; else m[k] = { de: l.de, para: l.para, v: l.v, cl: l.cl }; });
      return Object.keys(m).map(function (k) { return m[k]; });
    }
    links = links.map(function (l) { var i = l.de.slice(1); return manterAf[i] ? l : { de: 'aoutras', para: l.para, v: l.v, cl: l.cl }; });
    fozLinks = fozLinks.map(function (l) { var f = l.para.slice(1); return (manterFz[f] || f === 'demais') ? l : { de: l.de, para: 'fdemais', v: l.v, cl: l.cl }; });
    links = junta(links).concat(junta(fozLinks));
    Object.keys(CLASSES).forEach(function (cl) {
      var dif = (entra[cl] || 0) - (sai[cl] || 0);
      if (dif > 0.005 && entra[cl]) links.push({ de: 'l' + cl, para: 'fparada', v: dif, cl: 'parada' });
      else if (dif < -0.005) links.push({ de: 'aanteriores', para: 'l' + cl, v: -dif, cl: cl });
    });
    var nos = {};
    function no(id, col, nome) { if (!nos[id]) nos[id] = { id: id, col: col, nome: nome, entra: 0, sai: 0 }; return nos[id]; }
    links.forEach(function (l) {
      var a = no(l.de, l.de[0] === 'a' ? 0 : 1, ''), b = no(l.para, l.para[0] === 'l' ? 1 : 2, '');
      a.sai += l.v; b.entra += l.v;
    });
    Object.keys(nos).forEach(function (id) {
      var n = nos[id], r = id.slice(1);
      n.v = Math.max(n.entra, n.sai);
      if (id[0] === 'a') n.nome = r === 'outras' ? 'Demais receitas' : r === 'anteriores' ? 'Saldo de anos anteriores e ajustes' : dados.especies[+r].nome;
      if (id[0] === 'a' && dados.especies[+r]) n.esfera = dados.especies[+r].esfera;
      if (id[0] === 'l') n.nome = CLASSES[r] || r;
      if (id[0] === 'f') n.nome = r === 'parada' ? 'Arrecadado e não empenhado' : r === 'demais' ? 'Demais funções' : ((nomesFuncao && nomesFuncao[r]) || 'Função ' + r);
      n.especial = (r === 'parada' || r === 'demais' || r === 'outras' || r === 'anteriores');
    });
    var total = 0; links.forEach(function (l) { if (l.de[0] === 'a') total += l.v; });
    var juntadas = ordemAf.filter(function (i) { return !manterAf[i]; });
    return { nos: nos, links: links, meses: ms, total: total, entra: entra, sai: sai, juntadas: juntadas };
  };
  L.layoutSankey = function (grafo, W, H) {
    var cols = [[], [], []], pad = 10, nw = 14;
    Object.keys(grafo.nos).forEach(function (id) { cols[grafo.nos[id].col].push(grafo.nos[id]); });
    cols.forEach(function (c) { c.sort(function (a, b) { return (a.especial - b.especial) || (b.v - a.v); }); });
    var k = Infinity;
    cols.forEach(function (c) {
      if (!c.length) return;
      var s = c.reduce(function (t, n) { return t + n.v; }, 0);
      k = Math.min(k, (H - pad * (c.length - 1)) / (s || 1));
    });
    if (!isFinite(k)) k = 0;
    var xs = [210, W / 2 - nw / 2, W - 250];
    cols.forEach(function (c, i) {
      var y = 0;
      c.forEach(function (n) { n.x = xs[i]; n.y = y; n.h = Math.max(1, n.v * k); n.w = nw; y += n.h + pad; n.oe = 0; n.os = 0; });
    });
    var ls = grafo.links.slice().sort(function (a, b) {
      return (grafo.nos[a.para].y - grafo.nos[b.para].y) || (grafo.nos[a.de].y - grafo.nos[b.de].y);
    });
    ls.forEach(function (l) {
      var a = grafo.nos[l.de], b = grafo.nos[l.para], w = Math.max(1, l.v * k);
      l.w = w; l.y0 = a.y + a.os + w / 2; a.os += w;
    });
    ls.sort(function (a, b) { return grafo.nos[a.de].y - grafo.nos[b.de].y; });
    ls.forEach(function (l) { var b = grafo.nos[l.para]; l.y1 = b.y + b.oe + l.w / 2; b.oe += l.w; });
    var alto = 0; cols.forEach(function (c) { c.forEach(function (n) { alto = Math.max(alto, n.y + n.h); }); });
    return { cols: cols, links: ls, k: k, alto: alto };
  };

  // --- séries -------------------------------------------------------------------------------
  // Busca por hash: o começo (4 caracteres hexadecimais ou mais) do hash de um achado, das provas dele, da
  // resposta de uma fonte (sha256) ou do registro da coleta (rastreio). Sem rede: só o que as telas levam.
  L.hexDe = function (t) { return String(t === undefined || t === null ? '' : t).toLowerCase().replace(/[^0-9a-f]/g, ''); };
  L.buscarHash = function (q, fichas, hashes, limite) {
    var p = L.hexDe(q), out = [], vistos = {};
    if (p.length < 4) return out;
    function poe(x) { var k = x.t + '|' + x.h + '|' + (x.ficha || x.k); if (!vistos[k]) { vistos[k] = 1; out.push(x); } }
    (fichas || []).forEach(function (fi) {
      var r = fi.rastreio || {};
      var itens = [['achado', r.achado], ['apoio', r.apoio]].concat((r.provas || []).map(function (h) { return ['prova', h]; }));
      itens.forEach(function (x) {
        if (!x[1] || x[1].indexOf(p) !== 0) return;
        if (x[0] === 'prova' && x[1] === r.apoio) return;
        var per = L.periodoDa(fi);
        poe({ h: x[1], t: x[0], ficha: fi.codigo, r: fi.titulo, de: per[0], ate: per[1] });
      });
    });
    (hashes || []).forEach(function (e) {
      if (e.h && e.h.indexOf(p) === 0) poe({ h: e.h, t: e.t, k: e.k, r: e.r, p: e.p, u: e.u, v: e.v });
    });
    return out.slice(0, limite || 20);
  };
  L.janela = function (c, n) { return [L.menos(c, n - 1), c]; };
  L.somaPorMes = function (mapa, de, ate) {
    var n = 0, v = 0;
    Object.keys(mapa || {}).forEach(function (m) { if (m >= de && m <= ate) { n += mapa[m][0]; v += mapa[m][1].v; } });
    return [n, v];
  };

  if (typeof module !== 'undefined' && module.exports) { module.exports = L; return; }

  // ===========================================================================================
  // Página: dados, recorte e componentes
  // ===========================================================================================
  function json(id) { var el = document.getElementById(id); return el ? JSON.parse(el.textContent) : null; }
  var C = json('d-comum'), D = json('d-tela'), F = json('d-fontes') || {}, IND = json('d-indice') || [];
  var PID = document.body.dataset.pagina;
  var TEMAS = C.temas || {};
  var ORDEM = C.paginas.map(function (p) { return p.id; });
  var SEC = {}; C.secretarias.forEach(function (s) { SEC[s.id] = s; });
  var depois = [];

  function esc(t) {
    return String(t === undefined || t === null ? '' : t).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function lerStorage(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function gravarStorage(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* sem armazenamento */ } }

  // --- recorte --------------------------------------------------------------------------------
  var U = new URLSearchParams(location.search);
  var salvo = {}; try { salvo = JSON.parse(lerStorage('onisciente.recorte') || '{}'); } catch (e) { salvo = {}; }
  var S = {
    c: U.get('c') || salvo.c || C.padrao,
    s: U.has('s') ? U.get('s') : (salvo.s || '')
  };
  if (C.competencias.indexOf(S.c) < 0) S.c = C.padrao;
  if (S.s && !SEC[S.s]) S.s = '';
  function funcaoDoRecorte() { return S.s && SEC[S.s] ? SEC[S.s].funcao : null; }
  function qs(extra) {
    var p = new URLSearchParams();
    p.set('c', S.c); if (S.s) p.set('s', S.s);
    Object.keys(extra || {}).forEach(function (k) { if (extra[k] !== null && extra[k] !== undefined && extra[k] !== '') p.set(k, extra[k]); });
    return '?' + p.toString();
  }
  function link(pagina, extra, ancora) { return pagina + '.html' + qs(extra) + (ancora ? '#' + ancora : ''); }

  // --- números com origem ---------------------------------------------------------------------
  function fmt(v, modo) {
    if (modo === 'pct') return L.pct(v);
    if (modo === 'int') return L.int(v);
    if (modo === 'brl') return L.brl(v);
    if (modo === 'dias') return L.int(v) + (Math.round(v) === 1 ? ' dia' : ' dias');
    if (modo === 'pp') return NF2.format(v) + ' p.p.';
    if (modo === 'dec') return NF1.format(v);
    return L.brlCurto(v);
  }
  function num(n, modo, extraClasse) {
    if (!n || n.v === null || n.v === undefined) return '<span class="nd">sem dado</span>';
    var f = F[n.f] || {};
    return '<span class="n' + (f.u ? '' : ' sem') + (extraClasse ? ' ' + extraClasse : '') + '" tabindex="0" role="button" data-f="' +
      esc(n.f) + '" data-v="' + n.v + '"' + (n.s ? ' data-s="' + n.s + '"' : '') + ' data-m="' + (modo || 'curto') + '">' +
      fmt(n.v, modo) + '</span>';
  }
  function origem(chave, texto) {
    if (!chave) return '';
    var f = F[chave] || {};
    return '<span class="n' + (f.u ? '' : ' sem') + '" tabindex="0" role="button" data-f="' + esc(chave) + '">' +
      esc(texto || f.r || 'origem') + '</span>';
  }
  // Os ícones moram uma vez em cada página (símbolos SVG); aqui só se usam. As três condições têm sempre o
  // mesmo ícone: conforme (círculo com visto), alerta (triângulo com exclamação) e sem dado (quadrado tracejado
  // com interrogação). A cor diz o resto: a gravidade do alerta e, no sem dado, roxo quando falta documento do
  // Município e cinza quando a leitura é do próprio sistema.
  function ic(nome, classe) {
    return '<svg class="ic' + (classe ? ' ' + classe : '') + '" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-' + nome + '"/></svg>';
  }
  var COND = { conforme: ['conforme', 'conforme'], alerta: ['alerta', 'alerta'], sem_dado: ['semdado', 'sem dado'] };
  function icCond(cd, classe) { return ic((COND[cd] || COND.alerta)[0], 'cond ' + cd + (classe ? ' ' + classe : '')); }
  // O hash: 12 caracteres na tela, o completo no title e um botão que copia o completo. O ícone próprio
  // (cerquilha no hexágono) marca o que é verificado por hash; verde quando confere com o selo do rastreio.
  function hashCurto(h, rotulo, copiavel) {
    if (!h) return '';
    return '<code class="hash" title="' + esc(rotulo + ': ' + h) + '">' + esc(h.slice(0, 12)) + '</code>' +
      (copiavel === false ? '' : '<button type="button" class="copiar" data-copiar="' + esc(h) + '" aria-label="Copiar por inteiro: ' + esc(rotulo) + '">copiar</button>');
  }
  function icHash(estado) { return ic('hash', 'hash' + (estado ? ' ' + estado : '')); }
  var SELOS = {
    verde: ['verde', 'duas vias', 'conforme'], azul: ['azul', 'uma via', 'conforme'], roxo: ['roxo', 'não publicado', 'sem_dado'],
    vermelho: ['vermelho', 'leitura falhou', 'sem_dado'], cinza: ['cinza', 'aguardando coleta', 'sem_dado'],
    alerta: ['alerta', 'alerta', 'alerta'], indicio: ['indicio', 'indício', 'alerta'], critica: ['critica', 'indício crítico', 'alerta'],
    ok: ['verde', 'conforme', 'conforme']
  };
  function selo(s, texto) {
    var x = SELOS[s] || SELOS.azul;
    return '<span class="selo ' + x[0] + '">' + ic(COND[x[2]][0]) + esc(texto || x[1]) + '</span>';
  }
  function seloVias(o) { return o.divergencia ? selo('indicio', 'as vias divergem') : selo(o.selo, o.selo === 'verde' ? 'duas vias batem' : null); }
  var GRAV = { critica: 'crítica', alta: 'alta', media: 'média' };
  function grav(gv) { return '<span class="grav ' + esc(gv) + '">' + (GRAV[gv] || esc(gv)) + '</span>'; }
  function vazio(titulo, texto, roxo) {
    return '<div class="vazio' + (roxo ? ' roxo' : '') + '">' + ic('semdado', 'grande') +
      '<div><h3>' + esc(titulo) + '</h3><p>' + esc(texto) + '</p></div></div>';
  }
  function painel(id, titulo, sub, corpo, opts) {
    opts = opts || {};
    return '<section class="painel' + (opts.lamina === false ? '' : ' lamina') + (opts.classe ? ' ' + opts.classe : '') + '"' +
      (id ? ' id="' + id + '"' : '') + ' aria-labelledby="t-' + (id || titulo.length) + '"><header><div>' +
      (opts.eyebrow ? '<p class="eyebrow">' + esc(opts.eyebrow) + '</p>' : '') +
      '<h2 id="t-' + (id || titulo.length) + '">' + esc(titulo) + '</h2>' + (sub ? '<p class="sub">' + sub + '</p>' : '') +
      '</div>' + (opts.direita || '') + '</header>' + corpo + '</section>';
  }
  function kpi(rot, valor, det, classe) {
    return '<div class="kpi ' + (classe || '') + '"><span class="rot">' + esc(rot) + '</span><span class="val">' + valor +
      '</span>' + (det ? '<span class="det">' + det + '</span>' : '') + '</div>';
  }
  function nomeSec(id) { return SEC[id] ? SEC[id].nome : id; }
  // A coleta do próprio sistema que ainda não trouxe nada: quadro cinza, nunca roxo, porque a falha é do sistema.
  function coleta(nome) { var c = (C.coletas || {})[nome]; return c && c.situacao === 'coleta_nao_feita' ? c : null; }
  function naoFeita(c, titulo, texto) {
    return vazio('Coleta ainda não feita: ' + titulo, (c.motivo ? 'Motivo: ' + c.motivo + '. ' : '') +
      'É uma falha do próprio sistema, não do Município. ' + texto, false);
  }
  function nomeFuncao(f) { return (C.funcoes && C.funcoes[f]) || ('Função ' + f); }

  // --- a dica (balão da origem) ---------------------------------------------------------------
  var dica = document.getElementById('dica'), fixa = null, timer = null;
  var toque = window.matchMedia && window.matchMedia('(hover: none)').matches;
  function mostrar(el, fixar) {
    var f = F[el.dataset.f] || { r: 'Fonte não registrada', n: 'o original deste número não está guardado no banco' };
    var v = el.dataset.v !== undefined ? +el.dataset.v : null;
    var s = el.dataset.s || f.s;
    var html = '<b>' + esc(f.r) + '</b>';
    if (v !== null && !isNaN(v) && (!el.dataset.m || el.dataset.m === 'curto' || el.dataset.m === 'brl')) html += '<div class="mono">' + L.brl(v) + '</div>';
    html += '<div>' + selo(s) + (f.q ? ' lido em ' + L.data(f.q) : '') + '</div>';
    if (f.h) html += '<div class="h">' + icHash() + 'hash da resposta (sha256) ' + hashCurto(f.h, 'hash da resposta (sha256)', !!fixar) + '</div>';
    if (f.hr) html += '<div class="h">' + icHash(f.hv ? 'ok' : '') + 'hash do registro ' + hashCurto(f.hr, 'hash do registro da coleta', !!fixar) +
      (f.hv ? ' <span class="confere">confere com o selo da rodada</span>' : '') + '</div>';
    if (f.n) html += '<div class="' + (f.u ? '' : 'falta') + '">' + esc(f.n) + '</div>';
    if (f.u) html += '<div class="acao"><a href="' + esc(f.u) + '" target="_blank" rel="noopener">Abrir o original' + (f.c ? ' guardado' : '') + '</a>' +
      (fixar ? '<button type="button" data-fechar>Fechar</button>' : '') + '</div>';
    else if (fixar) html += '<div class="acao"><button type="button" data-fechar>Fechar</button></div>';
    dica.innerHTML = html; dica.hidden = false;
    var r = el.getBoundingClientRect(), d = dica.getBoundingClientRect();
    var x = Math.min(Math.max(8, r.left), window.innerWidth - d.width - 8);
    var y = r.bottom + 8; if (y + d.height > window.innerHeight - 8) y = Math.max(8, r.top - d.height - 8);
    dica.style.left = x + 'px'; dica.style.top = y + 'px';
    fixa = fixar ? el : null;
  }
  function esconder() { if (!fixa) dica.hidden = true; }
  document.addEventListener('mouseover', function (e) {
    var el = e.target.closest && e.target.closest('[data-f]');
    if (el && !toque) { clearTimeout(timer); if (!fixa) mostrar(el, false); }
  });
  document.addEventListener('mouseout', function (e) {
    var el = e.target.closest && e.target.closest('[data-f]');
    if (el && !toque) { timer = setTimeout(esconder, 220); }
  });
  dica.addEventListener('mouseenter', function () { clearTimeout(timer); });
  dica.addEventListener('mouseleave', function () { timer = setTimeout(esconder, 220); });
  document.addEventListener('focusin', function (e) { var el = e.target.closest && e.target.closest('[data-f]'); if (el) mostrar(el, false); });
  document.addEventListener('focusout', function (e) { if (e.target.closest && e.target.closest('[data-f]')) timer = setTimeout(esconder, 220); });
  function ativar(el) {
    var f = F[el.dataset.f] || {};
    if (toque || !f.u) { mostrar(el, true); return; }
    window.open(f.u, '_blank', 'noopener');
  }
  function copiar(bt) {
    var t = bt.dataset.copiar;
    function feito() { bt.textContent = 'copiado'; setTimeout(function () { bt.textContent = 'copiar'; }, 1600); }
    function manual() {
      var ta = document.createElement('textarea'); ta.value = t; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.opacity = '0'; document.body.appendChild(ta); ta.select();
      try { if (document.execCommand('copy')) feito(); else window.prompt('Copie o hash:', t); } catch (e) { window.prompt('Copie o hash:', t); }
      document.body.removeChild(ta);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(feito, manual);
    else manual();
  }
  document.addEventListener('click', function (e) {
    var cp = e.target.closest && e.target.closest('[data-copiar]');
    if (cp) { e.preventDefault(); e.stopPropagation(); copiar(cp); return; }
    if (e.target.closest('[data-fechar]')) { fixa = null; dica.hidden = true; return; }
    var el = e.target.closest('[data-f]');
    if (el) { e.preventDefault(); e.stopPropagation(); ativar(el); return; }
    if (fixa && !e.target.closest('#dica')) { fixa = null; dica.hidden = true; }
  });
  document.addEventListener('keydown', function (e) {
    var el = e.target.closest && e.target.closest('[data-f]');
    if (el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); ativar(el); }
  });

  // ===========================================================================================
  // Componentes de desenho
  // ===========================================================================================
  function ficha(fi) {
    var secs = (fi.secretarias || []).map(nomeSec).join(', ') || 'Município inteiro';
    var per = L.periodoDa(fi), periodo = per[0] === per[1] ? L.mes(per[0]) : L.mes(per[0]) + ' a ' + L.mes(per[1]);
    var cust = (fi.custodia || []).filter(function (o) { return o.url; }).map(function (o) {
      return '<li><a href="' + esc(o.url) + '" target="_blank" rel="noopener">' + esc(o.url) + '</a>' +
        (o.quando ? ', lido em ' + L.data(o.quando) : '') + (o.sha256 ? ' · resposta ' + hashCurto(o.sha256, 'hash da resposta (sha256)') : '') +
        (o.registro ? ' · registro ' + hashCurto(o.registro, 'hash do registro') : '') + '</li>';
    }).join('');
    var ra = fi.rastreio || {};
    var rastro = ra.achado ? '<div class="larga rastreio"><h4>' + icHash() + 'Rastreio</h4><p>Hash do achado ' + hashCurto(ra.achado, 'hash do achado') +
      (ra.apoio ? ' · hash das provas ' + hashCurto(ra.apoio, (ra.provas || []).length > 1 ? 'raiz de Merkle das provas' : 'hash da prova') +
        ((ra.provas || []).length > 1 ? ' <span class="nota">(raiz de ' + ra.provas.length + ' provas)</span>' : '')
        : ' · <span class="nota">sem prova guardada: a falta do documento é o próprio achado</span>') +
      '</p><p class="nota">Calculado sobre a ficha publicada no panorama do mês, como no parecer: qualquer mudança no texto da ficha muda o hash. A busca por hash fica na tela de indícios.</p></div>' : '';
    var corpo = [
      ['Como deveria ser', fi.como_deveria], ['Como está', fi.como_esta], ['Norma', fi.norma],
      ['Providência', fi.providencia], ['Caso semelhante', fi.caso], ['Observação', fi.observacao]
    ].filter(function (x) { return x[1]; }).map(function (x, i) {
      return '<div class="' + (i === 1 ? 'larga' : '') + '"><h4>' + x[0] + '</h4><p>' + esc(x[1]) + '</p></div>';
    }).join('');
    var prova = fi.fonte ? '<div class="larga custodia"><h4>Prova</h4>' + origem(fi.fonte) + '</div>' :
      cust ? '<div class="larga custodia"><h4>Prova guardada</h4><ul>' + cust + '</ul></div>' :
        '<div class="larga custodia"><h4>Prova</h4><p>' + selo('roxo', 'documento não publicado') + ' A ficha nasce da ausência do documento que a lei manda publicar.</p></div>';
    var cd = L.condicao(fi);
    var hs = ra.achado ? '<span class="hash-curto" title="' + esc('hash do achado: ' + ra.achado) + '">' + icHash() + esc(ra.achado.slice(0, 12)) + '</span>' : '';
    return '<details class="ficha ' + esc(fi.gravidade) + ' ' + cd + '" id="ficha-' + esc(fi.codigo).replace(/[^A-Za-z0-9_-]/g, '_') + '" data-codigo="' + esc(fi.codigo) + '">' +
      '<summary>' + icCond(cd, fi.tema === 'sistema' ? 'sistema' : fi.gravidade) + '<h3>' + esc(fi.titulo) + '</h3>' + (cd === 'sem_dado' ? '<span class="grav semdado">sem dado</span>' : grav(fi.gravidade)) +
      '<p class="meta"><span class="cod">' + esc(fi.codigo) + '</span><span>' + esc(fi.verificacao || '') + '</span><span>' +
      esc(secs) + '</span><span>' + esc(periodo) + '</span>' + hs + '</p></summary><div class="corpo">' + corpo + prova + rastro + '</div></details>';
  }
  function blocoFichas(lista, titulo, sub, id) {
    var f = L.filtrar(lista || [], { c: S.c, s: S.s });
    var ord = { critica: 0, alta: 1, media: 2 };
    f.sort(function (a, b) { return (ord[a.gravidade] - ord[b.gravidade]) || (a.codigo < b.codigo ? -1 : 1); });
    var corpo = f.length ? '<div class="fichas">' + f.slice(0, 40).map(ficha).join('') + '</div>' +
      (f.length > 40 ? '<p class="nota">Mostrando 40 de ' + f.length + '. <a href="' + link('indicios') + '">Ver todas em Indícios</a>.</p>' : '')
      : '<p class="sub">' + selo('ok', 'nenhum indício') + ' Nenhuma ficha deste tema no recorte escolhido.</p>';
    return painel(id || 'fichas', titulo || 'As fichas desta tela', sub || (f.length + ' ficha(s) no recorte, como no Cadê o Queijo: como deveria ser, como está, a norma e a prova.'), corpo, { lamina: false });
  }

  // gráfico de séries genérico (barras e linhas), com a origem em cada ponto
  function grafico(o) {
    var W = o.largura || 760, H = o.altura || 260, m = { e: 64, d: 14, t: 14, b: 34 };
    var n = o.x.length, iw = W - m.e - m.d, ih = H - m.t - m.b;
    var max = o.max || 0;
    o.series.forEach(function (s) { s.vals.forEach(function (v) { if (v && v.v > max) max = v.v; }); });
    (o.linhas || []).forEach(function (l) { if (l.v > max) max = l.v; });
    max = max * 1.08 || 1;
    var mn = o.min || 0;
    function y(v) { return m.t + ih - (v - mn) / (max - mn) * ih; }
    var bw = iw / Math.max(n, 1), barras = o.series.filter(function (s) { return s.tipo !== 'linha'; });
    var out = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.titulo || '') + '">';
    for (var i = 0; i <= 4; i++) {
      var v = mn + (max - mn) * i / 4, yy = y(v);
      out += '<line class="eixo" x1="' + m.e + '" x2="' + (W - m.d) + '" y1="' + yy + '" y2="' + yy + '"/>' +
        '<text x="' + (m.e - 6) + '" y="' + (yy + 4) + '" text-anchor="end">' + (o.fmt === 'pct' ? NF1.format(v) + '%' : L.brlCurto(v).replace('R$ ', '')) + '</text>';
    }
    o.x.forEach(function (rot, i) {
      if (n > 14 && i % Math.ceil(n / 12)) return;
      out += '<text x="' + (m.e + bw * i + bw / 2) + '" y="' + (H - 12) + '" text-anchor="middle">' + esc(rot) + '</text>';
    });
    if (o.agora !== undefined && o.agora >= 0) {
      var xa = m.e + bw * o.agora + bw / 2;
      out += '<line class="agora" x1="' + xa + '" x2="' + xa + '" y1="' + m.t + '" y2="' + (m.t + ih) + '"/>';
    }
    barras.forEach(function (s, j) {
      var w = (bw * 0.76) / barras.length;
      s.vals.forEach(function (v, i) {
        if (!v) return;
        var x = m.e + bw * i + bw * 0.12 + w * j, yy = y(Math.max(v.v, mn));
        out += '<rect class="' + s.cl + ' n" data-f="' + esc(v.f) + '" data-v="' + v.v + '" data-m="' + (o.fmt || 'curto') + '" tabindex="0" x="' + x.toFixed(1) +
          '" y="' + yy.toFixed(1) + '" width="' + Math.max(1, w - 2).toFixed(1) + '" height="' + Math.max(0, y(mn) - yy).toFixed(1) + '"><title>' +
          esc(s.nome + ', ' + o.x[i] + ': ' + fmt(v.v, o.fmt)) + '</title></rect>';
      });
    });
    o.series.filter(function (s) { return s.tipo === 'linha'; }).forEach(function (s) {
      var pts = [];
      s.vals.forEach(function (v, i) { if (v) pts.push([m.e + bw * i + bw / 2, y(v.v), v]); });
      if (pts.length > 1) out += '<polyline class="' + s.cl + '" points="' + pts.map(function (p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }).join(' ') + '"/>';
      pts.forEach(function (p) {
        out += '<circle class="n" r="5" cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" data-f="' + esc(p[2].f) + '" data-v="' + p[2].v + '" data-m="' + (o.fmt || 'curto') +
          '" tabindex="0" style="fill:var(--surface);stroke:currentColor;stroke-width:2.5" color="' + (s.cor || 'var(--royal)') + '"><title>' + esc(s.nome + ': ' + fmt(p[2].v, o.fmt)) + '</title></circle>';
      });
    });
    (o.linhas || []).forEach(function (l) {
      out += '<line class="' + l.cl + '" x1="' + m.e + '" x2="' + (W - m.d) + '" y1="' + y(l.v) + '" y2="' + y(l.v) + '"/>' +
        '<text x="' + (W - m.d - 4) + '" y="' + (y(l.v) - 5) + '" text-anchor="end" style="fill:var(--ink-2)">' + esc(l.rot) + '</text>';
    });
    out += '</svg>';
    var leg = '<p class="legenda">' + o.series.map(function (s) {
      return '<span><i style="background:' + (s.cor || 'var(--royal)') + '"></i>' + esc(s.nome) + '</span>';
    }).join('') + (o.linhas || []).map(function (l) { return '<span>' + esc(l.rot) + '</span>'; }).join(' · ') + '</p>';
    return '<div class="serie rola">' + out + '</div>' + leg;
  }

  // ===========================================================================================
  // As telas
  // ===========================================================================================
  var T = {};

  // --- Início -------------------------------------------------------------------------------
  T.panorama = function () {
    var ini = D.inicio.por_c[S.c] || {};
    var cont = L.contar(IND, S.c, S.s), tot = { critica: 0, alta: 0, media: 0, n: 0 };
    Object.keys(cont).forEach(function (t) { tot.n += cont[t].n; ['critica', 'alta', 'media'].forEach(function (g2) { tot[g2] += cont[t][g2] || 0; }); });
    var frase = (!S.s || (SEC[S.s] && SEC[S.s].pasta)) && ini.frase ? ini.frase :
      'Em ' + L.mes(S.c) + (S.s ? ', em ' + nomeSec(S.s) : ', no Município inteiro') + ', o Onisciente tem ' + tot.n +
      ' indício(s) abertos, ' + tot.critica + ' de gravidade crítica.';
    var placar = ['critica', 'alta', 'media'].map(function (g2) {
      return '<a class="' + g2 + '" href="' + link('indicios', { g: g2 }) + '"><b>' + tot[g2] + '</b><span>' + GRAV[g2] + '</span></a>';
    }).join('');
    var h = '<section class="painel frase lamina" aria-label="Em uma frase"><div><p class="eyebrow">Em uma frase · ' + esc(L.mes(S.c)) +
      (ini.dominio && (!S.s || SEC[S.s].pasta) ? ' · ' + esc(ini.dominio) : '') + '</p><blockquote>' + esc(frase) + '</blockquote>' +
      (ini.parecer ? '<p class="sub" style="margin-top:8px"><a href="' + ini.parecer + '">Abrir o parecer de ' + esc(L.mes(S.c)) + '</a></p>' : '') +
      '</div><div><div class="placar" aria-label="Indícios por gravidade">' + placar + '</div><p class="nota" style="margin-top:6px;text-align:center">fichas abertas: ' + esc(S.s ? nomeSec(S.s) : 'Município inteiro') + '</p></div></section>';
    h += painel('etapas', 'As etapas do gasto público', 'Cada etapa mostra, no recorte, o que está conforme, o que tem alerta e o que está sem dado. O clique abre a lista das desconformidades daquela etapa, e cada ficha da lista abre com a prova.', etapas(), { eyebrow: 'Por onde o dinheiro passa' });
    h += '<section class="grade gk lamina painel" aria-label="Os números do recorte"><h2 class="sr">Os números do recorte</h2>' +
      kpi('Arrecadado no ano', num(ini.receita), 'janeiro a ' + esc(L.mes(S.c)) + ', Município inteiro') +
      kpi('Empenhado no ano', num(ini.empenhado), 'exceto intraorçamentário') +
      kpi('Vinculado fora da finalidade', num(ini.fora_do_leito), 'recurso vinculado empenhado fora da finalidade da lei', ini.fora_do_leito && ini.fora_do_leito.v ? 'critico' : 'bom') +
      kpi('Contratos em 12 meses', ini.contratos ? L.int(ini.contratos[0]) + ' · ' + num(ini.contratos[1]) : '<span class="nd">sem dado</span>', 'publicados no PNCP pelo Município') +
      (ini.integridade ? kpi('Integridade da trilha', num(ini.integridade, 'dec') + '<small> de 100</small>', 'na pasta fiscalizada; com o que foi medido, o máximo possível é ' + NF1.format(ini.integridade_max || 0), 'ruim') : '') +
      '</section>';
    if (!S.s) h += painel('por-secretaria', 'Por secretaria', 'As secretarias com mais desconformidades no recorte. O clique abre a lista de cada uma.', porSecretaria());
    h += painel('legenda', 'Como ler as condições', '', legendaCondicoes() +
      '<p class="sub" style="margin-top:12px">Ao lado de cada número, o selo diz de onde ele veio: ' +
      ['verde', 'azul', 'roxo', 'vermelho', 'cinza'].map(function (s) { return selo(s); }).join(' ') +
      '. Passe o mouse (ou toque) em qualquer número sublinhado para ver a origem; o clique abre o original.</p>' +
      '<p class="sub" style="margin-top:6px"><a href="../index.html">Pareceres mensais</a> · <a href="../banco/index.html">O banco de dados</a></p>', { lamina: false });
    return h;
  };
  // O diagrama das etapas: um cartão por etapa, na ordem do gasto, com as três condições contadas no recorte.
  function etapas() {
    var et = C.etapas || [], cont = L.contarEtapas(IND, S.c, S.s, et, D.estacoes_com_documento);
    var sis = L.filtrar(IND, { c: S.c, s: S.s, temas: ['sistema'] }).length;
    var out = '<ol class="etapas">' + et.map(function (e, i) {
      var x = cont[e.id];
      var estado = x.alerta ? (x.critica ? 'critica' : 'alerta') : x.sem_dado ? 'semdado' : 'conforme';
      var rot = 'Etapa ' + (i + 1) + ', ' + e.nome + ': ' + x.conforme + ' conforme, ' + x.alerta + ' alerta(s), ' + x.sem_dado + ' sem dado';
      return '<li><a class="etapa ' + estado + '" data-etapa="' + e.id + '" href="' + link('indicios', { etapa: e.id }) + '" aria-label="' + esc(rot) + '">' +
        '<span class="etapa-topo">' + ic(e.id, 'etapa-ic') + '<span class="etapa-n">' + (i + 1) + '</span></span>' +
        '<b class="etapa-nome">' + esc(e.nome) + '</b><span class="etapa-confere">' + esc(e.confere) + '</span>' +
        '<span class="conds">' +
        '<span class="cd conforme">' + icCond('conforme') + '<b>' + x.conforme + '</b><small>conforme</small></span>' +
        '<span class="cd alerta' + (x.critica ? ' critica' : '') + '">' + icCond('alerta', x.critica ? 'critica' : '') + '<b>' + x.alerta + '</b><small>alerta' + (x.critica ? ', ' + x.critica + ' crítico' : '') + '</small></span>' +
        '<span class="cd sem_dado">' + icCond('sem_dado') + '<b>' + x.sem_dado + '</b><small>sem dado</small></span>' +
        '</span></a></li>';
    }).join('') + '</ol>';
    out += '<p class="etapa-sistema"><a href="' + link('indicios', { tema: 'sistema' }) + '">' + icCond('sem_dado', 'sistema') +
      '<span><b>' + sis + '</b> falha(s) de leitura do próprio sistema</span></a> <span class="nota">Não são do Município: é o que o Onisciente ainda não conseguiu ler.</span></p>';
    return out;
  }
  function porSecretaria() {
    var por = {};
    L.filtrar(IND, { c: S.c }).forEach(function (fi) {
      (fi.s || []).forEach(function (s) { var x = por[s] || (por[s] = { n: 0, critica: 0, sem_dado: 0 }); x.n++; if (fi.g === 'critica') x.critica++; if (L.condicao(fi) === 'sem_dado') x.sem_dado++; });
    });
    var ids = Object.keys(por).filter(function (s) { return SEC[s]; }).sort(function (a, b) { return por[b].n - por[a].n || (nomeSec(a) < nomeSec(b) ? -1 : 1); });
    if (!ids.length) return '<p class="sub">' + selo('ok', 'nenhuma ficha por secretaria') + ' Nenhuma ficha deste mês é atribuída a uma secretaria; as do Município inteiro estão nas etapas acima.</p>';
    return '<ul class="por-sec">' + ids.slice(0, 10).map(function (s) {
      var x = por[s];
      return '<li><a href="' + link('indicios', { s: s }) + '"><span class="nome">' + esc(nomeSec(s)) + '</span><span class="q">' +
        icCond(x.n - x.sem_dado ? 'alerta' : 'sem_dado', x.critica ? 'critica' : '') + '<b>' + x.n + '</b> ficha(s)' + (x.critica ? ', ' + x.critica + ' crítica(s)' : '') + '</span></a></li>';
    }).join('') + '</ul>' + (ids.length > 10 ? '<p class="nota">As 10 primeiras de ' + ids.length + '. As demais estão em <a href="' + link('secretarias') + '">Secretarias</a>.</p>' : '');
  }
  function legendaCondicoes() {
    return '<ul class="conds-legenda">' +
      '<li>' + icCond('conforme') + '<div><b>Conforme</b><span>O documento está publicado e a conferência não achou desconformidade.</span></div></li>' +
      '<li>' + icCond('alerta', 'critica') + '<div><b>Alerta</b><span>Indício de desconformidade. A cor diz a gravidade: vermelho crítico, laranja alto, amarelo médio.</span></div></li>' +
      '<li>' + icCond('sem_dado') + '<div><b>Sem dado</b><span>O que a lei manda publicar e não está publicado, ou o que o sistema ainda não conseguiu ler (em cinza).</span></div></li></ul>';
  }
  // Uma faixa no alto de cada tela: as condições dos temas desta tela no recorte, com o atalho para a lista.
  function faixa() {
    var temas = Object.keys(TEMAS).filter(function (t) { return TEMAS[t].pagina === PID; });
    if (!temas.length) return '';
    var f = L.filtrar(IND, { c: S.c, s: S.s, temas: temas }), al = 0, sd = 0, cr = 0;
    f.forEach(function (fi) { if (L.condicao(fi) === 'sem_dado') sd++; else { al++; if (fi.g === 'critica') cr++; } });
    return '<p class="faixa-cond" aria-label="Condições desta tela no recorte">' +
      (f.length ? '' : '<span class="cd conforme">' + icCond('conforme') + 'conforme: nenhuma ficha no recorte</span>') +
      (al ? '<span class="cd alerta">' + icCond('alerta', cr ? 'critica' : '') + '<b>' + al + '</b> alerta(s)' + (cr ? ', ' + cr + ' crítico(s)' : '') + '</span>' : '') +
      (sd ? '<span class="cd sem_dado">' + icCond('sem_dado') + '<b>' + sd + '</b> sem dado</span>' : '') +
      (f.length ? '<a href="' + link('indicios', { tema: temas.join(',') }) + '">Ver na lista</a>' : '') + '</p>';
  }

  // --- Origem do dinheiro --------------------------------------------------------------------
  var modoRio = U.get('modo') || 'todo';
  T.origem = function () {
    var rc = D.por_c[S.c];
    if (!rc) return vazio('Sem matriz para este período', 'A matriz de saldos contábeis de ' + L.mes(S.c) + ' não está no banco.', false);
    var h = painel('sankey', 'Receita, fonte e empenho', 'Receita realizada de janeiro a ' + esc(L.mes(S.c)) +
      ' por espécie, separada em recurso vinculado e livre pela fonte, e o empenhado por função de governo.',
      '<div id="sankey-area"></div>', {
        eyebrow: 'Origem do dinheiro',
        direita: '<div class="modos" role="group" aria-label="Fontes mostradas">' + [['todo', 'Todas as fontes'], ['vinculada', 'Vinculada'], ['livre', 'Livre']].map(function (m) {
          return '<button type="button" data-modo="' + m[0] + '" aria-pressed="' + (modoRio === m[0]) + '">' + m[1] + '</button>';
        }).join('') + '</div>'
      });
    h += '<div class="grade g2">' + vinculo(rc.cosip, 'cosip', 'COSIP: a iluminação pública', rc.cosip.lei) +
      vinculo(rc.fnas, 'fnas', 'FNAS: o Fundo Nacional de Assistência Social', 'Lei 8.742/1993, arts. 28 a 30') + '</div>';
    h += painel('origem', 'O que a União diz que mandou e o que entrou', 'Cada transferência conferida em duas vias: o Portal da Transparência (o que saiu da União) e a matriz do Município (o que entrou na fonte).',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Transferência</th><th class="num">União</th><th class="num">Município</th><th class="num">Diferença</th><th>Selo</th></tr></thead><tbody>' +
      rc.origem.map(function (o) {
        var a = o.vias[0], b = o.vias[1];
        var dif = a && b && a.valor && b.valor ? { v: a.valor.v - b.valor.v, f: b.valor.f } : null;
        return '<tr><td data-r="Transferência"><b>' + esc(o.titulo) + '</b><br><span class="nota">' + esc(o.norma || '') + '</span></td><td class="num" data-r="União">' + (a ? num(a.valor) : '') +
          '</td><td class="num" data-r="Município">' + (b ? num(b.valor) : '') + '</td><td class="num" data-r="Diferença">' + (dif ? num(dif) : '') + '</td><td data-r="Selo">' + seloVias(o) + '</td></tr>';
      }).join('') + '</tbody></table></div>');
    var fed = D.federais, orig = D.federais_origens;
    var origens = orig ? '<p class="nota" style="margin-top:10px">' + Object.keys(orig).sort().map(function (k) {
      var o = orig[k];
      return o.situacao === 'dado' ? selo('verde', k + ': ' + L.int(o.linhas) + ' linha(s) lida(s)')
        : selo('cinza', k + ': coleta ainda não feita') + (o.motivo ? ' <span class="nota">(' + esc(o.motivo) + ')</span>' : '');
    }).join(' ') + '</p>' : '';
    if (!fed) {
      var cf = coleta('federais');
      h += painel('federais', 'Os repasses federais, programa por programa', '', (cf ? naoFeita(cf, 'transferências federais',
        'Quando a coleta do FNS, do FNDE e do Transferegov trouxer as linhas, cada repasse aparece aqui, programa por programa. A conferência por transferência, acima, já usa o Portal da Transparência.')
        : vazio('Aguardando a coleta das transferências federais',
        'Quando a frente das transferências entregar os repasses do Fundo Nacional de Saúde, do FNDE, do FNAS e do Transferegov, programa por programa, cada repasse aparece aqui ao lado do que o Município registrou na fonte de destino. A conferência por transferência, acima, já usa o Portal da Transparência.')) + origens, { lamina: false });
    } else {
      var fl = fed.filter(function (r) { return r.mes.slice(0, 4) === S.c.slice(0, 4) && r.mes <= S.c; });
      h += painel('federais', 'Os repasses federais, programa por programa', fl.length + ' repasse(s) de janeiro a ' + esc(L.mes(S.c)) + '. O valor abre a leitura do órgão que repassou.',
        origens + (fl.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Origem e programa</th><th>Mês</th><th class="num">Repassado</th><th class="num">Registrado</th><th>Fonte de destino</th></tr></thead><tbody>' +
          fl.map(function (r) {
            var dif = r.registrado && Math.abs(r.valor.v - r.registrado.v) > 0.5;
            return '<tr><td data-r="Programa"><b>' + esc(r.origem) + '</b> ' + esc(r.programa) + '</td><td data-r="Mês">' + esc(L.mesCurto(r.mes)) + '</td><td class="num" data-r="Repassado">' + num(r.valor) +
              '</td><td class="num" data-r="Registrado">' + (r.registrado ? num(r.registrado) : selo('cinza', 'não cruzado por programa')) + (dif ? ' ' + selo('indicio', 'diverge') : '') + '</td><td data-r="Fonte">' + esc(r.fonte || '') + '</td></tr>';
          }).join('') + '</tbody></table></div>' : '<p class="sub">Nenhum repasse no período.</p>'), { lamina: false });
    }
    h += painel('desvios', 'Recurso vinculado fora da finalidade', 'Dinheiro que a lei amarra a uma finalidade e foi empenhado em função de governo que a lei não permite para ele. ' +
      'Indício, não acusação: a prova é a própria matriz contábil do Município.',
      rc.desvios.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Fonte</th><th>Onde foi empenhada</th><th class="num">Valor</th><th>Norma</th></tr></thead><tbody>' +
        rc.desvios.filter(function (d) { return !funcaoDoRecorte() || d.funcao === funcaoDoRecorte(); }).map(function (d) {
          return '<tr><td data-r="Fonte"><b>' + esc(d.fonte) + '</b> ' + esc(d.nome) + '</td><td data-r="Função">' + esc(nomeFuncao(d.funcao)) + ' (' + esc(d.funcao) + ')</td><td class="num" data-r="Valor">' +
            num(d.valor) + '</td><td data-r="Norma">' + esc(d.norma) + '</td></tr>';
        }).join('') + '</tbody></table></div>' : '<p>' + selo('ok', 'na finalidade') + ' Nenhum recurso vinculado fora da finalidade no recorte.</p>');
    if (rc.sem_catalogo && rc.sem_catalogo.length) {
      h += painel('sem-catalogo', 'Fontes que o catálogo ainda não classifica', 'Recurso que o Onisciente ainda não sabe se é vinculado ou livre; aparece em cinza no diagrama.',
        '<p>' + rc.sem_catalogo.slice(0, 12).map(function (x) { return '<span class="mono">' + esc(x[0]) + '</span> ' + num(x[1]); }).join(' · ') + '</p>', { lamina: false });
    }
    h += blocoFichas(D.fichas, 'As fichas da origem do dinheiro', 'Recurso vinculado fora da finalidade, COSIP e FNAS no recorte.');
    depois.push(desenharSankey);
    return h;
  };
  function vinculo(a, id, titulo, lei) {
    if (!a) return '';
    var fun = funcaoDoRecorte();
    var total = a.empenhado.reduce(function (t, x) { return t + x[1].v; }, 0) || 1;
    var barras = a.empenhado.map(function (x) {
      return '<div class="barra-l' + (x[2] ? '' : ' fora') + '"' + (fun && fun === x[0] ? ' style="outline:2px solid var(--gold);border-radius:6px"' : '') + '><span>' + esc(nomeFuncao(x[0])) +
        '</span><span class="trilho"><i style="width:' + (x[1].v / total * 100).toFixed(1) + '%"></i></span><span class="r">' + num(x[1]) +
        (x[2] ? '' : ' fora da finalidade') + '</span></div>';
    }).join('');
    var o = a.origem;
    var extra = '';
    if (o) extra = '<p style="margin-top:10px">' + seloVias(o) + ' União: ' + num(o.vias[0] && o.vias[0].valor) + ' · Município: ' + num(o.vias[1] && o.vias[1].valor) + '</p>';
    if (a.planilha) extra += '<p class="sub">Planilha de repasses do FNAS no ano: ' + num(a.planilha) + '</p>';
    return painel(id, titulo, 'Fonte ' + esc(a.fonte) + ', ' + esc(a.nome) + '. Funções permitidas pela lei: ' +
      (a.funcoes.length ? a.funcoes.map(function (f) { return esc(nomeFuncao(f)); }).join(', ') : 'não definido') + '.',
      '<p class="lei">' + esc(lei || a.norma || '') + '</p><div class="grade gk" style="margin-top:10px">' + kpi('Entrou na fonte no ano', num(a.receita), 'receita realizada na fonte, janeiro até o período') +
      kpi('Fora da finalidade', num({ v: a.desvios.reduce(function (t, d) { return t + d.valor.v; }, 0), f: a.receita.f }), 'empenhado em outras funções',
        a.desvios.length ? 'critico' : 'bom') + '</div><div class="barras">' + barras + '</div>' + extra,
      { classe: 'vinculo-card', eyebrow: 'Fonte vinculada' });
  }
  function desenharSankey() {
    var area = document.getElementById('sankey-area'); if (!area) return;
    var g2 = L.somarRio(D, S.c, modoRio, funcaoDoRecorte(), C.funcoes);
    var fa = (D.por_c[S.c] || {}).fonte;
    if (!g2.links.length) { area.innerHTML = vazio('Sem receita neste recorte', 'Nenhuma receita ou empenho deste tipo no período.'); return; }
    var W = 1000, H = Math.max(380, Object.keys(g2.nos).length * 22), lay = L.layoutSankey(g2, W, H);
    var om = L.omissosNoFluxo(D, g2), semDespesa = L.fontesSemDespesa(D, S.c, modoRio);
    var out = '<div class="rola"><svg class="sankey" viewBox="-4 -26 ' + (W + 8) + ' ' + (lay.alto + 34) + '" role="img" aria-label="Receita, fonte e empenho: ' + esc(L.brl(g2.total)) + ' de receita">';
    out += '<text class="col" x="' + (lay.cols[0][0] ? 210 : 0) + '" y="-10" text-anchor="end">Receita por espécie</text><text class="col" x="' + (W / 2) + '" y="-10" text-anchor="middle">Fonte</text><text class="col" x="' + (W - 250) + '" y="-10">Empenho por função</text>';
    lay.links.forEach(function (l) {
      var a = g2.nos[l.de], b = g2.nos[l.para], x0 = a.x + a.w, x1 = b.x, xm = (x0 + x1) / 2;
      out += '<path class="' + l.cl + (om[l.de] ? ' omisso' : '') + ' n" data-f="' + esc(fa) + '" data-v="' + l.v + '" tabindex="-1" d="M' + x0 + ',' + l.y0.toFixed(1) + ' C' + xm + ',' + l.y0.toFixed(1) + ' ' + xm + ',' + l.y1.toFixed(1) + ' ' + x1 + ',' + l.y1.toFixed(1) +
        '" stroke-width="' + l.w.toFixed(1) + '"><title>' + esc(a.nome + ' para ' + b.nome + ': ' + L.brl(l.v) + (om[l.de] ? ' (ponto omisso: ' + om[l.de].map(function (p) { return p.criterio; }).join(', ') + ')' : '')) + '</title></path>';
    });
    lay.cols.forEach(function (col, i) {
      col.forEach(function (n) {
        var cor = n.id[0] === 'l' ? (n.id === 'lvinculada' ? 'var(--vinc)' : n.id === 'llivre' ? 'var(--livre)' : 'var(--semcat)') :
          n.id === 'fparada' ? 'var(--parado)' : n.esfera ? 'var(--' + n.esfera + ')' : 'var(--ink-3)';
        out += '<g class="no' + (om[n.id] ? ' omisso' : '') + '">' + (om[n.id] ? '<title>' + esc(n.nome + ': receita sem a despesa apresentada. ' + om[n.id].map(function (p) { return p.criterio + ' ' + p.titulo + ' (' + p.motivo + ')'; }).join('; ')) + '</title>' : '') +
          '<rect x="' + n.x + '" y="' + n.y.toFixed(1) + '" width="' + n.w + '" height="' + n.h.toFixed(1) + '" fill="' + cor + '"/>';
        var tx = i === 0 ? n.x - 6 : n.x + n.w + 6, anc = i === 0 ? 'end' : 'start', ty = n.y + n.h / 2;
        if (n.h > 9 || i === 1) {
          out += '<text x="' + tx + '" y="' + (ty - 1).toFixed(1) + '" text-anchor="' + anc + '">' + esc(n.nome.length > 34 ? n.nome.slice(0, 33) + '…' : n.nome) + '</text>' +
            '<text class="v n" data-f="' + esc(fa) + '" data-v="' + n.v + '" tabindex="0" x="' + tx + '" y="' + (ty + 12).toFixed(1) + '" text-anchor="' + anc + '">' + L.brlCurto(n.v) + '</text>';
        }
        out += '</g>';
      });
    });
    out += '</svg></div>';
    out += '<p class="legenda"><span><i style="background:var(--vinc)"></i>Recurso vinculado</span><span><i style="background:var(--livre)"></i>Recurso livre</span>' +
      '<span><i style="background:var(--semcat)"></i>Fonte sem catálogo</span><span><i style="background:var(--parado)"></i>Arrecadado e não empenhado</span>' +
      '<span><i style="background:var(--federal)"></i>Federal</span><span><i style="background:var(--estadual)"></i>Estadual</span><span><i style="background:var(--municipal)"></i>Municipal</span>' +
      '<span><i style="background:var(--critico)"></i>Receita sem a despesa apresentada (ponto omisso)</span></p>';
    var marcados = Object.keys(om);
    if (marcados.length || semDespesa.length) {
      out += '<p class="nota">Em vermelho, a entrada da receita que chega sem a despesa (ou a apresentação) que a lei pede. O valor é o da fonte; só a cor muda.</p><ul class="omissos-lista">' +
        marcados.map(function (id) { return '<li><b>' + esc(g2.nos[id].nome) + '</b>: ' + om[id].map(function (p) { return esc(p.criterio + ' ' + p.titulo) + ' (' + esc(p.motivo) + ')'; }).join('; ') + '</li>'; }).join('') +
        semDespesa.slice(0, 8).map(function (x) { return '<li><b>Fonte ' + esc(x.fonte) + '</b> ' + esc(x.nome || '') + ': ' + num({ v: x.receita, f: fa }) + ' de receita e nenhum empenho apresentado no período</li>'; }).join('') +
        (semDespesa.length > 8 ? '<li>Mais ' + (semDespesa.length - 8) + ' fonte(s) com receita e sem empenho no período (na tabela).</li>' : '') + '</ul>';
    }
    if (funcaoDoRecorte()) out += '<p class="nota">Com ' + esc(nomeSec(S.s)) + ' no recorte, o empenho destaca a função ' + esc(nomeFuncao(funcaoDoRecorte())) + ' e junta as demais; a receita é a do Município inteiro, porque a receita não tem secretaria.</p>';
    var linhasTab = Object.keys(g2.nos).map(function (id) { return g2.nos[id]; }).sort(function (a, b) { return a.col - b.col || b.v - a.v; });
    out += '<details style="margin-top:8px"><summary>Em tabela (' + g2.meses.length + ' mês(es), ' + (modoRio === 'todo' ? 'todas as fontes' : 'recurso ' + (modoRio === 'vinculada' ? 'vinculado' : 'livre')) + ')</summary><table class="t"><thead><tr><th>Coluna</th><th>Item</th><th class="num">Valor</th></tr></thead><tbody>' +
      linhasTab.map(function (n) { return '<tr><td>' + ['Receita', 'Fonte', 'Empenho'][n.col] + '</td><td>' + esc(n.nome) + '</td><td class="num">' + num({ v: n.v, f: fa }) + '</td></tr>'; }).join('') + '</tbody></table></details>';
    area.innerHTML = out;
    area.closest('section').querySelectorAll('[data-modo]').forEach(function (b) {
      b.onclick = function () {
        modoRio = b.dataset.modo;
        area.closest('section').querySelectorAll('[data-modo]').forEach(function (x) { x.setAttribute('aria-pressed', x === b); });
        var u = new URLSearchParams(location.search); u.set('modo', modoRio); history.replaceState(null, '', '?' + u.toString() + location.hash);
        desenharSankey();
      };
    });
  }

  // --- Leis ---------------------------------------------------------------------------------
  T.leis = function () {
    var fun = funcaoDoRecorte();
    var regras = D.regras.slice().sort(function (a, b) { return (b.funcao === fun) - (a.funcao === fun) || (a.familia < b.familia ? -1 : 1); });
    var h = painel('regras', 'A régua de cada conferência', 'Cada regra que o Onisciente confere, com o parâmetro e a norma. ' + D.regras.length + ' regras na versão ' + esc(D.versao) + ' do mapa legal.',
      '<div class="filtros" style="margin-bottom:10px"><label class="sr" for="busca-lei">Buscar</label><input type="search" id="busca-lei" placeholder="Buscar regra ou norma"></div>' +
      '<div class="rola"><table class="t cartoes" id="tab-regras"><thead><tr><th>Regra</th><th class="num">Parâmetro</th><th>Norma</th><th>Família</th></tr></thead><tbody>' +
      regras.map(function (r) {
        return '<tr data-busca="' + esc((r.titulo + ' ' + r.norma + ' ' + r.id).toLowerCase()) + '"' + (fun && r.funcao === fun ? ' class="marcada"' : '') + '><td data-r="Regra"><b>' + esc(r.titulo) + '</b><br><span class="nota mono">' + esc(r.id) +
          '</span></td><td class="num" data-r="Parâmetro">' + (r.valor ? num(r.valor, r.unidade === '%' || r.unidade === 'percentual' ? 'pct' : 'int') + (r.unidade && r.unidade !== '%' && r.unidade !== 'percentual' ? ' ' + esc(r.unidade) : '') : '') +
          '</td><td data-r="Norma">' + esc(r.norma) + '</td><td data-r="Família">' + esc(r.familia || '') + '</td></tr>';
      }).join('') + '</tbody></table></div>');
    var areas = {};
    D.normas.forEach(function (n) { (areas[n.area] = areas[n.area] || []).push(n); });
    h += painel('normas', 'O acervo de normas', 'O texto de cada norma no acervo ctresb/leis ou no Sileg. O selo diz se a norma foi localizada e se foi revogada.',
      Object.keys(areas).sort().map(function (a) {
        return '<h3 style="margin:14px 0 6px;font-size:16px">' + esc(a) + '</h3><div class="rola"><table class="t cartoes"><tbody>' + areas[a].map(function (n) {
          var est = n.revogada ? selo('vermelho', 'revogada') : n.localizada ? selo('verde', 'localizada') : selo('roxo', 'não localizada');
          return '<tr data-busca="' + esc((n.norma + ' ' + n.assunto).toLowerCase()) + '"><td data-r="Norma"><b>' + esc(n.norma) + '</b><br><span class="sub">' + esc(n.assunto) + '</span></td><td data-r="Parâmetro">' + esc(n.parametro || '') +
            '</td><td data-r="Situação">' + est + '</td><td data-r="Texto">' + n.links.map(function (l) { return '<a href="' + esc(l[1]) + '" target="_blank" rel="noopener">' + esc(l[0]) + '</a>'; }).join('<br>') + '</td></tr>';
        }).join('') + '</tbody></table></div>';
      }).join(''), { lamina: false });
    depois.push(function () {
      var b = document.getElementById('busca-lei');
      if (b) b.oninput = function () {
        var t = b.value.toLowerCase();
        document.querySelectorAll('[data-busca]').forEach(function (tr) { tr.hidden = t && tr.dataset.busca.indexOf(t) < 0; });
      };
    });
    return h;
  };

  // --- Trilha -------------------------------------------------------------------------------
  var funTrilha = U.get('f');
  T.trilha = function () {
    var fun = funTrilha || funcaoDoRecorte() || '*';
    var ex = (D.exemplos[S.c] || {})[fun];
    var opcoes = '<option value="*">Todas as funções</option>' + D.funcoes.map(function (f) {
      return '<option value="' + f + '"' + (f === fun ? ' selected' : '') + '>' + esc(nomeFuncao(f)) + '</option>';
    }).join('');
    var seletor = '<label class="filtros"><span class="sr">Função de governo</span><select id="sel-funcao">' + opcoes + '</select></label>';
    if (!ex) return painel('estacoes', 'As nove estações', '', vazio('Sem matriz para ' + L.mes(S.c), 'A trilha agregada sai da matriz de saldos contábeis do mês, que não está no banco.'), { direita: seletor });
    var desc = {}; D.estacoes.forEach(function (e) { desc[e.n] = e; });
    var h = painel('estacoes', 'As nove estações em ' + L.mes(S.c), 'O dinheiro de ' + (fun === '*' ? 'todas as funções' : 'Função ' + esc(nomeFuncao(fun))) +
      ' no mês, estação por estação. Estação acesa tem documento publicado com o nível mínimo de prova; apagada é o que falta.',
      '<div class="estacoes">' + ex.linhas.map(function (l) {
        var e = desc[l.n], cls = l.acesa ? 'acesa' : (l.n === 9 ? 'apagada' : 'espera');
        var extra = l.vinculada ? '<span class="nota">vinculada ' + num(l.vinculada) + ' · livre ' + num(l.livre) + '</span>' : '';
        if (l.variacao) extra += '<span class="nota">créditos: ' + num(l.variacao) + '</span>';
        return '<div class="estacao ' + cls + '" id="est-' + l.n + '"><span class="pino" aria-hidden="true">' + l.n + '</span><div class="txt"><h3>' + esc(e.nome) + '</h3>' +
          '<span class="v">' + (l.valor ? num(l.valor) : (l.n === 9 ? selo('roxo') : selo('cinza', 'sem valor'))) + '</span>' + extra + '<p>' + esc(l.nota) + '</p><p class="nota">Prova: ' + esc(e.prova) + '</p></div></div>';
      }).join('') + '</div>' + (ex.ordem && ex.ordem.length ? '<p class="nota">' + selo('indicio', 'ordem violada') + ' ' + esc(ex.ordem.join('; ')) + '</p>' : ''),
      { direita: seletor, eyebrow: 'Liquidação e pagamento' });
    // o ano inteiro: estações por mês
    var meses = Object.keys(D.exemplos).filter(function (m) { return m.slice(0, 4) === S.c.slice(0, 4); }).sort();
    h += painel('ano', 'O ano estação por estação', 'Cada linha é um mês; cada casa, uma estação. Cheia é estação com documento; vazia é estação sem documento no mês.',
      '<div class="rola"><table class="t"><thead><tr><th>Mês</th>' + D.estacoes.map(function (e) { return '<th class="num" title="' + esc(e.nome) + '">' + e.n + '</th>'; }).join('') + '</tr></thead><tbody>' +
      meses.map(function (m) {
        var x = (D.exemplos[m] || {})[fun]; if (!x) return '';
        return '<tr' + (m === S.c ? ' class="marcada"' : '') + '><td>' + esc(L.mesCurto(m)) + '</td>' + x.linhas.map(function (l) {
          return '<td class="num">' + (l.acesa ? '<span class="selo verde" title="' + esc(desc[l.n].nome) + ' com documento"><i></i></span>' : '<span class="selo ' + (l.n === 9 ? 'roxo' : 'cinza') + '" title="' + esc(desc[l.n].nome) + ' sem documento"><i></i></span>') + '</td>';
        }).join('') + '</tr>';
      }).join('') + '</tbody></table></div>');
    var exe = D.execucao;
    var ce = coleta('execucao');
    if (!exe && ce) {
      h += painel('empenhos', 'Empenho a empenho', '', naoFeita(ce, 'execução, empenho a empenho',
        'Quando a coleta do portal da transparência do Município trouxer os empenhos, cada um aparece aqui com a sua trilha completa. Por enquanto a trilha acima é o agregado da matriz contábil, que é prova oficial do Tesouro.'));
    } else if (!exe) {
      h += painel('empenhos', 'Empenho a empenho', '', vazio('Aguardando a coleta da execução, empenho a empenho',
        'Quando a frente da execução entregar os empenhos do portal da transparência do Município (número, credor, contrato, liquidação e pagamento), cada empenho aparece aqui com a sua trilha completa. Por enquanto a trilha acima é o agregado da matriz contábil, que é prova oficial do Tesouro.'));
    } else {
      var lista = exe.filter(function (e) { return e.mes === S.c && (!S.s || e.orgao === S.s) && (fun === '*' || e.funcao === fun); });
      var tot = ((D.execucao_total || {})[S.c] || {})[S.s ? 'o:' + S.s + ':' + fun : fun];
      h += painel('empenhos', 'Empenho a empenho', (!tot || tot <= lista.length ? lista.length + ' empenho(s) no recorte' : L.int(tot) + ' empenhos no recorte; aqui os ' + L.int(lista.length) + ' de maior valor') + ', cada um com as suas estações somadas.',
        lista.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Empenho</th><th>Credor</th><th class="num">Valor</th><th>Estações</th></tr></thead><tbody>' +
          lista.slice(0, 200).map(function (e) {
            return '<tr><td data-r="Empenho"><b class="mono">' + esc(e.numero) + '</b><br><span class="nota">' + esc(L.data(e.data)) + (e.contrato ? ', contrato ' + esc(e.contrato) : ', sem contrato informado') + '</span></td><td data-r="Credor">' + esc(e.credor) +
              '</td><td class="num" data-r="Valor">' + num(e.valor) + '</td><td data-r="Estações">' + ['empenho', 'liquidacao', 'pagamento'].map(function (st) {
                var ev = e.eventos.filter(function (x) { return x.estacao === st; })[0];
                return ev ? selo('verde', st === 'liquidacao' ? 'liquidação' : st) + ' ' + num(ev.valor) : selo('roxo', (st === 'liquidacao' ? 'liquidação' : st) + ' ausente');
              }).join('<br>') + '</td></tr>';
          }).join('') + '</tbody></table></div>' : vazio('Nenhum empenho neste recorte', 'A execução entregue não tem empenho do mês e da secretaria escolhidos.'));
    }
    h += blocoFichas(D.fichas, 'As fichas da execução', 'Empenho, liquidação e pagamento sem rastro publicado.');
    depois.push(function () {
      var sel = document.getElementById('sel-funcao');
      if (sel) sel.onchange = function () { funTrilha = sel.value; var u = new URLSearchParams(location.search); u.set('f', funTrilha); history.replaceState(null, '', '?' + u.toString()); desenhar(); };
    });
    return h;
  };

  // --- Secretarias --------------------------------------------------------------------------
  T.secretarias = function () {
    var jan = L.janela(S.c, D.janela);
    var linhas = C.secretarias.map(function (s) {
      var o = D.orgaos[s.id] || { contratos: {}, achados: {} };
      return { s: s, c: L.somaPorMes(o.contratos, jan[0], jan[1]), a: L.somaPorMes(o.achados, jan[0], jan[1]), semNota: o.sem_nota, chaveC: o.contratos, chaveA: o.achados, t: (D.transparencia || {})[s.id] };
    }).sort(function (a, b) { return b.c[1] - a.c[1]; });
    function n2(mapa, x) { var k = Object.keys(mapa || {})[0]; return { v: x, f: k ? mapa[k][1].f : '' }; }
    var h = painel('quadro', 'As secretarias em 12 meses', 'De ' + esc(L.mes(jan[0])) + ' a ' + esc(L.mes(jan[1])) + '. O clique numa linha põe a secretaria no recorte de todas as telas.',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Órgão</th><th>Função</th><th class="num">Contratos</th><th class="num">Valor contratado</th><th class="num">Indícios de compras</th><th>Notas fiscais</th><th>Transparência</th></tr></thead><tbody>' +
      linhas.map(function (x) {
        return '<tr class="clic' + (x.s.id === S.s ? ' marcada' : '') + '" data-sec="' + x.s.id + '" tabindex="0"><td data-r="Órgão"><b>' + esc(x.s.nome) + '</b>' + (x.s.pasta ? ' ' + selo('alerta', 'pasta fiscalizada') : '') +
          '</td><td data-r="Função">' + (x.s.funcao ? esc(nomeFuncao(x.s.funcao)) : '<span class="nota">não identificada</span>') + '</td><td class="num" data-r="Contratos">' + L.int(x.c[0]) +
          '</td><td class="num" data-r="Valor">' + (x.c[0] ? num(n2(x.chaveC, x.c[1])) : '') + '</td><td class="num" data-r="Indícios">' + (x.a[0] ? '<b style="color:var(--indicio)">' + L.int(x.a[0]) + '</b>' : '0') +
          '</td><td data-r="Notas fiscais">' + (x.semNota ? selo('roxo', 'nenhuma publicada') : selo('cinza', 'sem leitura')) + '</td><td data-r="Transparência">' +
          (x.t ? (x.t.nota ? num(x.t.nota, 'int') + ' ' : '') + (x.t.obrigacoes && x.t.obrigacoes.length ? selo(x.t.obrigacoes.some(function (o) { return o.alerta; }) ? 'roxo' : 'ok', x.t.nivel || '') : esc(x.t.nivel || '')) : selo('cinza', 'aguardando o selo')) + '</td></tr>';
      }).join('') + '</tbody></table></div>');
    if (S.s && SEC[S.s]) {
      var s = SEC[S.s], fun = s.funcao, ex = (D.execucao || {})[fun] || {};
      var meses = Object.keys(ex).filter(function (m) { return m.slice(0, 4) === S.c.slice(0, 4); }).sort();
      h += painel('detalhe', s.nome, fun ? 'A execução da função ' + esc(nomeFuncao(fun)) + ' no ano, mês a mês, pela matriz contábil. A matriz traz a função, não o órgão: é a função inteira.' : 'A função deste órgão não foi identificada pelo nome.',
        fun && meses.length ? grafico({
          titulo: 'Execução mensal', x: meses.map(L.mesCurto), agora: meses.indexOf(S.c),
          series: [{ nome: 'Empenhado', cl: 'b1', cor: 'var(--royal)', vals: meses.map(function (m) { return ex[m].emp; }) },
          { nome: 'Liquidado', cl: 'b3', cor: 'var(--vinc)', vals: meses.map(function (m) { return ex[m].liq; }) },
          { nome: 'Pago', cl: 'b2', cor: 'var(--gold)', vals: meses.map(function (m) { return ex[m].pago; }) }]
        }) : vazio('Sem execução para mostrar', 'A matriz do ano não tem a função deste órgão.'), { eyebrow: 'Secretaria no recorte' });
    }
    depois.push(function () {
      document.querySelectorAll('[data-sec]').forEach(function (tr) {
        var ir = function (e) { if (e.target.closest('[data-f]')) return; mudar({ s: tr.dataset.sec === S.s ? '' : tr.dataset.sec }); };
        tr.onclick = ir; tr.onkeydown = function (e) { if (e.key === 'Enter') ir(e); };
      });
    });
    return h;
  };

  // --- Pisos e tetos ------------------------------------------------------------------------
  T.pisos = function () {
    var d = D.por_c[S.c];
    if (!d) return vazio('Sem medição para este período', 'Não há demonstrativo no banco para ' + L.mes(S.c) + '.');
    var fun = funcaoDoRecorte();
    var h = painel('medidas', 'Os percentuais pelo cálculo próprio', 'Pelo ' + esc(d.rgf || 'RGF') + ' e pelo ' + esc(d.rreo || 'RREO') + '. O cálculo é refeito a partir das linhas do demonstrativo; o declarado pelo Município fica ao lado.',
      '<div class="grade g3">' + d.medidas.map(function (m) { return medidor(m, fun); }).join('') + '</div>', { eyebrow: 'Orçamento' });
    h += painel('vias', 'As duas vias', 'O mesmo número em dois demonstrativos oficiais. Quando divergem, o selo fica azul e vira ficha.',
      d.vias.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Conferência</th><th class="num">Primeira via</th><th class="num">Segunda via</th><th>Selo</th></tr></thead><tbody>' +
        d.vias.map(function (v) {
          return '<tr><td data-r="Conferência">' + esc(v.titulo) + '</td><td class="num" data-r="Primeira via">' + (v.vias[0] ? num(v.vias[0].valor) : '') + '<br><span class="nota">' + esc(v.vias[0] ? v.vias[0].rotulo : '') +
            '</span></td><td class="num" data-r="Segunda via">' + (v.vias[1] ? num(v.vias[1].valor) : '') + '<br><span class="nota">' + esc(v.vias[1] ? v.vias[1].rotulo : '') + '</span></td><td data-r="Selo">' + seloVias(v) + '</td></tr>';
        }).join('') + '</tbody></table></div>' : '<p class="sub">Sem conferência em duas vias neste período.</p>');
    if (d.pasta && d.pasta.length) {
      h += painel('pasta', 'Os pisos da pasta fiscalizada', 'Percentuais próprios da Assistência Social, do parecer mensal.',
        '<div class="grade g3">' + d.pasta.map(function (m) {
          return m.percentual ? medidor({ titulo: m.titulo, percentual: m.percentual, limite: m.limite, situacao: m.situacao, selo: m.selo, tipo: 'piso', funcao: m.funcao }, fun) :
            '<div class="medidor">' + '<h3>' + esc(m.titulo) + '</h3>' + vazio('Demonstrativo não publicado', 'Piso de ' + L.pct(m.limite) + '. O Município não publicou o demonstrativo que permite a conta neste mês.', true) + origem(m.fonte_ausente, 'ver a origem') + '</div>';
        }).join('') + '</div>');
    }
    if (d.notas && d.notas.length) h += '<p class="nota">' + d.notas.map(esc).join(' ') + '</p>';
    h += blocoFichas(D.fichas, 'As fichas dos pisos e tetos');
    return h;
  };
  function medidor(m, fun) {
    var p = m.percentual ? m.percentual.v : null, lim = m.limite || 0;
    var teto = m.tipo === 'teto' || (m.tipo !== 'piso' && /PESSOAL|DIVIDA|OPERACOES|CAMARA|SALDO/.test(m.id || ''));
    var escala = Math.max(lim * 1.35, p || 0, m.alerta || 0) || 100;
    var ruim = m.situacao === 'descumpre' || m.situacao === 'nao_cumpre', alerta = m.situacao === 'alerta' || m.situacao === 'acompanha';
    var sit = { cumpre: ['ok', 'cumpre'], descumpre: ['critica', 'descumpre'], nao_cumpre: ['critica', 'não cumpre'], alerta: ['alerta', 'no alerta'], acompanha: ['alerta', 'acompanhar'], sem_dado: ['roxo', 'sem dado'] }[m.situacao] || ['azul', m.situacao];
    var marcas = '<span class="lim" style="left:' + (lim / escala * 100).toFixed(1) + '%"><span>' + (teto ? 'teto ' : 'piso ') + NF1.format(lim) + '%</span></span>';
    if (m.alerta) marcas += '<span class="lim al" style="left:' + (m.alerta / escala * 100).toFixed(1) + '%"><span>alerta ' + NF1.format(m.alerta) + '</span></span>';
    if (m.prudencial) marcas += '<span class="lim al" style="left:' + (m.prudencial / escala * 100).toFixed(1) + '%;top:-2px"></span>';
    return '<div class="medidor' + (ruim ? ' ruim' : alerta ? ' alerta' : '') + (fun && m.funcao === fun ? ' foco' : '') + '"><h3>' + esc(m.titulo) + '</h3>' +
      '<span class="grande">' + num(m.percentual, 'pct') + '</span><div class="regua-m" aria-hidden="true"><span class="enche" style="width:' + Math.min(100, (p || 0) / escala * 100).toFixed(1) + '%"></span>' + marcas + '</div>' +
      '<p>' + selo(sit[0], sit[1]) + ' ' + (m.selo ? selo(m.selo) : '') + '</p>' +
      (m.declarado ? '<p class="sub">Declarado pelo Município: ' + num(m.declarado, 'pct') + (m.divergencia ? ', diferença de ' + NF2.format(m.divergencia) + ' p.p.' : '') + '</p>' : '') +
      (m.norma ? '<p class="nota">' + esc(m.norma) + '</p>' : '') +
      (m.memoria ? '<details><summary class="nota">Memória de cálculo</summary><p class="sub">' + esc(m.memoria) + '</p></details>' : '') + '</div>';
  }

  // --- Pessoal ------------------------------------------------------------------------------
  T.pessoal = function () {
    var serie = D.serie.filter(function (x) { return x.ate <= S.c; });
    var ult = serie[serie.length - 1];
    var h = '';
    if (ult) {
      var folga = { v: D.limite - ult.percentual.v, f: ult.percentual.f };
      h += painel('teto', 'A despesa com pessoal do Executivo', 'Pelo ' + esc(ult.rotulo) + ', contra o limite de ' + NF1.format(D.limite) + '% da receita corrente líquida (' + esc(D.norma) + ').',
        '<div class="grade gk">' + kpi('Despesa com pessoal', num(ult.percentual, 'pct'), 'cálculo próprio sobre a RCL', ult.percentual.v >= (D.prudencial || 99) ? 'critico' : ult.percentual.v >= (D.alerta || 99) ? 'ruim' : 'bom') +
        kpi('Declarado no RGF', num(ult.declarado, 'pct')) + kpi('Folga até o limite', num(folga, 'pp')) + '</div>' +
        grafico({
          titulo: 'Pessoal por quadrimestre', fmt: 'pct', min: 30, x: serie.map(function (x) { return x.rotulo.replace('RGF do ', '').replace(' quadrimestre de ', 'º q. '); }),
          series: [{ nome: 'Cálculo próprio', tipo: 'linha', cl: 'l1', cor: 'var(--royal)', vals: serie.map(function (x) { return x.percentual; }) },
          { nome: 'Declarado', tipo: 'linha', cl: 'l2', cor: 'var(--gold)', vals: serie.map(function (x) { return x.declarado; }) }],
          linhas: [{ v: D.limite, rot: 'limite ' + NF1.format(D.limite) + '%', cl: 'lim' }].concat(D.prudencial ? [{ v: D.prudencial, rot: 'prudencial ' + NF1.format(D.prudencial) + '%', cl: 'alr' }] : []).concat(D.alerta ? [{ v: D.alerta, rot: 'alerta ' + NF1.format(D.alerta) + '%', cl: 'alr' }] : [])
        }) + '<details><summary class="nota">Memória de cálculo</summary><p class="sub">' + esc(ult.memoria) + '</p></details>', { eyebrow: 'Liquidação e pagamento' });
    } else h += vazio('Sem RGF até este período', 'O primeiro RGF no banco é posterior a ' + L.mes(S.c) + '.');
    var fun = funcaoDoRecorte();
    var meses = Object.keys(D.mensal).filter(function (m) { return m.slice(0, 4) === S.c.slice(0, 4) && m <= S.c; }).sort();
    h += painel('folha', 'A folha mês a mês', 'Liquidado em pessoal e encargos (grupo 31) no mês, ' + (fun ? 'na função ' + esc(nomeFuncao(fun)) : 'em todas as funções') + ', pela matriz contábil.',
      meses.length ? grafico({
        titulo: 'Folha mensal', x: meses.map(L.mesCurto), agora: meses.indexOf(S.c),
        series: [{ nome: fun ? nomeFuncao(fun) : 'Todas as funções', cl: 'b1', cor: 'var(--royal)', vals: meses.map(function (m) {
          var pf = D.mensal[m].por_funcao, f = D.mensal[m].fonte;
          if (fun) return pf[fun] || null;
          return { v: Object.keys(pf).reduce(function (t, k) { return t + pf[k].v; }, 0), f: f };
        }) }]
      }) : vazio('Sem matriz no ano', 'A matriz do ano ainda não está no banco.'));
    // 24/12/2026: a revisão geral anual medida na folha, cargo por cargo, porque a Prefeitura só publica uma tabela.
    var rv = D.revisao;
    if (rv) {
      var ROT = { indice: ['verde', 'recebeu o índice'], outro: ['alerta', 'outro percentual'], parado: ['critica', 'sem reajuste'] };
      var quedas = function (qs, cor, rot, porque) {
        return qs.length ? '<p>' + selo(cor, rot) + ' ' + qs.map(function (q) { return '<b>' + L.int(q.n) + '</b> em ' + esc(q.cargo) + ', de ' + L.brl(q.antes) + ' para ' + L.brl(q.depois); }).join('; ') + '. ' + porque(qs[0]) + '</p>' : '';
      };
      h += painel('revisao', 'A revisão geral anual chegou a quem', 'O salário de cada servidor efetivo na folha de abril e na folha depois do pagamento da revisão, contra o índice da lei. Só entra quem ficou no mesmo cargo e na mesma jornada.',
        '<p class="nota">' + origem(rv.folha, 'Folha por servidor') + ' · ' + esc(rv.norma) + (rv.prova.length === 3 ? ' · A tabela de vencimentos que a Prefeitura publica é a de setembro de 2025: ' + L.int(rv.prova[1].iguais) + ' efetivos têm naquele mês o salário igual a um valor dela, e eram ' + L.int(rv.prova[0].iguais) + ' em agosto (' + origem(rv.tabela, 'ver a tabela') + ').' : '') + '</p>' +
        rv.anos.slice().reverse().map(function (a, i) {
          var t = a.total, fora = a.cargos.filter(function (c) { return c.s !== 'indice'; });
          return '<details' + (i ? '' : ' open') + '><summary><b>' + a.ano + '</b> · ' + esc(a.lei) + ' · índice de ' + L.pct(a.indice) + ', de ' + L.mes(a.mes_antes) + ' a ' + L.mes(a.mes_depois) + '</summary>' +
            '<div class="grade gk">' + kpi('Receberam o índice exato', L.int(t.indice), 'de ' + L.int(t.n) + ' comparados') + kpi('Tiveram mais que o índice', L.int(t.acima), 'progressão, piso ou carreira própria') +
            kpi('Tiveram menos que o índice', L.int(t.abaixo), '') + kpi('Ficaram com o mesmo salário', L.int(t.igual), 'inclui cargo com piso próprio') + '</div>' +
            quedas(a.quedas.filter(function (q) { return q.minimo; }), 'alerta', 'salário da tabela abaixo do mínimo nacional', function (q) { return 'O valor de antes é o salário mínimo nacional (' + esc(q.minimo) + '); o de depois é o da tabela, já com o índice da lei, e ficou menor que o mínimo. A garantia do mínimo vale para o total recebido, não para o salário do cargo (Súmula Vinculante 16 do STF). Falta conferir quem recebeu no total menos que o mínimo.'; }) +
            quedas(a.quedas.filter(function (q) { return !q.minimo; }), 'critica', 'salário menor depois da revisão', function () { return 'É o valor do salário do cargo; o total recebido pode ter outras parcelas. Indício a conferir, não acusação.'; }) +
            '<div class="rola"><table class="t cartoes"><thead><tr><th>Cargo em que a maioria não teve o índice da lei</th><th class="num">Servidores</th><th class="num">Variação mais comum</th><th class="num">Quantos</th><th>Situação</th></tr></thead><tbody>' +
            fora.map(function (c) { return '<tr><td data-r="Cargo">' + esc(c.cargo) + '</td><td class="num" data-r="Servidores">' + L.int(c.n) + '</td><td class="num" data-r="Variação mais comum">' + L.pct(c.moda) + '</td><td class="num" data-r="Quantos">' + L.int(c.moda_n) + '</td><td data-r="Situação">' + (a.quedas.some(function (q) { return q.minimo && q.cargo === c.cargo; }) && c.moda < 0 ? selo('alerta', 'tabela abaixo do mínimo') : selo(ROT[c.moda < 0 ? 'parado' : c.s][0], c.moda < 0 ? 'salário menor' : ROT[c.s][1])) + '</td></tr>'; }).join('') +
            '</tbody></table></div><p class="nota">Nos outros ' + (a.cargos.length - fora.length) + ' cargos com cinco servidores ou mais, a variação mais comum foi a da lei. ' + (a.excluidas.length ? 'A lei deixa de fora: ' + esc(a.excluidas.join(', ')) + '. ' : '') + 'O magistério e os agentes de saúde têm piso nacional próprio.</p></details>';
        }).join(''));
    }
    var nm = D.nomeacoes;
    if (nm) {
      var ms = Object.keys(nm.meses).filter(function (m) { return m <= S.c; }).sort().slice(-12), atos = {};
      ms.forEach(function (m) { Object.keys(nm.meses[m]).forEach(function (a) { atos[a] = 1; }); });
      atos = Object.keys(atos).sort();
      var lista = [];
      ms.forEach(function (m) { ((nm.atos || {})[m] || []).forEach(function (x) { lista.push(x); }); });
      h += painel('atos', 'Atos de pessoal da pasta no Diário Oficial', 'Os atos publicados nos últimos 12 meses com ato: a contagem por tipo e cada ato com o nome e o cargo como o Diário publicou.',
        ms.length ? '<div class="rola"><table class="t"><thead><tr><th>Mês</th>' + atos.map(function (a) { return '<th class="num">' + esc(a) + '</th>'; }).join('') + '</tr></thead><tbody>' +
          ms.map(function (m) { return '<tr><td>' + esc(L.mesCurto(m)) + '</td>' + atos.map(function (a) { return '<td class="num">' + (nm.meses[m][a] ? num(nm.meses[m][a], 'int') : '') + '</td>'; }).join('') + '</tr>'; }).join('') +
          '</tbody></table></div>' +
          (lista.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Data</th><th>Ato</th><th>Nome</th><th>Cargo</th><th>Edição</th></tr></thead><tbody>' +
            lista.map(function (x) { return '<tr><td data-r="Data">' + esc(x[0]) + '</td><td data-r="Ato">' + esc(x[1]) + '</td><td data-r="Nome">' + esc(x[2]) + '</td><td data-r="Cargo">' + esc(x[3]) + '</td><td data-r="Edição">' + (x[4] ? '<a href="' + esc(x[4]) + '" target="_blank" rel="noopener">Diário' + (x[5] ? ', p. ' + esc(String(x[5])) : '') + '</a>' : '') + '</td></tr>'; }).join('') +
            '</tbody></table></div>' : '')
          : '<p class="sub">Nenhum ato até este período.</p>', { lamina: false });
    }
    h += blocoFichas(D.fichas, 'O que a lei manda pagar e não foi pago', 'As fichas de pessoal no recorte.', 'fichas');
    return h;
  };

  // --- Preço e entrega ----------------------------------------------------------------------
  var buscaContrato = '', estadoContrato = '', paginaContrato = 0;
  T.precos = function () {
    var jan = L.janela(S.c, D.janela);
    var cs = D.contratos.filter(function (x) { return x[1] >= jan[0] && x[1] <= jan[1] && (!S.s || x[2] === S.s); });
    var cont = { preco: {}, entrega: {}, prest: {} };
    cs.forEach(function (x) { cont.preco[x[7]] = (cont.preco[x[7]] || 0) + 1; cont.entrega[x[9]] = (cont.entrega[x[9]] || 0) + 1; cont.prest[x[10]] = (cont.prest[x[10]] || 0) + 1; });
    var h = painel('triangulo', 'O triângulo: preço, entrega e prestação', cs.length + ' contrato(s) de ' + esc(L.mes(jan[0])) + ' a ' + esc(L.mes(jan[1])) + (S.s ? ' de ' + esc(nomeSec(S.s)) : ' no Município') +
      '. Um contrato só fecha quando os três vértices estão conferidos: o preço bate com o país, a entrega tem nota fiscal e a conta foi prestada.',
      '<div class="grade g2"><div class="triangulo">' + triangulo(cont, cs.length) + '</div><div class="grade gk" style="align-content:start">' +
      kpi('Preço com indício', L.int(cont.preco.indicio || 0), 'contratos com item acima da mediana nacional', cont.preco.indicio ? 'ruim' : 'bom') +
      kpi('Preço conferido sem indício', L.int(cont.preco.conferido || 0), 'itens comparados com o catálogo') +
      kpi('Entrega sem nota publicada', L.int(cont.entrega.ausente || 0), 'órgão sem nenhuma nota fiscal no PNCP', cont.entrega.ausente ? 'falta' : '') +
      kpi('Prestação de contas', (C.entradas || []).indexOf('execucao') >= 0 ? L.int(cont.prest.conferido || 0) + ' conferida(s)' : 'aguardando', 'liquidação do empenho do contrato') + '</div></div>', { eyebrow: 'Contratação' });
    var achados = D.achados.filter(function (a) { return a[3] >= jan[0] && a[3] <= jan[1] && (!S.s || a[1] === S.s); });
    var precos = achados.filter(function (a) { return a[0] === 'preco'; });
    h += painel('preco', 'Preço acima do país', precos.length + ' item(ns) com preço unitário acima da mediana nacional para o mesmo item e unidade, depois de descartar os de unidade diferente.',
      precos.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Item e órgão</th><th class="num">Pago</th><th class="num">Mediana do país</th><th>Mês</th></tr></thead><tbody>' +
        precos.slice(0, 60).map(function (a) {
          return '<tr><td data-r="Item">' + esc(a[4]) + '<br><span class="nota">' + esc(nomeSec(a[1])) + '</span></td><td class="num" data-r="Pago">' + num(a[5], 'brl') + '</td><td class="num" data-r="Mediana">' + num(a[6], 'brl') + '</td><td data-r="Mês">' + esc(L.mesCurto(a[3])) + '</td></tr>';
        }).join('') + '</tbody></table></div>' + (precos.length > 60 ? '<p class="nota">Mostrando 60 de ' + precos.length + '; todos estão em <a href="' + link('indicios', { tema: 'precos' }) + '">Indícios</a>.</p>' : '')
        : '<p>' + selo('ok', 'sem indício') + ' Nenhum preço acima do país no recorte.</p>');
    var nf = achados.filter(function (a) { return a[0] === 'nf_ausente'; });
    var nfTodas = D.achados.filter(function (a) { return a[0] === 'nf_ausente' && (!S.s || a[1] === S.s) && a[7] <= S.c; });
    var porOrgao = {}; nfTodas.forEach(function (a) { porOrgao[a[1]] = a; });
    h += painel('notas', 'Notas fiscais nunca publicadas', 'A Lei 14.133/2021 manda publicar no PNCP as notas fiscais de cada contrato. Os órgãos abaixo não publicaram nenhuma no período lido.',
      Object.keys(porOrgao).length ? '<div class="grade g2">' + Object.keys(porOrgao).map(function (o) {
        var a = porOrgao[o];
        return '<div class="vazio roxo"><span class="ic" aria-hidden="true">!</span><div><h3>' + esc(nomeSec(o)) + '</h3><p>' + esc(a[4]) + '</p><p class="nota">Desde ' + esc(L.mes(a[7])) + '. ' + origem(a[5] && a[5].f, 'a leitura do PNCP') + '</p></div></div>';
      }).join('') + '</div>' : '<p class="sub">' + (nf.length ? '' : selo('cinza', 'sem leitura') + ' Nenhum órgão do recorte foi lido sem nota.') + '</p>');
    h += painel('contratos', 'Os contratos, um a um', 'Cada contrato com o estado dos três vértices. O valor abre a leitura do PNCP.',
      '<div class="filtros" style="margin-bottom:10px"><label><span class="sr">Buscar contrato</span><input type="search" id="busca-contrato" placeholder="Buscar fornecedor ou objeto" value="' + esc(buscaContrato) + '"></label>' +
      '<label><span class="sr">Estado</span><select id="estado-contrato"><option value="">Todos os estados</option><option value="indicio">Preço com indício</option><option value="ausente">Entrega sem nota</option><option value="conferido">Preço conferido</option></select></label></div><div id="lista-contratos"></div>', { lamina: false });
    h += blocoFichas(D.fichas, 'As fichas de preço e de notas');
    depois.push(function () {
      var b = document.getElementById('busca-contrato'), e = document.getElementById('estado-contrato');
      e.value = estadoContrato;
      var desenha = function () {
        var t = buscaContrato.toLowerCase();
        var f = cs.filter(function (x) { return (!t || (x[3] + ' ' + x[5]).toLowerCase().indexOf(t) >= 0) && (!estadoContrato || x[7] === estadoContrato || x[9] === estadoContrato); });
        var pp = 25, tot = Math.ceil(f.length / pp) || 1; paginaContrato = Math.min(paginaContrato, tot - 1);
        var est = { indicio: 'indício', conferido: 'conferido', sem_comparacao: 'sem comparação', ausente: 'nota não publicada', sem_leitura: 'sem leitura', aguardando: 'aguardando a execução' };
        document.getElementById('lista-contratos').innerHTML = '<div class="rola"><table class="t cartoes"><thead><tr><th>Fornecedor e objeto</th><th class="num">Valor</th><th>Preço</th><th>Entrega</th><th>Prestação</th></tr></thead><tbody>' +
          f.slice(paginaContrato * pp, paginaContrato * pp + pp).map(function (x) {
            return '<tr><td data-r="Contrato"><b>' + esc(x[3]) + '</b><br><span class="sub">' + esc(x[5]) + '</span><br><span class="nota">' + esc(nomeSec(x[2])) + ', ' + esc(L.mesCurto(x[1])) + ', <span class="mono">' + esc(x[0]) + '</span></span></td>' +
              '<td class="num" data-r="Valor">' + num(x[6]) + '</td><td data-r="Preço"><span class="estado ' + x[7] + '">' + est[x[7]] + (x[8] ? ' (' + x[8] + ')' : '') + '</span></td><td data-r="Entrega"><span class="estado ' + x[9] + '">' + est[x[9]] +
              '</span></td><td data-r="Prestação"><span class="estado ' + x[10] + '">' + est[x[10]] + '</span></td></tr>';
          }).join('') + '</tbody></table></div><div class="paginacao"><button class="bt" data-pg="-1"' + (paginaContrato ? '' : ' disabled') + '>Anterior</button><span>' + (paginaContrato + 1) + ' de ' + tot + ' (' + f.length + ' contratos)</span><button class="bt" data-pg="1"' + (paginaContrato < tot - 1 ? '' : ' disabled') + '>Próxima</button></div>';
        document.querySelectorAll('[data-pg]').forEach(function (bt) { bt.onclick = function () { paginaContrato += +bt.dataset.pg; desenha(); }; });
      };
      b.oninput = function () { buscaContrato = b.value; paginaContrato = 0; desenha(); };
      e.onchange = function () { estadoContrato = e.value; paginaContrato = 0; desenha(); };
      desenha();
    });
    return h;
  };
  function triangulo(cont, total) {
    function cor(st) { return st === 'ruim' ? 'var(--critico)' : st === 'falta' ? 'var(--ausencia)' : st === 'ok' ? 'var(--ok)' : 'var(--neutro)'; }
    var pr = cont.preco.indicio ? 'ruim' : cont.preco.conferido ? 'ok' : 'espera';
    var en = cont.entrega.ausente ? 'falta' : cont.entrega.conferido ? 'ok' : 'espera';
    var ps = cont.prest.ausente ? 'falta' : cont.prest.conferido ? 'ok' : 'espera';
    var v = [[220, 40, 'Preço', pr, (cont.preco.indicio || 0) + ' com indício'], [60, 300, 'Entrega', en, (cont.entrega.ausente || 0) + ' sem nota'], [380, 300, 'Prestação', ps, ps === 'espera' ? 'aguardando a execução' : (cont.prest.ausente || 0) + ' sem prestação']];
    var out = '<svg viewBox="0 0 440 360" role="img" aria-label="Triângulo preço, entrega e prestação de ' + total + ' contratos">' +
      '<polygon points="220,40 60,300 380,300" fill="var(--surface-2)" stroke="var(--line)" stroke-width="3"/>' +
      '<text x="220" y="215" text-anchor="middle" style="font:700 34px var(--f-mono)">' + total + '</text><text x="220" y="238" text-anchor="middle" class="vt">contratos no recorte</text>';
    v.forEach(function (p) {
      out += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="22" fill="' + cor(p[3]) + '"' + (p[3] === 'espera' ? ' fill-opacity=".25" stroke="var(--neutro)" stroke-dasharray="4 3" stroke-width="2"' : '') + '/>' +
        '<text x="' + p[0] + '" y="' + (p[1] + (p[1] < 100 ? -30 : 44)) + '" text-anchor="middle">' + p[2] + '</text><text class="vt" x="' + p[0] + '" y="' + (p[1] + (p[1] < 100 ? -14 : 60)) + '" text-anchor="middle">' + esc(p[4]) + '</text>';
    });
    return out + '</svg>';
  }

  // --- Licitação e modalidade (pedido da titular de 01/12/2026) -------------------------------
  var anoLic = '', tipoLic = '';
  T.licitacao = function () {
    var anos = D.anos || [];
    var ano = anoLic || (anos.indexOf(+S.c.slice(0, 4)) >= 0 ? String(+S.c.slice(0, 4)) : (anos.length ? String(anos[anos.length - 1]) : ''));
    if (anoLic === '' && !ano) ano = 'todos';
    function noRecorte(ano_, orgao) { return (ano === 'todos' || String(ano_) === ano) && (!S.s || orgao === S.s); }
    function soma(lista, i) {
      var t = 0, f = null; lista.forEach(function (x) { if (x[i]) { t += x[i].v; f = f || x[i].f; } });
      return f ? { v: t, f: f } : null;
    }
    var pncp = D.pncp.filter(function (x) { return noRecorte(x[0], x[1]); });
    var portal = D.portal.filter(function (x) { return noRecorte(x[0], x[1]); });
    var ordem = D.ordem || [];
    var porMod = {};
    ordem.forEach(function (m) { porMod[m] = { p: [], e: [], regimes: {} }; });
    pncp.forEach(function (x) { (porMod[x[3]] = porMod[x[3]] || { p: [], e: [], regimes: {} }).p.push(x); porMod[x[3]].regimes[x[4]] = 1; });
    portal.forEach(function (x) { (porMod[x[3]] = porMod[x[3]] || { p: [], e: [], regimes: {} }).e.push(x); porMod[x[3]].regimes[x[4]] = 1; });
    var mods = Object.keys(porMod).filter(function (m) { return porMod[m].p.length || porMod[m].e.length; });
    var contr = pncp.reduce(function (t, x) { return t + x[5]; }, 0), contrDiretas = pncp.filter(function (x) { return D.diretas.indexOf(x[3]) >= 0; }).reduce(function (t, x) { return t + x[5]; }, 0);
    var vLic = soma(portal.filter(function (x) { return D.licitacoes.indexOf(x[3]) >= 0; }), 6);
    var vDir = soma(portal.filter(function (x) { return D.diretas.indexOf(x[3]) >= 0; }), 6);
    var achados = D.achados.filter(function (a) { return (ano === 'todos' || a[4].slice(0, 4) === ano) && (!S.s || a[1] === S.s); });
    var seletor = '<label class="filtros"><span class="sr">Ano</span><select id="ano-lic">' + anos.map(function (a) { return '<option value="' + a + '"' + (String(a) === ano ? ' selected' : '') + '>' + a + '</option>'; }).join('') +
      '<option value="todos"' + (ano === 'todos' ? ' selected' : '') + '>' + (anos.length ? anos[0] + ' a ' + anos[anos.length - 1] : 'todos os anos') + '</option></select></label>';
    var rotAno = ano === 'todos' ? (anos.length ? 'de ' + anos[0] + ' a ' + anos[anos.length - 1] : '') : 'em ' + ano;
    var h = painel('modalidades', 'Por qual modalidade o Município contratou', 'Cada contratação publicada no PNCP e cada empenho do portal da transparência ' + esc(rotAno) + (S.s ? ' em ' + esc(nomeSec(S.s)) : ' no Município') +
      ', pela modalidade que a própria fonte declara e pelo regime legal: a Lei 14.133/2021 ou as leis revogadas em 30/12/2023, cujos contratos continuam. O escopo começa em ' + esc(D.desde) + '.',
      '<div class="grade gk">' +
      kpi('Contratações no PNCP', L.int(contr), contr ? L.int(contrDiretas) + ' sem licitação (dispensa, inexigibilidade e credenciamento)' : 'nenhuma no recorte') +
      kpi('Empenhado com licitação', vLic ? num(vLic) : '<span class="nd">sem dado</span>', 'pregão, concorrência e as demais licitações, no portal') +
      kpi('Empenhado sem licitação', vDir ? num(vDir) : '<span class="nd">sem dado</span>', 'dispensa e inexigibilidade declaradas no portal', vDir && vLic && vDir.v > vLic.v ? 'ruim' : '') +
      kpi('Alertas de licitação', L.int(achados.length), 'indícios, nunca acusação; cada um com a prova', achados.length ? 'ruim' : 'bom') + '</div>' +
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Modalidade e regime</th><th class="num">Contratações no PNCP</th><th class="num">Valor</th><th class="num">Contratos assinados</th><th class="num">Valor dos contratos</th><th class="num">Empenhos no portal</th><th class="num">Empenhado</th></tr></thead><tbody>' +
      mods.map(function (m) {
        var x = porMod[m], np = x.p.reduce(function (t, y) { return t + y[5]; }, 0), nc = x.p.reduce(function (t, y) { return t + y[7]; }, 0), ne = x.e.reduce(function (t, y) { return t + y[5]; }, 0);
        var extinta = D.extintas.indexOf(m) >= 0;
        return '<tr><td data-r="Modalidade"><b>' + esc(m) + '</b>' + (extinta ? ' ' + selo('indicio', 'modalidade extinta') : '') + '<br><span class="nota">' + esc((D.na_lei || {})[m] || '') + '</span><br><span class="nota">' + Object.keys(x.regimes).map(esc).join('; ') + '</span></td>' +
          '<td class="num" data-r="Contratações">' + L.int(np) + '</td><td class="num" data-r="Valor">' + num(soma(x.p, 6)) + '</td><td class="num" data-r="Contratos">' + L.int(nc) + '</td><td class="num" data-r="Valor dos contratos">' + num(soma(x.p, 8)) +
          '</td><td class="num" data-r="Empenhos">' + L.int(ne) + '</td><td class="num" data-r="Empenhado">' + num(soma(x.e, 6)) + '</td></tr>';
      }).join('') + '</tbody></table></div><p class="nota">O PNCP mostra o que foi publicado como contratação (o valor homologado; sem ele, o estimado). O portal mostra o que foi empenhado, já sem as anulações, com a modalidade e o processo que o empenho declara. As duas fontes não somam: são duas vistas da mesma despesa.</p>',
      { eyebrow: 'Contratação', direita: seletor });
    // por órgão
    var orgaos = {};
    portal.forEach(function (x) {
      var k = x[2]; var o = orgaos[k] = orgaos[k] || { nome: x[2], cnpj: x[1], lic: [], dir: [], out: [] };
      (D.licitacoes.indexOf(x[3]) >= 0 ? o.lic : D.diretas.indexOf(x[3]) >= 0 ? o.dir : o.out).push(x);
    });
    var lo = Object.keys(orgaos).map(function (k) { var o = orgaos[k]; o.vl = soma(o.lic, 6); o.vd = soma(o.dir, 6); o.vo = soma(o.out, 6); return o; })
      .sort(function (a, b) { return ((b.vd ? b.vd.v : 0) - (a.vd ? a.vd.v : 0)); });
    h += painel('orgaos', 'Licitação e contratação direta por órgão', 'O empenhado de cada órgão pela modalidade declarada no portal ' + esc(rotAno) + '. "Outros" são convênios, ajustes e a despesa que não nasce de contratação (pessoal, dívida, transferências).',
      lo.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Órgão</th><th class="num">Com licitação</th><th class="num">Sem licitação</th><th class="num">Parte sem licitação</th><th class="num">Outros</th></tr></thead><tbody>' +
        lo.slice(0, 60).map(function (o) {
          var vl = o.vl ? o.vl.v : 0, vd = o.vd ? o.vd.v : 0;
          return '<tr><td data-r="Órgão">' + esc(o.nome) + '</td><td class="num" data-r="Com licitação">' + num(o.vl) + '</td><td class="num" data-r="Sem licitação">' + num(o.vd) + '</td><td class="num" data-r="Parte sem licitação">' + (vl + vd > 0 ? L.pct(100 * vd / (vl + vd)) : '<span class="nd">sem dado</span>') + '</td><td class="num" data-r="Outros">' + num(o.vo) + '</td></tr>';
        }).join('') + '</tbody></table></div>' : vazio('Sem empenhos do portal no recorte', 'O portal da transparência ainda não trouxe empenhos com a modalidade para este recorte.'));
    // regimes
    var reg = {};
    portal.forEach(function (x) { (reg[x[4]] = reg[x[4]] || []).push(x); });
    h += painel('regimes', 'Em qual lei: Lei 14.133/2021 ou as leis revogadas', 'O regime de cada empenho pelo ano do processo que ele declara: processo até 2020, Lei 8.666/1993 (e Lei 10.520/2002 no pregão); de 2021 a 2023, a transição; de 2024 em diante, só a Lei 14.133/2021.',
      '<div class="rola"><table class="t"><thead><tr><th>Regime</th><th class="num">Empenhos</th><th class="num">Empenhado</th></tr></thead><tbody>' +
      Object.keys(reg).sort().map(function (r) {
        return '<tr><td>' + esc(r) + (/extinta/.test(r) ? ' ' + selo('indicio', 'indício') : '') + '</td><td class="num">' + L.int(reg[r].reduce(function (t, y) { return t + y[5]; }, 0)) + '</td><td class="num">' + num(soma(reg[r], 6)) + '</td></tr>';
      }).join('') + '</tbody></table></div>', { lamina: false });
    // amparos
    var amp = D.amparos.filter(function (x) { return ano === 'todos' || String(x[0]) === ano; });
    h += painel('amparos', 'O amparo legal de cada contratação', 'O fundamento que o PNCP publica para cada contratação ' + esc(rotAno) + ' (o recorte de secretaria não se aplica a este quadro). Fora das hipóteses da modalidade vira alerta.',
      amp.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Amparo</th><th>Modalidade</th><th class="num">Contratações</th><th class="num">Valor</th></tr></thead><tbody>' +
        amp.slice(0, 80).map(function (x) {
          return '<tr><td data-r="Amparo">' + esc(x[2]) + (x[5] ? '' : ' ' + selo('indicio', 'fora da modalidade')) + (x[0] && ano === 'todos' ? ' <span class="nota">' + esc(x[0]) + '</span>' : '') + '</td><td data-r="Modalidade">' + esc(x[1]) + '</td><td class="num" data-r="Contratações">' + L.int(x[3]) + '</td><td class="num" data-r="Valor">' + num(x[4]) + '</td></tr>';
        }).join('') + '</tbody></table></div>' : '<p class="sub">' + selo('cinza', 'sem leitura') + ' Nenhum amparo lido para o recorte.</p>', { lamina: false });
    // alertas
    var tipos = {}; achados.forEach(function (a) { tipos[a[0]] = (tipos[a[0]] || 0) + 1; });
    var lista = achados.filter(function (a) { return !tipoLic || a[0] === tipoLic; });
    h += painel('alertas', 'Onde a licitação não fecha', achados.length + ' alerta(s) ' + esc(rotAno) + '. Cada um é um indício para pedir o documento, nunca uma acusação: o valor abre a leitura em que ele se apoia, com o hash.',
      '<div class="grade g3">' + Object.keys(D.titulos).map(function (t) {
        return '<button type="button" class="kpi' + (tipos[t] ? ' ruim' : ' bom') + (tipoLic === t ? ' marcada' : '') + '" data-tipo-lic="' + esc(t) + '"><span class="rot">' + esc(D.titulos[t]) + '</span><span class="val">' + L.int(tipos[t] || 0) + '</span></button>';
      }).join('') + '</div>' +
      (lista.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Alerta</th><th class="num">Valor</th><th>Mês</th></tr></thead><tbody>' +
        lista.slice(0, 60).map(function (a) {
          return '<tr><td data-r="Alerta"><b>' + esc(D.titulos[a[0]] || a[0]) + '</b>: ' + esc(a[5]) + '<br><span class="nota">' + esc(a[2] || nomeSec(a[1])) + '</span></td><td class="num" data-r="Valor">' + num(a[6], 'brl') + (a[7] ? '<br><span class="nota">limite ' + num(a[7], 'brl') + '</span>' : '') + '</td><td data-r="Mês">' + esc(L.mesCurto(a[4])) + '</td></tr>';
        }).join('') + '</tbody></table></div>' + (lista.length > 60 ? '<p class="nota">Mostrando 60 de ' + lista.length + '; todos estão em <a href="' + link('indicios', { tema: 'licitacao' }) + '">Indícios</a>.</p>' : '')
        : '<p>' + selo('ok', 'sem alerta') + ' Nenhum alerta deste tipo no recorte.</p>'));
    // atrasos
    var atr = D.atrasos.filter(function (x) { return (ano === 'todos' || x[6].slice(0, 4) === ano) && (!S.s || x[1] === S.s); });
    h += painel('publicacao', 'Contratos publicados no PNCP depois do prazo', 'A Lei 14.133/2021, art. 94, dá 20 dias úteis da assinatura para publicar o contrato da licitação e 10 o da contratação direta; antes disso ele não tem eficácia. Com a data exata da publicação, o atraso é o dos dias úteis até ela; sem ela, o banco tem só o mês, e o atraso mostrado é o menor possível. ' + L.int(D.total_atrasos) + ' contrato(s) no período lido.',
      atr.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Contrato</th><th class="num">Valor</th><th>Assinado</th><th>Publicado</th><th class="num">Dias úteis</th></tr></thead><tbody>' +
        atr.slice(0, 40).map(function (x) {
          return '<tr><td data-r="Contrato"><b>' + esc(x[2]) + '</b> <span class="nota mono">' + esc(x[3]) + '</span><br><span class="nota">' + esc(nomeSec(x[1])) + ', ' + esc(x[9]) + ', <span class="mono">' + esc(x[0]) + '</span></span></td><td class="num" data-r="Valor">' + num(x[4]) + '</td><td data-r="Assinado">' + esc(L.data(x[5])) + '</td><td data-r="Publicado">' + esc(x[10] ? L.data(x[10]) : L.mesCurto(x[6])) + '</td><td class="num" data-r="Dias úteis">' + L.int(x[7]) + ' <span class="nota">prazo ' + x[8] + '</span></td></tr>';
        }).join('') + '</tbody></table></div>' : '<p>' + selo('ok', 'no prazo') + ' Nenhum contrato publicado fora do prazo no recorte.</p>', { lamina: false });
    var cob = D.cobertura || {};
    h += painel('cobertura-lic', 'O que esta conferência ainda não alcança', 'Falta de dado nunca vira atestado de regularidade.',
      '<ul class="lista">' +
      '<li>' + selo('cinza', 'coleta') + ' O PNCP é procurado nas ' + L.int(cob.modalidades_pedidas_ao_pncp || 0) + ' modalidades da tabela dele; o banco já tem ' + esc((cob.modalidades_lidas_no_pncp || []).join(', ')) + '. ' + L.int(cob.meses_com_todas_as_modalidades || 0) + ' mês(es) do escopo já foram procurados em todas' + (cob.meses_sem_todas_as_modalidades ? '; ' + L.int(cob.meses_sem_todas_as_modalidades) + ' ainda não (a coleta continua de onde parou a cada rodada)' : '') + '.' + ((cob.modalidades_recusadas_pelo_pncp || []).length ? ' O PNCP recusou o código ' + esc(cob.modalidades_recusadas_pelo_pncp.join(', ')) + '.' : '') + '</li>' +
      '<li>' + selo('cinza', 'coleta') + ' ' + L.int(cob.contratos_sem_a_contratacao_no_banco || 0) + ' contrato(s) do PNCP apontam para uma contratação que o banco não tem; para eles não se mede o prazo do art. 94.' + (cob.contratos_de_contratacao_anterior_ao_escopo ? ' Outros ' + L.int(cob.contratos_de_contratacao_anterior_ao_escopo) + ' nasceram de contratação anterior a 2024, fora do escopo.' : '') + '</li>' +
      '<li>' + selo('cinza', 'coleta') + ' ' + L.int(cob.contratos_com_publicacao_exata || 0) + ' contrato(s) têm a data exata da publicação no PNCP e o atraso medido em dias; nos demais, o banco tem só o mês, e o atraso é o menor possível.</li>' +
      '<li>' + selo('cinza', 'fora da conferência') + ' ' + L.int(cob.despesa_processo_anterior_a_2024 || 0) + ' empenho(s) de processo anterior a 2024 (regime antigo, sem PNCP obrigatório), ' + L.int(cob.despesa_servico_publico_concedido || 0) + ' de energia, água e esgoto (concessionária única) e ' + L.int(cob.despesa_convenios_sem_compra_de_empresa || 0) + ' de convênios e repasses.</li>' +
      '<li>' + selo('cinza', 'sem o ramo') + ' ' + L.int(cob.despesa_dispensas_sem_ramo || 0) + ' dispensa(s) do portal sem o ramo do objeto no histórico ficam fora da soma do fracionamento.</li></ul>', { lamina: false });
    h += blocoFichas(D.fichas, 'As fichas da licitação', 'Como deveria ser, como está, a norma, a providência e a prova de cada alerta.');
    depois.push(function () {
      var s = document.getElementById('ano-lic');
      if (s) s.onchange = function () { anoLic = s.value; desenhar(); };
      document.querySelectorAll('[data-tipo-lic]').forEach(function (b) { b.onclick = function () { tipoLic = tipoLic === b.dataset.tipoLic ? '' : b.dataset.tipoLic; desenhar(); }; });
    });
    return h;
  };

  // --- Contratos e empresas -----------------------------------------------------------------
  T.empresas = function () {
    var jan = L.janela(S.c, 12);
    var forn = D.fornecedores.map(function (f) {
      var cs = f.contratos.filter(function (x) { return x[1] >= jan[0] && x[1] <= jan[1] && (!S.s || x[2] === S.s); });
      return { f: f, cs: cs, v: cs.reduce(function (t, x) { return t + x[3].v; }, 0) };
    }).filter(function (x) { return x.cs.length; }).sort(function (a, b) { return b.v - a.v; });
    var h = painel('fornecedores', 'Quem recebeu', forn.length + ' fornecedor(es) com contrato assinado de ' + esc(L.mes(jan[0])) + ' a ' + esc(L.mes(jan[1])) + (S.s ? ' em ' + esc(nomeSec(S.s)) : '') + '. Pessoas físicas aparecem sem documento.',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Fornecedor</th><th class="num">Contratos</th><th class="num">Valor</th><th>Receita Federal</th></tr></thead><tbody>' +
      forn.slice(0, 80).map(function (x) {
        var r = x.f.receita, alertas = r ? (r.alertas || []).slice(0, 3).map(function (a) {
          return '<br>' + selo(a.gravidade === 'critica' ? 'critica' : 'indicio', a.titulo || a.tipo || 'alerta') + (a.texto ? ' <span class="nota">' + esc(a.texto) + '</span>' : '');
        }).join('') + ((r.alertas || []).length > 3 ? '<br><span class="nota">e mais ' + ((r.alertas || []).length - 3) + ' alerta(s)</span>' : '') : '';
        return '<tr><td data-r="Fornecedor"><b>' + esc(x.f.nome) + '</b><br><span class="nota mono">' + esc(x.f.ni) + '</span></td><td class="num" data-r="Contratos">' + x.cs.length + '</td><td class="num" data-r="Valor">' +
          num({ v: x.v, f: x.cs[0][3].f }) + '</td><td data-r="Receita">' + (r && r.cadastro === false ? selo('cinza', 'cadastro não coletado') + ' ' + origem(r.fonte, 'por quê') + alertas : r ? (r.abertura ? 'Aberta em ' + esc(L.data(r.abertura)) + '. ' : '') + esc(r.situacao || '') + ' ' + alertas + (r.socios && r.socios.length ? '<br><span class="nota">Sócios e administradores: ' +
            r.socios.map(function (s) { return esc(s.nome) + (s.qualificacao ? ' (' + esc(s.qualificacao) + ')' : ''); }).join(', ') + '</span>' : '') + ' ' + origem(r.fonte, 'cartão do CNPJ') : selo('cinza', 'aguardando')) + '</td></tr>';
      }).join('') + '</tbody></table></div>' + (forn.length > 80 ? '<p class="nota">Os 80 maiores de ' + forn.length + '.</p>' : ''), { eyebrow: 'Contratação' });
    var cob = D.cobertura;
    if (cob) {
      var faltam = Object.keys(cob.sancoes_nao_conferidas || {});
      h += painel('cobertura', 'O que a conferência das empresas já cobre', 'Ausência de dado nunca é atestado de empresa limpa: o que não foi conferido aparece em cinza, como falha do próprio sistema.',
        '<div class="grade g3">' + kpi('CNPJs contratados', L.int(cob.cnpjs || 0), 'pessoas jurídicas com contrato no PNCP') +
        kpi('Com o cadastro da Receita', L.int(cob.com_cadastro || 0) + ' de ' + L.int(cob.cnpjs || 0), cob.com_cadastro ? 'cartão do CNPJ no banco' : selo('cinza', 'coleta ainda não feita'), cob.com_cadastro ? '' : 'ruim') +
        kpi('Cadastros de sanção conferidos', L.int(4 - faltam.length) + ' de 4', faltam.length ? faltam.map(function (k) { return selo('cinza', k + ' não conferido'); }).join(' ') : 'CEIS, CNEP, CEPIM e TCU', faltam.length ? 'ruim' : 'bom') + '</div>' +
        (faltam.length ? '<ul class="lista">' + faltam.map(function (k) { return '<li>' + selo('cinza', k) + ' ' + esc(cob.sancoes_nao_conferidas[k]) + '</li>'; }).join('') + '</ul>' : '') +
        (cob.lacunas || []).map(function (l) { return '<p class="nota">' + esc(l) + '.</p>'; }).join('') +
        (cob.alertas_gerais || []).map(function (a) { return '<p>' + selo('cinza', a.titulo) + ' <span class="nota">' + esc(a.texto) + '</span></p>'; }).join(''));
    }
    var cem = coleta('empresas');
    if (!D.receita && cem) {
      h += painel('receita', 'A empresa por trás do contrato', '', naoFeita(cem, 'empresas na Receita Federal', 'Quando a coleta trouxer o cartão do CNPJ, o quadro de sócios e as sanções, cada fornecedor ganha a idade da empresa, quem a administra e os alertas. Nenhum CPF aparece.'));
    } else if (!D.receita) {
      h += painel('receita', 'A empresa por trás do contrato', '', vazio('Aguardando a coleta das empresas na Receita Federal',
        'Quando a frente das empresas entregar o cartão do CNPJ, o quadro de sócios e administradores e as sanções (CEIS e CNEP), cada fornecedor acima ganha a idade da empresa, quem a administra, se podia contratar com o Município e os alertas de empresa recente e sem experiência. Nenhum CPF aparece.'));
    }
    // Quem assina pela empresa (frente Q, procurações): o termo do contrato no PNCP contra o quadro de sócios.
    var pq = D.procuracoes, cpq = coleta('procuracoes');
    if (pq) {
      var pqi = (pq.indicios || []).filter(function (a) { return !S.s || !a.orgao || a.orgao === S.s; }), pqc = pq.cobertura || {};
      h += painel('procuracoes', 'Quem assina pela empresa', 'O termo do contrato publicado no PNCP nomeia quem representa a contratada (Lei 14.133/2021, art. 89, § 1º). Quem assina sem estar no quadro de sócios e administradores da Receita pode agir por procuração: é indício a conferir, não acusação, e a providência é pedir a cópia da procuração pela Lei de Acesso à Informação.',
        '<div class="grade g3">' + kpi('Termos lidos', L.int(pqc.documentos_lidos || 0), 'documentos do PNCP dos ' + L.int(pqc.contratos || 0) + ' contratos de 2024 a 2026') +
        kpi('Indícios a conferir', L.int(pqi.length), pqi.length ? 'representante fora do quadro, procuração citada ou termo sem representante' : 'nenhum no recorte', pqi.length ? 'ruim' : 'bom') +
        kpi('Documentos não lidos', L.int(pq.falhas || 0), pq.falhas ? selo('cinza', 'falha de leitura do sistema') : 'todos os baixados foram lidos', pq.falhas ? 'ruim' : '') + '</div>' +
        (pqi.length ? '<ul class="lista">' + pqi.slice(0, 40).map(function (a) {
          return '<li>' + selo('indicio', a.titulo || a.tipo) + ' <b>' + esc(a.razao || '') + '</b>' + (a.cnpj ? ' <span class="nota mono">' + esc(a.cnpj) + '</span>' : '') +
            '<br><span class="nota">' + esc(a.texto) + (a.por_nome ? ' Casado só pelo nome (sem CPF de um dos lados): pode ser homônimo.' : '') + '</span> ' +
            origem(a.fonte, 'documento no PNCP') + ' ' + hashCurto(a.hash, 'hash do achado') +
            (a.providencia ? '<br><span class="nota">Providência: ' + esc(a.providencia) + '</span>' : '') + '</li>';
        }).join('') + '</ul>' + (pqi.length > 40 ? '<p class="nota">Os 40 primeiros de ' + pqi.length + '.</p>' : '') : '') +
        (pq.falhas ? '<p>' + selo('cinza', L.int(pq.falhas) + ' documento(s) sem texto') + ' <span class="nota">PDF digitalizado sem camada de texto ou download que falhou: nesses contratos o representante não foi conferido. É falha do próprio sistema, não do Município.</span></p>' : ''), { eyebrow: 'Procurações' });
    } else if (cpq) {
      h += painel('procuracoes', 'Quem assina pela empresa', '', naoFeita(cpq, 'documentos dos contratos no PNCP', 'Quando o robô baixar o termo de cada contrato, esta parte mostra quem assinou pela contratada e se a pessoa está no quadro de sócios e administradores da Receita.'));
    }
    var conc = D.concentracao.filter(function (x) { return x.mes <= S.c && x.mes >= jan[0] && (!S.s || x.orgao === S.s); });
    h += painel('concentracao', 'Poucos levam quase tudo', 'Órgãos em que poucos credores levam a maior parte do contratado no ano.',
      conc.length ? '<div class="grade g2">' + conc.map(function (x) {
        return '<div class="kpi ruim"><span class="rot">' + esc(nomeSec(x.orgao)) + ', ' + esc(x.ano) + '</span><span class="val">' + esc(x.levam) + ' de ' + esc(x.credores) + ' credores</span><span class="det">levam ' + esc(x.corte) + '% de ' + num(x.total) + '</span></div>';
      }).join('') + '</div>' : '<p>' + selo('ok', 'sem concentração') + ' Nenhuma concentração acima do corte no recorte.</p>');
    h += blocoFichas(D.fichas, 'As fichas dos contratos', 'Dispensas no teto, fracionamento, emergenciais, aditivos e concentração.');
    return h;
  };

  // --- Grupos e parentesco ------------------------------------------------------------------
  // Empresas ligadas por sócio, administrador, endereço, telefone ou correio em comum; quanto cada grupo
  // recebeu de 2024 a 2026, de quem e por quê; os sobrenomes em comum a conferir e a nota de possível laranja.
  // Cada ligação, sinal, indício e motivo traz as linhas de origem com o hash do registro.
  var FAIXA_NOME = { forte: 'forte', medio: 'médio', fraco: 'fraco' };
  var FAIXA_SELO = { forte: 'critica', medio: 'indicio', fraco: 'alerta' };
  function linhasOrigem(ls) {
    if (!ls || !ls.length) return '';
    return '<ul class="lista origem-linhas">' + ls.map(function (x) {
      return '<li><span class="nota">' + esc(x.r) + '</span> ' + icHash() + hashCurto(x.h, 'hash do registro (' + x.t + ')') +
        (x.u ? ' <a href="' + esc(x.u) + '" target="_blank" rel="noopener">abrir o original</a>' : '') + '</li>';
    }).join('') + '</ul>';
  }
  function pessoaG(p) {
    return '<b>' + esc(p.nome) + '</b>' + (p.doc ? ' <span class="mono nota">' + esc(p.doc) + '</span>' : '') +
      '<br><span class="nota">' + esc(p.papel) + (p.empresa ? ', CNPJ ' + esc(p.empresa) : '') + '</span>';
  }
  function indicioG(i) {
    return '<tr><td data-r="Nota">' + selo(FAIXA_SELO[i.faixa], FAIXA_NOME[i.faixa] + ', ' + i.nota) + '</td><td data-r="Pessoa">' + pessoaG(i.a) +
      '</td><td data-r="Outra pessoa">' + pessoaG(i.b) + '</td><td data-r="Sobrenomes">' + i.sob.map(function (s) {
        return '<b>' + esc(s[0]) + '</b> <span class="nota">peso ' + NF2.format(s[1]) + ', ' + L.int(s[2]) + ' pessoa(s) no banco</span>';
      }).join('<br>') + '</td><td data-r="Onde">' + i.ctx.map(esc).join('<br>') +
      (i.cor.length ? '<br><span class="nota">Corrobora: ' + i.cor.map(function (c) { return esc(c[1]); }).join('; ') + '.</span>' : '') +
      '<details><summary class="nota">linhas de origem</summary>' + linhasOrigem((i.a.l || []).concat(i.b.l || [])) + '</details></td></tr>';
  }
  function tabelaIndicios(lista) {
    return '<div class="rola"><table class="t cartoes"><thead><tr><th>Nota</th><th>Pessoa</th><th>Outra pessoa</th><th>Sobrenomes em comum</th><th>Onde e o que corrobora</th></tr></thead><tbody>' +
      lista.map(indicioG).join('') + '</tbody></table></div>';
  }
  L.ordenarGrupos = function (gs) { return gs.slice().sort(function (a, b) { return (b.volume - a.volume) || (a.id < b.id ? -1 : 1); }); };
  T.grupos = function () {
    var gs = L.ordenarGrupos(D.grupos || []), cob = D.cobertura || {}, pf = D.por_faixa || {}, lf = D.laranjas_por_faixa || {};
    var aberto = U.get('g') || '';
    var h = painel('resumo-grupos', 'Empresas ligadas entre si', esc(D.aviso),
      '<div class="grade g3">' + kpi('Grupos', L.int(gs.length), L.int(cob.empresas_em_grupos || 0) + ' empresas de ' + L.int(cob.empresas || 0) + ' com cadastro na Receita') +
      kpi('Indícios de parentesco', L.int((pf.forte || 0) + (pf.medio || 0) + (pf.fraco || 0)), 'forte ' + L.int(pf.forte || 0) + ', médio ' + L.int(pf.medio || 0) + ', fraco ' + L.int(pf.fraco || 0), pf.forte ? 'ruim' : '') +
      kpi('Possível laranja', L.int(D.total_laranjas || 0), 'forte ' + L.int(lf.forte || 0) + ', médio ' + L.int(lf.medio || 0) + ', fraco ' + L.int(lf.fraco || 0), lf.forte ? 'ruim' : '') + '</div>' +
      '<p class="nota">A pessoa é o nome inteiro com os seis dígitos do meio do CPF que a Receita publica: dois homônimos com dígitos diferentes nunca viram a mesma pessoa. ' +
      'Os valores são de 2024 a 2026. O recorte de secretaria não se aplica a esta tela: cada grupo mostra todos os órgãos que o pagam.</p>', { eyebrow: 'Cruzamento de dados' });
    h += painel('lista-grupos', 'Os grupos, do maior volume para o menor', 'Volume é o maior entre o que foi pago e o que foi contratado, para não somar duas vezes o mesmo dinheiro. Abra um grupo para ver as empresas, as ligações com as linhas de origem, os totais por ano e por fonte, quem paga e os sinais.',
      gs.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Grupo</th><th class="num">Empresas</th><th class="num">Pago</th><th class="num">Contratado</th><th>Sinais</th><th class="num">Parentesco</th></tr></thead><tbody>' +
        gs.map(function (g) {
          return '<tr><td data-r="Grupo"><a href="#g-' + esc(g.id) + '"><b>' + esc(g.nome) + '</b></a><br><span class="nota mono">' + esc(g.id) + '</span></td><td class="num" data-r="Empresas">' + g.n +
            '</td><td class="num" data-r="Pago">' + num(g.pago) + '</td><td class="num" data-r="Contratado">' + num(g.contratado) + '</td><td data-r="Sinais">' +
            (g.sinais.length ? selo('indicio', g.sinais.length + ' sinal(is)') : selo('ok', 'nenhum')) + '</td><td class="num" data-r="Parentesco">' + g.parentes.length + '</td></tr>';
        }).join('') + '</tbody></table></div>' : vazio('Nenhum grupo no banco', 'Nenhuma empresa com cadastro da Receita está ligada a outra por sócio, endereço, telefone ou correio em comum.'));
    var anosT = ['2024', '2025', '2026'];
    h += painel('detalhe-grupos', 'Cada grupo por dentro', '', gs.map(function (g) {
      var fontes = {};
      anosT.forEach(function (a) { Object.keys((g.anos || {})[a] || {}).forEach(function (f) { fontes[f] = 1; }); });
      var nomes = {}; g.membros.forEach(function (m) { nomes[m.raiz] = m.razao; });
      var corpo = '<div class="rola"><table class="t cartoes"><thead><tr><th>Empresa</th><th>Cadastro</th><th class="num">Capital</th><th class="num">Pago</th><th class="num">Contratado</th></tr></thead><tbody>' +
        g.membros.map(function (m) {
          return '<tr><td data-r="Empresa"><b>' + esc(m.razao) + '</b><br><span class="nota mono">' + esc(m.cnpjs.join(', ')) + '</span>' + linhasOrigem(m.l) + '</td><td data-r="Cadastro">' +
            esc(m.situacao || '') + (m.desde ? ' desde ' + esc(L.data(m.desde)) : '') + (m.abertura ? '<br>Aberta em ' + esc(L.data(m.abertura)) : '') + '<br><span class="nota">' + esc(m.natureza || '') +
            (m.endereco ? '; ' + esc(m.endereco) : '') + (m.telefone ? '; telefone ' + esc(m.telefone) : '') + (m.email ? '; ' + esc(m.email) : '') + '</span></td><td class="num" data-r="Capital">' +
            (m.capital ? num(m.capital, 'brl') : '<span class="nd">sem dado</span>') + '</td><td class="num" data-r="Pago">' + num(m.pago) + '</td><td class="num" data-r="Contratado">' + num(m.contratado) + '</td></tr>';
        }).join('') + '</tbody></table></div>';
      corpo += '<h4>O que liga as empresas</h4><ul class="lista">' + g.ligacoes.map(function (x) {
        return '<li>' + selo('azul', (D.titulos_ligacao || {})[x.tipo] || x.tipo) + ' ' + esc(x.texto) + '<details><summary class="nota">linhas de origem</summary>' + linhasOrigem(x.l) + '</details></li>';
      }).join('') + '</ul>';
      corpo += '<h4>Totais por ano e por fonte</h4><div class="rola"><table class="t"><thead><tr><th>Fonte</th>' + anosT.map(function (a) { return '<th class="num">' + a + '</th>'; }).join('') + '</tr></thead><tbody>' +
        Object.keys(fontes).map(function (f) {
          return '<tr><td>' + esc((D.fontes_nome || {})[f] || f) + '</td>' + anosT.map(function (a) { var v = ((g.anos || {})[a] || {})[f]; return '<td class="num">' + (v ? num(v) : '') + '</td>'; }).join('') + '</tr>';
        }).join('') + '</tbody></table></div>';
      corpo += '<h4>Para onde vai: quem paga o grupo e por quê</h4><div class="grade g2"><div><table class="t"><tbody>' + g.pagadores.map(function (p) {
        return '<tr><td>' + esc(p[1]) + '<br><span class="nota">' + esc((D.fontes_nome || {})[p[0]] || p[0]) + '</span></td><td class="num">' + num(p[2]) + '</td></tr>';
      }).join('') + '</tbody></table></div><div><table class="t"><tbody>' + g.objetos.map(function (o) {
        return '<tr><td>' + esc(o[0]) + '</td><td class="num">' + num(o[1]) + '</td></tr>';
      }).join('') + '</tbody></table></div></div><p class="nota">' + selo('cinza', 'sem fonte') + ' O que o grupo paga adiante (fornecedores, sócios, folha) não está em fonte nenhuma do banco.</p>';
      if (g.sinais.length) {
        corpo += '<h4>Sinais de fachada a conferir</h4><ul class="lista">' + g.sinais.map(function (s) {
          return '<li>' + selo('indicio', s.titulo) + ' ' + esc(s.texto) + '<details><summary class="nota">linhas de origem</summary>' + linhasOrigem(s.l) + '</details></li>';
        }).join('') + '</ul>';
      }
      if (g.parentes.length) corpo += '<h4>Sobrenomes em comum nas empresas do grupo</h4>' + tabelaIndicios(g.parentes.map(function (n) { return D.indicios[n]; }));
      return '<details class="ficha media alerta" id="g-' + esc(g.id) + '"' + (aberto === g.id ? ' open' : '') + '><summary><h3>' + esc(g.nome) + '</h3><p class="meta"><span class="cod">' + esc(g.id) + '</span><span>' +
        g.n + ' empresas</span><span>pago ' + num(g.pago) + '</span><span>contratado ' + num(g.contratado) + '</span></p></summary><div class="corpo"><div class="larga">' + corpo + '</div></div></details>';
    }).join(''), { lamina: false });
    var ind = D.indicios || [];
    h += painel('parentesco', 'Sobrenomes em comum: indícios de parentesco a conferir', 'Entre sócios e administradores do mesmo grupo, de empresas que disputaram a mesma compra e entre eles e agentes públicos. O peso de cada sobrenome cai com a frequência dele entre ' +
      L.int(cob.nomes || 0) + ' nomes de pessoa do banco; sobrenome comum sozinho nunca passa de 15 pontos. Sobrenome igual não prova parentesco.',
      ind.length ? tabelaIndicios(ind) : '<p>' + selo('ok', 'nenhum') + ' Nenhum par com sobrenome de peso.</p>');
    var lr = D.laranjas || [];
    h += painel('laranjas', 'Possível laranja: a nota de cada sócio ou administrador', 'Soma o indício de parentesco mais forte da pessoa e os sinais da pessoa e das empresas dela. É um ponto de partida para conferir no contrato social, na Junta Comercial e no processo da compra, não uma conclusão.' +
      (D.total_laranjas > lr.length ? ' Mostrando as ' + lr.length + ' maiores notas de ' + D.total_laranjas + '.' : ''),
      lr.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Nota</th><th>Pessoa</th><th>Empresas</th><th>Motivos e linhas de origem</th></tr></thead><tbody>' + lr.map(function (x) {
        return '<tr><td data-r="Nota">' + selo(FAIXA_SELO[x.faixa], FAIXA_NOME[x.faixa] + ', ' + x.nota) + '</td><td data-r="Pessoa"><b>' + esc(x.nome) + '</b> <span class="mono nota">' + esc(x.doc) + '</span><br><span class="nota">' + esc(x.papel) +
          '</span></td><td data-r="Empresas">' + x.empresas.map(esc).join('<br>') + '</td><td data-r="Motivos"><ul class="lista">' + x.motivos.map(function (m) {
            return '<li>' + esc(m.t) + '<details><summary class="nota">linhas de origem</summary>' + linhasOrigem(m.l) + '</details></li>';
          }).join('') + '</ul></td></tr>';
      }).join('') + '</tbody></table></div>' : '<p>' + selo('ok', 'nenhuma') + ' Nenhuma pessoa com nota de possível laranja.</p>');
    var rp = D.representacoes || [];
    h += painel('representacoes', 'Quem representa os sócios', 'O representante legal que o quadro de sócios da Receita publica: o de sócio menor de idade, o procurador de sócio no exterior e o de sócio pessoa jurídica. É a única procuração aberta; a nomeada em cartório ou nos documentos da compra não está aqui.',
      rp.length ? '<ul class="lista">' + rp.map(function (x) {
        return '<li>' + selo('indicio', x.titulo) + ' ' + esc(x.texto) + '<details><summary class="nota">linhas de origem</summary>' + linhasOrigem(x.l) + '</details></li>';
      }).join('') + '</ul>' : '<p>' + selo('ok', 'nenhum') + ' Nenhum indício de representação.</p>');
    var ag = cob.agentes || {};
    h += painel('limites', 'O que os dados não sustentam', 'Agentes públicos no cruzamento: ' + (Object.keys(ag).length ? Object.keys(ag).map(function (k) { return esc(k) + ' ' + L.int(ag[k]); }).join('; ') : 'nenhum') + '.',
      '<ul class="lista">' + (D.limites || []).map(function (t) { return '<li>' + selo('cinza', 'limite') + ' ' + esc(t) + '</li>'; }).join('') + '</ul>');
    return h;
  };

  // --- Contas -------------------------------------------------------------------------------
  // --- Procurações e representantes (03/12/2026, pedido da titular; sem consulta paga desde 24/12/2026, G-01) -------
  // O que o CPF dos sócios (Receita) e o contrato no PNCP já validam de graça, e a fonte gratuita da internet onde se
  // confere cada empresa. Só a empresa e o motivo: os nomes das pessoas ficam na tela dos grupos.
  T.juceg = function () {
    var v = D.validado || {}, es = D.empresas || [], pm = D.por_motivo || [];
    var h = painel('resumo-juceg', 'O que já se valida e onde conferir de graça', esc(D.aviso || ''),
      '<div class="grade g3">' +
      kpi('CPF dos sócios na Receita', L.int(v.empresas_receita || 0), L.int(v.pessoas_receita || 0) + ' pessoas no quadro de sócios; ' + L.int(v.grupos || 0) + ' grupos formados') +
      kpi('Quem assina no PNCP', v.procuracoes === 'lida' ? 'lido' : 'aguardando', v.procuracoes === 'lida' ? L.int(v.contratos_pncp || 0) + ' contratos conferidos' : 'a coleta dos documentos dos contratos ainda não rodou') +
      kpi('A conferir', L.int(D.total || 0), 'empresa(s) com procurador, representante ou indício de laranja', D.total ? 'alerta' : '') + '</div>' +
      (pm.length ? '<ul class="lista">' + pm.map(function (m) {
        return '<li><b>' + L.int(m.n) + '</b> ' + esc(m.motivo) + ' <span class="nota">(' + esc(m.onde) + ')</span></li>';
      }).join('') + '</ul>' : ''), { eyebrow: 'Cruzamento de dados' });
    h += painel('lista-juceg', 'Empresas a conferir', 'Primeiro as que têm procurador ou representante em jogo, depois as de indício de laranja; dentro de cada motivo, do maior volume para o menor. A fonte indicada é a gratuita onde se confere o motivo principal.',
      es.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Empresa</th><th>Motivo</th><th>Onde conferir</th><th class="num">Pago</th><th class="num">Contratado</th></tr></thead><tbody>' +
        es.map(function (e) {
          return '<tr><td data-r="Empresa"><b>' + esc(e.razao) + '</b><br><span class="nota mono">' + esc((e.cnpjs && e.cnpjs[0]) || ('raiz ' + e.raiz)) + '</span>' +
            (e.grupo ? '<br><a class="nota" href="' + esc(link('grupos', { g: e.grupo }, 'g-' + e.grupo)) + '">grupo ' + esc(e.grupo_nome || e.grupo) + '</a>' : '') + '</td>' +
            '<td data-r="Motivo">' + e.motivos.map(esc).join('<br>') + '</td><td data-r="Onde conferir">' + esc(e.onde) + '</td>' +
            '<td class="num" data-r="Pago">' + (e.pago ? num(e.pago) : '<span class="nota">fora dos grupos</span>') + '</td>' +
            '<td class="num" data-r="Contratado">' + (e.contratado ? num(e.contratado) : '<span class="nota">fora dos grupos</span>') + '</td></tr>';
        }).join('') + '</tbody></table></div>' : vazio('Nenhuma empresa a conferir', 'O cruzamento com o CPF dos sócios não deixou empresa com procurador, representante ou indício de laranja.', false),
      { eyebrow: 'Cruzamento de dados' });
    h += painel('fontes-juceg', 'As fontes gratuitas', 'Toda conferência é feita em fonte gratuita da internet. O Onisciente não usa consulta paga.',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Fonte</th><th>O que traz</th></tr></thead><tbody>' +
        (D.fontes || []).map(function (c) {
          var nome = c.endereco ? '<a href="' + esc(c.endereco) + '" target="_blank" rel="noopener">' + esc(c.nome) + '</a>' : esc(c.nome);
          return '<tr><td data-r="Fonte"><b>' + nome + '</b></td><td data-r="O que traz">' + esc(c.traz) + '</td></tr>';
        }).join('') + '</tbody></table></div>', { eyebrow: 'Cruzamento de dados' });
    return h;
  };
  // --- Emendas parlamentares (24/12/2026, pedido do titular) ------------------------------------
  // O CNPJ, o telefone, a data e a busca sem acento, iguais nas telas das emendas, das entidades e dos portais.
  function doc(c) {
    c = String(c || '');
    if (c.length === 14) return c.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
    if (/^\d{11}$/.test(c)) return c.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, '$1.$2.$3-$4');
    return c;
  }
  function fone(t) { t = t.replace(/\D/g, ''); return t.length < 10 ? t : '(' + t.slice(0, 2) + ') ' + t.slice(2, -4) + '-' + t.slice(-4); }
  function dt(x) { return x ? L.data(x) : ''; }
  function chato(t) { return String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
  // O contato que a entidade declarou no espelho da emenda, no SEI da Prefeitura: de onde saiu e se difere da Receita (26/12/2026).
  function noEspelho(es, fonte) {
    if (!es) return '';
    function lista(q, f) { return (q || []).map(f).join(' ou '); }
    var p = [];
    if (es.te) p.push(lista(es.te, function (t) { return '<a href="tel:+55' + esc(t) + '">' + esc(fone(t)) + '</a>'; }));
    if (es.em) p.push(lista(es.em, function (t) { return '<a href="mailto:' + esc(t) + '">' + esc(t) + '</a>'; }));
    if (es.en) p.push(esc(es.en));
    if (es.rs) p.push('Representante: ' + esc(es.rs));
    return p.join('<br>') + ((es.df || []).length ? '<br>' + selo('cinza', es.df.join(' e ') + ' diferente' + (es.df.length > 1 ? 's' : '') + ' da Receita') : '') +
      '<br><span class="nota">Declarado pela entidade no espelho da emenda: processo <span class="mono">' + esc(es.p) + '</span>, documento <span class="mono">' + esc(es.d) + '</span>, de ' + dt(es.dt) + (es.im ? ', lido da imagem do documento' : '') + '. ' + origem(fonte, 'SEI da Prefeitura') + '</span>';
  }
  // O contato e o presidente que outra página pública traz, com a página de onde saíram (26/12/2026).
  function pagina(u, t) { return '<a href="' + esc(u) + '" target="_blank" rel="noopener noreferrer">' + esc(t) + '</a>'; }
  function emOutra(of) {
    if (!of || !(of.te || of.em)) return '';
    var p = (of.te || []).map(function (t) { return '<a href="tel:+55' + esc(t) + '">' + esc(fone(t)) + '</a>'; }).concat((of.em || []).map(function (t) { return '<a href="mailto:' + esc(t) + '">' + esc(t) + '</a>'; }));
    return p.join('<br>') + (of.cf ? '<br>' + selo('cinza', 'a conferir') : '') + '<br><span class="nota">' + (of.nt ? esc(of.nt) + ' ' : '') + 'Publicado em ' + pagina(of.u, of.fo) + ', lido em ' + dt(of.dt) + '.</span>';
  }
  function presidenteEmOutra(of) {
    var p = of && of.pr; if (!p) return '';
    return '<b>' + esc(p[0]) + '</b>, ' + esc(p[1]) + (p[2] ? ', ' + (/^\d{4}-/.test(p[2]) ? 'desde ' + dt(p[2]) : /^\d/.test(p[2]) ? 'desde ' + esc(p[2]) : esc(p[2])) : '') + '<br><span class="nota">Publicado em ' + pagina(p[4], p[3]) + '.</span>';
  }
  // Cada emenda do ano, de quem indicou até quem recebeu: a emenda, o empenho, a liquidação, o pagamento, a entidade
  // com o cadastro e o contato dela, os impedimentos e o que falta publicar. O detalhe só é desenhado quando abre.
  T.emendas = function () {
    var K = D.chaves || {}, EM = D.emendas || [], EP = D.empenhos || {}, EN = D.entidades || {}, R = D.resumo || {};
    var AL = {}; (D.alertas || []).forEach(function (a) { AL[a.id] = a; });
    var ESF = { m: ['Municipal', 'municipal'], e: ['Estadual', 'estadual'], f: ['Federal', 'federal'] };
    var SELO_G = { critica: 'critica', alta: 'alerta', media: 'alerta', sem_dado: 'roxo' };
    var DESP = K.despesa, PASSO = 40;
    function nd(t) { return '<span class="nd">' + esc(t) + '</span>'; }
    function n(v, f) { return v === undefined || v === null ? nd('sem dado') : num({ v: v, f: f }, 'brl'); }
    function nomeEnt(c, reserva) { var x = EN[c] || {}; return x.r || x.n || reserva || ''; }
    // O nome que a emenda traz e o do credor do empenho falam da mesma entidade? (uma palavra própria em comum)
    function parecido(a, b) {
      var comuns = /^(associacao|instituto|fundacao|goiania|goias|municipal|secretaria|escola|conselho|escolar|gestor|centro|para|ltda)$/;
      var x = chato(a).split(/[^a-z0-9]+/).filter(function (p) { return p.length > 2 && !comuns.test(p); }), y = ' ' + chato(b).replace(/[^a-z0-9]+/g, ' ') + ' ';
      return x.some(function (p) { return y.indexOf(' ' + p + ' ') >= 0; });
    }
    // O estágio a que o dinheiro chegou: serve ao filtro e à cor da linha.
    function estagio(e) {
      if ((e.pg || 0) > 0 || (e.re || 0) > 0 || (e.pp || 0) > 0 || (e.op || 0) > 0) return 'pago';
      if (e.em || (e.oe || []).some(function (x) { return x[2] > 0; })) return 'empenhado';
      return e.si === 'Não acatada' ? 'nao_acatada' : 'sem_empenho';
    }
    var EST = { pago: ['verde', 'com pagamento'], empenhado: ['azul', 'empenhada'], sem_empenho: ['roxo', 'sem empenho localizado'], nao_acatada: ['cinza', 'não acatada'] };
    EM.forEach(function (e, i) {
      e._i = i; e._s = estagio(e);
      var orgaos = {};
      (e.em || []).forEach(function (x) { orgaos[EP[x[0]][1]] = 1; });
      e._o = Object.keys(orgaos);
      e._b = chato([e.n, e.au, e.en, e.c, doc(e.c), nomeEnt(e.c), e.fi, e.ar, e.si, e.pr, (e.em || []).map(function (x) { return x[0] + ' ' + EP[x[0]][2] + ' ' + EP[x[0]][3]; }).join(' '),
        e.ob, (e.ic || []).join(' '), (e.oe || []).map(function (x) { return x[0] + ' ' + x[3] + ' ' + x[4] + ' ' + x[5]; }).join(' '),
        (e.fv || []).map(function (x) { return x[1] + ' ' + x[2]; }).join(' ')].join(' '));
    });
    var doAno = EM.filter(function (e) { return e.a === D.ano; }), daCidade = doAno;
    // O pago de uma emenda: na federal, o que a União repassou; na estadual, o maior entre o que o Estado e o Município pagaram, que é o mesmo dinheiro.
    function pagoDe(e) { return e.e === 'f' && e.re !== undefined ? e.re : Math.max(e.pg || 0, e.op || 0); }
    // Os objetos de uma emenda, cada um com a fonte, sem repetir o mesmo texto: [rótulo, texto].
    function objetos(e) {
      var o = [], ja = {}, rot = e.e === 'm' ? 'Objeto na lei' : e.o === K.empenho_estadual ? 'Objeto no empenho' : e.o === K.despesa ? 'Objeto no empenho' : e.o === K.anexo_estadual ? 'Objeto na lei' : e.o === K.sislog ? 'Objeto na indicação' : 'Objeto';
      function poe(r, t) { var k = chato(t).replace(/[^a-z0-9]+/g, ' ').trim(); if (k && !ja[k]) { ja[k] = 1; o.push([r, t]); } }
      poe(rot, e.fi); poe('Objeto no painel', e.ob);
      if (e.e !== 'f') (e.oe || []).forEach(function (x) { poe('Objeto no empenho', x[5]); });
      if (e.o !== K.despesa) (e.em || []).forEach(function (x) { poe(e.e === 'm' ? 'No empenho' : 'No empenho do Município', EP[x[0]][11]); });
      return o;
    }
    // Todas as datas de empenho, com quem empenhou quando há mais de uma esfera.
    function dias(e) {
      var g = {};
      (e.oe || []).forEach(function (x) { if (x[1]) (g[e.e === 'f' ? 'União' : 'Estado'] = g[e.e === 'f' ? 'União' : 'Estado'] || {})[x[1]] = 1; });
      (e.em || []).forEach(function (x) { if (EP[x[0]][0]) (g['Município'] = g['Município'] || {})[EP[x[0]][0].slice(0, 10)] = 1; });
      return Object.keys(g).map(function (q) { return [q, Object.keys(g[q]).sort()]; });
    }
    function textoDias(e, max) {
      var g = dias(e);
      if (!g.length) return e.sd ? nd(e.sd) : nd('sem empenho publicado');
      return g.map(function (x) {
        var d = x[1], c = d.slice(0, max).map(dt).join(', ');
        return (e.e === 'm' ? '' : esc(x[0]) + ': ') + '<b>' + c + '</b>' + (d.length > max ? ' e mais ' + (d.length - max) + ', até ' + dt(d[d.length - 1]) : '');
      }).join('; ');
    }
    function quemEnviou(e, max) {
      var ic = e.ic || [];
      return (e.au ? '<b>' + esc(e.au) + '</b>' : nd('a fonte não diz o parlamentar')) + (ic.length ? (/BANCADA/i.test(e.au || '') ? ', o empenho do Município cita ' : ', com apoio de ') + esc(ic.slice(0, max).join(', ')) + (ic.length > max ? ' e mais ' + (ic.length - max) : '') : '');
    }

    // 1. O retrato: uma faixa por esfera, do valor ao pagamento, e o quanto de cada uma tem empenho, entidade e contato.
    function medida(rot, k, tot, dica) {
      var p = tot ? k / tot : 0;
      return '<li title="' + esc(dica) + '"><span>' + esc(rot) + '</span><i class="tr"><b style="width:' + (100 * p).toFixed(1) + '%"></b></i><span class="mono">' + L.int(k) + '</span></li>';
    }
    // Estaduais do estado inteiro e federais só de Goiás (pedido do titular de 25/12/2026); as municipais são de Goiânia.
    var GRUPO = { m: ['municipal', 'Municipal de Goiânia', 'municipais'], e: ['estadual', 'Estadual, todos os municípios', 'estaduais'], fd: ['federal', 'Federal para Goiás', 'federais'] };
    // O Estado registra com local Goiânia também o que vai a órgão dele e a entidade de outra cidade: a soma aparece aberta (25/12/2026).
    var SEDE = { eg: ['goiania', 'Estadual, entidade com sede em Goiânia'], eo: ['orgao', 'Estadual, órgão do Estado'], ef: ['fora', 'Estadual, entidade de outra cidade'], ed: ['demais', 'Estadual, registrada em outros municípios'] };
    function sedesDaEstadual(sd) {
      if (!sd) return '';
      function li(q) {
        var y = sd[SEDE[q][0]];
        return !y ? '' : '<li><button type="button" class="em-lk" data-em-esf="' + q + '">' + esc(SEDE[q][1].replace('Estadual, ', '')) + '</button><b class="mono">' + mi(y.valor) + '</b><small>' + L.int(y.n) + ' emendas, ' + mi(y.pago) + ' pagos</small></li>';
      }
      return '<ul class="em-sd">' + li('ed') + '</ul><p class="em-sd-t">Registradas em Goiânia, por quem recebe</p><ul class="em-sd">' + ['eg', 'eo', 'ef'].map(li).join('') + '</ul>';
    }
    function cartao(k) {
      var s = k.charAt(0), x = R[GRUPO[k][0]] || {}, fv = s === 'm' ? K.painel_municipal : s === 'e' ? K.sislog : K.portal_uniao;
      var h = '<article class="em-esf ' + ESF[s][1] + '"><h3>' + GRUPO[k][1] + '</h3><p class="em-n"><b>' + L.int(x.n || 0) + '</b> emendas de ' + D.ano + '</p>' +
        '<dl>' + '<div><dt>' + (s === 'f' ? 'Empenhado pela União' : 'Valor') + '</dt><dd>' + num({ v: x.valor, f: fv }) + '</dd></div>' + (s === 'm' ? '<div><dt>Empenhado pelo Município</dt><dd>' + num({ v: x.empenhado, f: DESP }) + '</dd></div>' : '') + (s === 'e' ? '<div><dt>Pago pelo Estado</dt><dd>' + num({ v: x.pago_pelo_estado, f: K.empenho_estadual }) + '</dd></div>' : '') +
        (s === 'e' ? '' : '<div><dt>' + (s === 'f' ? 'Recebido, pelo Portal da União' : 'Pago pelo Município') + '</dt><dd>' + (s === 'f' ? num({ v: x.recebido, f: K.portal_uniao }) : num({ v: x.pago, f: DESP })) + '</dd></div>') + '</dl>' +
        '<ul class="em-cob">' + medida('com parlamentar', x.com_parlamentar || 0, x.n, 'A fonte diz quem enviou') + medida('com data do empenho', x.com_data || 0, x.n, 'Há a data de um empenho do Município, do Estado ou da União') +
        medida('com objeto', x.com_objeto || 0, x.n, 'O objeto está na lei, no painel, na parceria ou no empenho') + medida('com entidade', x.com_entidade || 0, x.n, 'A fonte diz quem recebe') + medida('com CNPJ', x.com_cnpj || 0, x.n, 'O CNPJ de quem recebe é conhecido') +
        (s === 'm' ? medida('com empenho municipal', x.com_empenho || 0, x.n, 'Há empenho do Município que cita a emenda') : '') + medida('com cadastro', x.com_cadastro || 0, x.n, 'Cadastro da Receita lido') +
        medida('com contato', x.com_contato || 0, x.n, 'Telefone, e-mail ou endereço no cadastro da Receita') + '</ul>' +
        (x.sem_valor ? '<p class="nota">' + L.int(x.sem_valor) + ' sem valor publicado, fora da soma.</p>' : '') +
        (x.substituidas ? '<p class="nota">' + L.int(x.substituidas) + ' saíram do painel e estão fora da soma: o valor já está em outra emenda.</p>' : '') +
        (s === 'e' ? sedesDaEstadual(x.sedes) : '') +
        '<button type="button" class="bt" data-em-esf="' + k + '">Ver as ' + GRUPO[k][2] + '</button></article>';
      return h;
    }
    var h = painel('resumo', 'As emendas de ' + D.ano + ' em uma tela', 'Entram as emendas dos vereadores de Goiânia, as dos deputados estaduais para todos os municípios de Goiás e as federais que vão para Goiás. São três recortes diferentes: não some um com o outro. Painel da Prefeitura de ' + esc((D.atualizado || {}).painel || '') + '.',
      '<div class="em-esfs">' + ['m', 'e', 'fd'].map(cartao).join('') + '</div>' +
      (D.antes && D.antes.n ? '<p class="nota" style="margin-top:10px">Mais ' + L.int(D.antes.n) + ' emendas de anos anteriores, ou sem o ano escrito, tiveram empenho ou recebimento em ' + D.ano + ': <button type="button" class="em-lk" data-em-ano="antes">ver essas</button>.</p>' : ''),
      { eyebrow: 'Emendas parlamentares' });

    // 1b. Falta alguma? O total oficial contra a aba, o que a norma destina e o que cada lei traz para Goiás (24/12/2026).
    var Q = D.quadro;
    function mi(v) { return v === undefined || v === null ? nd('sem dado') : v >= 1e9 ? 'R$\u00a0' + (v / 1e9).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + '\u00a0bi' : 'R$\u00a0' + (v / 1e6).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + '\u00a0mi'; }
    function cel(rot, v, ap) { return '<td class="num" data-r="' + rot + '"' + (v ? ' title="' + esc(L.brl(v)) + '"' : '') + '>' + (ap ? 'cerca de ' : '') + mi(v) + '</td>'; }
    function fora(u, t) { return '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(t) + '</a>'; }
    // A lista do Estado é refeita por portaria: o retrato de cada atualização e o que mudou para Goiânia (24/12/2026).
    function listaEstado(S) {
      if (!S) return '';
      var u = S.v[S.v.length - 1], TIPO = { entrou: ['azul', 'veio para Goiânia'], saiu: ['cinza', 'saiu de Goiânia'], trocou: ['cinza', 'mudou de entidade'] };
      function lugar(n, l) { return esc(n) + (l && l !== 'GOIANIA' ? '<br><span class="nota">' + esc(l) + '</span>' : ''); }
      return '<h3 class="em-anoh">A lista do Estado em 2026 <small>' + L.int(u.q) + ' linhas, ' + mi(u.to) + '</small></h3><p class="sub">O Estado refaz a lista por portaria. A que vale nesta aba é a de ' + dt(u.d) + '.</p>' +
        '<div class="rola"><table class="t cartoes"><thead><tr><th>Atualização</th><th class="num">Goiânia</th><th class="num">Outras cidades</th><th class="num">A definir</th></tr></thead><tbody>' + S.v.slice().reverse().map(function (x) {
          return '<tr><td data-r="Atualização"><b>' + dt(x.d) + '</b><br><span class="nota">' + esc(x.t) + ', ' + fora(x.u, x.n) + '. ' + L.int(x.ng) + ' emendas para Goiânia.</span></td>' + cel('Goiânia', x.gy) + cel('Outras cidades', x.ou) + cel('A definir', x.ad) + '</tr>';
        }).join('') + '</tbody></table></div>' +
        (S.de && S.de.inteiro ? '<p class="sub">Dos ' + mi(S.de.total) + ' a definir, o sistema de emendas do Estado já traz beneficiário e local de <b>' + mi(S.de.com_destino) + '</b>: ' + mi(S.de.goiania.v) + ' registrados em Goiânia e ' + mi(S.de.outras.v) + ' em outras cidades, tudo nesta aba. Faltam ' + mi(S.de.falta) + '. Leitura de ' + dt(S.de.lida_em) + ', feita uma vez. ' + origem(K.sislog, 'ver a fonte') + '</p>' : '') +
        (S.m.length ? '<details class="em-goias"><summary>As ' + L.int(S.m.length) + ' mudanças para Goiânia desde ' + dt(S.desde) + '</summary><p class="sub">Trocar a entidade ou a cidade é permitido dentro do prazo do Estado. A lista não publica o motivo.</p><div class="rola"><table class="t cartoes" id="em-t-mud"><thead><tr><th>Emenda</th><th>O que houve</th><th>Antes</th><th>Agora</th><th class="num">Valor</th></tr></thead><tbody>' + S.m.map(function (x) {
          return '<tr><td data-r="Emenda"><b>' + esc(x[0]) + '</b><br><span class="nota">' + esc(x[1]) + '</span></td><td data-r="O que houve">' + selo(TIPO[x[3]][0], TIPO[x[3]][1]) + '</td><td data-r="Antes">' + lugar(x[4], x[5]) + '</td><td data-r="Agora">' + lugar(x[6], x[7]) + '</td><td class="num" data-r="Valor">' + L.brl(x[2]) + '</td></tr>';
        }).join('') + '</tbody></table></div></details>' : '');
    }
    if (Q) {
      h += painel('falta', 'Falta alguma emenda?', 'O total oficial de 2026 contra o que esta aba soma. União lida em ' + dt(Q.lido) + ', com o arquivo do Portal de ' + dt(Q.arquivo) + '.',
        '<div class="rola"><table class="t cartoes"><thead><tr><th>O quê</th><th class="num">Total oficial</th><th class="num">Nesta aba</th><th class="num">Diferença</th></tr></thead><tbody>' + Q.levantado.map(function (x) {
          var df = x.of - x.ab;
          return '<tr><td data-r="O quê"><b>' + esc(x.t) + '</b> ' + selo(x.s === 'ok' ? 'verde' : x.s === 'falta' ? 'alerta' : 'azul', x.s === 'ok' ? 'completo' : x.s === 'falta' ? 'incompleto' : 'outro recorte') + '<br><span class="nota">' + esc(x.p) + '</span></td>' + cel('Total oficial', x.of) + cel('Nesta aba', x.ab) + '<td class="num" data-r="Diferença">' + (Math.abs(df) < 100 ? 'nenhuma' : mi(df)) + '</td></tr>';
        }).join('') + '</tbody></table></div>' + listaEstado(Q.estado));
      h += painel('goias', 'Quanto cada lei traz para Goiás', 'O estado inteiro, por ano, do que a lei autoriza ao que foi pago no próprio ano. É outro recorte: não soma com o dinheiro de Goiânia lá de cima.',
        Q.goias.slice().reverse().map(function (g) {
          return '<h3 class="em-anoh">' + g.a + ' <small>emendas da União com Goiás na lei: ' + mi(g.uniao) + '</small></h3><div class="rola"><table class="t cartoes"><thead><tr><th>De onde vem</th><th class="num">Autorizado</th><th class="num">Empenhado</th><th class="num">Pago</th></tr></thead><tbody>' +
            g.l.map(function (x) { return '<tr><td data-r="De onde vem"><span class="em-e ' + ESF[x.e][1] + '">' + ESF[x.e][0] + '</span> ' + esc(x.t) + (x.nt ? '<br><span class="nota">' + esc(x.nt) + '</span>' : '') + '</td>' + cel('Autorizado', x.au, x.ap && x.au % 1e5 === 0) + cel('Empenhado', x.em) + cel('Pago', x.pg, x.ap) + '</tr>'; }).join('') + '</tbody></table></div>' +
            '<p class="nota">Recebido em ' + g.a + ' por quem tem sede em Goiás, de emendas de qualquer ano: ' + g.rec.map(function (r) { return esc(r.t) + ' ' + mi(r.gyn + r.resto) + ' (' + mi(r.gyn) + ' em Goiânia)'; }).join('; ') + '. Desse total, ' + mi(g.antes) + ' são de emendas de anos anteriores.</p>';
        }).join('') +
        '<details class="em-goias"><summary>As ' + L.int(Q.lista.length) + ' emendas federais com destino a Goiás, de 2024 a 2026</summary><div class="rola"><table class="t cartoes" id="em-t-go"><thead><tr><th>Ano</th><th>Quem indicou</th><th>Para quê</th><th class="num">Empenhado</th><th class="num">Pago até hoje</th></tr></thead><tbody id="em-go-l"></tbody></table></div><p class="em-pe"><button type="button" class="bt" id="em-go-mais">Mostrar mais</button></p></details>');
      h += painel('norma', 'Quanto a norma destina a emendas', 'O percentual de cada fonte, a receita que serve de base, o que a conta dá e o que a lei autorizou, em todo o país no caso da União.',
        Q.norma.map(function (f) {
          var ESFN = { f: 'f', e: 'e', m: 'm' }[f.e];
          return '<h3 class="em-anoh"><span class="em-e ' + ESF[ESFN][1] + '">' + ESF[ESFN][0] + '</span> ' + esc(f.t) + ' <small>' + (f.p ? String(f.p).replace('.', ',') + '% da receita' : 'sem percentual na norma') + '</small></h3><p class="sub">' + esc(f.r) + ' ' + fora(f.u, f.n) + '.</p>' +
            '<div class="rola"><table class="t cartoes"><thead><tr><th>Ano</th><th class="num">Receita de base</th><th class="num">' + (f.p ? 'O percentual dá' : 'Limite') + '</th><th class="num">Autorizado</th><th class="num">Empenhado</th><th class="num">Pago</th></tr></thead><tbody>' +
            f.anos.map(function (x) { return '<tr><td data-r="Ano"><b>' + x.a + '</b>' + (x.nt ? '<br><span class="nota">' + esc(x.nt) + (x.url ? ' ' + fora(x.url, 'ver') : '') + '</span>' : '') + '</td>' + cel('Receita de base', x.base) + cel(f.p ? 'O percentual dá' : 'Limite', x.dv) + cel('Autorizado', x.au, x.ap && x.au % 1e5 === 0) + cel('Empenhado', x.em) + cel('Pago', x.pg, x.ap) + '</tr>'; }).join('') + '</tbody></table></div>';
        }).join('') + '<p class="nota">Receita da União: ' + fora(Q.receita.u, Q.receita.t) + '. O pago é o do próprio ano, sem os restos pagos depois.</p>');
    }

    // 2. A lista, com os filtros.
    function opcoes(o) { return Object.keys(o).sort(function (a, b) { return o[b] - o[a] || a.localeCompare(b); }); }
    var autores = {}, orgs = {};
    EM.forEach(function (e) { if (e.au) autores[e.au] = (autores[e.au] || 0) + 1; e._o.forEach(function (x) { orgs[x] = (orgs[x] || 0) + 1; }); });
    // O município: nas estaduais, onde o Estado registra; nas federais, os que receberam; as dos vereadores são de Goiânia.
    var muns = {}; EM.forEach(function (e) { e._c = e.e === 'm' ? ['Goiânia'] : e.ci || []; if (e.a === D.ano) e._c.forEach(function (c) { muns[c] = (muns[c] || 0) + 1; }); });
    function sel(id, rot, todos, lista, texto) {
      return '<label for="' + id + '" class="em-f"><span>' + rot + '</span><select id="' + id + '"><option value="">' + todos + '</option>' +
        lista.map(function (x) { return '<option value="' + esc(x) + '">' + esc(texto ? texto(x) : x) + '</option>'; }).join('') + '</select></label>';
    }
    h += painel('lista', 'Cada emenda e o caminho do dinheiro', 'Cada linha traz quem enviou, a data do empenho e o objeto. Toque nela para ver os empenhos, quem recebeu, o contato e o que falta publicar.',
      '<div class="filtros em-filtros"><label for="em-busca" class="em-f em-larga"><span>Buscar</span><input type="search" id="em-busca" placeholder="Entidade, CNPJ, parlamentar, empenho, finalidade ou número"></label>' +
      sel('em-esf', 'Esfera', 'Todas', ['m', 'e', 'ed', 'eg', 'eo', 'ef', 'fd'], function (x) { return SEDE[x] ? SEDE[x][1] : GRUPO[x][1]; }) +
      sel('em-mun', 'Município', 'Todos', Object.keys(muns).sort(function (a, b) { return a.localeCompare(b); }), function (x) { return x + ' (' + muns[x] + ')'; }) +
      sel('em-autor', 'Parlamentar', 'Todos', Object.keys(autores).sort(function (a, b) { return a.localeCompare(b); }), function (x) { return x + ' (' + autores[x] + ')'; }) +
      sel('em-est', 'Onde o dinheiro está', 'Todos', ['pago', 'empenhado', 'sem_empenho', 'nao_acatada'], function (x) { return EST[x][1]; }) +
      sel('em-org', 'Secretaria que empenhou', 'Todas', opcoes(orgs), function (x) { return x + ' (' + orgs[x] + ')'; }) +
      sel('em-al', 'Alerta', 'Todos', (D.alertas || []).filter(function (a) { return a.n; }).map(function (a) { return a.id; }), function (x) { return AL[x].t + ' (' + AL[x].n + ')'; }) +
      sel('em-ano', 'Ano da emenda', String(D.ano), ['antes', 'todos'], function (x) { return x === 'antes' ? 'Anos anteriores' : 'Todos os anos'; }) +
      '<button type="button" class="bt" id="em-limpa">Limpar</button></div>' +
      '<p class="em-cont" id="em-cont" aria-live="polite"></p><div id="em-res"></div>' +
      '<p class="em-pe"><button type="button" class="bt" id="em-mais" hidden>Mostrar mais ' + PASSO + '</button> <button type="button" class="bt" id="em-csv">Baixar esta lista (planilha CSV)</button></p>',
      { lamina: false });

    function linhaDaLista(e) {
      var graves = (e.al || []).filter(function (a) { return AL[a] && AL[a].g !== 'sem_dado'; });
      var v = e.v !== undefined ? e.v : e.re !== undefined ? e.re : e.ep;
      return '<details class="em" id="' + esc(e.i) + '" data-em="' + e._i + '"><summary><span class="em-e ' + ESF[e.e][1] + '">' + ESF[e.e][0] + '</span>' +
        '<span class="em-t"><b>' + (e.en || nomeEnt(e.c) ? esc(e.en || nomeEnt(e.c)) : 'Entidade não informada') + '</b>' + (e.cc === 'credor' && e.en && !parecido(e.en, nomeEnt(e.c)) ? '<small>pago ou empenhado a ' + esc(nomeEnt(e.c)) + '</small>' : '') + '<small>' + esc([e.n ? 'nº ' + e.n : 'sem número', e.a && e.a !== D.ano ? 'de ' + e.a : '', e.lu !== 'f' && (e.ci || []).length ? (e.ci.length > 2 ? e.ci.length + ' municípios' : e.ci.join(' e ')) : '', e.e === 'f' && /comissão/.test(e.rc) ? 'só a parte de Goiás' : e.lu === 'f' ? 'sede em ' + e.rc.split('sede em ').pop() : e.lu === 'o' ? 'órgão do Estado' : ''].filter(Boolean).join(' · ')) + '</small>' +
        '<span class="em-3"><span><i>Enviou</i><span>' + quemEnviou(e, 3) + '</span></span><span><i>Empenho</i><span>' + textoDias(e, 3) + '</span></span>' +
        (objetos(e).slice(0, 3).map(function (x) { return '<span><i>' + esc(x[0]) + '</i><span class="em-fi">' + esc(x[1]) + '</span></span>'; }).join('') || '<span><i>Objeto</i><span>' + nd('nenhuma fonte lida publica') + '</span></span>') + '</span></span>' +
        '<span class="em-v"><b class="mono">' + (v === undefined ? '<span class="nd">sem valor</span>' : L.brl(v)) + '</b>' + selo(EST[e._s][0], EST[e._s][1]) +
        (graves.length ? selo(graves.some(function (a) { return AL[a].g === 'critica'; }) ? 'critica' : 'alerta', graves.length + (graves.length > 1 ? ' alertas' : ' alerta')) : '') + '</span></summary><div class="em-d"></div></details>';
    }

    // 3. O detalhe: os passos do dinheiro, na ordem, cada um com o documento ou a falta dele.
    function passo(ok, tit, corpo) {
      return '<li class="' + ok + '">' + icCond(ok === 'ok' ? 'conforme' : ok === 'falta' ? 'sem_dado' : 'alerta') + '<div><h4>' + esc(tit) + '</h4>' + corpo + '</div></li>';
    }
    function entidade(c, papel) {
      var x = EN[c]; if (!x) return '';
      var linhas = [];
      function l(r, t) { if (t) linhas.push('<div><dt>' + r + '</dt><dd>' + t + '</dd></div>'); }
      l('CNPJ', '<span class="mono">' + esc(doc(c)) + '</span> <button type="button" class="copiar" data-copiar="' + esc(c) + '" aria-label="Copiar o CNPJ">copiar</button>');
      l('Nome fantasia', esc(x.f || ''));
      l('Situação na Receita', x.s ? selo(x.s === 'ATIVA' ? 'verde' : 'critica', x.s.toLowerCase()) + (x.ds ? ' desde ' + dt(x.ds) : '') : '');
      l('Aberta em', dt(x.ab)); l('Natureza', esc(x.na || '')); l('Atividade principal (CNAE)', x.cn ? '<span class="mono">' + esc(x.cn) + '</span>' : '');
      if (x.r && x.ind) l('Contato', nd('é empresário individual: o endereço e o telefone podem ser os da casa da pessoa e ficam fora desta tela'));
      else if (x.r) {
        l('Telefone', x.te ? x.te.split('/').map(function (t) { t = t.trim(); return '<a href="tel:+55' + esc(t.replace(/\D/g, '')) + '">' + esc(fone(t)) + '</a>'; }).join(' ou ') : nd('a Receita não traz'));
        l('E-mail', x.em ? '<a href="mailto:' + esc(x.em) + '">' + esc(x.em) + '</a>' : nd('a Receita não traz'));
        l('Endereço da entidade', x.en ? esc(x.en) : nd('a Receita não traz'));
      }
      l('Contato no espelho da emenda', noEspelho(x.es, K.espelho));
      l('Contato em outra fonte pública', emOutra(x.of)); l('Presidente em outra fonte pública', presidenteEmOutra(x.of));
      l('Responsáveis', (x.q || []).length ? '<ul class="em-q">' + x.q.map(function (q) { return '<li><b>' + esc(q[0]) + '</b>' + (q[1] ? ', ' + esc(q[1]) : '') + (q[2] ? ', desde ' + dt(q[2]) : '') + (q[3] ? ' <span class="nota mono">' + esc(q[3]) + '</span>' : '') + '</li>'; }).join('') + '</ul>' : x.r ? nd('sem quadro de dirigentes na Receita') : '');
      var im = (x.im || []);
      l('Cadastros de impedidos', im.length ? '<ul class="em-q">' + im.map(function (i) {
        return '<li>' + selo(i[6] && (!i[2] || i[2] >= D.ano + '-01-01') ? 'alerta' : 'cinza', i[0]) + ' ' + esc(i[4]) + (i[6] ? '' : ' (não impede contratar)') + ', ' + esc(i[3]) + (i[1] ? ', de ' + dt(i[1]) : '') + (i[2] ? ' a ' + dt(i[2]) : i[0] === 'CEPIM' ? '' : ', sem data de fim') + (i[7] && i[7] !== 'Sem Informação' ? '. Vale: ' + esc(i[7].toLowerCase()) : '') + (i[8] ? '. Base: ' + esc(i[8]) : '') + (i[5] ? '' : ' (outro estabelecimento do mesmo CNPJ raiz)') + '</li>';
      }).join('') + '</ul>' + origem(K.impedimentos, 'ver o cadastro') : selo('verde', 'nada consta') + ' em CEIS, CNEP, CEPIM e TCU. ' + origem(K.impedimentos, 'ver o cadastro'));
      return '<div class="em-ent"><p class="em-pp">' + esc(papel) + '</p><h5><a href="entidades.html#c' + esc(c) + '">' + esc(nomeEnt(c)) + '</a></h5><dl>' + linhas.join('') + '</dl>' +
        (x.r ? '<p class="nota">' + origem(K.cadastro, 'Cadastro da Receita') + (x.lido ? ', lido em ' + dt(x.lido) : '') + (x.h ? ' · hash ' + hashCurto(x.h, 'hash do cadastro lido') : '') + '</p>' : '<p>' + selo('cinza', 'cadastro da Receita ainda não lido') + ' O CNPJ já está na lista do robô e entra na próxima coleta.</p>') + '</div>';
    }
    // O empenho do Estado ou da União: é o mesmo dinheiro em etapa anterior e não se soma ao empenho do Município.
    function naOrigem(e) {
      var oe = e.oe || [], F = e.e === 'f' ? K.empenho_uniao : K.empenho_estadual;
      if (!oe.length) return '';
      function li(x) {
        return '<li><b class="mono">' + esc(x[0]) + '</b>' + (x[1] ? ' de <b>' + dt(x[1]) + '</b>' : ', ' + nd('data do empenho não publicada')) + (x[2] === null || x[2] === undefined ? '' : ': ' + num({ v: x[2], f: F }, 'brl') + (x[2] ? '' : ' (saldo zerado)')) +
          '<br>para <b>' + esc(x[3]) + '</b> <span class="mono nota">' + esc(doc(x[4])) + '</span><br>' + esc(x[5]) +
          (x[6] ? '<br><span class="nota">Pago pelo Estado: ' + num({ v: x[6], f: F }, 'brl') + (x[7] ? ', ' + (x[7] === x[8] ? 'em ' + dt(x[7]) : 'de ' + dt(x[7]) + ' a ' + dt(x[8])) : '') + '</span>' : '') +
          (x[11] ? '<details><summary class="nota">o que o empenho escreve</summary><p>' + esc(x[11]) + '</p></details>' : '') + '</li>';
      }
      return '<p class="em-pp">' + (e.e === 'f' ? 'Pela União, em Goiás' : 'Pelo Estado') + '</p><ul class="em-emp">' + oe.slice(0, 5).map(li).join('') + '</ul>' +
        (oe.length > 5 ? '<details><summary>Mais ' + (oe.length - 5) + ' empenhos</summary><ul class="em-emp">' + oe.slice(5).map(li).join('') + '</ul></details>' : '') + '<p class="nota">' + origem(F, 'ver a fonte') + '</p>';
    }
    function detalhe(e) {
      var ps = [], em = e.em || [], fv = e.fv || [];
      ps.push(passo(e.au ? 'ok' : 'falta', '1. Quem enviou', '<p>' + quemEnviou(e, 99) + '</p>' + (e.e === 'f' && /BANCADA/i.test(e.au || '') ? '<p class="nota">A União publica só o nome da bancada' + ((e.ic || []).length ? '; o nome do parlamentar é o que o empenho do Município escreve.' : ', sem o parlamentar que pediu.') + '</p>' : '') + '<p class="nota">' + esc([e.ti, e.rc].filter(Boolean).join(' · ')) + '</p>'));
      ps.push(passo((e.al || []).indexOf('sem_finalidade') >= 0 ? 'falta' : 'ok', '2. A emenda', '<p>' + (e.fi ? esc(e.fi) : nd('finalidade não localizada')) + '</p><dl class="em-dl"><div><dt>Número</dt><dd class="mono">' + esc(e.n || 'não escrito') + '</dd></div>' +
        '<div><dt>Valor</dt><dd>' + n(e.v, e.o) + (e.vl !== undefined ? ' <span class="nota">na lei: ' + num({ v: e.vl, f: K.loa_municipal }, 'brl') + '</span>' : '') + '</dd></div>' +
        objetos(e).slice(1).filter(function (x) { return x[0].indexOf('No empenho'); }).map(function (x) { return '<div><dt>' + esc(x[0]) + '</dt><dd>' + esc(x[1]) + '</dd></div>'; }).join('') + (e.rd ? '<div><dt>Redestinação, no painel</dt><dd>' + esc(e.rd) + '</dd></div>' : '') +
        (e.su ? '<div><dt>Na soma</dt><dd>Fora: saiu do painel, e o valor dela já está em outra emenda.</dd></div>' : '') +
        (e.si ? '<div><dt>Situação na fonte</dt><dd>' + esc(e.si) + '</dd></div>' : '') + (e.pr ? '<div><dt>Processo</dt><dd class="mono">' + esc(e.pr) + '</dd></div>' : '') + (e.ar && e.ar !== e.fi ? '<div><dt>Área</dt><dd>' + esc(e.ar) + '</dd></div>' : '') + '</dl>' +
        '<p class="nota">' + origem(e.o, 'ver a fonte') + (e.h ? ' · hash da linha ' + hashCurto(e.h, 'hash da linha na fonte') : '') +
        // A página da própria emenda no Portal da União: a área, a ação e o total, que o arquivo dos favorecidos não traz.
        (e.e === 'f' && /^20\d{10}$/.test(e.n || '') ? ' · <a href="https://portaldatransparencia.gov.br/emendas/detalhe?codigoEmenda=' + e.n + '" target="_blank" rel="noopener">abrir esta emenda no Portal da União</a>' : '') + '</p>'));
      ps.push(passo((e.da || []).length ? 'ok' : 'falta', '3. O empenho', naOrigem(e) + (em.length ? (e.oe ? '<p class="em-pp">Pelo Município</p>' : '') + '<ul class="em-emp">' + em.map(function (x) {
        var p = EP[x[0]];
        return '<li><b class="mono">' + esc(x[0]) + '</b> de ' + dt(p[0]) + ': ' + num({ v: p[4], f: DESP }, 'brl') + (Math.abs(p[4] - x[1]) > 0.01 ? ' (desta emenda: ' + num({ v: x[1], f: DESP }, 'brl') + ')' : '') +
          '<br>' + esc(p[1]) + ' para <b>' + esc(p[2]) + '</b> <span class="mono nota">' + esc(doc(p[3])) + '</span>' + (p[5] ? '<br>' + selo('alerta', 'anulado') + ' ' + num({ v: p[5], f: DESP }, 'brl') : '') +
          '<details><summary class="nota">o que o empenho escreve</summary><p>' + esc(p[11]) + '</p><p class="nota">Fonte de recurso ' + esc(p[9]) + ', elemento ' + esc(p[10]) + ' · ' + origem(DESP, 'ver a fonte') + ' · hash da resposta ' + hashCurto(p[12], 'hash da resposta (sha256)') + '</p></details></li>';
      }).join('') + '</ul>' : '<p>' + (e.e === 'm' ? 'Nenhum empenho do Portal da Transparência cita esta emenda.' : e.oe ? 'Nenhum empenho do Município cita esta emenda: o dinheiro foi direto a quem recebeu, ou o empenho não escreve o número.' : 'Nenhum empenho do ' + (e.e === 'e' ? 'Estado ou do Município' : 'Município') + ' cita esta emenda nos dados publicados.') + '</p>')));
      if (em.length) ps.push(passo(e.lq > 0 ? 'ok' : 'falta', '4. A liquidação', '<p>' + (e.lq > 0 ? n(e.lq, DESP) + ' com a entrega reconhecida pelo Município.' : 'Ainda sem liquidação no Portal da Transparência.') + '</p>'));
      var ult = em.map(function (x) { return EP[x[0]][8]; }).sort().pop();
      var pagou = (e.pg || 0) > 0 || (e.re || 0) > 0 || (e.pp || 0) > 0 || (e.op || 0) > 0;
      ps.push(passo(pagou ? (e.al || []).indexOf('pago_fora_do_painel') >= 0 ? 'alerta' : 'ok' : 'falta', (em.length ? '5' : '4') + '. O pagamento', '<dl class="em-dl">' +
        (em.length ? '<div><dt>Portal da Transparência</dt><dd>' + n(e.pg || 0, DESP) + (ult ? ' <span class="nota">último em ' + dt(ult) + '</span>' : '') + '</dd></div>' : '') +
        (e.e === 'm' && e.pp !== undefined ? '<div><dt>Painel das emendas</dt><dd>' + n(e.pp, K.painel_municipal) + '</dd></div>' : '') +
        (e.op !== undefined ? '<div><dt>Pago pelo Estado</dt><dd>' + n(e.op, K.empenho_estadual) + '</dd></div>' : '') +
        (e.re !== undefined ? '<div><dt>Recebido em ' + D.ano + ', Portal da União</dt><dd>' + n(e.re, K.portal_uniao) + '</dd></div>' : '') + '</dl>' + (pagou ? '' : '<p>Nenhum pagamento localizado.</p>')));
      var vistos = {}, ents = '';
      if (e.cp) ents += '<p class="nota">CNPJ no painel da Prefeitura: <span class="mono">' + esc(e.cp) + '</span></p>';
      if (e.c) { vistos[e.c] = 1; ents += entidade(e.c, e.cc === 'nome_igual' ? 'Beneficiada. O CNPJ é o do credor do Município com o nome igual; a fonte da emenda não o publica.' : e.cc === 'credor' ? 'Quem recebeu, pelo credor do empenho' : e.cc === 'painel' ? 'Beneficiada, com o CNPJ que o painel da Prefeitura publica. Confira se o nome abaixo é o da entidade da emenda.' : 'Beneficiada, como a fonte publica'); }
      var outros = [];
      em.forEach(function (x) { var c = EP[x[0]][3]; if (c && c.length === 14 && !vistos[c]) { vistos[c] = 1; outros.push([c, 'Credor do empenho ' + x[0]]); } });
      fv.forEach(function (x) { if (x[1] && !vistos[x[1]]) { vistos[x[1]] = 1; outros.push([x[1], x[0] === 'recebido' ? 'Recebeu da União' : 'Parceria da emenda']); } });
      ents += outros.slice(0, 1).map(function (o) { return entidade(o[0], o[1]); }).join('');
      if (outros.length > 1) ents += '<details><summary>Mais ' + (outros.length - 1) + ' que receberam</summary>' + outros.slice(1).map(function (o) { return entidade(o[0], o[1]); }).join('') + '</details>';
      if (fv.length) ents += '<details' + (fv.length < 6 ? ' open' : '') + '><summary>O que a União publica desta emenda (' + fv.length + ')</summary><ul class="em-q">' + fv.map(function (x) {
        return '<li>' + (x[0] === 'recebido' ? 'Recebido' + (x[4] ? ', último em ' + esc(x[4].slice(4) + '/' + x[4].slice(0, 4)) : '') : x[0] === 'parceria' ? 'Parceria ' + esc(x[4]) : 'Plano de trabalho ' + esc(x[4])) + ': <b>' + esc(x[2]) + '</b> <span class="mono nota">' + esc(doc(x[1])) + '</span>, ' + n(x[3], K.portal_uniao) + (x[5] ? '<br><span class="nota">' + esc(x[5]) + '</span>' : '') + (x[6] ? ' ' + selo(/IMPEDIDO/.test(x[6]) ? 'critica' : 'azul', x[6].toLowerCase()) : '') + '</li>';
      }).join('') + '</ul></details>';
      ps.push(passo(e.c ? 'ok' : 'falta', (em.length ? '6' : '5') + '. Quem recebeu', ents || '<p><b>' + esc(e.en || 'Entidade não informada') + '</b></p><p>' + (e.en ? 'A fonte publica só o nome. O CNPJ, o cadastro e o contato entram quando sair o empenho.' : 'A fonte não diz quem recebe.') + '</p>'));
      ps.push(passo('falta', (em.length ? '7' : '6') + '. O cumprimento', '<p>A prestação de contas e as certidões apresentadas pela entidade não estão publicadas junto da emenda. O pedido está pronto em <a href="' + esc(link('sem_publicacao', null, 'pedidos')) + '">Dados sem Publicação</a>.</p>'));
      var al = (e.al || []).filter(function (a) { return AL[a]; }), sn = e.sn || [];
      return (al.length ? '<ul class="em-al">' + al.map(function (a) {
        return '<li>' + selo(SELO_G[AL[a].g], AL[a].t) + ' ' + esc(AL[a].d) + (a === 'impedida' || a === 'sancao_registrada' ? '<ul class="em-q">' + sn.map(function (s) {
          return '<li><b>' + esc(nomeEnt(s[0])) + '</b>: ' + esc(s[2]) + ' (' + esc(s[1]) + '), aplicada por ' + esc(s[3]) + ', de ' + dt(s[4]) + (s[5] ? ' a ' + dt(s[5]) : ', sem data de fim') + (s[7] ? ', com base na ' + esc(s[7]) : '') + '. ' +
            (s[6] && s[6] !== 'Sem Informação' ? 'O cadastro diz que vale: ' + esc(s[6].toLowerCase()) + '. ' : s[1] === 'TCU-INIDONEOS' ? 'Vale para licitação da administração federal. ' : 'O cadastro não informa até onde vale. ') +
            (s[8] === 'vigente' ? 'Já valia' : 'Começou ou acabou no mesmo período') + ' do dinheiro: ' + esc((s[9] || []).map(function (m) { return m.length === 7 ? m.slice(5) + '/' + m.slice(0, 4) : dt(m); }).join(', ')) + '.</li>';
        }).join('') + '</ul>' : '') + '</li>';
      }).join('') + '</ul>' : '') +
        ((e.no || []).length ? '<ul class="em-al nota">' + e.no.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' : '') + '<ol class="em-cam">' + ps.join('') + '</ol>';
    }

    // 4. Quem indicou e quem recebeu, para começar por um nome.
    // partes(e) devolve [[chave, valor, pago]]: cada entidade entra com a parte dela, nunca com a emenda inteira.
    function soma(lista, partes) {
      var o = {};
      lista.forEach(function (e) { partes(e).forEach(function (q) { if (!q[0]) return; var x = o[q[0]] || (o[q[0]] = { k: q[0], n: 0, v: 0, pg: 0, e: {} }); x.n++; x.v += q[1] || 0; x.pg += q[2] || 0; x.e[e.e] = 1; }); });
      return Object.keys(o).map(function (k) { return o[k]; });
    }
    function maior(a, b) { return Math.max(b.v, b.pg) - Math.max(a.v, a.pg); }
    function esfs(x) { return Object.keys(x.e).map(function (s) { return '<span class="em-e ' + ESF[s][1] + '">' + ESF[s][0] + '</span>'; }).join(' '); }
    var porAutor = soma(daCidade, function (e) { return [[e.au, e.su ? 0 : e.v, pagoDe(e)]]; }).sort(function (a, b) { return b.v - a.v; });
    var porEnt = soma(daCidade, function (e) { return e.qr || []; }).sort(maior);
    function tabela(id, rot, lista, cel) {
      return '<div class="rola"><table class="t cartoes" id="' + id + '"><thead><tr><th>' + rot + '</th><th class="num">Emendas</th><th class="num">Valor</th><th class="num">Pago ou recebido</th></tr></thead><tbody>' + lista.map(function (x, i) {
        return '<tr' + (i >= 15 ? ' hidden' : '') + '><td data-r="' + rot + '">' + cel(x) + '</td><td class="num" data-r="Emendas">' + L.int(x.n) + '</td><td class="num" data-r="Valor">' + L.brl(x.v) + '</td><td class="num" data-r="Pago ou recebido">' + L.brl(x.pg) + '</td></tr>';
      }).join('') + '</tbody></table></div>' + (lista.length > 15 ? '<p class="em-pe"><button type="button" class="bt" data-em-tudo="' + id + '">Mostrar as ' + lista.length + ' linhas</button></p>' : '');
    }
    function celEnt(x) {
        var c = EN[x.k] || {};
        return '<button type="button" class="em-lk" data-em-busca="' + esc(x.k) + '"><b>' + esc(nomeEnt(x.k)) + '</b></button> ' + esfs(x) + '<br><span class="nota mono">' + esc(doc(x.k)) + '</span>' +
          (c.te && !c.ind ? ' <span class="nota">' + esc(c.te.split('/').map(function (t) { return fone(t.trim()); }).join(' ou ')) + '</span>' : '') + (c.em ? ' <span class="nota">' + esc(c.em) + '</span>' : '') +
          (c.s && c.s !== 'ATIVA' ? ' ' + selo('critica', c.s.toLowerCase()) : '') + ((c.im || []).some(function (i) { return i[6] && (!i[2] || i[2] >= D.ano + '-01-01'); }) ? ' ' + selo('alerta', 'sanção registrada') : '');
    }
    // Quanto vai para cada município: a federal com a parte de quem recebeu ali, nunca a emenda inteira (25/12/2026).
    if ((D.municipios || []).length) h += painel('municipios', 'Quanto vai para cada município', 'Os ' + L.int(D.municipios.length) + ' municípios com emenda estadual ou federal em ' + D.ano + '. A estadual conta onde o Estado a registra; a federal, na cidade de quem recebeu. As dos vereadores ficam fora, porque são só de Goiânia. O nome filtra a lista de cima.',
      '<div class="rola"><table class="t cartoes" id="em-t-mun"><thead><tr><th>Município</th><th class="num">Estaduais</th><th class="num">Valor das estaduais</th><th class="num">Pago pelo Estado</th><th class="num">Recebido de federais</th></tr></thead><tbody>' + D.municipios.map(function (x, i) {
        return '<tr' + (i >= 15 ? ' hidden' : '') + '><td data-r="Município"><button type="button" class="em-lk" data-em-mun="' + esc(x[0]) + '"><b>' + esc(x[0]) + '</b></button></td><td class="num" data-r="Estaduais">' + L.int(x[1]) + '</td><td class="num" data-r="Valor das estaduais">' + L.brl(x[2]) + '</td><td class="num" data-r="Pago pelo Estado">' + L.brl(x[3]) + '</td><td class="num" data-r="Recebido de federais">' + L.brl(x[5]) + '</td></tr>';
      }).join('') + '</tbody></table></div>' + (D.municipios.length > 15 ? '<p class="em-pe"><button type="button" class="bt" data-em-tudo="em-t-mun">Mostrar os ' + D.municipios.length + ' municípios</button></p>' : ''));
    h += painel('entidades', 'Quem recebeu', 'Cada entidade, prefeitura ou fornecedor com a parte dela nas emendas do ano; o que um fundo recebeu e repassou aparece nos dois. O nome filtra a lista de cima. A ficha de cada uma, com presidente e contato, está em <a href="' + esc(link('entidades')) + '">Entidades que receberam</a>.',
      tabela('em-t-ent', 'Entidade', porEnt, celEnt));
    h += painel('autores', 'Quem indicou', 'Vereadores, deputados estaduais, deputados federais, senadores, bancadas e comissões. O nome filtra a lista de cima.',
      tabela('em-t-aut', 'Parlamentar', porAutor, function (x) { return '<button type="button" class="em-lk" data-em-aut="' + esc(x.k) + '"><b>' + esc(x.k) + '</b></button> ' + esfs(x); }));

    // 5. Os alertas e o que falta.
    h += painel('alertas', 'Alertas a conferir', 'Alerta é indício a conferir, não acusação. O número filtra a lista de cima.',
      '<ul class="em-als">' + (D.alertas || []).filter(function (a) { return a.n && a.g !== 'sem_dado'; }).map(function (a) {
        return '<li><button type="button" class="em-lk" data-em-alerta="' + a.id + '"><b class="mono">' + L.int(a.n) + '</b></button><div>' + selo(SELO_G[a.g], a.t) + '<p class="sub">' + esc(a.d) + '</p></div></li>';
      }).join('') + '</ul>');
    h += painel('faltas', 'O que não tem dado e por quê', 'A falta de publicação é alerta de transparência, e o que é falha do próprio sistema está dito assim.',
      '<ul class="em-als">' + (D.faltas || []).map(function (x) { return '<li><b class="mono">' + (x.n === null ? '?' : L.int(x.n)) + '</b><div>' + selo('roxo', x.t) + '<p class="sub">' + esc(x.p) + '</p></div></li>'; }).join('') + '</ul>' +
      ((D.sem_ligacao || []).length ? '<details><summary>Os ' + D.sem_ligacao.length + ' empenhos de emenda federal sem o número da emenda</summary><ul class="em-emp">' + D.sem_ligacao.map(function (k) {
        var p = EP[k]; return '<li><b class="mono">' + esc(k) + '</b> de ' + dt(p[0]) + ': ' + num({ v: p[4], f: DESP }, 'brl') + ', <b>' + esc(p[2]) + '</b> <span class="mono nota">' + esc(doc(p[3])) + '</span><br><span class="nota">' + esc(p[11]) + '</span></li>';
      }).join('') + '</ul></details>' : ''));

    depois.push(function () {
      var $ = function (id) { return document.getElementById(id); }, lim = PASSO, atual = [];
      function valor(id) { return $(id) ? $(id).value : ''; }
      function filtrar() {
        var t = chato(valor('em-busca')).split(/\s+/).filter(Boolean), s = valor('em-esf'), a = valor('em-autor'), es = valor('em-est'), o = valor('em-org'), al = valor('em-al'), an = valor('em-ano'), mu = valor('em-mun');
        atual = EM.filter(function (e) {
          return (an === 'todos' || (an === 'antes' ? e.a !== D.ano : e.a === D.ano)) && (!s || (s === 'fd' ? e.e === 'f' : SEDE[s] ? e.e === 'e' && e.lu === SEDE[s][0].charAt(0) : e.e === s)) && (!a || e.au === a) && (!mu || e._c.indexOf(mu) >= 0) && (!es || e._s === es) && (!o || e._o.indexOf(o) >= 0) && (!al || (e.al || []).indexOf(al) >= 0) &&
            t.every(function (x) { return e._b.indexOf(x) >= 0; });
        });
        lim = PASSO; desenha();
      }
      function desenha() {
        var v = 0, p = 0; atual.forEach(function (e) { v += e.su ? 0 : e.v || 0; p += pagoDe(e); });
        $('em-cont').innerHTML = '<b>' + L.int(atual.length) + '</b> emenda(s)' + ', ' + L.brl(v) + ' de valor e ' + L.brl(p) + ' pago ou recebido.' + (valor('em-mun') && atual.some(function (e) { return e.e === 'f' && (e.ci || []).length > 1; }) ? ' <span class="nota">A federal que vai a várias cidades conta inteira aqui; a parte desta cidade está no quadro por município.</span>' : '');
        $('em-res').innerHTML = atual.length ? atual.slice(0, lim).map(linhaDaLista).join('') : vazio('Nenhuma emenda com esses filtros', 'Tire um filtro ou busque por outro nome.', false);
        $('em-mais').hidden = atual.length <= lim;
      }
      function abrir(d) { if (d && d.open) { var c = d.querySelector('.em-d'); if (c && !c.innerHTML) c.innerHTML = detalhe(EM[+d.dataset.em]); } }
      $('em-res').addEventListener('toggle', function (ev) { if (ev.target.dataset && ev.target.dataset.em !== undefined) abrir(ev.target); }, true);
      ['em-esf', 'em-mun', 'em-autor', 'em-est', 'em-org', 'em-al', 'em-ano'].forEach(function (id) { $(id).onchange = filtrar; });
      var espera; $('em-busca').oninput = function () { clearTimeout(espera); espera = setTimeout(filtrar, 160); };
      $('em-mais').onclick = function () { lim += PASSO; desenha(); };
      function limpar() { ['em-busca', 'em-esf', 'em-mun', 'em-autor', 'em-est', 'em-org', 'em-al', 'em-ano'].forEach(function (id) { $(id).value = ''; }); }
      $('em-limpa').onclick = function () { limpar(); filtrar(); };
      function ir(id, v) { limpar(); $(id).value = v; filtrar(); $('lista').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
      document.querySelectorAll('[data-em-esf]').forEach(function (b) { b.onclick = function () { ir('em-esf', b.dataset.emEsf); }; });
      document.querySelectorAll('[data-em-mun]').forEach(function (b) { b.onclick = function () { ir('em-mun', b.dataset.emMun); }; });
      document.querySelectorAll('[data-em-busca]').forEach(function (b) { b.onclick = function () { ir('em-busca', b.dataset.emBusca); }; });
      document.querySelectorAll('[data-em-aut]').forEach(function (b) { b.onclick = function () { ir('em-autor', b.dataset.emAut); }; });
      document.querySelectorAll('[data-em-alerta]').forEach(function (b) { b.onclick = function () { ir('em-al', b.dataset.emAlerta); }; });
      document.querySelectorAll('[data-em-ano]').forEach(function (b) { b.onclick = function () { ir('em-ano', b.dataset.emAno); }; });
      document.querySelectorAll('[data-em-tudo]').forEach(function (b) { b.onclick = function () { document.querySelectorAll('#' + b.dataset.emTudo + ' tr[hidden]').forEach(function (r) { r.hidden = false; }); b.hidden = true; }; });
      $('em-csv').onclick = function () {
        function q(x) { return '"' + String(x === undefined || x === null ? '' : x).replace(/"/g, '""') + '"'; }
        function r(x) { return x === undefined || x === null ? '' : String(x).replace('.', ','); }
        var cab = ['Esfera', 'Ano', 'Número', 'Municípios', 'Parlamentar', 'Entidade', 'CNPJ', 'Telefone', 'E-mail', 'Endereço', 'Responsáveis', 'Apoiada por', 'Datas de empenho', 'Por que falta a data', 'Objeto na lei ou na fonte', 'Objeto no painel', 'Objeto no empenho', 'Situação', 'Processo', 'Valor', 'Empenhado pelo Município', 'Liquidado', 'Pago pelo Município', 'Pago pelo Estado', 'Recebido (União)', 'Empenhos', 'Alertas', 'Hash da linha na fonte'];
        var ls = [cab.map(q).join(';')].concat(atual.map(function (e) {
          var x = EN[e.c] || {};
          return [ESF[e.e][0], e.a, e.n, e._c.join(', '), e.au, nomeEnt(e.c) || e.en, e.c ? doc(e.c) : '', x.te, x.em, x.en, (x.q || []).map(function (y) { return y[0] + (y[1] ? ' (' + y[1] + ')' : ''); }).join(', '), (e.ic || []).join(', '), (e.da || []).map(dt).join(', '), e.sd, e.fi, e.ob, objetos(e).filter(function (y) { return /empenho/.test(y[0]); }).map(function (y) { return y[1]; }).join(' | '), e.si, e.pr, r(e.v), r(e.ep), r(e.lq), r(e.pg), r(e.op), r(e.re),
            (e.em || []).concat(e.oe || []).map(function (y) { return y[0]; }).join(' '), (e.al || []).map(function (a) { return AL[a] ? AL[a].t : a; }).join('; '), e.h].map(q).join(';');
        }));
        var u = URL.createObjectURL(new Blob(['\ufeff' + ls.join('\r\n')], { type: 'text/csv;charset=utf-8' })), a = document.createElement('a');
        a.href = u; a.download = 'emendas_' + D.ano + '.csv'; document.body.appendChild(a); a.click(); document.body.removeChild(a); setTimeout(function () { URL.revokeObjectURL(u); }, 2000);
      };
      if (Q) {
        var goN = 0, goMais = function () {
          goN += PASSO;
          $('em-go-l').innerHTML = Q.lista.slice(0, goN).map(function (x) {
            return '<tr><td data-r="Ano">' + x[0] + '</td><td data-r="Quem indicou"><b>' + esc(x[2]) + '</b><br><span class="nota">' + (/^20\d{10}$/.test(x[3]) ? fora('https://portaldatransparencia.gov.br/emendas/detalhe?codigoEmenda=' + x[3], x[3]) : esc(x[3])) + ' · ' + ({ individual: 'individual', bancada: 'de bancada', comissao: 'de comissão' }[x[1]] || esc(x[1])) + '</span></td><td data-r="Para quê">' + esc(x[5]) + (x[4] ? '<br><span class="nota">' + esc(x[4]) + '</span>' : '') + '</td>' + cel('Empenhado', x[6]) + cel('Pago até hoje', x[7]) + '</tr>';
          }).join('');
          $('em-go-mais').hidden = goN >= Q.lista.length;
        };
        $('em-go-mais').onclick = goMais; goMais();
      }
      if (U.get('q')) $('em-busca').value = U.get('q');
      filtrar();
      var alvo = decodeURIComponent(location.hash.slice(1)), x = EM.filter(function (e) { return e.i === alvo; })[0];
      if (x) { $('em-ano').value = 'todos'; $('em-busca').value = ''; atual = [x]; desenha(); var d = $(x.i); d.open = true; abrir(d); d.scrollIntoView({ block: 'start' }); }
    });
    return h;
  };

  // --- Entidades que receberam emendas (25/12/2026): uma ficha por entidade -----------------------------
  T.entidades = function () {
    var K = D.chaves || {}, TP = D.tipos || {}, EN = D.entidades || [], R = D.resumo || {}, TS = D.terceiro_setor || {}, AV = D.alertas || {}, PASSO = 40, TERCEIRO = ['osc', 'esc', 'sin'];
    var ESF = { m: ['Municipal', 'municipal'], e: ['Estadual', 'estadual'], f: ['Federal', 'federal'] };
    var PAPEL = { i: 'indicada na emenda', u: 'recebeu da União', m: 'recebeu pelo Município', o: 'recebeu pelo Estado', c: 'empenho da União em nome dela' };
    function nd(t) { return '<span class="nd">' + esc(t) + '</span>'; }
    function nome(x) { return x.r || x.n || doc(x.c); }
    // O contato mais novo: o que a entidade declarou no espelho; sem ele, o da Receita; sem os dois, o de outra fonte pública.
    function telsDe(x) { var f = fones(x); return x.es && x.es.te ? x.es.te : f.length ? f : (x.of && x.of.te) || []; }
    function mailsDe(x) { return x.es && x.es.em ? x.es.em : x.em ? [x.em] : (x.of && x.of.em) || []; }
    function fones(x) { return (x.te || '').split('/').map(function (t) { return t.trim(); }).filter(Boolean); }
    // Quem responde pela entidade: o presidente; sem esse cargo na Receita, o diretor ou administrador.
    function chefes(x) {
      var q = x.q || [], p = q.filter(function (y) { return /presidente/i.test(y[1] || ''); });
      if (!q.length && x.of && x.of.pr) return [x.of.pr];
      return p.length ? p : q;
    }
    function esfs(x) { var o = {}; x.l.forEach(function (y) { if (y[2] === D.ano) o[y[1]] = 1; }); return Object.keys(o); }
    function objetosDe(x, max) {
      var ja = {}, o = [];
      x.l.forEach(function (y) { var k = chato(y[5]).replace(/[^a-z0-9]+/g, ' ').trim(); if (k && !ja[k]) { ja[k] = 1; o.push(y[5]); } });
      return { t: o.slice(0, max), n: o.length };
    }
    function restrita(x) { return (x.im || []).some(function (i) { return i[6] && (!i[2] || i[2] >= D.ano + '-01-01'); }); }
    EN.forEach(function (x, i) {
      x._i = i; x._e = esfs(x); x._m = x.mu ? x.mu + (x.uf && x.uf !== 'GO' ? ' (' + x.uf + ')' : '') : '';
      x._b = chato([nome(x), x.f, x.n, x.c, doc(x.c), x.em, x.te, x.es ? (x.es.te || []).concat(x.es.em || [], x.es.rs || []).join(' ') : '', x.of ? (x.of.te || []).concat(x.of.em || [], (x.of.pr || []).slice(0, 1)).join(' ') : '', x.mu, (x.q || []).map(function (q) { return q[0]; }).join(' '), (x.ar || []).join(' '), x.l.map(function (y) { return [y[3], y[4], y[5], (y[11] || []).join(' ')].join(' '); }).join(' ')].join(' '));
    });
    var doAno = EN.filter(function (x) { return x.no; });

    // 1. O retrato: quantas são, quanto receberam e o que se sabe de cada uma.
    function medida(rot, k, tot) {
      return '<li><span>' + esc(rot) + '</span><i class="tr"><b style="width:' + (tot ? 100 * k / tot : 0).toFixed(1) + '%"></b></i><span class="mono">' + L.int(k) + '</span></li>';
    }
    var h = painel('resumo', 'Quem recebeu emendas em ' + D.ano, 'Uma ficha para cada entidade que as emendas municipais, estaduais e federais de ' + D.ano + ' indicaram ou pagaram. O pago é outra etapa do mesmo dinheiro: não some um com o outro.',
      '<div class="grade gk">' + kpi('Associações e outras entidades', L.int(TS.n || 0), 'sem fins lucrativos, sindicatos e cooperativas') + kpi('Destinado a elas', L.brlCurto(TS.valor || 0), 'em ' + L.int(TS.emendas || 0) + ' participações em emendas') +
      kpi('Já pago a elas', L.brlCurto(TS.pago || 0), 'pelo Município, pelo Estado ou pela União') + kpi('Cidades', L.int(TS.cidades || 0), 'pela sede na Receita') + '</div>' +
      '<div class="en-dois"><div class="em-esf municipal"><h3>O que se sabe delas</h3><ul class="em-cob">' + medida('dirigente', TS.presidente, TS.n) + medida('telefone', TS.telefone, TS.n) + medida('e-mail', TS.email, TS.n) + (TS.espelho ? medida('contato no espelho', TS.espelho, TS.n) : '') + medida('endereço', TS.endereco, TS.n) + '</ul></div>' +
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Tipo</th><th class="num">Entidades</th><th class="num">Destinado</th><th class="num">Pago ou recebido</th></tr></thead><tbody>' + Object.keys(TP).filter(function (t) { return R[t] && R[t].n; }).map(function (t) {
        return '<tr><td data-r="Tipo"><button type="button" class="em-lk" data-en-tipo="' + t + '"><b>' + esc(TP[t]) + '</b></button></td><td class="num" data-r="Entidades">' + L.int(R[t].n) + '</td><td class="num" data-r="Destinado">' + L.brl(R[t].valor) + '</td><td class="num" data-r="Pago ou recebido">' + L.brl(R[t].pago) + '</td></tr>';
      }).join('') + '</tbody></table></div></div><p class="nota" style="margin-top:10px">O que um fundo recebeu e repassou a uma entidade aparece nas duas linhas.' + ((D.sem_cnpj || {}).n ? ' Mais ' + L.int(D.sem_cnpj.n) + ' emendas não trazem o CNPJ de quem recebe: são órgãos da própria Prefeitura ou linhas sem beneficiário.' : '') + '</p>', { eyebrow: 'Emendas parlamentares' });

    // 2. A lista, com os filtros.
    function conta(f) { var o = {}; doAno.forEach(function (x) { f(x).forEach(function (k) { if (k) o[k] = (o[k] || 0) + 1; }); }); return o; }
    function sel(id, rot, todos, lista, texto) {
      return '<label for="' + id + '" class="em-f"><span>' + rot + '</span><select id="' + id + '">' + (todos === null ? '' : '<option value="">' + todos + '</option>') + lista.map(function (x) { return '<option value="' + esc(x) + '">' + esc(texto(x)) + '</option>'; }).join('') + '</select></label>';
    }
    function alfa(a, b) { return a.localeCompare(b); }
    var muns = conta(function (x) { return [x._m]; }), areas = conta(function (x) { return x.ar || []; }), auts = conta(function (x) { var o = {}; x.l.forEach(function (y) { if (y[4] && y[2] === D.ano) o[y[4]] = 1; }); return Object.keys(o); });
    function rot(o) { return function (x) { return x + ' (' + o[x] + ')'; }; }
    var SIT = { pago: 'com pagamento', nao_pago: 'sem pagamento localizado', restrita: 'com sanção registrada', irregular: 'situação na Receita diferente de ativa', espelho: 'com contato lido no espelho da emenda', difere: 'contato do espelho diferente da Receita', outra: 'com contato em outra fonte pública', sem_contato: 'sem telefone nem e-mail', sem_resp: 'sem dirigente publicado', alerta: 'com alerta a conferir em alguma emenda' };
    h += painel('lista', 'Cada entidade e as emendas dela', 'Toque na entidade para ver todas as emendas, o contato, os dirigentes e o cadastro.',
      '<div class="filtros em-filtros"><label for="en-busca" class="em-f em-larga"><span>Buscar</span><input type="search" id="en-busca" placeholder="Entidade, CNPJ, presidente, parlamentar, objeto ou cidade"></label>' +
      sel('en-tipo', 'Tipo', null, ['terceiro', 'todas'].concat(Object.keys(TP).filter(function (t) { return R[t] && R[t].n; })), function (t) { return t === 'terceiro' ? 'Associações e outras entidades' : t === 'todas' ? 'Todos os tipos' : TP[t]; }) +
      sel('en-mun', 'Cidade da sede', 'Todas', Object.keys(muns).sort(alfa), rot(muns)) +
      sel('en-esf', 'Esfera', 'Todas', ['m', 'e', 'f'], function (x) { return ESF[x][0]; }) +
      sel('en-aut', 'Parlamentar', 'Todos', Object.keys(auts).sort(alfa), rot(auts)) +
      (Object.keys(areas).length ? sel('en-area', 'Área de atuação', 'Todas', Object.keys(areas).sort(alfa), rot(areas)) : '') +
      sel('en-sit', 'Situação', 'Todas', Object.keys(SIT), function (x) { return SIT[x]; }) +
      sel('en-ord', 'Ordem', null, ['v', 'pg', 'no', 'nome'], function (x) { return { v: 'maior valor destinado', pg: 'maior valor pago', no: 'mais emendas', nome: 'nome' }[x]; }) +
      '<button type="button" class="bt" id="en-limpa">Limpar</button></div><p class="em-cont" id="en-cont" aria-live="polite"></p><div id="en-res"></div>' +
      '<p class="em-pe"><button type="button" class="bt" id="en-mais" hidden>Mostrar mais ' + PASSO + '</button> <button type="button" class="bt" id="en-csv">Baixar as entidades (planilha CSV)</button> <button type="button" class="bt" id="en-csv2">Baixar cada emenda delas (planilha CSV)</button></p>', { lamina: false });

    function quem(x) {
      var q = chefes(x);
      return q.length ? q.slice(0, 2).map(function (y) { return '<b>' + esc(y[0]) + '</b>' + (y[1] ? ', ' + esc(y[1].toLowerCase()) : ''); }).join('; ') + (q.length > 2 ? ' e mais ' + (q.length - 2) : '') : nd(x.t === 'pub' ? 'órgão público: a Receita não traz o dirigente' : 'a Receita não traz');
    }
    function contato(x) {
      if (x.ind) return nd('empresário individual: o contato pode ser o da casa da pessoa');
      var p = telsDe(x).slice(0, 2).map(function (t) { return esc(fone(t)); }).concat(mailsDe(x).slice(0, 1).map(esc));
      return p.length ? p.join(' · ') : nd('a Receita não traz telefone nem e-mail');
    }
    function linha(x) {
      var o = objetosDe(x, 2);
      return '<details class="em" id="c' + x.c + '" data-en="' + x._i + '"><summary><span class="en-es">' + x._e.map(function (s) { return '<span class="em-e ' + ESF[s][1] + '">' + ESF[s][0] + '</span>'; }).join('') + '</span>' +
        '<span class="em-t"><b>' + esc(nome(x)) + '</b><small>' + esc([doc(x.c), x._m, TP[x.t]].filter(Boolean).join(' · ')) + '</small><span class="em-3"><span><i>Presidente</i><span>' + quem(x) + '</span></span><span><i>Contato</i><span>' + contato(x) + '</span></span>' +
        '<span><i>' + (o.n > 1 ? L.int(o.n) + ' objetos' : 'Objeto') + '</i><span>' + (o.t.map(function (t) { return '<span class="em-fi">' + esc(t) + '</span>'; }).join('') || nd('nenhuma fonte lida publica')) + '</span></span></span></span>' +
        '<span class="em-v"><b class="mono">' + L.brl(x.v || 0) + '</b><small>' + L.int(x.no) + (x.no === 1 ? ' emenda' : ' emendas') + '</small>' + (x.pg ? selo('verde', 'pago ' + L.brl(x.pg)) : selo('cinza', 'sem pagamento localizado')) +
        (x.s && x.s !== 'ATIVA' ? selo('critica', x.s.toLowerCase()) : '') + (restrita(x) ? selo('alerta', 'sanção registrada') : '') + '</span></summary><div class="em-d"></div></details>';
    }
    function ficha1(x) {
      var ls = [];
      function l(r, t) { if (t) ls.push('<div><dt>' + r + '</dt><dd>' + t + '</dd></div>'); }
      l('CNPJ', '<span class="mono">' + esc(doc(x.c)) + '</span> <button type="button" class="copiar" data-copiar="' + esc(x.c) + '" aria-label="Copiar o CNPJ">copiar</button>');
      l('Nome fantasia', esc(x.f || ''));
      l('Dirigentes', (x.q || []).length ? '<ul class="em-q">' + x.q.map(function (q) { return '<li><b>' + esc(q[0]) + '</b>' + (q[1] ? ', ' + esc(q[1]) : '') + (q[2] ? ', desde ' + dt(q[2]) : '') + '</li>'; }).join('') + '</ul>' : nd(x.t === 'pub' ? 'órgão público: a Receita não traz o dirigente' : 'a Receita não traz'));
      l('Presidente em outra fonte pública', presidenteEmOutra(x.of));
      if (x.ind) l('Contato', nd('é empresário individual: o endereço e o telefone podem ser os da casa da pessoa e ficam fora desta tela'));
      else {
        l('Telefone', fones(x).map(function (t) { return '<a href="tel:+55' + esc(t.replace(/\D/g, '')) + '">' + esc(fone(t)) + '</a>'; }).join(' ou ') || nd('a Receita não traz'));
        l('E-mail', x.em ? '<a href="mailto:' + esc(x.em) + '">' + esc(x.em) + '</a>' : nd('a Receita não traz'));
        l('Endereço', x.en ? esc(x.en) : nd('a Receita não traz'));
        l('Contato no espelho da emenda', noEspelho(x.es, K.espelho));
        l('Contato em outra fonte pública', emOutra(x.of));
      }
      l('Situação na Receita', x.s ? selo(x.s === 'ATIVA' ? 'verde' : 'critica', x.s.toLowerCase()) + (x.ds ? ' desde ' + dt(x.ds) : '') : nd('cadastro ainda não lido'));
      l('Aberta em', dt(x.ab)); l('Natureza jurídica', esc(x.na || '')); l('Atividade principal', x.cn ? esc(x.cd || '') + ' <span class="mono nota">' + esc(x.cn) + '</span>' : '');
      l('Área de atuação', (x.ar || []).length ? esc(x.ar.join('; ')) + ' ' + origem(K.mapa_oscs, 'Mapa das OSCs') : '');
      l('Certificações', (x.ce || []).length ? '<ul class="em-q">' + x.ce.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('') + '</ul>' + origem(K.mapa_oscs, 'Mapa das OSCs') : '');
      var im = x.im || [];
      if (x.r) l('Cadastros de impedidos', im.length ? '<ul class="em-q">' + im.map(function (i) { return '<li>' + selo(i[6] ? 'alerta' : 'cinza', i[0]) + ' ' + esc(i[4]) + (i[6] ? '' : ' (não impede contratar)') + ', ' + esc(i[3]) + (i[1] ? ', de ' + dt(i[1]) : '') + (i[2] ? ' a ' + dt(i[2]) : ', sem data de fim') + (i[5] ? '' : ' (outro estabelecimento do mesmo CNPJ raiz)') + '</li>'; }).join('') + '</ul>' + origem(K.impedimentos, 'ver o cadastro') : selo('verde', 'nada consta') + ' em CEIS, CNEP, CEPIM e TCU. ' + origem(K.impedimentos, 'ver o cadastro'));
      return '<div class="em-ent"><dl>' + ls.join('') + '</dl><p class="nota">' + origem(K.cadastro, 'Cadastro da Receita') + (x.lido ? ', lido em ' + dt(x.lido) : '') + '</p></div>';
    }
    function detalhe(x) {
      return ficha1(x) + '<h4 class="en-h">As emendas dela</h4><ul class="em-emp en-l">' + x.l.map(function (y) {
        return '<li><span class="em-e ' + ESF[y[1]][1] + '">' + ESF[y[1]][0] + '</span> <a href="emendas.html#' + encodeURIComponent(y[0]) + '"><b>' + esc(y[3] ? 'nº ' + y[3] : 'sem número') + '</b></a>' + (y[2] !== D.ano ? ' <span class="nota">' + (y[2] ? 'de ' + y[2] : 'ano não escrito') + '</span>' : '') + ' <span class="nota">' + PAPEL[y[8]] + '</span>' +
          '<dl class="em-dl"><div><dt>Objeto</dt><dd>' + (y[5] ? esc(y[5]) : nd('não publicado')) + '</dd></div><div><dt>Enviou</dt><dd>' + (y[4] ? '<b>' + esc(y[4]) + '</b>' + ((y[11] || []).length ? ', com ' + esc(y[11].join(', ')) : '') : nd('a fonte não diz')) + '</dd></div>' +
          '<div><dt>Empenho</dt><dd>' + ((y[9] || []).length ? y[9].slice(0, 6).map(dt).join(', ') + (y[9].length > 6 ? ' e mais ' + (y[9].length - 6) : '') : nd('data não localizada')) + '</dd></div>' +
          '<div><dt>Valor para ela</dt><dd class="mono">' + (y[10] ? nd('fora da soma: já está em outra emenda') : y[6] ? L.brl(y[6]) : nd('a fonte não separa')) + '</dd></div><div><dt>Pago ou recebido</dt><dd class="mono">' + (y[7] ? L.brl(y[7]) : nd('nenhum pagamento localizado')) + '</dd></div>' + ((y[12] || []).length ? '<div><dt>A conferir</dt><dd>' + y[12].map(function (a) { return selo('alerta', AV[a][0]); }).join(' ') + '</dd></div>' : '') + '</dl></li>';
      }).join('') + '</ul>';
    }

    // 3. O que falta e de onde vem.
    h += painel('fontes', 'De onde vem cada dado', '', '<ul class="em-als en-f">' + [
      ['Valor, objeto e parlamentar', 'Da aba Emendas: painel e lei da Prefeitura, sistema de emendas do Estado e Portal da Transparência da União.'],
      ['Presidente, contato e cadastro', 'Do CNPJ na Receita Federal' + (D.contato_lido ? ', base de ' + esc(D.contato_lido) : '') + '. É o que a entidade declarou; pode estar desatualizado.'],
    ].concat(D.espelho && D.espelho.processos_abertos ? [['Contato no espelho da emenda', 'Do espelho que está no processo de cada emenda municipal, no SEI da Prefeitura: ' + L.int(D.espelho.processos_abertos) + ' processos abertos em ' + dt(D.espelho.lida_em) + ', ' + L.int(D.espelho.processos_com_espelho) + ' com espelho. É o que a entidade declarou. E-mail que parece conta particular de uma pessoa e endereço que parece residencial ficam fora, salvo quando a Receita já os publica. ' + origem(K.espelho, 'SEI da Prefeitura')]] : []).concat(D.outras && D.outras.entidades ? [['Contato em outra fonte pública', 'De ' + L.int(D.outras.entidades) + ' entidades, buscado em ' + dt(D.outras.lida_em) + ' em sites oficiais, federações, listas do governo e guias; na escola estadual, é o e-mail da escola. A ficha traz a página de cada um, e o selo "a conferir" marca o que veio de guia ou não bateu por inteiro.']] : []).concat([
      ['Área e certificações', D.mapa_lido ? 'Do Mapa das Organizações da Sociedade Civil, do Ipea, base de ' + esc(D.mapa_lido) + '.' : 'Ainda não lidas.'],
      ['Sem publicação', 'As certidões, o plano de trabalho e a prestação de contas de cada entidade não estão publicados junto da emenda. O pedido está pronto em <a href="' + esc(link('sem_publicacao', null, 'pedidos')) + '">Dados sem Publicação</a>.']
    ]).map(function (x) { return '<li><b>' + x[0] + '</b><p class="sub">' + x[1] + '</p></li>'; }).join('') + '</ul>');

    depois.push(function () {
      var $ = function (id) { return document.getElementById(id); }, ids = ['en-busca', 'en-tipo', 'en-mun', 'en-esf', 'en-aut', 'en-area', 'en-sit', 'en-ord'], lim = PASSO, atual = [];
      function val(id) { return $(id) ? $(id).value : ''; }
      var TESTE = { pago: function (x) { return x.pg > 0; }, nao_pago: function (x) { return !x.pg; }, restrita: restrita, irregular: function (x) { return x.s && x.s !== 'ATIVA'; }, espelho: function (x) { return !!x.es; }, difere: function (x) { return !!(x.es && (x.es.df || []).length); }, outra: function (x) { return !!(x.of && (x.of.te || x.of.em)); }, sem_contato: function (x) { return !telsDe(x).length && !mailsDe(x).length; }, sem_resp: function (x) { return !(x.q || []).length && !(x.of && x.of.pr) && x.t !== 'pub'; }, alerta: function (x) { return x.l.some(function (y) { return y[2] === D.ano && (y[12] || []).length; }); } };
      function filtrar() {
        var t = chato(val('en-busca')).split(/\s+/).filter(Boolean), tp = val('en-tipo'), m = val('en-mun'), s = val('en-esf'), a = val('en-aut'), ar = val('en-area'), st = val('en-sit'), o = val('en-ord');
        atual = doAno.filter(function (x) {
          return (tp === 'todas' || (tp === 'terceiro' ? TERCEIRO.indexOf(x.t) >= 0 : x.t === tp)) && (!m || x._m === m) && (!s || x._e.indexOf(s) >= 0) && (!a || x.l.some(function (y) { return y[4] === a && y[2] === D.ano; })) && (!ar || (x.ar || []).indexOf(ar) >= 0) && (!st || TESTE[st](x)) && t.every(function (y) { return x._b.indexOf(y) >= 0; });
        }).sort(function (x, y) { return o === 'nome' ? alfa(nome(x), nome(y)) : (y[o] || 0) - (x[o] || 0) || (y.v || 0) - (x.v || 0); });
        lim = PASSO; desenha();
      }
      function desenha() {
        var v = 0, p = 0; atual.forEach(function (x) { v += x.v || 0; p += x.pg || 0; });
        $('en-cont').innerHTML = '<b>' + L.int(atual.length) + '</b> ' + (atual.length === 1 ? 'entidade' : 'entidades') + ', ' + L.brl(v) + ' destinados e ' + L.brl(p) + ' pagos ou recebidos em ' + D.ano + '.';
        $('en-res').innerHTML = atual.length ? atual.slice(0, lim).map(linha).join('') : vazio('Nenhuma entidade com esses filtros', 'Tire um filtro ou busque por outro nome.', false);
        $('en-mais').hidden = atual.length <= lim;
      }
      function abrir(d) { var c = d.querySelector('.em-d'); if (d.open && !c.innerHTML) c.innerHTML = detalhe(EN[+d.dataset.en]); }
      $('en-res').addEventListener('toggle', function (ev) { if (ev.target.dataset && ev.target.dataset.en !== undefined) abrir(ev.target); }, true);
      ids.slice(1).forEach(function (id) { if ($(id)) $(id).onchange = filtrar; });
      var espera; $('en-busca').oninput = function () { clearTimeout(espera); espera = setTimeout(filtrar, 160); };
      $('en-mais').onclick = function () { lim += PASSO; desenha(); };
      function limpar() { ids.forEach(function (id) { if ($(id)) $(id).value = id === 'en-tipo' ? 'terceiro' : id === 'en-ord' ? 'v' : ''; }); }
      $('en-limpa').onclick = function () { limpar(); filtrar(); };
      document.querySelectorAll('[data-en-tipo]').forEach(function (b) { b.onclick = function () { limpar(); $('en-tipo').value = b.dataset.enTipo; filtrar(); $('lista').scrollIntoView({ behavior: 'smooth', block: 'start' }); }; });
      function planilha(arq, cab, ls) {
        function q(x) { return '"' + String(x === undefined || x === null ? '' : x).replace(/"/g, '""') + '"'; }
        var u = URL.createObjectURL(new Blob(['\ufeff' + [cab].concat(ls).map(function (l) { return l.map(q).join(';'); }).join('\r\n')], { type: 'text/csv;charset=utf-8' })), a = document.createElement('a');
        a.href = u; a.download = arq; document.body.appendChild(a); a.click(); document.body.removeChild(a); setTimeout(function () { URL.revokeObjectURL(u); }, 2000);
      }
      function r(x) { return String(x || 0).replace('.', ','); }
      $('en-csv').onclick = function () {
        planilha('entidades_emendas_' + D.ano + '.csv', ['Entidade', 'Nome fantasia', 'CNPJ', 'Tipo', 'Cidade', 'Presidente ou responsável', 'Todos os dirigentes', 'Telefone', 'E-mail', 'Endereço', 'Telefone no espelho', 'E-mail no espelho', 'Processo do espelho', 'Data do espelho', 'Contato em outra fonte', 'Outra fonte', 'Situação na Receita', 'Aberta em', 'Natureza jurídica', 'Atividade principal', 'Área de atuação', 'Certificações', 'Sanções registradas', 'Emendas em ' + D.ano, 'Esferas', 'Destinado', 'Pago ou recebido', 'Parlamentares', 'Objetos'],
          atual.map(function (x) {
            var au = {}; x.l.forEach(function (y) { if (y[4] && y[2] === D.ano) au[y[4]] = 1; });
            return [nome(x), x.f, doc(x.c), TP[x.t], x._m, chefes(x).map(function (y) { return y[0]; }).join(', '), (x.q || []).map(function (y) { return y[0] + (y[1] ? ' (' + y[1] + ')' : ''); }).join(', '), x.ind ? '' : fones(x).map(fone).join(' / '), x.ind ? '' : x.em, x.ind ? '' : x.en, x.es ? (x.es.te || []).map(fone).join(' / ') : '', x.es ? (x.es.em || []).join(' / ') : '', x.es ? x.es.p : '', x.es ? dt(x.es.dt) : '', x.of ? (x.of.te || []).map(fone).concat(x.of.em || []).join(' / ') : '', x.of ? x.of.u || '' : '', x.s, dt(x.ab), x.na, x.cd, (x.ar || []).join('; '), (x.ce || []).join('; '), (x.im || []).map(function (i) { return i[0] + ': ' + i[4]; }).join('; '), x.no, x._e.map(function (s) { return ESF[s][0]; }).join(', '), r(x.v), r(x.pg), Object.keys(au).join(', '), objetosDe(x, 99).t.join(' | ')];
          }));
      };
      $('en-csv2').onclick = function () {
        var ls = []; atual.forEach(function (x) { x.l.forEach(function (y) { if (y[2] === D.ano) ls.push([nome(x), doc(x.c), x._m, chefes(x).map(function (z) { return z[0]; }).join(', '), ESF[y[1]][0], y[2], y[3], y[4], y[5], (y[9] || []).map(dt).join(', '), r(y[6]), r(y[7]), PAPEL[y[8]]]); }); });
        planilha('entidades_e_emendas_' + D.ano + '.csv', ['Entidade', 'CNPJ', 'Cidade', 'Presidente ou responsável', 'Esfera', 'Ano', 'Número da emenda', 'Parlamentar', 'Objeto', 'Datas de empenho', 'Valor para a entidade', 'Pago ou recebido', 'Como aparece'], ls);
      };
      if (U.get('q')) { $('en-busca').value = U.get('q'); $('en-tipo').value = 'todas'; }
      filtrar();
      var alvo = location.hash.slice(2), x = EN.filter(function (e) { return e.c === alvo; })[0];
      if (x) { atual = [x]; desenha(); var d = $('c' + x.c); d.open = true; abrir(d); d.scrollIntoView({ block: 'start' }); }
    });
    return h;
  };

  // --- Portais públicos (24/12/2026): as listas inteiras que o portal publica -------------------------
  T.portal = function () {
    var M = D.modulos || [], TL = D.telas || {}, AN = D.anos || [], PASSO = 50;
    function total(m) { return Object.keys(m.anos).reduce(function (s, a) { return s + m.anos[a].n; }, 0); }
    var regs = M.reduce(function (s, m) { return s + (m.resumo ? 0 : total(m)); }, 0);
    var docs = (D.documentos || []).reduce(function (s, d) { return s + d.itens.length; }, 0);
    var telas = Object.keys(TL).filter(function (k) { return k !== 'documentos'; });
    var h = painel('resumo', 'O que os portais publicam, inteiro e pesquisável', 'As listas do portal da transparência de Goiânia de ' + AN[0] + ' a ' + AN[AN.length - 1] + ', com todas as colunas da fonte. A despesa e a folha têm tela própria.',
      '<div class="grade gk">' + kpi('Registros trazidos', L.int(regs), 'em ' + M.filter(total).length + ' listas') + kpi('Documentos localizados', L.int(docs), 'com o endereço de cada um') +
      kpi('Listas lidas na tela', L.int(telas.length), 'só abrem no navegador') + kpi('Pontos a conferir', L.int((D.alertas || []).reduce(function (s, a) { return s + a.n; }, 0)), 'tirados das próprias listas') + '</div>',
      { eyebrow: 'Consulta' });

    // 1. As listas, com a contagem e a soma de cada ano.
    h += painel('listas', 'Cada lista, ano a ano', 'A contagem e a soma são do que está gravado aqui. Toque em abrir para ver e pesquisar as linhas.',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Lista</th>' + AN.map(function (a) { return '<th class="num">' + a + '</th>'; }).join('') + '<th>Leitura</th><th></th></tr></thead><tbody>' +
      M.map(function (m) {
        return '<tr><td data-r="Lista"><b>' + origem(m.f, m.n) + '</b>' + (m.obs ? '<br><span class="nota">' + esc(m.obs) + '</span>' : '') + (m.anos.outros ? '<br><span class="nota">Mais ' + L.int(m.anos.outros.n) + ' de outros anos ainda em vigor no período.</span>' : '') + '</td>' +
          AN.map(function (a) {
            var x = m.anos[a];
            return '<td class="num" data-r="' + a + '">' + (x ? L.int(x.n) + (x.v !== undefined ? '<br><span class="nota">' + L.brl(x.v) + '</span>' : '') : (m.vazios || []).indexOf(String(a)) >= 0 || (m.vazios || []).indexOf('tudo') >= 0 ? selo('roxo', 'lista vazia') : '<span class="nd">nenhum</span>') + '</td>';
          }).join('') +
          '<td data-r="Leitura">' + (m.lido ? dt(m.lido) : selo('cinza', 'ainda não lida')) + (m.falhas ? '<br>' + selo('vermelho', m.falhas.length + ' período(s) sem leitura') : '') + '</td><td>' +
          (m.arqs.length ? '<button type="button" class="bt" data-pt-abrir="' + m.id + '">Abrir</button>' : m.resumo ? '<span class="nota">só o resumo</span>' : '') + '</td></tr>';
      }).join('') + '</tbody></table></div>');

    // 2. As linhas de uma lista, tiradas do arquivo que o site publica ao lado.
    var com = M.filter(function (m) { return m.arqs.length; });
    h += painel('linhas', 'Pesquisar nas linhas', 'A lista escolhida é lida inteira no seu aparelho. Nada é enviado.',
      '<div class="filtros em-filtros"><label for="pt-mod" class="em-f"><span>Lista</span><select id="pt-mod">' + com.map(function (m) { return '<option value="' + m.id + '">' + esc(m.n) + '</option>'; }).join('') + '</select></label>' +
      '<label for="pt-ano" class="em-f"><span>Período</span><select id="pt-ano"></select></label>' +
      '<label for="pt-busca" class="em-f em-larga"><span>Buscar</span><input type="search" id="pt-busca" placeholder="Nome, CNPJ, número, objeto ou órgão"></label></div>' +
      '<p class="em-cont" id="pt-cont" aria-live="polite">Escolha a lista e toque em Carregar.</p><div id="pt-res"></div>' +
      '<p class="em-pe"><button type="button" class="bt" id="pt-carrega">Carregar</button> <button type="button" class="bt" id="pt-mais" hidden>Mostrar mais ' + PASSO + '</button> <button type="button" class="bt" id="pt-csv" hidden>Baixar esta seleção (planilha CSV)</button></p>', { lamina: false });

    // 3. O que o próprio portal diz e pede conferência.
    h += painel('alertas', 'Pontos a conferir', 'Saem das próprias listas publicadas. São indícios a conferir, não acusação.',
      (D.alertas || []).length ? '<ul class="em-als">' + D.alertas.map(function (a) {
        return '<li><b class="mono">' + L.int(a.n) + '</b><div>' + selo('alerta', a.t) + ' ' + origem(a.f, 'ver a fonte') + '<p class="sub">' + esc(a.d) + '</p>' +
          (a.l.length ? '<details><summary>Ver ' + (a.l.length > 1 ? 'as ' + a.l.length + ' linhas' : 'a linha') + '</summary><ul class="em-emp">' + a.l.map(function (l) { return '<li><b>' + esc(l[0]) + '</b><br><span class="nota">' + esc(l.slice(1).join(' · ')) + '</span></li>'; }).join('') + '</ul></details>' : '') + '</div></li>';
      }).join('') + '</ul>' : '<p>' + selo('ok', 'nada a conferir') + '</p>');

    // 4. O que foi lido na tela.
    function tabelaTela(t) {
      return '<div class="rola"><table class="t cartoes"><thead><tr>' + t.colunas.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>' + t.linhas.map(function (l) {
        return l.length === 1 ? '<tr><td colspan="' + t.colunas.length + '">' + selo('roxo', 'declaração') + ' ' + esc(l[0]) + '</td></tr>' : '<tr>' + l.map(function (c, i) { return '<td data-r="' + esc(t.colunas[i] || '') + '">' + esc(c) + '</td>'; }).join('') + '</tr>';
      }).join('') + '</tbody></table></div>';
    }
    var sal = TL.padrao_remuneratorio;
    function notaAtricon(a) {
      if (!a) return '';
      return '<details><summary><b>' + esc(a.titulo) + '</b> · ' + a.entidades.length + ' órgãos</summary><p class="nota">' + selo('azul', 'leitura de tela') + ' em ' + dt(a.lida_em_utc) + ' · ' + origem(a.fonte, 'ver a fonte') + '. A nota é de uma associação privada; não é prova sozinha.</p>' +
        a.entidades.map(function (e) {
          var ruins = e.criterios.filter(function (c) { return c.tem_item_nao_atendido; });
          return '<h4>' + esc(e.orgao) + ' · ' + esc(e.indice) + ', selo ' + esc(e.nivel) + '</h4>' +
            '<p class="nota">' + e.notas_por_ciclo.map(function (n) { return n.ciclo + ': ' + esc(n.nota_final) + ' (' + esc(n.nivel) + ')'; }).join(' · ') + '</p><ul class="em-emp">' +
            ruins.map(function (c) { return '<li>' + selo('alerta', 'critério ' + c.numero) + ' ' + esc(c.pergunta) + '<br><span class="nota">Não atende: ' + esc(Object.keys(c.itens).filter(function (k) { return c.itens[k] === 'não atende'; }).join(', ')) + ' · ' + esc(c.exigibilidade) + '</span></li>'; }).join('') + '</ul>' +
            (e.criterios.length > 20 ? '<details><summary>Os ' + e.criterios.length + ' critérios</summary><ul class="em-emp">' + e.criterios.map(function (c) { return '<li>' + esc(c.numero) + ' · ' + esc(c.pergunta) + ' <span class="nota">' + esc(Object.keys(c.itens).filter(function (k) { return c.itens[k] !== 'não se aplica'; }).map(function (k) { return k + ': ' + c.itens[k]; }).join(', ')) + '</span></li>'; }).join('') + '</ul></details>' : '');
        }).join('') + '</details>';
    }
    h += painel('tela', 'O que só abre no navegador', 'O endereço goiania.nucleogov.com.br, da Prefeitura, e o acessoainformacao.tcmgo.tc.br, do TCM-GO, recusam o robô. Estas listas foram copiadas da tela, conferidas linha a linha, e valem na data da leitura.',
      ['obras', 'obras_paralisadas', 'convenios_recebidos', 'renuncia_receita', 'tcmgo_contas_irregulares'].filter(function (k) { return TL[k]; }).map(function (k) {
        var t = TL[k];
        return '<details><summary><b>' + esc(t.titulo) + '</b> · ' + t.linhas.filter(function (l) { return l.length > 1; }).length + ' linhas</summary><p class="nota">' + selo('azul', 'leitura de tela') + ' em ' + dt(t.lida_em_utc) + ', página atualizada em ' + esc(t.atualizado_em_na_pagina || 'data não informada') + ' · ' + origem(t.fonte, 'ver a fonte') + '</p>' + (t.observacao ? '<p class="nota">' + esc(t.observacao) + '</p>' : '') + tabelaTela(t) + '</details>';
      }).join('') + notaAtricon(TL.atricon_pntp2026) +
      (sal ? '<details><summary><b>Tabelas de vencimento de cada carreira</b> · ' + sal.tabelas.length + ' tabelas</summary><p class="nota">' + selo('azul', 'leitura de tela') + ' em ' + dt(sal.lida_em_utc) + ' · ' + origem(sal.fonte, 'ver a fonte') + ' · <a href="' + esc(sal.documento) + '" target="_blank" rel="noopener">abrir o documento da Prefeitura</a>. Todas trazem os valores de setembro de 2025; a Prefeitura não publica as tabelas de antes e depois de cada revisão.</p>' +
        sal.tabelas.map(function (t) { return '<details><summary>' + esc(t.cargo_ou_carreira) + (t.lei ? ' · ' + esc(t.lei) : '') + (t.jornada ? ' · ' + esc(t.jornada) : '') + '</summary>' + tabelaTela(t) + '</details>'; }).join('') + '</details>' : ''));

    // 5. Os documentos.
    var dt2 = TL.documentos;
    h += painel('documentos', 'Os documentos publicados', 'O título e o endereço de cada documento do período, por grupo.',
      (D.documentos || []).map(function (d) {
        var g = {}; d.itens.forEach(function (x) { (g[x[0]] = g[x[0]] || []).push(x); });
        return '<details><summary><b>' + esc(d.n) + '</b> · ' + d.itens.length + ' documentos</summary><p class="nota">' + origem(d.f, 'ver a página') + '</p>' + (d.erro ? '<p>' + selo('vermelho') + ' ' + esc(d.erro) + '</p>' : '') +
          Object.keys(g).map(function (k) { return '<h4>' + esc(k) + '</h4><ul class="em-emp">' + g[k].map(function (x) { return '<li>' + x[1] + ' · <a href="' + esc(x[3]) + '" target="_blank" rel="noopener">' + esc(x[2] || 'documento') + '</a></li>'; }).join('') + '</ul>'; }).join('') +
          (d.avisos.length ? '<ul class="em-als">' + d.avisos.map(function (a) { return '<li><b></b><div>' + selo('roxo', 'não encontrado') + ' ' + esc(a) + '</div></li>'; }).join('') + '</ul>' : '') + '</details>';
      }).join('') +
      (dt2 ? '<details><summary><b>Conselhos, saúde, estagiários, terceirizados e contratações</b> · ' + dt2.paginas.length + ' páginas</summary><p class="nota">' + selo('azul', 'leitura de tela') + ' ' + origem(dt2.fonte, 'ver a fonte') + '. O portal abre o arquivo num quadro da própria página, sem mostrar o endereço dele.</p>' +
        dt2.paginas.map(function (p) {
          return '<details><summary>' + esc(p.titulo) + ' · ' + p.linhas.length + '</summary><p class="nota">Lida em ' + dt(p.lida_em_utc) + ' · <a href="' + esc(p.pagina) + '" target="_blank" rel="noopener">abrir a página</a></p><ul class="em-emp">' + p.linhas.map(function (l) { return '<li>' + esc(l.celulas.join(' · ')) + (l.url_documento ? ' <a href="' + esc(l.url_documento) + '" target="_blank" rel="noopener">abrir</a>' : '') + '</li>'; }).join('') + '</ul></details>';
        }).join('') + '</details>' : ''), { lamina: false });

    // 6. O que continua faltando.
    h += painel('faltas', 'O que continua faltando e por quê', 'A recusa é da fonte. Nenhuma foi contornada.',
      '<ul class="em-als">' + (D.faltas || []).map(function (x) { return '<li><b></b><div>' + selo('roxo', x.t) + '<p class="sub">' + esc(x.p) + '</p></div></li>'; }).join('') + '</ul>');

    depois.push(function () {
      var $ = function (id) { return document.getElementById(id); }, linhas = [], atual = [], lim = PASSO, cols = [], m = null, guarda = {};
      if (!$('pt-mod')) return;
      function rotulo(a) { var x = (a.match(/_(\d{4})\.jsonl/) || [])[1]; return x || 'Todo o período'; }
      function periodos() {
        m = com.filter(function (x) { return x.id === $('pt-mod').value; })[0]; if (!m) return;
        $('pt-ano').innerHTML = m.arqs.slice().reverse().map(function (a) { return '<option value="' + esc(a[0]) + '">' + rotulo(a[0]) + ' (' + L.int(a[1]) + ')</option>'; }).join('');
      }
      function abrir(arq) {
        if (guarda[arq]) return Promise.resolve(guarda[arq]);
        return fetch('portal/' + arq).then(function (r) {
          if (!r.ok) throw new Error('arquivo não encontrado');
          if (!window.DecompressionStream) throw new Error('este navegador não abre o arquivo comprimido; atualize o navegador');
          return new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).text();
        }).then(function (t) { return (guarda[arq] = t.split('\n').filter(Boolean).map(function (l) { return JSON.parse(l); })); });
      }
      function filtrar() {
        var t = chato($('pt-busca').value).split(/\s+/).filter(Boolean);
        atual = linhas.filter(function (x) { if (!t.length) return true; x._b = x._b || chato(cols.map(function (c) { return x[c]; }).join(' ')); return t.every(function (p) { return x._b.indexOf(p) >= 0; }); });
        lim = PASSO; desenha();
      }
      function desenha() {
        $('pt-cont').innerHTML = '<b>' + L.int(atual.length) + '</b> de ' + L.int(linhas.length) + ' linhas de ' + esc(m.n) + '.';
        $('pt-res').innerHTML = atual.length ? '<div class="rola"><table class="t cartoes"><thead><tr>' + cols.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>' + atual.slice(0, lim).map(function (x) {
          return '<tr>' + cols.map(function (c) { var v = x[c] || ''; return '<td data-r="' + esc(c) + '">' + (/^https?:\/\/\S+$/.test(v) ? '<a href="' + esc(v) + '" target="_blank" rel="noopener">abrir</a>' : esc(v)) + '</td>'; }).join('') + '</tr>';
        }).join('') + '</tbody></table></div>' : vazio('Nenhuma linha com essa busca', 'Tire uma palavra ou escolha outro período.', false);
        $('pt-mais').hidden = atual.length <= lim; $('pt-csv').hidden = !atual.length;
      }
      function carregar() {
        if (!m) return;
        var arq = $('pt-ano').value; $('pt-cont').textContent = 'Lendo a lista…';
        abrir(arq).then(function (ls) { linhas = ls; cols = m.cols.slice(); filtrar(); }, function (e) {
          linhas = []; $('pt-res').innerHTML = ''; $('pt-cont').textContent = 'Não foi possível ler a lista (' + (e && e.message || 'sem rede') + '). Ela abre no site publicado.';
        });
      }
      $('pt-mod').onchange = function () { periodos(); linhas = []; $('pt-res').innerHTML = ''; carregar(); };
      $('pt-ano').onchange = carregar; $('pt-carrega').onclick = carregar;
      var espera; $('pt-busca').oninput = function () { clearTimeout(espera); espera = setTimeout(function () { if (linhas.length) filtrar(); else carregar(); }, 200); };
      $('pt-mais').onclick = function () { lim += PASSO; desenha(); };
      $('pt-csv').onclick = function () {
        function q(x) { return '"' + String(x === undefined || x === null ? '' : x).replace(/"/g, '""') + '"'; }
        var u = URL.createObjectURL(new Blob(['\ufeff' + [cols.map(q).join(';')].concat(atual.map(function (x) { return cols.map(function (c) { return q(x[c]); }).join(';'); })).join('\r\n')], { type: 'text/csv;charset=utf-8' })), a = document.createElement('a');
        a.href = u; a.download = 'portal_' + $('pt-ano').value.replace('.jsonl.gz', '') + '.csv'; document.body.appendChild(a); a.click(); document.body.removeChild(a); setTimeout(function () { URL.revokeObjectURL(u); }, 2000);
      };
      document.querySelectorAll('[data-pt-abrir]').forEach(function (b) { b.onclick = function () { $('pt-mod').value = b.dataset.ptAbrir; periodos(); carregar(); $('linhas').scrollIntoView({ behavior: 'smooth', block: 'start' }); }; });
      periodos();
    });
    return h;
  };

  T.contas = function () {
    var ano = +S.c.slice(0, 4);
    // Escopo (decisão do usuário, 28/11/2026): nunca um exercício anterior a D.primeiro (2024).
    var desde = Math.max(ano - 1, D.primeiro || 0);
    var ent = D.entregas.filter(function (e) { return e.exercicio >= desde && e.exercicio <= ano && e.mes <= S.c; });
    var atrasadas = ent.filter(function (e) { return !e.no_prazo; });
    var h = painel('entregas', 'As entregas ao Tesouro', 'Cada demonstrativo de ' + (desde < ano ? desde + ' e ' : '') + ano + ' com o prazo e a data da entrega no SICONFI.',
      '<div class="grade gk" style="margin-bottom:12px">' + kpi('Entregas no período', L.int(ent.length)) + kpi('Fora do prazo', L.int(atrasadas.length), 'pelo extrato do SICONFI', atrasadas.length ? 'ruim' : 'bom') + '</div>' +
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Demonstrativo</th><th>Prazo</th><th>Entregue</th><th class="num">Atraso</th></tr></thead><tbody>' +
      ent.slice().reverse().map(function (e) {
        return '<tr><td data-r="Demonstrativo">' + esc(e.rotulo) + '</td><td data-r="Prazo">' + esc(L.data(e.prazo)) + '</td><td data-r="Entregue">' + esc(L.data(e.entregue)) + '</td><td class="num" data-r="Atraso">' +
          (e.no_prazo ? selo('ok', 'no prazo') : num(e.atraso, 'dias')) + '</td></tr>';
      }).join('') + '</tbody></table></div>', { eyebrow: 'Prestação de contas' });
    h += painel('anuais', 'As contas anuais', 'Prazos da ' + esc(D.norma) + '. A conferência é possível quando o banco tem os demonstrativos do exercício.',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Exercício</th><th>Entrega ao TCM</th><th>Parecer prévio até</th><th>Julgamento até</th><th>Conferência</th><th>Situação</th></tr></thead><tbody>' +
      D.anuais.filter(function (a) { return a.exercicio < ano; }).reverse().map(function (a) {
        return '<tr><td data-r="Exercício"><b>' + a.exercicio + '</b></td><td data-r="Entrega">' + esc(L.data(a.prazo_entrega)) + '</td><td data-r="Parecer">' + esc(L.data(a.parecer_ate)) + '</td><td data-r="Julgamento">' + esc(L.data(a.julgamento_ate)) +
          '</td><td data-r="Conferência">' + (a.conferencia === 'possível' ? selo('verde', 'possível') : selo('cinza', 'sem demonstrativos no banco')) + '</td><td data-r="Situação">' + selo('cinza', 'aguardando o TCM') + ' ' + origem(a.fonte, 'por quê') + '</td></tr>';
      }).join('') + '</tbody></table></div>');
    h += blocoFichas(D.fichas, 'As fichas de contas e prestações');
    return h;
  };

  // --- Indícios -----------------------------------------------------------------------------
  var FI = {
    familias: (U.get('fam') || '').split(',').filter(Boolean), gravidades: (U.get('g') || '').split(',').filter(Boolean),
    temas: (U.get('tema') || '').split(',').filter(Boolean), texto: U.get('q') || '', estacao: U.get('est') || '',
    etapas: (U.get('etapa') || '').split(',').filter(Boolean), condicoes: (U.get('cd') || '').split(',').filter(Boolean),
    de: U.get('de') || '', ate: U.get('ate') || '', hash: U.get('hash') || '', mostrar: 30
  };
  var TIPO_HASH = {
    achado: 'hash do achado', apoio: 'hash das provas do achado', prova: 'uma prova do achado',
    resposta: 'hash da resposta (sha256)', registro: 'hash do registro da coleta'
  };
  function resultadosHash(q) {
    if (!q) return '';
    var p = L.hexDe(q);
    if (p.length < 4) return '<p class="nota">Digite pelo menos 4 caracteres do hash (algarismos e as letras de a a f).</p>';
    var achados = L.buscarHash(p, D.fichas, D.hashes, 20);
    var tit = {}; C.paginas.forEach(function (pg) { tit[pg.id] = pg.titulo; });
    if (!achados.length) {
      return '<p class="sem-hash">' + icHash('sem') + 'Nenhum hash começando com <code class="hash">' + esc(p) + '</code> nas telas. ' +
        'Para procurar em todos os registros do banco: <code>python -m onisciente rastreio --hash ' + esc(p) + '</code>.</p>';
    }
    return '<p class="sub">' + achados.length + ' resultado(s) para <code class="hash">' + esc(p) + '</code>.</p><ul class="res-hash">' + achados.map(function (x) {
      var cab = icHash(x.v ? 'ok' : '') + '<code class="hash" title="' + esc(TIPO_HASH[x.t] + ': ' + x.h) + '"><mark>' + esc(x.h.slice(0, p.length)) + '</mark>' +
        esc(x.h.slice(p.length, Math.max(12, p.length))) + '</code><button type="button" class="copiar" data-copiar="' + esc(x.h) + '" aria-label="Copiar por inteiro: ' + esc(TIPO_HASH[x.t] || 'hash') + '">copiar</button> ' +
        '<span class="tipo">' + esc(TIPO_HASH[x.t] || x.t) + '</span>';
      if (x.ficha) {
        var u = new URLSearchParams(); u.set('c', S.c); u.set('s', ''); u.set('q', x.ficha); if (x.de) u.set('de', x.de); if (x.ate) u.set('ate', x.ate);
        return '<li>' + cab + '<br><a href="indicios.html?' + u.toString() + '#ficha-' + esc(x.ficha).replace(/[^A-Za-z0-9_-]/g, '_') + '">' +
          '<b>' + esc(x.ficha) + '</b> ' + esc(x.r) + '</a></li>';
      }
      return '<li>' + cab + (x.v ? ' <span class="confere">confere com o selo da rodada</span>' : '') + '<br>' + esc(x.r) +
        ' · <a href="' + link(x.p) + '">ver na tela ' + esc(tit[x.p] || x.p) + '</a>' +
        (x.u ? ' · <a href="' + esc(x.u) + '" target="_blank" rel="noopener">abrir o original</a>' : '') + '</li>';
    }).join('') + '</ul>';
  }
  function etapaPorId(id) { return (C.etapas || []).filter(function (e) { return e.id === id; })[0]; }
  // O cabeçalho da etapa escolhida: o que ela confere e as telas onde ela aparece em detalhe.
  function cabecalhoEtapa() {
    var e = etapaPorId(FI.etapas[0]); if (!e || FI.etapas.length > 1) return '';
    var i = (C.etapas || []).indexOf(e), telas = [];
    e.temas.forEach(function (t) { var pg = TEMAS[t] && TEMAS[t].pagina; if (pg && telas.indexOf(pg) < 0) telas.push(pg); });
    var tit = {}; C.paginas.forEach(function (p) { tit[p.id] = p.titulo; });
    return '<section class="painel etapa-cab" aria-label="Etapa escolhida">' + ic(e.id, 'etapa-ic') + '<div><p class="eyebrow">Etapa ' + (i + 1) + ' de ' + C.etapas.length + '</p><h2>' + esc(e.nome) + '</h2>' +
      '<p class="sub">' + esc(e.confere) + '. Em detalhe: ' + telas.map(function (pg) { return '<a href="' + link(pg) + '">' + esc(tit[pg] || pg) + '</a>'; }).join(' · ') +
      ' · <a href="' + link('indicios') + '">todas as etapas</a></p></div></section>';
  }
  T.indicios = function () {
    var fams = Object.keys(D.familias);
    var periodos = C.competencias.slice().reverse();
    var opt = function (sel) { return '<option value="">Competência do recorte</option>' + periodos.map(function (c) { return '<option value="' + c + '"' + (c === sel ? ' selected' : '') + '>' + esc(L.mes(c)) + '</option>'; }).join(''); };
    var rot = D.rotulos || {};
    var h = cabecalhoEtapa() + '<section class="painel" aria-label="Filtros dos indícios"><div class="filtros">' +
      '<fieldset><legend>Etapa</legend>' + (C.etapas || []).map(function (e) { return '<button type="button" class="chip" data-etapa="' + e.id + '" aria-pressed="' + (FI.etapas.indexOf(e.id) >= 0) + '">' + ic(e.id) + esc(e.nome) + '</button>'; }).join('') + '</fieldset>' +
      '<fieldset><legend>Condição</legend>' + [['alerta', 'Alerta'], ['sem_dado', 'Sem dado']].map(function (x) { return '<button type="button" class="chip" data-cond="' + x[0] + '" aria-pressed="' + (FI.condicoes.indexOf(x[0]) >= 0) + '">' + icCond(x[0]) + x[1] + '</button>'; }).join('') + '</fieldset>' +
      '<fieldset><legend>Família</legend>' + fams.map(function (f) { return '<button type="button" class="chip" data-fam="' + f + '" aria-pressed="' + (FI.familias.indexOf(f) >= 0) + '" title="' + esc(D.familias[f]) + '">' + esc(rot[f] || f) + '</button>'; }).join('') + '</fieldset>' +
      '<fieldset><legend>Gravidade</legend>' + ['critica', 'alta', 'media'].map(function (g2) { return '<button type="button" class="chip" data-grav="' + g2 + '" aria-pressed="' + (FI.gravidades.indexOf(g2) >= 0) + '">' + GRAV[g2] + '</button>'; }).join('') + '</fieldset>' +
      '<fieldset><legend>Tema</legend><select id="f-tema"><option value="">Todos os temas</option>' + Object.keys(TEMAS).map(function (t) { return '<option value="' + t + '"' + (FI.temas[0] === t ? ' selected' : '') + '>' + esc(TEMAS[t].titulo) + '</option>'; }).join('') + '</select></fieldset>' +
      '<fieldset><legend>Período</legend><select id="f-de" aria-label="De">' + opt(FI.de) + '</select><select id="f-ate" aria-label="Até">' + opt(FI.ate) + '</select></fieldset>' +
      '<fieldset><legend>Texto</legend><input type="search" id="f-texto" placeholder="Código, título ou norma" value="' + esc(FI.texto) + '"></fieldset>' +
      (FI.estacao ? '<fieldset><legend>Estação</legend><button type="button" class="chip" data-limpa-est aria-pressed="true">Estação ' + esc(FI.estacao) + ' ×</button></fieldset>' : '') +
      '</div></section>' +
      painel('busca-hash', 'Procurar por hash', 'Cole o hash, ou o começo dele (4 caracteres ou mais), de um achado, das provas de um achado, da resposta de uma fonte (sha256) ou do registro de uma coleta, como aparece no parecer, nas fichas e no balão de origem de cada número.',
        '<form class="busca-hash" role="search" onsubmit="return false"><label>' + icHash() + '<span class="sr">Hash</span><input type="search" id="f-hash" autocomplete="off" spellcheck="false" placeholder="ex.: 3fa2c1d0" value="' + esc(FI.hash) + '"></label></form>' +
        '<div id="res-hash" aria-live="polite">' + resultadosHash(FI.hash) + '</div>', { lamina: false }) +
      '<div id="lista-fichas"></div>';
    depois.push(function () {
      function sync() {
        var u = new URLSearchParams(); u.set('c', S.c); if (S.s) u.set('s', S.s);
        if (FI.familias.length) u.set('fam', FI.familias.join(',')); if (FI.gravidades.length) u.set('g', FI.gravidades.join(','));
        if (FI.temas.length) u.set('tema', FI.temas.join(',')); if (FI.texto) u.set('q', FI.texto); if (FI.estacao) u.set('est', FI.estacao);
        if (FI.etapas.length) u.set('etapa', FI.etapas.join(',')); if (FI.condicoes.length) u.set('cd', FI.condicoes.join(','));
        if (FI.de) u.set('de', FI.de); if (FI.ate) u.set('ate', FI.ate); if (FI.hash) u.set('hash', FI.hash);
        history.replaceState(null, '', '?' + u.toString());
      }
      function lista() {
        var f = L.filtrar(D.fichas, { c: S.c, s: S.s, de: FI.de || (FI.ate ? '0000-00' : ''), ate: FI.ate || (FI.de ? S.c : ''), familias: FI.familias, gravidades: FI.gravidades, temas: FI.temas, etapas: FI.etapas, condicoes: FI.condicoes, texto: FI.texto, estacao: FI.estacao, estacoesDaFamilia: D.estacoes_da_familia });
        var ord = { critica: 0, alta: 1, media: 2 }, ordT = Object.keys(TEMAS);
        // Com etapa, secretaria ou tema escolhidos a lista sai inteira, agrupada por tema: a ficha fica a um clique.
        var inteira = !!(FI.etapas.length || FI.temas.length || S.s);
        f.sort(function (a, b) {
          return (inteira ? ordT.indexOf(a.tema) - ordT.indexOf(b.tema) : 0) || (ord[a.gravidade] - ord[b.gravidade]) || (L.periodoDa(b)[1] > L.periodoDa(a)[1] ? 1 : -1);
        });
        var corpo = '', tAnt = null, vis = inteira ? f : f.slice(0, FI.mostrar);
        vis.forEach(function (fi) {
          if (inteira && fi.tema !== tAnt) {
            corpo += (tAnt === null ? '' : '</div>') + '<h3 class="grupo-lista">' + esc(TEMAS[fi.tema] ? TEMAS[fi.tema].titulo : fi.tema) + '</h3><div class="fichas">';
            tAnt = fi.tema;
          }
          corpo += ficha(fi);
        });
        corpo = inteira ? corpo + (vis.length ? '</div>' : '') : '<div class="fichas">' + corpo + '</div>';
        var periodo = FI.de || FI.ate ? 'de ' + L.mes(FI.de || C.competencias[0]) + ' a ' + L.mes(FI.ate || S.c) : 'em ' + L.mes(S.c);
        document.getElementById('lista-fichas').innerHTML = '<p class="sub" aria-live="polite" style="margin-bottom:10px"><b>' + f.length + '</b> ficha(s) ' + esc(periodo) + (S.s ? ', ' + esc(nomeSec(S.s)) : '') + '.</p>' +
          (f.length ? corpo + (!inteira && f.length > FI.mostrar ? '<p style="margin-top:12px"><button type="button" class="bt" id="mais">Mostrar mais ' + Math.min(30, f.length - FI.mostrar) + '</button></p>' : '')
            : vazio('Nenhuma ficha com estes filtros', 'Tire um filtro ou mude o período.'));
        var m = document.getElementById('mais'); if (m) m.onclick = function () { FI.mostrar += 30; lista(); };
        marcarLaminas();
      }
      document.querySelectorAll('[data-fam]').forEach(function (b) { b.onclick = function () { tog(FI.familias, b.dataset.fam); b.setAttribute('aria-pressed', FI.familias.indexOf(b.dataset.fam) >= 0); FI.mostrar = 30; sync(); lista(); }; });
      document.querySelectorAll('[data-etapa]').forEach(function (b) { b.onclick = function () { tog(FI.etapas, b.dataset.etapa); FI.mostrar = 30; sync(); desenhar(); }; });
      document.querySelectorAll('[data-cond]').forEach(function (b) { b.onclick = function () { tog(FI.condicoes, b.dataset.cond); b.setAttribute('aria-pressed', FI.condicoes.indexOf(b.dataset.cond) >= 0); FI.mostrar = 30; sync(); lista(); }; });
      document.querySelectorAll('[data-grav]').forEach(function (b) { b.onclick = function () { tog(FI.gravidades, b.dataset.grav); b.setAttribute('aria-pressed', FI.gravidades.indexOf(b.dataset.grav) >= 0); FI.mostrar = 30; sync(); lista(); }; });
      document.getElementById('f-tema').onchange = function () { FI.temas = this.value ? [this.value] : []; sync(); lista(); };
      document.getElementById('f-de').onchange = function () { FI.de = this.value; sync(); lista(); };
      document.getElementById('f-ate').onchange = function () { FI.ate = this.value; sync(); lista(); };
      document.getElementById('f-texto').oninput = function () { FI.texto = this.value; sync(); lista(); };
      document.getElementById('f-hash').oninput = function () { FI.hash = this.value.trim(); sync(); document.getElementById('res-hash').innerHTML = resultadosHash(FI.hash); };
      var le = document.querySelector('[data-limpa-est]'); if (le) le.onclick = function () { FI.estacao = ''; sync(); desenhar(); };
      lista();
    });
    return h;
  };
  function tog(lista, v) { var i = lista.indexOf(v); if (i >= 0) lista.splice(i, 1); else lista.push(v); }

  var AUD = { cumpre: ['verde', 'atendido'], falha: ['roxo', 'não atendido'], sem_dado: ['cinza', 'não verificável'] };
  function seloAud(x) { var a = AUD[x] || AUD.sem_dado; return selo(a[0], a[1]); }
  var NOME_LEITURA = { oficial: 'Leitura oficial', restritiva: 'Leitura restritiva' };
  var NOME_MODO = { comprovada: 'comprovada', teto: 'no teto' };
  function telaSelo(sl) {
    var dec = sl.declarado || {}, h = '';
    var decVal = esc(dec.nivel || '') + (dec.nota ? ' · ' + num(dec.nota, 'int') : (dec.nota_texto ? ' · ' + esc(dec.nota_texto) : ''));
    var leit = sl.leituras || [];
    var oficial = leit.filter(function (x) { return x.leitura === 'oficial' && x.modo === 'comprovada'; })[0];
    h += painel('selo', 'O selo declarado e o selo refeito', esc(sl.programa || '') + '. O Onisciente refaz a avaliação critério por critério, como auditor independente, em duas leituras: a oficial (a da cartilha) e a restritiva (a que exige a prova completa). Cada uma aparece comprovada (só o que as provas lidas mostram) e no teto (o máximo possível com o que falta provar).',
      '<div class="grade g2">' + kpi('Declarado', decVal, 'ciclo ' + esc(dec.ciclo || '') + (dec.nota ? '' : ', sem a nota exata publicada') + ' ' + origem(dec.fonte, 'ver a notícia')) +
      (oficial ? kpi('Refeito pelo Onisciente', esc(oficial.nivel || '') + ' · ' + num(oficial.indice, 'pct'), 'leitura oficial, só com as provas lidas', oficial.selo ? 'bom' : 'critico')
        : kpi('Refeito pelo Onisciente', esc((sl.auditado || {}).nivel || 'sem cálculo') + ((sl.auditado || {}).nota ? ' · ' + num(sl.auditado.nota, 'int') : ''), 'com as provas abaixo',
          sl.auditado && sl.auditado.nota && dec.nota && sl.auditado.nota.v < dec.nota.v ? 'critico' : 'bom')) + '</div>' +
      (sl.veredito && sl.veredito.frase ? '<p class="destaque" style="margin:12px 0">' + esc(sl.veredito.frase) + '</p>' : '') +
      (leit.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>Leitura</th><th>Modo</th><th class="num">Índice</th><th>Nível</th><th>Essenciais em falta</th></tr></thead><tbody>' +
        leit.map(function (x) {
          return '<tr><td data-r="Leitura"><b>' + esc(NOME_LEITURA[x.leitura] || x.leitura) + '</b></td><td data-r="Modo">' + esc(NOME_MODO[x.modo] || x.modo) + '</td><td class="num" data-r="Índice">' + num(x.indice, 'pct') +
            '</td><td data-r="Nível">' + selo(x.selo ? 'ok' : 'indicio', x.nivel || '') + '</td><td data-r="Essenciais em falta">' + (x.essenciais_em_falta.length ? esc(x.essenciais_em_falta.join(', ')) : 'nenhum') + '</td></tr>';
        }).join('') + '</tbody></table></div>' : '') +
      (dec.ciclo_seguinte ? '<p class="nota">' + esc(dec.ciclo_seguinte) + '</p>' : '') +
      (sl.radar && !sl.radar.lido && sl.radar.motivo ? '<p class="nota">' + selo('cinza', 'Radar não lido') + ' ' + esc(sl.radar.motivo) + '.</p>' : ''), { eyebrow: 'Prestação de contas' });
    (sl.orgaos || []).forEach(function (o) {
      if (S.s && o.cnpj && o.cnpj !== S.s) return;
      h += painel('selo-' + esc(o.sigla.toLowerCase()), o.orgao, esc(o.nivel) + '. ' + esc(o.texto),
        '<div class="rola"><table class="t cartoes"><thead><tr><th>Obrigação</th><th>Situação</th><th class="num">Dinheiro em jogo</th><th>O que se viu</th></tr></thead><tbody>' +
        o.obrigacoes.map(function (x) {
          return '<tr><td data-r="Obrigação"><b>' + esc(x.id) + '</b> ' + esc(x.texto) + '<br><span class="nota">' + esc(x.base) + (x.pntp ? '; PNTP ' + esc(x.pntp) : '') + '</span></td><td data-r="Situação">' +
            (x.alerta ? selo('roxo', x.estado || 'em falta') : selo('ok', x.estado || 'cumprida')) + '</td><td class="num" data-r="Em jogo">' + (x.valor ? num(x.valor) : '') +
            '</td><td data-r="O que se viu">' + x.provas.slice(0, 3).map(function (pv) { return '<span class="nota">' + esc(pv) + '</span>'; }).join('<br>') + '</td></tr>';
        }).join('') + '</tbody></table></div>', { eyebrow: 'Fundo e Conselho' });
    });
    var crit = sl.criterios || [];
    var cont = { cumpre: 0, falha: 0, sem_dado: 0 };
    crit.forEach(function (c) { cont[c.auditado] = (cont[c.auditado] || 0) + 1; });
    h += painel('criterios', 'Critério por critério', crit.length + ' critérios. Na leitura oficial: ' + cont.cumpre + ' atendido(s), ' + cont.falha + ' não atendido(s), ' + cont.sem_dado + ' não verificável(is). Não verificável é prova que o sistema ainda não leu (cinza), nunca culpa do Município.',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Critério</th><th>Peso</th><th>Oficial</th><th>Restritiva</th><th>Prova</th></tr></thead><tbody>' +
      crit.map(function (c) {
        return '<tr><td data-r="Critério"><b>' + esc(c.id) + '</b> ' + esc(c.criterio) + (c.nota ? '<br><span class="nota">' + esc(c.nota) + '</span>' : '') + '</td><td data-r="Peso">' + esc(c.peso || '') + '</td><td data-r="Oficial">' + seloAud(c.auditado) +
          '</td><td data-r="Restritiva">' + seloAud(c.auditado_restritiva || c.auditado) + '</td><td data-r="Prova">' + origem(c.fonte, 'abrir') + '</td></tr>';
      }).join('') + '</tbody></table></div>');
    if ((sl.pendencias || []).length) h += painel('pendencias', 'O que ainda falta na própria auditoria', '', sl.pendencias.map(function (pd) { return '<p class="nota">' + esc(pd) + '</p>'; }).join(''), { lamina: false });
    return h;
  }

  // --- Transparência ------------------------------------------------------------------------
  T.transparencia = function () {
    var h = '';
    var cs = coleta('selo_transparencia');
    if (D.selo) h += telaSelo(D.selo);
    else if (cs) h += painel('selo', 'O selo de transparência, auditado', '', naoFeita(cs, 'auditoria do selo de transparência', 'Quando a auditoria do selo for gerada, esta seção mostra o selo declarado ao lado do selo refeito, critério por critério.'), { eyebrow: 'Prestação de contas' });
    else {
      h += painel('selo', 'O selo de transparência, auditado', '', vazio('Aguardando a coleta do selo de transparência',
        'O Município apresenta um selo de transparência. Quando a frente do selo entregar a metodologia replicada e as provas de cada critério, esta seção mostra o selo declarado ao lado do selo refeito pelo Onisciente, critério por critério, e a nota de cada secretaria. Enquanto isso, o que a lei manda publicar e não está publicado aparece logo abaixo.'), { eyebrow: 'Prestação de contas' });
    }
    var aus = D.ausencias.filter(function (a) { return a.cs.indexOf(S.c) >= 0 && (!S.s || a.secretarias.indexOf(S.s) >= 0); });
    var mun = D.municipio.filter(function (a) { return a.mes <= S.c; });
    h += painel('ausencias', 'O que a lei manda publicar e não está publicado', (aus.length + mun.length) + ' ausência(s) no recorte. Cada uma impede uma conferência e vira item de ofício.',
      (aus.length || mun.length ? '<div class="rola"><table class="t cartoes"><thead><tr><th>O que falta</th><th>Onde deveria estar</th><th>Conferência impedida</th><th>Fundamento</th></tr></thead><tbody>' +
        aus.map(function (a) {
          return '<tr><td data-r="O que falta">' + selo('roxo') + ' <b>' + esc(a.o_que_falta) + '</b>' + (a.periodo ? '<br><span class="nota">' + esc(a.periodo) + '</span>' : '') + '</td><td data-r="Onde">' + esc(a.onde_deveria_estar) + '</td><td data-r="Conferência">' + esc(a.conferencia_impedida) + '</td><td data-r="Fundamento">' + esc(a.fundamento) + '</td></tr>';
        }).join('') + mun.map(function (a) {
          return '<tr><td data-r="O que falta">' + selo('roxo') + ' <b>' + esc(a.o_que_falta) + '</b><br><span class="nota">prazo ' + esc(L.data(a.prazo)) + '</span></td><td data-r="Onde">' + esc(a.onde) + '</td><td data-r="Conferência">' + origem(a.fonte, 'ver') + '</td><td data-r="Fundamento">' + esc(a.fundamento) + '</td></tr>';
        }).join('') + '</tbody></table></div>' : '<p>' + selo('ok', 'nada faltando') + ' Nenhuma ausência registrada neste recorte.</p>'));
    var ofs = D.oficios[S.c] || [];
    h += painel('oficios', 'Os ofícios prontos', 'Pedido de acesso à informação pronto para protocolo, um por órgão, com os itens que faltam.',
      ofs.length ? ofs.map(function (o, i) {
        return '<h3 style="font-size:16px;margin:10px 0 6px">' + esc(o.destinatario) + ' · ' + o.itens + ' item(ns) <button type="button" class="bt" data-copiar="of-' + i + '">Copiar o texto</button></h3><pre class="oficio" id="of-' + i + '">' + esc(o.texto) + '</pre>';
      }).join('') : '<p class="sub">Nenhum ofício gerado para ' + esc(L.mes(S.c)) + '.</p>');
    h += painel('escada', 'Se não responderem', 'A escada contra a não resposta, degrau por degrau.',
      '<div class="escada">' + D.escada.map(function (d) {
        return '<div class="degrau"><p class="eyebrow">Degrau ' + d.n + '</p><h3>' + esc(d.nome) + '</h3><p>' + esc(d.fundamento) + '</p><p>' + (d.decidir ? 'Resposta em ' + d.decidir + ' dias. ' : '') + (d.agir ? 'Recurso em ' + d.agir + ' dias. ' : '') + esc(d.obs || '') + '</p></div>';
      }).join('') + '</div>');
    var falhas = D.falhas.filter(function (x) { return !x.mes || x.mes.slice(0, 4) === S.c.slice(0, 4); });
    h += painel('falhas', 'O que o próprio sistema não conseguiu ler', 'Falha do Onisciente, nunca imputada ao Município: ' + falhas.length + ' leitura(s) falharam no ano. Cada uma é refeita na próxima coleta.',
      falhas.length ? '<details><summary>Ver as leituras que falharam</summary><div class="rola"><table class="t"><thead><tr><th>Fonte</th><th>O que</th><th>Erro</th></tr></thead><tbody>' + falhas.slice(0, 100).map(function (x) {
        return '<tr><td>' + selo('vermelho') + ' ' + esc(x.motor) + '</td><td>' + esc(x.alvo) + ' ' + esc(x.mes) + '</td><td class="nota">' + esc(x.erro) + '</td></tr>';
      }).join('') + '</tbody></table></div></details>' : '<p>' + selo('ok', 'sem falhas') + ' Todas as leituras do ano deram certo.</p>', { lamina: false });
    h += blocoFichas(D.fichas, 'As fichas de transparência, leis e sistema');
    depois.push(function () {
      document.querySelectorAll('[data-copiar]').forEach(function (b) {
        b.onclick = function () {
          var t = document.getElementById(b.dataset.copiar).textContent;
          (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () { b.textContent = 'Copiado'; }, function () { b.textContent = 'Selecione e copie'; });
        };
      });
    });
    return h;
  };

  // --- Dados sem publicação ------------------------------------------------------------------
  // Pedido da titular de 06/12/2026: os pedidos de acesso à informação ficam aqui, prontos e não enviados.
  // Cada lacuna do sistema diz o dado exato a pedir, e os ofícios saem agrupados por órgão.
  var TIPO_PEDIDO = { registro: 'lacuna conhecida', panorama: 'conferência do mês', prazo: 'prazo vencido', norma: 'norma não localizada' };
  T.sem_publicacao = function () {
    var ps = D.pedidos || [], ofs = D.oficios || [];
    var orgaos = [];
    ps.forEach(function (p) { if (orgaos.indexOf(p.orgao) < 0) orgaos.push(p.orgao); });
    orgaos.sort();
    var h = painel('resumo', 'Os dados que faltam publicar e o pedido de cada um',
      ps.length + ' dado(s) a pedir, em ' + ofs.length + ' ofício(s), um por órgão. ' + esc(D.aviso),
      '<p class="nota">' + selo('roxo') + ' Cada linha é uma lacuna do sistema: o dado exato a pedir, a conferência que ele destrava, onde a lei manda publicar e o fundamento. A lista se refaz a cada geração do painel: entra o que as conferências apuram como não publicado e sai o que passa a ser publicado.</p>',
      { eyebrow: 'Acesso à informação' });
    var filtros = '<div class="filtros" style="margin-bottom:10px"><label class="sr" for="busca-semp">Buscar</label><input type="search" id="busca-semp" placeholder="Buscar dado, órgão ou fundamento"> ' +
      '<label class="sr" for="sel-orgao-semp">Órgão</label><select id="sel-orgao-semp"><option value="">Todos os órgãos</option>' +
      orgaos.map(function (o) { return '<option value="' + esc(o) + '">' + esc(o) + '</option>'; }).join('') + '</select></div>';
    h += painel('pedidos', 'O dado exato a pedir, lacuna por lacuna', 'Agrupado pelo órgão que guarda o dado.',
      ps.length ? filtros + orgaos.map(function (o) {
        var doOrgao = ps.filter(function (p) { return p.orgao === o; });
        return '<div data-orgao="' + esc(o) + '"><h3 style="margin:14px 0 6px;font-size:16px">' + esc(o) + ' · ' + doOrgao.length + ' dado(s)</h3><div class="rola"><table class="t cartoes"><thead><tr><th>Dado a pedir</th><th>Conferência que destrava</th><th>Onde deveria estar</th><th>Fundamento</th></tr></thead><tbody>' +
          doOrgao.map(function (p) {
            var meta = [TIPO_PEDIDO[p.tipo] || p.tipo, p.periodo, p.requisitos && p.requisitos.length ? 'requisito(s) ' + p.requisitos.join(', ') : ''].filter(Boolean).join(' · ');
            return '<tr data-busca-semp="' + esc((p.o_que_falta + ' ' + p.orgao + ' ' + p.fundamento + ' ' + p.conferencia_impedida).toLowerCase()) + '"><td data-r="Dado a pedir">' + selo('roxo') + ' <b>' + esc(p.o_que_falta) + '</b><br><span class="nota">' + esc(meta) + ' · ' + origem(p.fonte, 'ver a fonte') + '</span>' +
              (p.origem ? '<br><span class="sub">' + esc(p.origem) + '</span>' : '') + '</td><td data-r="Conferência">' + esc(p.conferencia_impedida) + '</td><td data-r="Onde">' + esc(p.onde) + '</td><td data-r="Fundamento">' + esc(p.fundamento) + '</td></tr>';
          }).join('') + '</tbody></table></div></div>';
      }).join('') : '<p>' + selo('ok', 'nada faltando') + ' Nenhum dado sem publicação registrado.</p>');
    h += painel('oficios-semp', 'Os ofícios prontos, um por órgão', 'O texto completo para conferir, assinar e protocolar. Nada é enviado por aqui.',
      ofs.length ? ofs.map(function (o, i) {
        return '<details' + (i ? '' : ' open') + '><summary><b>' + esc(o.destinatario) + '</b> · ' + o.itens + ' item(ns)</summary><p><button type="button" class="bt" data-copiar="ofsp-' + i + '">Copiar o texto</button></p><pre class="oficio" id="ofsp-' + i + '">' + esc(o.texto) + '</pre></details>';
      }).join('') : '<p class="sub">Nenhum ofício a gerar.</p>');
    h += painel('escada-semp', 'Se não responderem', 'A escada contra a não resposta, degrau por degrau.',
      '<div class="escada">' + (D.escada || []).map(function (d) {
        return '<div class="degrau"><p class="eyebrow">Degrau ' + d.n + '</p><h3>' + esc(d.nome) + '</h3><p>' + esc(d.fundamento) + '</p><p>' + (d.decidir ? 'Resposta em ' + d.decidir + ' dias. ' : '') + (d.agir ? 'Recurso em ' + d.agir + ' dias. ' : '') + esc(d.obs || '') + '</p></div>';
      }).join('') + '</div>', { lamina: false });
    depois.push(function () {
      var b = document.getElementById('busca-semp'), so = document.getElementById('sel-orgao-semp');
      function filtrar() {
        var t = b ? b.value.toLowerCase() : '', o = so ? so.value : '';
        document.querySelectorAll('[data-orgao]').forEach(function (g) {
          var mostra = !o || g.dataset.orgao === o, algum = false;
          g.querySelectorAll('[data-busca-semp]').forEach(function (tr) { var v = mostra && (!t || tr.dataset.buscaSemp.indexOf(t) >= 0); tr.hidden = !v; if (v) algum = true; });
          g.hidden = !algum;
        });
      }
      if (b) b.oninput = filtrar;
      if (so) so.onchange = filtrar;
      document.querySelectorAll('[data-copiar]').forEach(function (bt) {
        bt.onclick = function () {
          var t = document.getElementById(bt.dataset.copiar).textContent;
          (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () { bt.textContent = 'Copiado'; }, function () { bt.textContent = 'Selecione e copie'; });
        };
      });
    });
    return h;
  };

  // --- Previsto e realizado-----------------------------------------------------------------
  T.tempo = function () {
    var fun = funcaoDoRecorte();
    var anos = D.anos;
    var h = '';
    var x = anos.map(function (a) { return String(a.ano); });
    var proj = {}; (fun ? (D.projecao_funcao[fun] || []) : D.projecao).forEach(function (p) { proj[p.ano] = p; });
    var serieDot = anos.map(function (a) { return fun ? (a.funcoes && a.funcoes[fun] ? a.funcoes[fun].dotacao : null) : a.dotacao || null; });
    var serieReal = anos.map(function (a) { return fun ? (a.funcoes && a.funcoes[fun] ? a.funcoes[fun].liquidado : null) : a.pago || null; });
    var serieProj = anos.map(function (a) { return proj[a.ano] && proj[a.ano].projetado && proj[a.ano].projetado.v !== null ? proj[a.ano].projetado : null; });
    h += painel('linha', 'Previsto e realizado, de ' + D.primeiro + ' a ' + D.ultimo_ppa, (fun ? 'Função ' + esc(nomeFuncao(fun)) + ': dotação atualizada e liquidado' : 'Município: dotação atualizada e despesa paga') +
      ' por exercício, pelo RREO; os anos futuros e o ano corrente trazem a projeção pela ' + esc(D.regua) + '.',
      grafico({
        titulo: 'Previsto e realizado', x: x, agora: x.indexOf(S.c.slice(0, 4)),
        series: [{ nome: 'Previsto (dotação atualizada)', cl: 'b1', cor: 'var(--royal)', vals: serieDot },
        { nome: fun ? 'Realizado (liquidado)' : 'Realizado (pago)', cl: 'b2', cor: 'var(--gold)', vals: serieReal },
        { nome: 'Projetado', cl: 'b3', cor: 'var(--vinc)', vals: serieProj }]
      }) + (D.falta ? '<p style="margin-top:10px">' + selo('alerta', 'projeção limitada') + ' ' + esc(D.falta) + '</p>' : ''), { eyebrow: 'Orçamento' });
    h += painel('anos', 'Ano a ano', 'Os exercícios sem RREO no banco aparecem como lacuna da coleta, em cinza.',
      '<div class="rola"><table class="t cartoes"><thead><tr><th>Ano</th><th>Situação</th><th class="num">Receita prevista</th><th class="num">Receita realizada</th><th class="num">Dotação</th><th class="num">Empenhado</th><th class="num">Pago</th></tr></thead><tbody>' +
      anos.map(function (a) {
        var sit = { fechado: selo('verde', 'fechado'), parcial: selo('azul', 'até o ' + a.bimestre + 'º bimestre'), sem_dado: selo('cinza', 'fora do banco'), futuro: selo('cinza', 'futuro') }[a.tipo];
        return '<tr' + (String(a.ano) === S.c.slice(0, 4) ? ' class="marcada"' : '') + '><td data-r="Ano"><b>' + a.ano + '</b></td><td data-r="Situação">' + sit + ' ' + origem(a.fonte, 'origem') + '</td>' +
          ['receita_prevista', 'receita_realizada', 'dotacao', 'empenhado', 'pago'].map(function (k) { return '<td class="num" data-r="' + k.replace('_', ' ') + '">' + (a[k] ? num(a[k]) : '') + '</td>'; }).join('') + '</tr>';
      }).join('') + '</tbody></table></div>');
    h += blocoFichas(D.fichas, 'As fichas do orçamento e da receita', 'Previsão, dotação e o ritmo da arrecadação.');
    return h;
  };

  // ===========================================================================================
  // Moldura: recorte, régua, caminho, apresentação
  // ===========================================================================================
  function montarSeletores() {
    var sa = document.getElementById('sel-alvo'), sp = document.getElementById('sel-periodo'), ss = document.getElementById('sel-secretaria');
    sa.innerHTML = (C.alvos.length ? C.alvos : [C.alvo]).map(function (a) { return '<option value="' + esc(a.id) + '">' + esc(a.nome) + '</option>'; }).join('');
    sa.onchange = function () { var a = C.alvos.filter(function (x) { return x.id === sa.value; })[0]; if (a && a.url) location.href = a.url; };
    sp.innerHTML = C.competencias.slice().reverse().map(function (c) {
      return '<option value="' + c + '"' + (c === S.c ? ' selected' : '') + '>' + esc(L.mes(c)) + (C.pareceres.indexOf(c) >= 0 ? ' · parecer' : '') + '</option>';
    }).join('');
    var pasta = C.secretarias.filter(function (s) { return s.pasta; }), outras = C.secretarias.filter(function (s) { return !s.pasta; });
    function op(s) { return '<option value="' + s.id + '"' + (s.id === S.s ? ' selected' : '') + '>' + esc(s.nome) + '</option>'; }
    ss.innerHTML = '<option value="">Município inteiro</option>' + (pasta.length ? '<optgroup label="Pasta fiscalizada">' + pasta.map(op).join('') + '</optgroup>' : '') +
      '<optgroup label="Demais órgãos">' + outras.map(op).join('') + '</optgroup>';
    sp.onchange = function () { mudar({ c: sp.value }); };
    ss.onchange = function () { mudar({ s: ss.value }); };
    var br = document.getElementById('bt-recorte'), rec = document.getElementById('recorte');
    if (window.matchMedia('(max-width: 760px)').matches) {
      br.hidden = false;
      br.onclick = function () { var ab = rec.dataset.aberto !== 'true'; rec.dataset.aberto = ab; br.setAttribute('aria-expanded', ab); };
    }
  }
  function mudar(novo) {
    if (novo.c !== undefined) S.c = novo.c;
    if (novo.s !== undefined) S.s = novo.s;
    gravarStorage('onisciente.recorte', JSON.stringify(S));
    var u = new URLSearchParams(location.search); u.set('c', S.c); if (S.s) u.set('s', S.s); else u.delete('s');
    history.replaceState(null, '', '?' + u.toString() + location.hash);
    document.getElementById('sel-periodo').value = S.c; document.getElementById('sel-secretaria').value = S.s;
    desenhar();
  }
  // As normas não têm contagem; os grupos e a JUCEG têm a fixa de 2024 a 2026 (C.fixas).
  // 03/12/2026: as Desconformidades contam todas as fichas do recorte; Secretarias e Normas não têm contagem
  // própria (o zero com a bolinha verde dava a entender "tudo conforme").
  // 06/12/2026: os Dados sem Publicação têm a contagem própria de pedidos (C.fixas), não a das fichas.
  // 25/12/2026: as Entidades que receberam também não têm fichas; o alerta de cada uma está na emenda.
  var SEM_CONTA = ['leis', 'secretarias', 'sem_publicacao', 'entidades'];
  function seta() {
    var bt = document.getElementById('ao-topo'), pedido = false;
    if (!bt) return;
    function ver() {
      pedido = false;
      var raiz = document.documentElement;
      var mostra = L.mostrarTopo(window.scrollY || raiz.scrollTop, raiz.scrollHeight, window.innerHeight);
      if (bt.dataset.visivel !== String(mostra)) bt.dataset.visivel = mostra;
    }
    function pedir() { if (!pedido) { pedido = true; requestAnimationFrame(ver); } }
    window.addEventListener('scroll', pedir, { passive: true });
    window.addEventListener('resize', pedir);
    bt.addEventListener('click', function () {
      var calmo = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollTo({ top: 0, behavior: calmo ? 'auto' : 'smooth' });
    });
    ver();
  }
  function atualizarMoldura() {
    var cont = L.contar(IND, S.c, S.s), porTela = {};
    C.paginas.forEach(function (p) { porTela[p.id] = L.contarTela(cont, TEMAS, p.id, C.fixas); });
    document.querySelectorAll('[data-cont]').forEach(function (el) {
      var r = porTela[el.dataset.cont] || { n: 0, critica: 0, semdado: 0 };
      if (r.rotulo) el.title = r.n + ' ' + r.rotulo;
      el.innerHTML = r.n ? '<i' + (r.critica ? ' class="c"' : (r.semdado >= r.n ? ' class="s"' : '')) + ' aria-hidden="true"></i>' + r.n +
        '<span class="sr"> ' + (r.semdado >= r.n ? 'a confirmar' : 'indício(s)') + '</span>' : (SEM_CONTA.indexOf(el.dataset.cont) >= 0 ? '' : '<i class="z" aria-hidden="true"></i>0');
    });
    // As abas do topo (desenho novo, decisão L-02 de 22/12/2026): o total de cada aba soma as telas dela; o
    // Início e as Desconformidades contam todas as fichas do recorte.
    // As seis etapas contam pelos temas da etapa (L.contarEtapas), como a Constelação: uma tela de detalhe pode
    // trazer temas de outra etapa (a Execução mostra a liquidação e o pagamento). Revisão do PR 27.
    var etapas = {}, porEtapa = L.contarEtapas(IND, S.c, S.s, C.etapas || [], null);
    document.querySelectorAll('[data-telas]').forEach(function (a) {
      var x = porEtapa[a.dataset.aba];
      if (x) { etapas[a.dataset.aba] = L.estadoEtapa([{ n: x.n, critica: x.critica, semdado: x.sem_dado }]); return; }
      var telas = (a.dataset.aba === 'inicio' || a.dataset.aba === 'desconf') ? ['indicios'] : a.dataset.telas.split(' ').filter(Boolean);
      etapas[a.dataset.aba] = L.estadoEtapa(telas.map(function (t) { return porTela[t] || { n: 0, critica: 0, semdado: 0 }; }));
    });
    var NOME_ESTADO = { critica: 'com indício crítico', alerta: 'com alerta', ok: 'conforme', semdado: 'a confirmar' };
    document.querySelectorAll('[data-total]').forEach(function (el) {
      var t = etapas[el.dataset.total]; if (!t) return;
      if (['secretarias', 'normas'].indexOf(el.dataset.total) >= 0) { el.innerHTML = ''; return; }
      el.className = 'cnt ' + t.estado;
      el.innerHTML = L.int(t.n) + '<span class="sr"> ' + NOME_ESTADO[t.estado] + '</span>';
      el.title = t.n + ' no recorte; ' + NOME_ESTADO[t.estado] + (t.critica ? ' (' + t.critica + ' crítico(s))' : '');
    });
    document.querySelectorAll('a[data-pagina]').forEach(function (a) { a.href = link(a.dataset.pagina); });
    // As abas levam à Constelação com o mesmo recorte (o mês fecha o período dela); a dos Dados sem Publicação é tela.
    document.querySelectorAll('a[data-aba]').forEach(function (a) {
      var direta = { sempub: 'sem_publicacao', emendas: 'emendas', portal: 'portal' }[a.dataset.aba];
      a.href = direta ? link(direta) : 'index.html' + qs() + '#' + a.dataset.aba;
    });
    var resumo = L.mes(S.c) + ' · ' + (S.s ? nomeSec(S.s) : 'Município inteiro');
    document.getElementById('onde').textContent = 'Recorte: ' + resumo + '. ' + C.alvo.nome + '.';
    document.getElementById('resumo-recorte').textContent = resumo;
    document.getElementById('gerado').textContent = 'Gerado em ' + L.data(C.gerado_em) + ' a partir do banco histórico, versão ' + C.versao + '.';
    var i = ORDEM.indexOf(PID), ant = ORDEM[i - 1], prox = ORDEM[i + 1];
    var tit = {}; C.paginas.forEach(function (p) { tit[p.id] = p.titulo; });
    document.getElementById('caminho').innerHTML = (ant ? '<a href="' + link(ant) + '"><small>Tela anterior</small><b>' + esc(tit[ant]) + '</b></a>' : '<span></span>') +
      (prox ? '<a class="prox" href="' + link(prox) + '"><small>Seguindo o dinheiro</small><b>' + esc(tit[prox]) + '</b></a>'
        : '<a class="prox" href="' + link('index') + '"><small>Seguindo o dinheiro</small><b>De volta às etapas</b></a>');
  }
  function desenhar() {
    depois = [];
    var tela = document.getElementById('tela');
    try { tela.innerHTML = faixa() + (T[PID] || function () { return ''; })(); }
    catch (e) { tela.innerHTML = vazio('Esta tela não pôde ser desenhada', 'Erro: ' + e.message, false); if (window.console) console.error(e); }
    depois.forEach(function (f) { f(); });
    atualizarMoldura();
    marcarLaminas();
  }

  // --- modo apresentação --------------------------------------------------------------------
  var lam = [], li = 0, apresentando = false;
  function marcarLaminas() { lam = Array.prototype.slice.call(document.querySelectorAll('#tela .lamina')); if (apresentando) irPara(Math.min(li, lam.length - 1)); }
  function irPara(i) {
    if (!lam.length) return;
    lam.forEach(function (l) { l.classList.remove('agora'); });
    li = Math.max(0, Math.min(i, lam.length - 1));
    lam[li].classList.add('agora');
    document.getElementById('palco-cont').textContent = (li + 1) + ' de ' + lam.length;
    var tit = C.paginas.filter(function (p) { return p.id === PID; })[0];
    document.getElementById('palco-tela').textContent = tit.titulo + ' · ' + L.mes(S.c) + (S.s ? ' · ' + nomeSec(S.s) : '') + '. Passe o mouse nos números para ver a origem.';
    if (PID === 'origem' && lam[li].id === 'sankey') desenharSankey();
  }
  function apresentar(liga, inicio) {
    apresentando = liga; document.body.classList.toggle('apresentando', liga);
    document.getElementById('bt-apresentar').setAttribute('aria-pressed', liga);
    if (liga) { marcarLaminas(); irPara(inicio === -1 ? lam.length - 1 : (inicio || 0)); if (document.documentElement.requestFullscreen && !document.fullscreenElement) document.documentElement.requestFullscreen().catch(function () { }); }
    else { lam.forEach(function (l) { l.classList.remove('agora'); }); if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen().catch(function () { }); }
    var u = new URLSearchParams(location.search); if (liga) u.set('apresentar', '1'); else { u.delete('apresentar'); u.delete('l'); } history.replaceState(null, '', '?' + u.toString());
  }
  function passo(d) {
    if (li + d >= lam.length) { var i = ORDEM.indexOf(PID); if (ORDEM[i + 1]) location.href = link(ORDEM[i + 1], { apresentar: 1, l: 0 }); return; }
    if (li + d < 0) { var j = ORDEM.indexOf(PID); if (j > 0) location.href = link(ORDEM[j - 1], { apresentar: 1, l: -1 }); return; }
    irPara(li + d);
  }
  document.addEventListener('keydown', function (e) {
    if (e.target.closest && e.target.closest('input,select,textarea')) return;
    if (apresentando) {
      if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') { e.preventDefault(); passo(1); }
      else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); passo(-1); }
      else if (e.key === 'Escape') apresentar(false);
    } else if ((e.key === 'p' || e.key === 'P') && !e.ctrlKey && !e.metaKey && !e.altKey) apresentar(true);
  });
  document.addEventListener('fullscreenchange', function () { if (!document.fullscreenElement && apresentando) apresentar(false); });

  // --- partida ------------------------------------------------------------------------------
  montarSeletores();
  document.getElementById('bt-apresentar').onclick = function () { apresentar(!apresentando); };
  document.getElementById('palco-sair').onclick = function () { apresentar(false); };
  document.getElementById('bt-tema').onclick = function () {
    var r = document.documentElement, escuro = r.dataset.theme ? r.dataset.theme === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
    r.dataset.theme = escuro ? 'light' : 'dark'; gravarStorage('onisciente.tema', r.dataset.theme);
  };
  var topo = document.querySelector('.topo');
  function altura() { document.documentElement.style.setProperty('--alto-topo', topo.offsetHeight + 'px'); }
  altura(); window.addEventListener('resize', altura);
  seta();
  desenhar();
  if (U.get('apresentar') === '1') apresentar(true, +(U.get('l') || 0));
  if (location.hash) { var alvo = document.getElementById(location.hash.slice(1)); if (alvo) setTimeout(function () { alvo.scrollIntoView(); if (alvo.tagName === 'DETAILS') alvo.open = true; }, 30); }
})();
