/* Onisciente · Constelação + Mosaico integrados. D3 v7. Dados do banco, montados pela geração das telas
   (onisciente/telas/constelacao.py). Modelo de layout da titular de 21/12/2026. */
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const tip=$('#tip');
function showTip(e,h){tip.innerHTML=h;tip.style.display='block';const x=Math.min(e.clientX+16,innerWidth-tip.offsetWidth-8),y=Math.min(e.clientY+16,innerHeight-tip.offsetHeight-8);tip.style.left=x+'px';tip.style.top=y+'px'}
function hideTip(){tip.style.display='none'}
const R=v=>{const a=Math.abs(v),s=v<0?'−':'';if(a>=1e9)return s+'R$ '+(a/1e9).toFixed(2).replace('.',',')+' bi';if(a>=1e6)return s+'R$ '+(a/1e6).toFixed(1).replace('.',',')+' mi';if(a>=1e3)return s+'R$ '+Math.round(a/1e3).toLocaleString('pt-BR')+' mil';return s+'R$ '+Math.round(a)};
const N=v=>Math.round(v).toLocaleString('pt-BR');
// O texto das fontes (empresa, objeto, ficha, norma) entra no HTML sempre escapado (revisão de 21/12/2026).
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const P=v=>isFinite(v)?(v*100).toFixed(1).replace('.',',')+'%':'sem dado';
const MES=['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'];
const LAST=D.meses.length-1;
const ml=i=>{const[y,m]=D.meses[i].split('-');return MES[+m-1]+'/'+y.slice(2)};
// Os pisos e tetos são os da competência mais recente apurada; o rótulo diz qual (revisão de 21/12/2026).
const PISOS_EM=D.pisos_ref?(([y,m])=>MES[+m-1]+'/'+y.slice(2))(D.pisos_ref.split('-')):'';
const LOW=new Set(['de','da','do','das','dos','e','em','a','o','no','na']);
const tt=s=>s.toLowerCase().split(/\s+/).map((w,i)=>i&&LOW.has(w)?w:w.charAt(0).toUpperCase()+w.slice(1)).join(' ');
const curto=s=>tt(s).replace(/^Secretaria Municipal (de |da |do |dos )?/,'').replace(/^Fundo Municipal (de |da |do |dos )?/,'Fundo de ').replace(/ de Goiania$/,'').replace(/^Goiania Camara Municipal.*/,'Câmara Municipal');
const norm=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
const cut=(t,n)=>t.length>n?t.slice(0,n-1)+'…':t;

/* ---------- vocabulário fixo ---------- */
const ETN=['Origem do dinheiro','Orçamento','Contratação','Liquidação','Pagamento','Prestação de contas'];
const ETC=['#0E9FB5','#6366F1','#E2580F','#8B3FD9','#D6336C','#B57C05'];
const GN=['crítica','alta','média'],GC=['#E01B0E','#E07B00','#C99A06'],SDC='#9B5CF0';
const TEMA={vinculo:'Vinculado fora da finalidade',cosip:'COSIP',fnas:'FNAS',pisos:'Pisos e tetos',orcamento:'Orçamento',licitacao:'Licitação e modalidade',empresas:'Contratos e empresas',precos:'Preços',notas:'Notas fiscais',execucao:'Execução',pessoal:'Pessoal',contas:'Contas',selo:'Selo de transparência',oficios:'Ofícios'};
const TEMA_ET={vinculo:0,cosip:0,fnas:0,pisos:1,orcamento:1,licitacao:2,empresas:2,precos:2,notas:3,execucao:4,pessoal:4,contas:5,selo:5,oficios:5};
// As modalidades vêm com os dados (a ordem e as cores do modelo; a que o PNCP publicar fora delas entra no fim).
const MODS=D.mods,MODC=D.modc;
const CATN=['Livre','Vinculada','Sem catálogo'],CATC=['#F5B82E','#0E9FB5','#8B98B8'];
const ESF={municipal:['Municipal','#E2580F'],estadual:['Estadual','#3B82F6'],federal:['Federal','#22C55E']};
const FUNC='#7EA4FF',HUB='#F5B82E';
const FN=c=>D.funcoes[c]||('Função '+c);

/* ---------- índices das fichas ---------- */
const F=D.fichas.map((f,i)=>({i,et:f[0],cd:f[1],gr:f[2],tema:f[3],secs:f[4],ms:f[5],tit:f[6],fam:f[7],cn:f[8],fo:f[9],txt:f[10],cod:f[11]}));
const idx=(key)=>{const m=new Map();F.forEach(f=>{[].concat(key(f)).forEach(k=>{if(k==null)return;let a=m.get(k);if(!a)m.set(k,a=[]);a.push(f.i)})});return m};
const fSec=idx(f=>f.secs),fCn=idx(f=>f.cn),fTema=idx(f=>f.tema),fFo=idx(f=>f.fo),fEt=idx(f=>f.et),fFam=idx(f=>f.fam);
const secFun=D.secs.map(s=>s[1]);
const FKW={'10':/sa[uú]de|sus\b|siops/i,'12':/ensino|fundeb|educa/i,'08':/assist[eê]ncia|igd|fnas|suas/i,'15':/ilumina|cosip/i};
const fFun=new Map();Object.keys(D.funcoes).forEach(c=>{const s=new Set();D.secs.forEach((x,i)=>{if(x[1]===c)(fSec.get(i)||[]).forEach(k=>s.add(k))});if(FKW[c])F.forEach(f=>{if((f.tema==='pisos'||f.tema==='orcamento'||f.tema==='vinculo'||f.tema==='cosip'||f.tema==='fnas')&&FKW[c].test(f.tit))s.add(f.i)});fFun.set(c,[...s])});
const raizG=new Map();D.grupos.forEach((g,i)=>g.m.forEach(m=>raizG.set(m[0],i)));
const orgSec=i=>D.omap[i];
const orgNome=i=>curto(D.orgs[i]);
const secNome=i=>i<0?'Município inteiro':curto(D.secs[i][0]);

/* ---------- estado global ---------- */
const S={aba:(ABA_INICIAL=>['inicio','origem','orcamento','contratacao','liquidacao','pagamento','prestacao','cruzamento','desconf','secretarias','normas'].includes(ABA_INICIAL)?ABA_INICIAL:'inicio')(decodeURIComponent(location.hash.slice(1))),a:0,b:LAST,temas:new Set(),grav:new Set([0,1,2]),cond:new Set([0,1]),sel:null,medida:'dinheiro',pilha:[],lim:60};
// O mês que vem de uma tela de detalhe (?c=AAAA-MM) fecha o período, e a secretaria (?s=) volta com os links
// de detalhe: ir de uma tela a outra pelas abas não troca o recorte (revisão do PR 27).
const Q=new URLSearchParams(location.search),QS=Q.get('s')||'';if(D.meses.indexOf(Q.get('c'))>=0)S.b=D.meses.indexOf(Q.get('c'));
const filtroAtivo=()=>S.temas.size>0||S.grav.size<3||S.cond.size<2;
function passa(i){const f=F[i];if(S.temas.size&&!S.temas.has(f.tema))return false;if(!S.grav.has(f.gr))return false;if(!S.cond.has(f.cd))return false;if(f.ms.length&&!f.ms.some(m=>m>=S.a&&m<=S.b))return false;return true}
const conta=fi=>{if(!fi)return{n:0,g:-1};let n=0,g=9,sd=0;for(const i of fi)if(passa(i)){n++;if(F[i].cd)sd++;else g=Math.min(g,F[i].gr)}return{n,g:g===9?(sd?3:-1):g}};
const corG=g=>g===3?SDC:GC[g]||'#888';
const uniq=(...ls)=>[...new Set(ls.flat().filter(x=>x!=null))];

/* ---------- agregados do período ---------- */
function soma(){const a=S.a,b=S.b;const inP=i=>i>=a&&i<=b;
 const rec=new Map(),cat=[0,0,0],emp=new Map(),fv=new Map(),X=new Map(),orgs=new Map(),emps=new Map();
 for(const[k,rows]of Object.entries(D.rec)){if(!inP(+k))continue;rows.forEach(([e,c,v])=>{const r=rec.get(e)||[0,0,0];r[c]+=v;rec.set(e,r);cat[c]+=v})}
 for(const[k,rows]of Object.entries(D.emp)){if(!inP(+k))continue;rows.forEach(([c,fn,v])=>{const r=emp.get(fn)||[0,0,0];r[c]+=v;emp.set(fn,r)})}
 for(const[k,rows]of Object.entries(D.fv)){if(!inP(+k))continue;rows.forEach(([cd,nm,c,r,e])=>{const x=fv.get(cd)||{cd,nm,c,r:0,e:0};x.r+=r;x.e+=e;fv.set(cd,x)})}
 for(const[fn,mm]of Object.entries(D.X)){const t=[0,0,0];for(const[k,v]of Object.entries(mm))if(inP(+k)){t[0]+=v[0];t[1]+=v[1];t[2]+=v[2]}if(t[0]||t[1]||t[2])X.set(fn,t)}
 // A chave da empresa é o documento publicado ou, sem documento, o nome (c[8]; revisão de 21/12/2026).
 for(const c of D.cont){if(!inP(c[0]))continue;
  let o=orgs.get(c[1]);if(!o){o={oi:c[1],v:0,q:0,mods:Array(MODS.length).fill(0),emps:new Map(),ct:[]};orgs.set(c[1],o)}
  let e=emps.get(c[8]);if(!e){e={cnpj:c[8],doc:c[3],nome:tt(c[2]),v:0,q:0,mods:Array(MODS.length).fill(0),orgs:new Map(),ct:[]};emps.set(c[8],e)}
  o.v+=c[4];o.q++;o.mods[c[6]]+=c[4];o.ct.push(c);o.emps.set(c[8],(o.emps.get(c[8])||0)+c[4]);e.v+=c[4];e.q++;e.mods[c[6]]+=c[4];e.orgs.set(c[1],(e.orgs.get(c[1])||0)+c[4]);e.ct.push(c)}
 return{rec,cat,emp,fv,X,orgs,emps}}
let A=soma();

/* ---------- fábrica de pontos (os mesmos em todas as abas) ---------- */
const NO={
 esp:(e)=>{const r=A.rec.get(e)||[0,0,0];const[nm,esf]=D.esp[e];return{id:'esp'+e,tipo:'esp',nome:nm,v:d3.sum(r),r3:r,cor:(ESF[esf]||['','#999'])[1],fi:[],sub:'Receita · '+(ESF[esf]||[esf])[0],
  mos:()=>({kpis:[['Arrecadado',R(d3.sum(r))],['Livre',R(r[0])],['Vinculada',R(r[1])],['Sem catálogo',R(r[2])]],raiz:{nome:nm,children:r.map((v,c)=>({nome:CATN[c],v,cor:CATC[c],no:()=>NO.cat(c)})).filter(x=>x.v>0)}})}},
 cat:(c)=>{const fi=c===1?uniq(fTema.get('vinculo')||[],fTema.get('cosip')||[],fTema.get('fnas')||[]):[];[...A.fv.values()].filter(x=>x.c===c).forEach(x=>(fFo.get(x.cd)||[]).forEach(i=>fi.push(i)));
  const emp=d3.sum([...A.emp.values()],r=>r[c]);
  return{id:'cat'+c,tipo:'cat',nome:'Recurso '+CATN[c].toLowerCase(),v:A.cat[c],cor:CATC[c],fi:uniq(fi),sub:'Natureza do recurso',
  mos:()=>({kpis:[['Recebido',R(A.cat[c])],['Empenhado',R(emp)],['Fontes',N([...A.fv.values()].filter(x=>x.c===c).length)]],
   raiz:{nome:CATN[c],children:[{nome:'Recebido por fonte',children:[...A.fv.values()].filter(x=>x.c===c&&x.r>0).map(x=>({nome:x.cd+' '+x.nm,v:x.r,cor:x.e>x.r*1.02?'#E2580F':CATC[c],fi:fFo.get(x.cd),no:()=>NO.fonte(x.cd)}))},
    {nome:'Empenhado por função',children:[...A.emp].filter(([fn,r])=>r[c]>0).map(([fn,r])=>({nome:FN(fn),v:r[c],cor:FUNC,fi:fFun.get(fn),no:()=>NO.fun(fn)}))}]}})}},
 fonte:(cd)=>{const x=A.fv.get(cd)||{nm:'',c:2,r:0,e:0};const exc=x.e>x.r*1.02&&x.e-x.r>1e5;
  return{id:'fo'+cd,tipo:'fonte',nome:'Fonte '+cd+' · '+x.nm,v:Math.max(x.r,x.e),cor:CATC[x.c],fi:fFo.get(cd)||[],sub:'Fonte de recurso · '+CATN[x.c].toLowerCase(),exc,
  mos:()=>({kpis:[['Recebido',R(x.r)],['Empenhado',R(x.e)],['Diferença',R(x.e-x.r),exc]],aviso:exc?`Empenhou ${R(x.e-x.r)} a mais do que a fonte recebeu no período.`:'',
   raiz:{nome:x.nm,children:[{nome:'Recebido',v:x.r,cor:CATC[x.c]},{nome:exc?'Empenhado além do recebido':'Empenhado',v:exc?x.e-x.r:x.e,cor:exc?'#E01B0E':'#7EA4FF'}].filter(d=>d.v>0)}})}},
 fun:(fn)=>{const e=A.emp.get(fn)||[0,0,0],x=A.X.get(fn)||[d3.sum(e),0,0];const secs=D.secs.map((s,i)=>[s,i]).filter(([s])=>s[1]===fn);
  const orgsF=[...A.orgs.values()].filter(o=>secFun[orgSec(o.oi)]===fn);
  return{id:'fn'+fn,tipo:'fun',nome:FN(fn),v:x[0]||d3.sum(e),exe:x,cor:FUNC,fi:fFun.get(fn)||[],sub:'Função de governo',
  mos:()=>({kpis:[['Empenhado',R(x[0])],['Liquidado',R(x[1])],['Pago',R(x[2])],['A liquidar',R(Math.max(0,x[0]-x[1])),x[0]-x[1]>x[0]*.25]],
   raiz:{nome:FN(fn),children:[{nome:'Execução',children:[{nome:'Pago',v:x[2],cor:'#15803D'},{nome:'Liquidado e não pago',v:Math.max(0,x[1]-x[2]),cor:'#F5B82E'},{nome:'Empenhado e não liquidado',v:Math.max(0,x[0]-x[1]),cor:'#E2580F'}].filter(d=>d.v>0)},
    ...(orgsF.length?[{nome:'Contratado pelas secretarias desta função',children:orgsF.map(o=>({nome:orgNome(o.oi),v:o.v,cor:'#0E1C52',fi:fSec.get(orgSec(o.oi)),no:()=>NO.org(o.oi)}))}]:[])]}})}},
 org:(oi)=>{const o=A.orgs.get(oi)||{v:0,q:0,mods:Array(MODS.length).fill(0),emps:new Map(),ct:[]};const s=orgSec(oi);
  return{id:'o'+oi,tipo:'org',nome:orgNome(oi),v:o.v,cor:HUB,hub:1,fi:fSec.get(s)||[],sub:'Secretaria · '+(secFun[s]?FN(secFun[s]):''),o,
  // Pedido da titular de 21/12/2026: ao selecionar um órgão, o mosaico mostra todos os contratos dele por volume financeiro.
  mos:()=>{const sd=(o.mods[0]+o.mods[1])/(o.v||1);const ct=o.ct.slice().sort((x,y)=>y[4]-x[4]);
   return{kpis:[['Contratado',R(o.v)],['Contratos',N(o.q)],['Empresas',N(o.emps.size)],['Sem disputa',P(sd),sd>.5]],contratos:ct,
    corNota:'cor do bloco: modalidade',
    raiz:{nome:orgNome(oi),children:ct.map(c=>({nome:tt(c[2])+' · '+c[5],v:c[4],cor:MODC[c[6]],fi:fCn.get(c[3]),no:()=>NO.emp(c[8]),borda:!!c[3]&&raizG.has(String(c[3]).slice(0,8)),nota:MODS[c[6]]+' · '+ml(c[0])}))}}}}},
 emp:(cn)=>{const e=A.emps.get(cn)||{nome:cn,v:0,q:0,mods:Array(MODS.length).fill(0),orgs:new Map(),ct:[]};const g=raizG.get(cn.slice(0,8));const mem=g!=null?D.grupos[g].m.find(m=>m[0]===cn.slice(0,8)):null;
  return{id:'e'+cn,tipo:'emp',nome:e.nome,v:e.v,cor:MODC[d3.maxIndex(e.mods)],fi:fCn.get(cn)||[],g,cn,e,sub:(cn.startsWith('nome:')?'documento não publicado':cn.length===14?'CNPJ '+cn:'documento '+cn)+(g!=null?' · grupo econômico':''),
  mos:()=>({kpis:[['Contratado',R(e.v)],['Contratos',N(e.q)],...(mem&&mem[3]?[['Capital social',R(mem[3])],['Capital ÷ contrato',P(mem[3]/(e.v||1)),mem[3]/(e.v||1)<.1]]:[]),...(mem?[['Aberta em',mem[2].split('-').reverse().join('/')]]:[])],
   aviso:g!=null?`Faz parte de um grupo de ${D.grupos[g].m.length} empresas ligadas por ${[...new Set(D.grupos[g].l.map(l=>({pessoa:'mesma pessoa no quadro',socio_pj:'sócio pessoa jurídica',endereco:'mesmo endereço',telefone:'mesmo telefone',email:'mesmo correio eletrônico'})[l[0]]||l[0]))].join(', ')}.`:'',
   raiz:{nome:e.nome,children:[...e.orgs].map(([oi,v])=>({nome:orgNome(oi),no:()=>NO.org(oi),children:e.ct.filter(c=>c[1]===oi).map(c=>({nome:ml(c[0])+' · '+c[5],v:c[4],cor:MODC[c[6]]}))}))}})}},
 grupo:(gi)=>{const g=D.grupos[gi];const fi=uniq(...g.m.map(m=>m[6].flatMap(c=>fCn.get(c)||[])));
  return{id:'g'+gi,tipo:'grupo',nome:tt(g.nome),v:g.vol,cor:d3.schemeTableau10[gi%10],fi,sub:'Grupo econômico de '+g.m.length+' empresas · valores de todo o período coletado',
  mos:()=>({kpis:[['Volume',R(g.vol)],['Pago',R(g.pago)],['Empresas',N(g.m.length)]],aviso:'O volume e o pago do grupo somam todo o período coletado (2024 a 2026) e não mudam com o período escolhido na linha do tempo.',raiz:{nome:g.nome,children:[{nome:'Empresas do grupo (contratado)',children:g.m.map(m=>({nome:tt(m[1]),v:m[4]||m[5]||1,cor:d3.schemeTableau10[gi%10],fi:m[6].flatMap(c=>fCn.get(c)||[]),no:()=>{const c=m[6].find(c=>A.emps.has(c));return c?NO.emp(c):null}}))},{nome:'Quem pagou',children:g.pag.map(p=>({nome:curto(p[0]),v:p[1],cor:'#0E1C52'}))}]}})}},
 tema:(t)=>({id:'t'+t,tipo:'tema',nome:TEMA[t]||t,v:(fTema.get(t)||[]).length,cor:ETC[TEMA_ET[t]],fi:fTema.get(t)||[],sub:'Tipo de alerta · '+ETN[TEMA_ET[t]],alertas:1}),
 etapa:(e)=>({id:'et'+e,tipo:'etapa',nome:ETN[e],v:(fEt.get(e)||[]).length,cor:ETC[e],fi:fEt.get(e)||[],sub:'Etapa '+(e+1)+' do gasto',alertas:1}),
 sec:(s)=>({id:'s'+s,tipo:'sec',nome:secNome(s),v:(fSec.get(s)||[]).length,cor:HUB,hub:1,fi:fSec.get(s)||[],sub:'Secretaria',alertas:1}),
 piso:(k)=>{const p=D.pisos[k];const ok=p[4]==='cumpre';return{id:'p'+k,tipo:'piso',nome:p[0],v:1,p,cor:ok?'#22C55E':'#F5B82E',fi:(fTema.get('pisos')||[]).filter(i=>norm(F[i].tit).includes(norm(p[0]).split(' ').slice(-1)[0])),sub:(p[3]==='minimo'?'Piso mínimo ':'Teto máximo ')+N(p[2])+'% · '+p[6]+(PISOS_EM?' · apurado em '+PISOS_EM:''),
  mos:()=>({kpis:[['Apurado pelo Onisciente',p[1]==null?'sem dado':String(p[1]).replace('.',',')+'%'],[p[3]==='minimo'?'Mínimo':'Máximo',String(p[2]).replace('.',',')+'%'],['Situação',p[4],!ok]],raiz:null})}},
 norma:(k)=>{const n=D.normas[k];const ts=temasDaNorma(n);return{id:'n'+k,tipo:'norma',nome:n[2],v:1+n[5].length,cor:n[6]?'#C9D2F0':'#E01B0E',fi:uniq(...ts.map(t=>fTema.get(t)||[])),sub:n[1]+(n[6]?'':' · texto não localizado'),ts,alertas:1}},
 area:(a)=>({id:'a'+a,tipo:'area',nome:a,v:1,cor:HUB,hub:1,fi:uniq(...D.normas.map((n,k)=>n[1]===a?NO.norma(k).fi:[])),sub:'Área do direito',alertas:1}),
};
const CONF={Pisos:'pisos','Preço':'precos',Pessoal:'pessoal','Ausências':'selo','Ofícios':'oficios','Contra a não resposta':'oficios',Trilha:'execucao',Contas:'contas',Licitação:'licitacao',Empresas:'empresas',Notas:'notas',COSIP:'cosip',FNAS:'fnas','Orçamento':'orcamento'};
const PREF={PISO:'pisos',RIO:'vinculo',VIN:'vinculo',ENT:'execucao',PRC:'precos',PCT:'contas',ORC:'orcamento',PES:'pessoal',CTA:'contas',DISPENSA:'licitacao',EMERGENCIAL:'licitacao',ADITIVO:'licitacao',PUBLICACAO:'licitacao',MODALIDADE:'licitacao',AMPARO:'licitacao',FNAS:'fnas',COSIP:'cosip',SELO:'selo'};
function temasDaNorma(n){return uniq(n[5].map(c=>CONF[c]||PREF[c.split('-')[0]]))}

/* ---------- as abas (lentes) ---------- */
const topEsp=()=>[...A.rec].filter(([e,r])=>d3.sum(r)>0).map(([e])=>NO.esp(e));
const topFun=(n)=>[...A.X.keys()].concat([...A.emp.keys()]).filter((v,i,a)=>a.indexOf(v)===i).map(NO.fun).filter(x=>x.v>0).sort((a,b)=>b.v-a.v).slice(0,n);
const topOrg=()=>[...A.orgs.values()].sort((a,b)=>b.v-a.v).map(o=>NO.org(o.oi));
const topEmp=n=>[...A.emps.values()].sort((a,b)=>b.v-a.v).slice(0,n).map(e=>NO.emp(e.cnpj));
function ligaOrgEmp(orgs,emps,L){const ids=new Set(orgs.map(o=>o.id));emps.forEach(e=>e.e.orgs.forEach((v,oi)=>{if(ids.has('o'+oi))L.push(['o'+oi,e.id,v])}))}
function ligaGrupos(emps,L){const r=new Map(emps.map(e=>[e.cn.slice(0,8),e]));D.grupos.forEach(g=>g.l.forEach(([t,a,b])=>{const x=r.get(a),y=r.get(b);if(x&&y&&x!==y)L.push([x.id,y.id,0,'grupo'])}))}
const ABAS=[
 {id:'inicio',nome:'Início',desc:'A trilha inteira do dinheiro em cinco camadas: de que receita veio, de que natureza, em que função foi empenhado, que secretaria contratou e qual empresa recebeu. A espessura da linha é o valor.',
  const(){const es=topEsp(),cs=[0,1,2].map(NO.cat).filter(c=>c.v>0),fs=topFun(14),os=topOrg().slice(0,22),em=topEmp(40);const L=[];
   es.forEach(e=>e.r3.forEach((v,c)=>v>0&&L.push([e.id,'cat'+c,v])));fs.forEach(f=>{const r=A.emp.get(f.id.slice(2))||[0,0,0];r.forEach((v,c)=>v>0&&L.push(['cat'+c,f.id,v]))});
   os.forEach(o=>{const fn=secFun[orgSec(o.o.oi)];if(fn&&fs.find(f=>f.id==='fn'+fn))L.push(['fn'+fn,o.id,o.v])});ligaOrgEmp(os,em,L);
   return{tipo:'camadas',cols:['Receita','Natureza','Função (empenho)','Secretaria (contratos)','Empresa'],camadas:[es,cs,fs,os,em],L}},
  mosGeral(){return{bandas:[
   {t:'Origem',aba:'origem',raiz:{children:topEsp().map(e=>({nome:e.nome,v:e.v,cor:e.cor,no:()=>NO.esp(+e.id.slice(3))}))}},
   {t:'Orçamento',aba:'orcamento',raiz:{children:topFun(30).map(f=>({nome:f.nome,v:f.exe[0],cor:FUNC,fi:f.fi,no:()=>NO.fun(f.id.slice(2))}))}},
   {t:'Contratação',aba:'contratacao',raiz:{children:topOrg().map(o=>({nome:o.nome,v:o.v,cor:'#0E1C52',fi:o.fi,no:()=>NO.org(o.o.oi)}))}},
   {t:'Liquidação',aba:'liquidacao',raiz:{children:topFun(30).map(f=>({nome:f.nome,v:f.exe[1],cor:'#8B3FD9',fi:f.fi,no:()=>NO.fun(f.id.slice(2))}))}},
   {t:'Pagamento',aba:'pagamento',raiz:{children:topFun(30).map(f=>({nome:f.nome,v:f.exe[2],cor:'#15803D',fi:f.fi,no:()=>NO.fun(f.id.slice(2))}))}},
   {t:'Prestação',aba:'prestacao',fichas:1,raiz:{children:['contas','selo','oficios'].map(t=>({nome:TEMA[t],v:(fTema.get(t)||[]).length,cor:ETC[5],fi:fTema.get(t),no:()=>NO.tema(t)}))}}]}}},
 {id:'origem',et:0,nome:'Origem do dinheiro',desc:'De onde veio o dinheiro: cada espécie de receita, se o recurso é livre ou vinculado, por qual fonte entrou e em que função foi empenhado. Fonte com anel vermelho empenhou mais do que recebeu.',
  const(){const es=topEsp(),cs=[0,1,2].map(NO.cat).filter(c=>c.v>0),fo=[...A.fv.values()].filter(x=>x.r>0||x.e>0).sort((a,b)=>Math.max(b.r,b.e)-Math.max(a.r,a.e)).slice(0,26).map(x=>NO.fonte(x.cd)),fs=topFun(16);const L=[];
   es.forEach(e=>e.r3.forEach((v,c)=>v>0&&L.push([e.id,'cat'+c,v])));fo.forEach(f=>{const x=A.fv.get(f.id.slice(2));L.push(['cat'+x.c,f.id,x.r||x.e])});fs.forEach(f=>{const r=A.emp.get(f.id.slice(2))||[0,0,0];r.forEach((v,c)=>v>0&&L.push(['cat'+c,f.id,v]))});
   return{tipo:'camadas',cols:['Receita por espécie','Natureza','Fonte de recurso','Função (empenho)'],camadas:[es,cs,fo,fs],L}},
  mosGeral(){const g=d3.group(topEsp(),e=>D.esp[+e.id.slice(3)][1]);return{kpis:[['Arrecadado',R(d3.sum(A.cat))],['Livre',R(A.cat[0])],['Vinculada',R(A.cat[1])],['Sem catálogo',R(A.cat[2])]],raiz:{nome:'Receita',children:[...g].map(([esf,es])=>({nome:'Receita '+(ESF[esf]||[esf])[0].toLowerCase(),children:es.map(e=>({nome:e.nome,v:e.v,cor:e.cor,no:()=>NO.esp(+e.id.slice(3))}))}))}}}},
 {id:'orcamento',et:1,nome:'Orçamento',desc:'O que foi empenhado em cada função e os pisos e tetos da Constituição e da Lei de Responsabilidade Fiscal pelo cálculo próprio. O medidor de cada piso mostra o apurado contra o limite.',
  const(){const cs=[0,1,2].map(NO.cat).filter(c=>c.v>0),fs=topFun(20),ps=D.pisos.map((p,k)=>NO.piso(k));const L=[];
   fs.forEach(f=>{const r=A.emp.get(f.id.slice(2))||[0,0,0];r.forEach((v,c)=>v>0&&L.push(['cat'+c,f.id,v]))});ps.forEach(p=>{const fn=(D.regras.find(r=>norm(r[1])===norm(p.nome))||[])[3];if(fn&&fs.find(f=>f.id==='fn'+fn))L.push(['fn'+fn,p.id,1])});
   return{tipo:'camadas',cols:['Natureza','Função (empenhado)','Pisos e tetos'],camadas:[cs,fs,ps],L}},
  mosGeral(){const fs=topFun(40);return{kpis:[['Empenhado',R(d3.sum(fs,f=>f.exe[0]))],['Liquidado',R(d3.sum(fs,f=>f.exe[1]))],['Pago',R(d3.sum(fs,f=>f.exe[2]))]],pisos:1,
   raiz:{nome:'Funções',children:fs.map(f=>({nome:f.nome,v:f.exe[0],cor:d3.interpolateRgb('#E2580F','#15803D')(f.exe[0]?f.exe[1]/f.exe[0]:0),fi:f.fi,no:()=>NO.fun(f.id.slice(2)),nota:'liquidado '+P(f.exe[1]/(f.exe[0]||1))}))}}}},
 {id:'contratacao',et:2,nome:'Contratação',desc:'Quem contratou quem. Estrelas douradas são secretarias; pontos são empresas, com a cor da modalidade. Contorno dourado e linha tracejada: empresas do mesmo grupo econômico.',
  const(){const os=topOrg(),em=topEmp((S.qt??260)||Infinity);const L=[];ligaOrgEmp(os,em,L);ligaGrupos(em,L);return{tipo:'anel',camadas:[os,em],L}},
  mosGeral(){const os=topOrg();const v=d3.sum(os,o=>o.v),sd=d3.sum(os,o=>o.o.mods[0]+o.o.mods[1]);
   return{kpis:[['Contratado',R(v)],['Contratos',N(d3.sum(os,o=>o.o.q))],['Empresas',N(A.emps.size)],['Sem disputa',P(sd/(v||1)),1]],
   raiz:{nome:'Município',children:os.map(o=>({nome:o.nome,no:()=>NO.org(o.o.oi),fi:o.fi,children:[...o.o.emps].map(([cn,v])=>{const e=A.emps.get(cn);return{nome:e.nome,v,cor:MODC[d3.maxIndex(e.mods)],fi:fCn.get(cn),no:()=>NO.emp(cn),borda:raizG.has(cn.slice(0,8))}})}))}}}},
 {id:'liquidacao',et:3,nome:'Liquidação',desc:'A entrega comprovada. Cada função traz um anel: a parte cheia é o que foi liquidado do empenhado; o que falta é o empenhado sem entrega comprovada.',
  const(){const fs=topFun(18),os=topOrg().slice(0,24),em=topEmp(30);const L=[];os.forEach(o=>{const fn=secFun[orgSec(o.o.oi)];if(fn&&fs.find(f=>f.id==='fn'+fn))L.push(['fn'+fn,o.id,o.v])});ligaOrgEmp(os,em,L);
   fs.forEach(f=>f.anel=f.exe[0]?f.exe[1]/f.exe[0]:0);return{tipo:'camadas',cols:['Função (liquidado ÷ empenhado)','Secretaria','Empresa'],camadas:[fs,os,em],L}},
  mosGeral(){const fs=topFun(40);const e=d3.sum(fs,f=>f.exe[0]),l=d3.sum(fs,f=>f.exe[1]);return{kpis:[['Empenhado',R(e)],['Liquidado',R(l)],['A liquidar',R(e-l),1]],
   raiz:{nome:'Funções',children:fs.map(f=>({nome:f.nome,no:()=>NO.fun(f.id.slice(2)),fi:f.fi,children:[{nome:'Liquidado',v:f.exe[1],cor:'#8B3FD9'},{nome:'A liquidar',v:Math.max(0,f.exe[0]-f.exe[1]),cor:'#E2580F',hach:1}].filter(d=>d.v>0)}))}}}},
 {id:'pagamento',et:4,nome:'Pagamento',desc:'O dinheiro que saiu e o que deixou de sair. O anel de cada função mostra o pago contra o liquidado: o que falta é dívida reconhecida e não paga.',
  const(){const fs=topFun(18),os=topOrg().slice(0,24),em=topEmp(30);const L=[];os.forEach(o=>{const fn=secFun[orgSec(o.o.oi)];if(fn&&fs.find(f=>f.id==='fn'+fn))L.push(['fn'+fn,o.id,o.v])});ligaOrgEmp(os,em,L);
   fs.forEach(f=>f.anel=f.exe[1]?f.exe[2]/f.exe[1]:0);return{tipo:'camadas',cols:['Função (pago ÷ liquidado)','Secretaria','Empresa'],camadas:[fs,os,em],L}},
  mosGeral(){const fs=topFun(40);const l=d3.sum(fs,f=>f.exe[1]),p=d3.sum(fs,f=>f.exe[2]);return{kpis:[['Liquidado',R(l)],['Pago',R(p)],['Liquidado e não pago',R(l-p),1]],
   raiz:{nome:'Funções',children:fs.map(f=>({nome:f.nome,no:()=>NO.fun(f.id.slice(2)),fi:f.fi,children:[{nome:'Pago',v:f.exe[2],cor:'#15803D'},{nome:'Liquidado e não pago',v:Math.max(0,f.exe[1]-f.exe[2]),cor:'#E2580F',hach:1}].filter(d=>d.v>0)}))}}}},
 {id:'prestacao',et:5,nome:'Prestação de contas',desc:'Contas entregues, julgadas e publicadas. No centro, os temas da prestação de contas; em volta, as secretarias, do tamanho das fichas que acumulam em cada tema.',
  const(){const ts=['contas','selo','oficios'].map(NO.tema);const sc=new Map();ts.forEach(t=>t.fi.forEach(i=>(F[i].secs.length?F[i].secs:[-1]).forEach(s=>{const k=t.id+'|'+s;sc.set(k,(sc.get(k)||0)+1)})));
   const ss=uniq([...sc.keys()].map(k=>+k.split('|')[1])).map(s=>({...NO.sec(s),hub:0,cor:'#C9D2F0'}));const L=[...sc].map(([k,v])=>{const[t,s]=k.split('|');return[t,'s'+s,v]});
   ts.forEach(t=>t.hub=1);return{tipo:'anel',camadas:[ts,ss],L,inverso:1}},
  mosGeral(){return{medida:'alertas',filtro:f=>f.et===5}}},
 {id:'cruzamento',ferr:1,nome:'Cruzamento',desc:'Os grupos econômicos: empresas ligadas pelo mesmo sócio, endereço ou telefone (linha tracejada), e as secretarias que pagaram cada uma. Cada cor é um grupo.',
  const(){const em=[];D.grupos.forEach((g,gi)=>g.m.forEach(m=>{const c=m[6].find(c=>A.emps.has(c))||m[6][0];const n=A.emps.has(c)?NO.emp(c):{id:'e'+c,tipo:'emp',nome:tt(m[1]),v:m[4]||m[5]||1,cn:c,e:{orgs:new Map()},fi:fCn.get(c)||[],sub:'grupo econômico',mos:()=>({kpis:[['Contratado',R(m[4])],['Pago',R(m[5])]],raiz:null})};n.g=gi;n.cor=d3.schemeTableau10[gi%10];em.push(n)}));
   const ids=new Set();em.forEach(e=>e.e.orgs.forEach((v,oi)=>ids.add(oi)));const os=[...ids].map(NO.org);const L=[];ligaOrgEmp(os,em,L);ligaGrupos(em,L);return{tipo:'anel',camadas:[os,em],L}},
  mosGeral(){return{kpis:[['Grupos',N(D.grupos.length)],['Empresas',N(d3.sum(D.grupos,g=>g.m.length))],['Volume',R(d3.sum(D.grupos,g=>g.vol))]],aviso:'O volume dos grupos soma todo o período coletado (2024 a 2026) e não muda com o período escolhido na linha do tempo.',
   raiz:{nome:'Grupos',children:D.grupos.map((g,gi)=>({nome:tt(g.nome),no:()=>NO.grupo(gi),fi:NO.grupo(gi).fi,children:g.m.map(m=>({nome:tt(m[1]),v:Math.max(m[4],m[5],1),cor:d3.schemeTableau10[gi%10],fi:m[6].flatMap(c=>fCn.get(c)||[])}))}))}}}},
 {id:'desconf',ferr:1,nome:'Desconformidades',desc:'Todas as fichas pela trilha: cada etapa liga aos tipos de alerta que confere, e cada tipo às secretarias onde ele aparece. O tamanho é o número de fichas no recorte.',
  const(){const es=[0,1,2,3,4,5].map(NO.etapa),ts=Object.keys(TEMA).filter(t=>fTema.has(t)).map(NO.tema);const sc=new Map();ts.forEach(t=>t.fi.forEach(i=>F[i].secs.forEach(s=>{const k=t.id+'|'+s;sc.set(k,(sc.get(k)||0)+1)})));
   const ss=uniq([...sc.keys()].map(k=>+k.split('|')[1])).map(NO.sec).sort((a,b)=>b.v-a.v).slice(0,26);const ok=new Set(ss.map(s=>s.id));const L=[];ts.forEach(t=>L.push(['et'+TEMA_ET[t.id.slice(1)],t.id,t.v]));sc.forEach((v,k)=>{const[t,s]=k.split('|');if(ok.has('s'+s))L.push([t,'s'+s,v])});
   return{tipo:'camadas',cols:['Etapa','Tipo de alerta','Secretaria'],camadas:[es,ts,ss],L,alertas:1}},
  mosGeral(){return{medida:'alertas'}}},
 {id:'secretarias',ferr:1,nome:'Secretarias',desc:'Cada secretaria ligada à sua função de governo, do tamanho do que contratou. O anel mostra as fichas abertas.',
  const(){const os=topOrg();const fns=uniq(os.map(o=>secFun[orgSec(o.o.oi)]));const fs=fns.map(NO.fun);fs.forEach(f=>f.hub=1);const L=os.map(o=>['fn'+secFun[orgSec(o.o.oi)],o.id,o.v]).filter(l=>l[0]!=='fnundefined');os.forEach(o=>{o.hub=0;o.cor='#F5B82E'});return{tipo:'anel',camadas:[fs,os],L}},
  mosGeral(){const os=topOrg();const mx=d3.max(os,o=>o.fi.length)||1;return{kpis:[['Secretarias',N(os.length)],['Contratado',R(d3.sum(os,o=>o.v))]],corNota:'cor: fichas abertas',
   raiz:{nome:'Secretarias',children:os.map(o=>({nome:o.nome,v:o.v,cor:d3.interpolateRgbBasis(['#FDF1DC','#F5B82E','#E2580F','#9B1309'])(Math.sqrt(o.fi.length/mx)),fi:o.fi,no:()=>NO.org(o.o.oi)}))}}}},
 {id:'normas',ferr:1,nome:'Normas',desc:'A régua: cada área do direito, as normas que o Onisciente aplica e os tipos de alerta que elas conferem. Norma em vermelho: texto ainda não localizado no acervo.',
  const(){const as=uniq(D.normas.map(n=>n[1])).map(NO.area),ns=D.normas.map((n,k)=>NO.norma(k)),ts=Object.keys(TEMA).filter(t=>fTema.has(t)).map(NO.tema);const L=[];ns.forEach(n=>{L.push(['a'+D.normas[+n.id.slice(1)][1],n.id,1]);n.ts.forEach(t=>L.push([n.id,'t'+t,1]))});
   return{tipo:'camadas',cols:['Área','Norma','Tipo de alerta conferido'],camadas:[as,ns,ts],L}},
  mosGeral(){const g=d3.group(D.normas.map((n,k)=>[n,k]),x=>x[0][1]);return{kpis:[['Normas',N(D.normas.length)],['Regras',N(D.regras.length)],['Não localizadas',N(D.normas.filter(n=>!n[6]).length),1]],
   raiz:{nome:'Normas',children:[...g].map(([a,ns])=>({nome:a,no:()=>NO.area(a),children:ns.map(([n,k])=>{const no=NO.norma(k);const c=no.fi.length;return{nome:n[2],v:1+n[5].length,u:'conferência(s)',cor:!n[6]?'#E01B0E':c?d3.interpolateRgb('#F5D27A','#E2580F')(Math.min(1,c/400)):'#C9D2F0',fi:no.fi,no:()=>NO.norma(k)}})}))}}}},
];
const ABA=id=>ABAS.find(a=>a.id===id);
const REFAZ={esp:n=>NO.esp(+n.id.slice(3)),cat:n=>NO.cat(+n.id.slice(3)),fonte:n=>NO.fonte(n.id.slice(2)),fun:n=>NO.fun(n.id.slice(2)),
 org:n=>NO.org(+n.id.slice(1)),emp:n=>NO.emp(n.cn),grupo:n=>NO.grupo(+n.id.slice(1)),tema:n=>NO.tema(n.id.slice(1)),etapa:n=>NO.etapa(+n.id.slice(2)),
 sec:n=>NO.sec(+n.id.slice(1)),piso:n=>NO.piso(+n.id.slice(1)),norma:n=>NO.norma(+n.id.slice(1)),area:n=>NO.area(n.id.slice(1))};

/* =================== CONSTELAÇÃO =================== */
const cv=$('#cv'),ctx=cv.getContext('2d');let W=0,H=0,dpr=1,tr=d3.zoomIdentity,sim=null,nodes=[],links=[],byId=new Map(),modelo=null;const TL=96,RODAPE=44;   // a linha do tempo; a faixa da legenda e da busca, no pé do quadro

function tamanho(){document.documentElement.style.setProperty('--alto-topo',document.querySelector('.topo').offsetHeight+'px');const r=$('#const').getBoundingClientRect();dpr=devicePixelRatio||1;W=r.width;H=r.height-TL;cv.style.height=H+'px';cv.width=W*dpr;cv.height=H*dpr}
function montarConst(reaquece=true){
 const aba=ABA(S.aba);const keep=new Map(nodes.map(n=>[n.id,n]));modelo=aba.const();nodes=[];byId=new Map();
 const left=10,right=10;const aw=W-left-right;
 modelo.camadas.forEach((cam,li)=>{const mx=d3.max(cam,n=>n.v)||1;cam.forEach(n=>{if(byId.has(n.id))return;n.L=li;const big=modelo.tipo==='anel'?(li===0?18:40):(li===0||cam.length<=4?26:20);n.r=(modelo.tipo==='anel'&&li===0?6:2.5)+Math.sqrt(n.v/mx)*big;if(n.tipo==='piso')n.r=16;
  const o=keep.get(n.id);if(o){n.x=o.x;n.y=o.y;n.vx=o.vx;n.vy=o.vy}nodes.push(n);byId.set(n.id,n)})});
 modelo.camadas.forEach(cam=>cam.slice().sort((x,y)=>y.v-x.v).forEach((n,i)=>n.rk=i));
 links=modelo.L.filter(l=>byId.has(l[0])&&byId.has(l[1])).map(([s,t,v,k])=>({source:byId.get(s),target:byId.get(t),v,k}));
 const mxL=d3.max(links.filter(l=>!l.k),l=>l.v)||1;links.forEach(l=>l.w=l.k?1:.4+Math.sqrt(l.v/mxL)*7);
 if(sim)sim.stop();
 const cy=(H-RODAPE)/2+12;
 if(modelo.tipo==='camadas'){const nc=modelo.camadas.length;const mL=W<700?40:150,mR=W<700?40:175;const colX=i=>left+mL+(aw-mL-mR)*(nc===1?.5:i/(nc-1));
  nodes.forEach(n=>{n.fx=null;n.fy=null;if(n.x==null){n.x=colX(n.L);n.y=cy+(Math.random()-.5)*H*.6}});
  modelo.colX=colX;
  sim=d3.forceSimulation(nodes).alphaDecay(.04).force('x',d3.forceX(n=>colX(n.L)).strength(.9)).force('y',d3.forceY(cy).strength(.012))
   .force('link',d3.forceLink(links).strength(0)).force('collide',d3.forceCollide(n=>Math.max(n.r+2,n.L===modelo.camadas.length-1?n.r+1.5:7.5)).iterations(3)).force('charge',d3.forceManyBody().strength(-22).distanceMax(140));
  // ordena verticalmente pelo peso das ligações (menos cruzamentos)
  for(let it=0;it<2;it++)nodes.forEach(n=>{const ls=links.filter(l=>l.target===n||l.source===n);if(ls.length&&n.L>0){const ys=ls.map(l=>(l.source===n?l.target:l.source).y);n.y=d3.mean(ys)+(Math.random()-.5)*10}});
 }else{const cx=left+aw/2,R0=Math.min(aw*.5,(H-RODAPE)*.5)*.72;const hubs=nodes.filter(n=>n.L===0);modelo.cx=cx;
  hubs.forEach((n,i)=>{const a=-Math.PI/2+i/hubs.length*2*Math.PI;n.fx=cx+R0*Math.cos(a);n.fy=cy+R0*Math.sin(a);if(n.x==null){n.x=n.fx;n.y=n.fy}});
  nodes.forEach(n=>{if(n.L>0&&n.x==null){const l=links.find(l=>l.target===n||l.source===n);const h=l?(l.source===n?l.target:l.source):null;n.x=(h?h.x:cx)+(Math.random()-.5)*40;n.y=(h?h.y:cy)+(Math.random()-.5)*40}});
  const deg=new Map();links.forEach(l=>{if(!l.k){deg.set(l.target.id,(deg.get(l.target.id)||0)+l.v);deg.set(l.source.id,(deg.get(l.source.id)||0)+l.v)}});
  sim=d3.forceSimulation(nodes).alphaDecay(.035).force('link',d3.forceLink(links).strength(l=>l.k?.25:.06+.5*Math.min(1,l.v/(deg.get(l.target.L?l.target.id:l.source.id)||l.v))).distance(l=>l.k?18:70))
   .force('charge',d3.forceManyBody().strength(n=>n.L===0?-260:-5-n.r*2).distanceMax(300)).force('collide',d3.forceCollide(n=>n.r+1.2).iterations(2))
   .force('x',d3.forceX(cx).strength(.012)).force('y',d3.forceY(cy).strength(.012));}
 // No computador nenhum ponto sai do quadro nem entra na faixa da legenda e da busca; no celular cabe arrastando.
 if(W>=480)sim.force('quadro',()=>nodes.forEach(n=>{if(n.fy!=null)return;const a=n.r+26,b=H-RODAPE-n.r;if(n.y+n.vy<a){n.y=a;n.vy=0}else if(n.y+n.vy>b){n.y=b;n.vy=0}}));
 sim.on('tick',desenhar);if(!reaquece)sim.alpha(.35);
 // A seleção acompanha o período: o ponto fora da constelação é refeito com os agregados do período novo
 // (revisão de 21/12/2026), para o mosaico nunca mostrar os contratos e os totais do período anterior.
 if(S.sel){const n=byId.get(S.sel.id),f=REFAZ[S.sel.tipo];S.sel=n||(f?f(S.sel):null)}
 canto();
}
function vizinhos(n){const s=new Set([n.id]);links.forEach(l=>{if(l.source===n)s.add(l.target.id);if(l.target===n)s.add(l.source.id)});return s}
function desenhar(){
 ctx.save();ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
 if(modelo&&modelo.tipo==='camadas'){ctx.font='600 11.5px "IBM Plex Sans"';ctx.textAlign='center';modelo.cols.forEach((c,i)=>{const x=tr.applyX(modelo.colX(i));ctx.fillStyle='rgba(245,184,46,.85)';ctx.fillText(c,x,16)})}
 ctx.translate(tr.x,tr.y);ctx.scale(tr.k,tr.k);
 const sel=S.sel&&byId.get(S.sel.id),viz=sel?vizinhos(sel):null,fa=filtroAtivo();
 nodes.forEach(n=>n.c=conta(n.fi));
 const curva=modelo.tipo==='camadas';
 for(const l of links){const on=!viz||(l.source===sel||l.target===sel);if(l.k==='grupo'){if(viz&&!on)continue;ctx.setLineDash([4/tr.k,3/tr.k]);ctx.strokeStyle='rgba(245,184,46,.9)';ctx.lineWidth=1.4/tr.k}
  else{ctx.setLineDash([]);const apaga=fa&&!(l.source.c.n||l.target.c.n);ctx.strokeStyle=viz?(on?'rgba(255,210,122,.75)':'rgba(126,164,255,.03)'):apaga?'rgba(126,164,255,.04)':(curva?'rgba(126,164,255,.22)':'rgba(126,164,255,.16)');ctx.lineWidth=(curva?l.w:Math.max(.5,l.w*.35))/tr.k*(on&&viz?1.2:1)}
  ctx.beginPath();ctx.moveTo(l.source.x,l.source.y);if(curva&&!l.k){const mx=(l.source.x+l.target.x)/2;ctx.bezierCurveTo(mx,l.source.y,mx,l.target.y,l.target.x,l.target.y)}else ctx.lineTo(l.target.x,l.target.y);ctx.stroke()}
 ctx.setLineDash([]);
 for(const n of nodes){const dim=(viz&&!viz.has(n.id))||(fa&&!n.c.n&&!(n.hub&&!n.fi.length));ctx.globalAlpha=dim?.13:.95;
  if(n.hub){ctx.fillStyle=n.cor;ctx.beginPath();for(let i=0;i<6;i++){const a=Math.PI/3*i+Math.PI/6;ctx.lineTo(n.x+n.r*Math.cos(a),n.y+n.r*Math.sin(a))}ctx.closePath();ctx.fill();ctx.strokeStyle='#08102E';ctx.lineWidth=1.5/tr.k;ctx.stroke()}
  else if(n.tipo==='piso'){const p=n.p,fr=p[1]==null?0:Math.min(1.4,p[1]/p[2]);ctx.fillStyle='#0F1A45';ctx.beginPath();ctx.arc(n.x,n.y,n.r,0,7);ctx.fill();ctx.lineWidth=5/tr.k;ctx.strokeStyle='#24346F';ctx.beginPath();ctx.arc(n.x,n.y,n.r-3,-Math.PI/2,Math.PI*1.5);ctx.stroke();ctx.strokeStyle=n.cor;ctx.beginPath();ctx.arc(n.x,n.y,n.r-3,-Math.PI/2,-Math.PI/2+Math.min(1,fr)*2*Math.PI);ctx.stroke();ctx.fillStyle='#fff';ctx.font=`600 ${9/tr.k*Math.min(tr.k,1.5)}px "IBM Plex Mono"`;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(p[1]==null?'sem dado':Math.round(p[1])+'%',n.x,n.y)}
  else{ctx.fillStyle=n.cor;ctx.beginPath();ctx.arc(n.x,n.y,n.r,0,7);ctx.fill();
   if(n.anel!=null){ctx.lineWidth=Math.max(2.5,n.r*.28);ctx.strokeStyle='rgba(8,16,46,.85)';ctx.beginPath();ctx.arc(n.x,n.y,n.r*.72,0,7);ctx.stroke();ctx.strokeStyle='#fff';ctx.beginPath();ctx.arc(n.x,n.y,n.r*.72,-Math.PI/2,-Math.PI/2+Math.min(1,n.anel)*2*Math.PI);ctx.stroke()}
   if(n.g!=null&&S.aba!=='cruzamento'){ctx.strokeStyle='#F5B82E';ctx.lineWidth=1.4/tr.k;ctx.beginPath();ctx.arc(n.x,n.y,n.r,0,7);ctx.stroke()}}
  if(n.exc&&!dim){ctx.strokeStyle='#E01B0E';ctx.lineWidth=2.5/tr.k;ctx.beginPath();ctx.arc(n.x,n.y,n.r+3/tr.k,0,7);ctx.stroke()}
  if(n.c.n&&!dim){const w=Math.min(4,1.2+Math.log2(1+n.c.n)*.4)/tr.k;ctx.globalAlpha=.85;ctx.strokeStyle=corG(n.c.g);ctx.lineWidth=w;ctx.beginPath();ctx.arc(n.x,n.y,n.r+w/2+2/tr.k,0,7);ctx.stroke()}
  if(n===sel){ctx.strokeStyle='#fff';ctx.lineWidth=2.5/tr.k;ctx.beginPath();ctx.arc(n.x,n.y,n.r+9/tr.k,0,7);ctx.stroke()}}
 ctx.globalAlpha=1;
 // rótulos
 const fs=11/tr.k;ctx.font=`600 ${fs}px "IBM Plex Sans Condensed",sans-serif`;ctx.textBaseline='middle';
 const ult=modelo.camadas.length-1;let k=0;const lim=tr.k>2.4?80:tr.k>1.4?30:12;
 const ord=nodes.slice().sort((a,b)=>b.r-a.r);
 for(const n of ord){const dim=(viz&&!viz.has(n.id))||(fa&&!n.c.n&&!(n.hub&&!n.fi.length));if(dim)continue;
  if(modelo.tipo==='camadas'){n._rk=n._rk||0}const sempre=W<700?(n.L===0&&n.rk<10):modelo.tipo==='camadas'?(n.L===0||n.L===ult?n.r>7:(n.rk<(tr.k>1.6?60:14))):n.L===0;if(!sempre&&!viz){if(k++>=lim)continue}
  let t=cut(n.nome,modelo.tipo==='camadas'?26:30);
  if(modelo.tipo==='camadas'){const dir=n.L===ult;ctx.textAlign=dir?'left':'right';const x=n.x+(dir?1:-1)*(n.r+5/tr.k);ctx.fillStyle='rgba(8,16,46,.6)';const w=ctx.measureText(t).width;ctx.fillRect(dir?x-2/tr.k:x-w-2/tr.k,n.y-fs*.65,w+4/tr.k,fs*1.3);ctx.fillStyle=n.hub?'#FFE3A3':'#E9EDFB';ctx.fillText(t,x,n.y)}
  else if(n.L===0){const left=n.fx<modelo.cx;ctx.textAlign=left?'right':'left';ctx.fillStyle='#FFE3A3';ctx.fillText(t,n.x+(left?-1:1)*(n.r+5/tr.k),n.y)}
  else{ctx.textAlign='center';ctx.fillStyle='rgba(8,16,46,.75)';const w=ctx.measureText(t).width;ctx.fillRect(n.x-w/2-3/tr.k,n.y+n.r+3/tr.k,w+6/tr.k,fs+4/tr.k);ctx.fillStyle='#E9EDFB';ctx.fillText(t,n.x,n.y+n.r+3/tr.k+fs/2+2/tr.k)}}
 ctx.restore();
}
function achar(px,py){const[x,y]=tr.invert([px,py]);let b=null,bd=1e9;for(const n of nodes){const d=Math.hypot(n.x-x,n.y-y);if(d<n.r+5/tr.k&&d<bd){bd=d;b=n}}return b}
const zoom=d3.zoom().scaleExtent([.4,8]).on('zoom',e=>{tr=e.transform;desenhar()});
function centrar(n){if(!n||n.x==null)return;const k=Math.max(tr.k,1.4);d3.select(cv).transition().duration(650).call(zoom.transform,d3.zoomIdentity.translate(W/2+(W>900?140:0),H/2).scale(k).translate(-n.x,-n.y))}
function tipNo(n){const c=conta(n.fi);let h=`<b>${E(n.nome)}</b><br><small>${E(n.sub)}</small>`;
 if(n.tipo==='fun')h+=`<br>empenhado <span class=n>${R(n.exe[0])}</span><br>liquidado <span class=n>${R(n.exe[1])}</span> · pago <span class=n>${R(n.exe[2])}</span>`;
 else if(n.tipo==='fonte'){const x=A.fv.get(n.id.slice(2));h+=`<br>recebeu <span class=n>${R(x.r)}</span> · empenhou <span class=n>${R(x.e)}</span>${n.exc?'<br><span style="color:#FF6B5E">empenhou mais do que recebeu</span>':''}`}
 else if(n.tipo==='piso')h+=`<br>apurado <span class=n>${n.p[1]==null?'sem dado':String(n.p[1]).replace('.',',')+'%'}</span> · ${E(n.p[4])}`;
 else if(!n.alertas&&n.tipo!=='area')h+=`<br><span class=n>${R(n.v)}</span>`;
 if(c.n)h+=`<br><span style="color:${corG(c.g)}">● ${N(c.n)} ficha(s) no filtro</span>`;return h}
cv.addEventListener('mousemove',e=>{const n=achar(e.offsetX,e.offsetY);cv.style.cursor=n?'pointer':'grab';if(n)showTip(e,tipNo(n));else hideTip()});
cv.addEventListener('mouseleave',hideTip);
cv.addEventListener('click',e=>{const n=achar(e.offsetX,e.offsetY);selecionar(n||null,false)});
d3.select(cv).call(zoom).on('dblclick.zoom',null);

// A descrição da aba saiu de cima do gráfico (pedido do titular de 01/01/2027); segue no nome acessível do quadro.
function canto(){const a=ABA(S.aba);const el=$('#canto');$('#const').setAttribute('aria-label','Constelação. '+a.nome+': '+a.desc);
 const leg={inicio:[['#E2580F','Receita municipal'],['#3B82F6','estadual'],['#22C55E','federal'],[CATC[0],'livre'],[CATC[1],'vinculada'],[FUNC,'função'],[HUB,'secretaria']],
  origem:[['#E2580F','municipal'],['#3B82F6','estadual'],['#22C55E','federal'],[CATC[0],'livre'],[CATC[1],'vinculada'],[CATC[2],'sem catálogo'],[FUNC,'função'],['#E01B0E','anel vermelho: empenhou mais do que recebeu',1]],
  orcamento:[[FUNC,'função'],['#22C55E','piso cumprido'],['#F5B82E','piso em acompanhamento']],
  contratacao:[...MODS.map((m,i)=>[MODC[i],m]),['#F5B82E','contorno e tracejado: mesmo grupo econômico',1]],cruzamento:[['#F5B82E','secretaria'],['#4E79A7','cada cor, um grupo']],
  liquidacao:[[FUNC,'função; anel branco = liquidado'],[HUB,'secretaria']],pagamento:[[FUNC,'função; anel branco = pago'],[HUB,'secretaria']],
  prestacao:[[ETC[5],'tema'],['#C9D2F0','secretaria']],desconf:ETC.map((c,i)=>[c,ETN[i]]),secretarias:[[HUB,'secretaria'],[FUNC,'função']],normas:[[HUB,'área'],['#C9D2F0','norma'],['#E01B0E','norma não localizada']]}[a.id]||[];
 el.innerHTML=`<input class="busca" id="busca" placeholder="Buscar ponto: empresa, CNPJ, secretaria, fonte…" aria-label="Buscar ponto na constelação">
 ${a.id==='contratacao'?'<div class="qt">Mostrar '+[[260,'260 maiores'],[800,'800'],[0,'todas']].map(([q,t])=>`<button class="chip ${(S.qt??260)===q?'on':''}" data-q="${q}" style="padding:1px 8px">${t}</button>`).join('')+'</div>':''}`;
 $('#leg').innerHTML='<b style="color:#F5B82E">Legenda ▴</b>'+leg.map(([c,t,anel])=>`<span><i style="${anel?'background:none;border:2px solid '+E(c):'background:'+E(c)}"></i>${E(t)}</span>`).join('')+'<span><i style="background:none;border:2px solid #E07B00"></i>anel = fichas no filtro (cor da gravidade)</span>';
 el.querySelectorAll('[data-q]').forEach(b=>b.onclick=()=>{S.qt=+b.dataset.q;montarConst()});
 const bu=$('#busca');bu.onkeydown=e=>{if(e.key!=='Enter')return;const q=norm(bu.value.trim());if(!q)return;const rx=new RegExp('\\b'+q.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));let n=nodes.find(n=>rx.test(norm(n.nome))||(n.cn&&n.cn.includes(q)))||nodes.find(n=>norm(n.nome).includes(q));
  if(!n&&S.aba==='contratacao'){const e2=[...A.emps.values()].find(e=>norm(e.nome).includes(q)||e.cnpj.includes(q));if(e2){S.qt=0;montarConst(false);n=byId.get('e'+e2.cnpj)}}
  if(n){selecionar(n,true)}else bu.style.borderColor='#E01B0E'};bu.oninput=()=>bu.style.borderColor=''}

/* =================== MOSAICO =================== */
const msvg=d3.select('#msvg');
function selecionar(n,centra){S.sel=n;S.pilha=[];S.lista=null;S.lim=60;if(n&&$('#mos').classList.contains('fechado'))abrirMos(true);$('#dica').style.opacity=0;desenhar();mosaico();if(centra)centrar(byId.get(n&&n.id))}
function abrirMos(on){$('#mos').classList.toggle('fechado',!on);$('#divisor').style.display=on?'':'none';$('#abreMos').style.display=on?'none':'block';setTimeout(()=>{tamanho();desenhar();if(on)mosaico()},30)}
$('#abreMos').onclick=()=>abrirMos(true);
function fichasFoco(){const a=ABA(S.aba);let base;if(S.sel)base=S.sel.fi||[];else if(a.et!=null)base=fEt.get(a.et)||[];else if(a.id==='normas'||a.id==='cruzamento'){base=a.id==='cruzamento'?uniq(...D.grupos.map((g,gi)=>NO.grupo(gi).fi)):F.map(f=>f.i)}else base=F.map(f=>f.i);return base.filter(passa)}
function hierAlertas(fs){const g=d3.group(fs.map(i=>F[i]),f=>f.et,f=>f.tema,f=>f.cd?3:f.gr);
 return{nome:'Fichas',children:[...g].map(([et,ts])=>({nome:ETN[et],children:[...ts].map(([t,gs])=>({nome:TEMA[t]||t,no:()=>NO.tema(t),children:[...gs].map(([gr,l])=>({nome:(TEMA[t]||t)+' · '+(gr===3?'sem dado':GN[gr]),v:l.length,cor:corG(gr),fi:l.map(f=>f.i),cont:1}))}))}))}}
// As telas de detalhe da aba (decisão L-02 da titular, 22/12/2026: o painel só com o desenho novo; tudo o que as
// telas antigas mostravam fica a um clique da aba, no mês final do período escolhido).
function telasDet(id){const l=(D.telas||{})[id]||[];if(!l.length)return'';const c=D.meses[S.b]?'?c='+encodeURIComponent(D.meses[S.b])+(QS?'&s='+encodeURIComponent(QS):''):'';
 return`<div class="telas-det"><span>Em detalhe:</span>${l.map(([t,nome,q])=>`<a href="${E(t)}.html${c}" title="${E(q)}">${E(nome)}</a>`).join('')}</div>`}
function mosaico(){
 const a=ABA(S.aba),n=S.sel;let M;
 if(n&&n.mos)M=n.mos();else if(n)M={kpis:[],raiz:null};else M=a.mosGeral();
 const forcaAl=M.medida==='alertas'||(M.raiz===null&&!M.bandas)||(n&&n.alertas);
 const medida=forcaAl?'alertas':S.medida;
 const fs=fichasFoco();
 // cabeçalho
 const c=conta(n?n.fi:fs.map(i=>i)),porT=d3.rollups(fs,v=>v.length,i=>F[i].tema).sort((x,y)=>y[1]-x[1]),tot=d3.sum(porT,d=>d[1])||1;
 $('#moscab').innerHTML=`<button class="fecha-mos" title="Fechar o mosaico">×</button>
  <div class="mig"><button data-m="aba">${a.nome}</button>${n?`<span>›</span><button data-m="sel">${E(cut(n.nome,40))}</button>`:''}${S.pilha.map((p,i)=>`<span>›</span><button data-m="${i}">${E(cut(p.data.nome,30))}</button>`).join('')}</div>
  ${telasDet(a.id)}
  <h3>${E(n?n.nome:a.nome)}</h3><div class="sub">${n?E(n.sub):'Panorama da aba · '+ml(S.a)+' a '+ml(S.b)}</div>
  ${M.kpis&&M.kpis.length?`<div class="kpis">${M.kpis.map(([t,v,q])=>`<div class="${q?'q':''}"><span>${E(t)}</span><b>${E(v)}</b></div>`).join('')}<div class="${fs.length?'q':''}" style="${fs.length?'background:#7A0F08':''}"><span>Fichas no filtro</span><b>${N(fs.length)}</b></div></div>`:''}
  ${M.aviso?`<div style="margin-top:7px;background:#FFF1E8;border:1px solid #F3C9A6;border-radius:8px;padding:6px 9px;font-size:12.5px">${E(M.aviso)}</div>`:''}
  ${fs.length?`<div class="faixa-al">${porT.map(([t,v])=>`<i style="width:${v/tot*100}%;background:${ETC[TEMA_ET[t]]}" data-t="${t}" title="${TEMA[t]}: ${v}"></i>`).join('')}</div><div class="faixa-leg">${porT.slice(0,8).map(([t,v])=>`<span data-t="${t}"><b style="color:${ETC[TEMA_ET[t]]}">■</b> ${TEMA[t]||t} <b class="n">${v}</b></span>`).join('')}</div>`:''}`;
 $('#moscab').querySelector('.fecha-mos').onclick=()=>abrirMos(false);
 $$('#moscab [data-t]').forEach(x=>x.onclick=()=>{const t=x.dataset.t;if(S.temas.has(t))S.temas.delete(t);else S.temas.add(t);tudo(false)});
 $$('#moscab .mig button').forEach(b=>b.onclick=()=>{const m=b.dataset.m;if(m==='aba'){selecionar(null);return}if(m==='sel'){S.pilha=[];mosaico();return}S.pilha=S.pilha.slice(0,+m+1);mosaico()});
 // controles
 $('#mosctl').innerHTML=`<div class="sg" id="med">${forcaAl?'<button class="on">Medida: fichas</button>':`<button data-m="dinheiro" class="${medida==='dinheiro'?'on':''}">Medir dinheiro</button><button data-m="alertas" class="${medida==='alertas'?'on':''}">Medir alertas</button>`}</div>
  <span class="nota">${medida==='alertas'?'bloco = fichas por etapa, tipo e gravidade':'bloco = valor · '+(M.corNota||'contorno colorido = fichas no filtro')}</span>`;
 $$('#med [data-m]').forEach(b=>b.onclick=()=>{S.medida=b.dataset.m;S.pilha=[];mosaico()});
 // medidores de pisos
 $('#extra').innerHTML=(M.pisos&&PISOS_EM?`<p class="pisos-ref">Pisos e tetos apurados em ${E(PISOS_EM)}, a competência mais recente; não mudam com o período escolhido.</p>`:'')+(M.pisos?D.pisos.map((p,k)=>{const ok=p[4]==='cumpre';const fr=p[1]==null?0:p[1]/Math.max(p[2]*1.5,p[1]);return`<div class="gauge" data-p="${k}"><span>${E(cut(p[0],30))}</span><b style="color:${ok?'#15803D':'#B86400'}">${p[1]==null?'sem dado':String(p[1]).replace('.',',')}%</b><div class="bar"><i style="width:${fr*100}%;background:${ok?'#15803D':'#E07B00'}"></i><u style="left:${p[2]/Math.max(p[2]*1.5,p[1]||0)*100}%"></u></div><span>${p[3]==='minimo'?'mínimo':'máximo'} ${String(p[2]).replace('.',',')}% · ${E(p[4])}</span></div>`}).join(''):'');
 if(M.contratos)$('#extra').innerHTML=tabelaContratos(M.contratos);
 $$('#extra [data-cn]').forEach(r=>r.onclick=()=>{const no=NO.emp(r.dataset.cn);const ex=byId.get(no.id);selecionar(ex||no,!!ex)});
 $$('#extra [data-p]').forEach(g=>g.onclick=()=>{const no=byId.get('p'+g.dataset.p)||NO.piso(+g.dataset.p);selecionar(no,!!byId.get(no.id))});
 // dados do mapa
 const el=$('#mosmapa');const Wm=el.clientWidth,Hm=el.clientHeight;msvg.selectAll('*').remove();
 if(M.bandas&&medida==='dinheiro'&&!S.pilha.length)return bandas(M.bandas,Wm,Hm),lista(fs);
 let raizD=medida==='alertas'?hierAlertas(M.filtro?fs.filter(i=>M.filtro(F[i])):fs):(M.raiz||hierAlertas(fs));
 let h=d3.hierarchy(raizD).sum(d=>d.children?0:Math.max(0,d.v||0)).sort((x,y)=>y.value-x.value);
 for(const p of S.pilha){const alvo=h.descendants().find(d=>d.data.nome===p.data.nome&&d.depth===p.depth);if(alvo)h=alvo.copy().sum(d=>d.children?0:Math.max(0,d.v||0))}
 if(!h.value){msvg.append('text').attr('x',Wm/2).attr('y',Hm/2).attr('text-anchor','middle').attr('fill','#47557F').text('Nada a mostrar neste recorte e filtro.');lista(fs);return}
 desenhaMapa(h,Wm,Hm,medida);lista(fs);
}
function tabelaContratos(ct){const tot=d3.sum(ct,c=>c[4])||1;
 return`<details class="contratos" open><summary>Todos os contratos do órgão no período, do maior para o menor <b class="n">${N(ct.length)}</b></summary><div class="ct-rol"><table><thead><tr><th>#</th><th>Empresa e objeto</th><th>Modalidade</th><th>Mês</th><th class="num">Valor</th><th class="num">%</th></tr></thead><tbody>${ct.map((c,i)=>`<tr data-cn="${E(c[8])}" title="${E(c[7])}"><td class="n">${i+1}</td><td><b>${E(tt(c[2]))}</b><small>${E(c[3]||'documento não publicado')} · ${E(c[5])}</small></td><td><i style="background:${E(MODC[c[6]])}"></i>${E(MODS[c[6]])}</td><td class="n">${ml(c[0])}</td><td class="num n">${R(c[4])}</td><td class="num n">${P(c[4]/tot)}</td></tr>`).join('')}</tbody></table></div></details>`}
function rotulo(g,d,w,h,claro,valorTxt){if(w<46||h<22)return;const fs=Math.max(10,Math.min(19,Math.sqrt(w*h)/9));
 g.append('text').attr('x',5).attr('y',fs+2).attr('fill',claro?'#0E1C52':'#fff').style('font',`600 ${fs}px "IBM Plex Sans Condensed"`).text(cut(d.data.nome,Math.floor((w-10)/(fs*.48))));
 if(h>fs*2+8)g.append('text').attr('x',5).attr('y',fs*2+6).attr('fill',claro?'#0E1C52':'#fff').attr('opacity',.85).style('font',`500 ${fs*.78}px "IBM Plex Mono"`).text(valorTxt)}
const claroCor=c=>{const x=d3.hsl(c);return x.l>.62};
function desenhaMapa(h,Wm,Hm,medida){
 const dois=h.height>=2;d3.treemap().size([Wm,Hm]).paddingOuter(dois?3:1).paddingTop(d=>dois&&d.depth===1?18:dois&&d.depth===0?0:1).paddingInner(1.5).round(true).tile(d3.treemapSquarify.ratio(1.25))(h);
 const fa=filtroAtivo();const defs=msvg.append('defs');defs.append('pattern').attr('id','hach').attr('width',7).attr('height',7).attr('patternUnits','userSpaceOnUse').attr('patternTransform','rotate(45)').append('rect').attr('width',3).attr('height',7).attr('fill','rgba(255,255,255,.35)');
 if(dois)(h.children||[]).forEach(g=>{const w=g.x1-g.x0,hh=g.y1-g.y0;const gg=msvg.append('g').attr('transform',`translate(${g.x0},${g.y0})`).style('cursor','zoom-in');
  gg.append('rect').attr('width',w).attr('height',hh).attr('rx',6).attr('fill','#0E1C52');
  const cg=g.data.fi?conta(g.data.fi):{n:0};
  if(w>40)gg.append('text').attr('x',6).attr('y',13).attr('fill','#fff').style('font','600 11.5px "IBM Plex Sans Condensed"').text(cut(g.data.nome+' · '+(medida==='alertas'?N(g.value)+' fichas':(g.leaves()[0].data.u?N(g.value)+' '+g.leaves()[0].data.u:R(g.value))),Math.floor((w-(cg.n?50:12))/5.6)));
  if(cg.n&&w>60)gg.append('text').attr('x',w-6).attr('y',13).attr('text-anchor','end').attr('fill',cg.g===3?'#D4B0FF':'#FF9A8A').style('font','600 11px "IBM Plex Mono"').text('● '+cg.n);
  gg.on('click',()=>{S.pilha.push({data:g.data,depth:g.depth});const no=g.data.no&&g.data.no();if(no&&byId.get(no.id)){S.sel=byId.get(no.id);S.pilha=[];desenhar()}mosaico()})
   .on('mousemove',e=>showTip(e,`<b>${E(g.data.nome)}</b><br>${medida==='alertas'?N(g.value)+' fichas':R(g.value)}<br><small>clique para abrir</small>`)).on('mouseleave',hideTip)});
 const folhas=h.leaves().filter(d=>d.x1-d.x0>.5&&d.y1-d.y0>.5);
 const lv=msvg.append('g').selectAll('g').data(folhas).join('g').attr('transform',d=>`translate(${d.x0},${d.y0})`).style('cursor','pointer');
 lv.each(function(d){const w=d.x1-d.x0,hh=d.y1-d.y0,g=d3.select(this);const cor=d.data.cor||'#7C879F';const cc=d.data.cont?{n:0}:conta(d.data.fi);const apaga=fa&&!d.data.cont&&d.data.fi!==undefined&&!cc.n;
  g.attr('data-o',apaga?.25:1);
  g.append('rect').attr('width',w).attr('height',hh).attr('rx',3).attr('fill',cor).attr('stroke',cc.n?corG(cc.g):(d.data.borda?'#F5B82E':'none')).attr('stroke-width',cc.n?Math.min(4,1.5+Math.log2(1+cc.n)*.5):2);
  if(d.data.hach)g.append('rect').attr('width',w).attr('height',hh).attr('fill','url(#hach)').attr('rx',3);
  rotulo(g,d,w,hh,claroCor(cor),medida==='alertas'?N(d.value)+' fichas':d.data.u?N(d.data.v)+' '+d.data.u:R(d.data.v)+(d.data.nota?' · '+d.data.nota:''));
  if(cc.n&&w>48&&hh>30){const t=`● ${cc.n}`;g.append('rect').attr('x',w-8-t.length*6.4).attr('y',hh-19).attr('width',t.length*6.4+4).attr('height',15).attr('rx',7).attr('fill',corG(cc.g));g.append('text').attr('x',w-6-t.length*6.4+2).attr('y',hh-8).attr('fill','#fff').style('font','600 10.5px "IBM Plex Mono"').text(t)}});
 lv.on('mousemove',(e,d)=>{const cc=d.data.cont?{n:d.value,g:-1}:conta(d.data.fi);showTip(e,`<b>${E(d.data.nome)}</b>${d.parent&&d.parent.data.nome?'<br><small>'+E(d.parent.data.nome)+'</small>':''}<br>${medida==='alertas'?N(d.value)+' ficha(s)':'<span class=n>'+R(d.data.v)+'</span>'}${!d.data.cont&&cc.n?`<br><span style="color:${corG(cc.g)}">● ${cc.n} ficha(s) no filtro</span>`:''}${d.data.no?'<br><small>clique: abre este ponto nos dois painéis</small>':''}`)}).on('mouseleave',hideTip)
  .on('click',(e,d)=>{hideTip();if(d.data.cont){S.lista=d.data.fi;lista(null);return}const no=d.data.no&&d.data.no();if(no){const ex=byId.get(no.id);selecionar(ex||no,!!ex)}});
 // entrada suave
 lv.attr('opacity',0).transition().duration(420).delay((d,i)=>Math.min(i,60)*4).attr('opacity',function(){return d3.select(this).attr('data-o')||1});
}
function bandas(B,Wm,Hm){const n=B.length,gap=6,bw=(Wm-gap*(n-1))/n;
 B.forEach((b,i)=>{const x0=i*(bw+gap);const h=d3.hierarchy(b.raiz).sum(d=>d.children?0:Math.max(0,d.v||0)).sort((a,c)=>c.value-a.value);
  d3.treemap().size([bw,Hm-46]).paddingInner(1.5).round(true)(h);const g=msvg.append('g').attr('transform',`translate(${x0},0)`);
  const cab=g.append('g').style('cursor','pointer').on('click',()=>trocaAba(b.aba));
  cab.append('rect').attr('width',bw).attr('height',40).attr('rx',8).attr('fill',ETC[i]);
  cab.append('text').attr('x',8).attr('y',16).attr('fill','#fff').style('font','700 12.5px "Zilla Slab"').text((i+1)+' '+b.t);
  cab.append('text').attr('x',8).attr('y',32).attr('fill','#fff').attr('opacity',.9).style('font','500 11px "IBM Plex Mono"').text(b.fichas?N(h.value)+' fichas':R(h.value));
  if(i<n-1)g.append('text').attr('x',bw+gap/2).attr('y',24).attr('text-anchor','middle').attr('fill','#B57C05').style('font','700 12px sans-serif').text('›');
  const fa=filtroAtivo();
  // Banda sem nada no período: aviso no lugar dos blocos (revisão de 22/12/2026; h.leaves() devolveria a raiz sem nome).
  if(!h.value){g.append('text').attr('x',8).attr('y',66).attr('fill','#47557F').style('font','500 11.5px "IBM Plex Sans"').text('Nada neste período')}
  const lv=g.append('g').attr('transform','translate(0,46)').selectAll('g').data(h.value?h.leaves():[]).join('g').attr('transform',d=>`translate(${d.x0},${d.y0})`).style('cursor','pointer');
  lv.each(function(d){const w=d.x1-d.x0,hh=d.y1-d.y0,gg=d3.select(this);const cc=conta(d.data.fi);const ap=fa&&d.data.fi&&!cc.n;gg.attr('opacity',ap?.25:1);
   gg.append('rect').attr('width',w).attr('height',hh).attr('rx',3).attr('fill',d.data.cor).attr('fill-opacity',.92).attr('stroke',cc.n?corG(cc.g):'none').attr('stroke-width',cc.n?3:0);
   if(w>40&&hh>18)gg.append('text').attr('x',4).attr('y',13).attr('fill',claroCor(d.data.cor)?'#0E1C52':'#fff').style('font','600 11px "IBM Plex Sans Condensed"').text(cut(d.data.nome,Math.floor(w/5.6)));
   if(w>40&&hh>32)gg.append('text').attr('x',4).attr('y',26).attr('fill',claroCor(d.data.cor)?'#0E1C52':'#fff').attr('opacity',.85).style('font','500 10px "IBM Plex Mono"').text(b.fichas?N(d.value):R(d.value))});
  lv.on('mousemove',(e,d)=>{const cc=conta(d.data.fi);showTip(e,`<b>${E(d.data.nome)}</b><br>${E(b.t)}: ${b.fichas?N(d.value)+' fichas':'<span class=n>'+R(d.value)+'</span>'}${cc.n?`<br><span style="color:${corG(cc.g)}">● ${cc.n} ficha(s) no filtro</span>`:''}<br><small>clique: abre este ponto</small>`)}).on('mouseleave',hideTip)
   .on('click',(e,d)=>{hideTip();const no=d.data.no&&d.data.no();if(no){const ex=byId.get(no.id);selecionar(ex||no,!!ex)}})});
}
function lista(fs){const el=$('#lista');const l=(S.lista||fs||fichasFoco()).filter(passa).sort((a,b)=>F[a].cd-F[b].cd||F[a].gr-F[b].gr);const min=el.classList.contains('min');
 el.innerHTML=`<h4><span>Trilha de alertas ${S.lista?'<small style="font:500 12px var(--f-b);color:#47557F">· bloco escolhido <button class="mais" id="tudoL" style="display:inline;margin:0 0 0 6px;padding:1px 8px">ver todas</button></small>':''}</span><span><span class="n" style="font-size:13px">${N(l.length)} fichas</span> ${min?'▴':'▾'}</span></h4>`+
  l.slice(0,S.lim).map(i=>{const f=F[i];const c=f.cd?SDC:GC[f.gr];return`<div class="ficha"><i style="background:${c}"></i><div>${E(f.tit)}<small><b style="color:${c}">${f.cd?'sem dado':GN[f.gr]}</b> · ${ETN[f.et]} · ${E(TEMA[f.tema]||f.tema)} · ${f.secs.length?E(f.secs.slice(0,2).map(secNome).join(', '))+(f.secs.length>2?' e outras':''):'Município inteiro'} · ${f.ms.length?(f.ms.length>2?ml(f.ms[0])+' a '+ml(f.ms[f.ms.length-1]):f.ms.map(ml).join(', ')):'exercício'}</small><div class="det"><b>Como está:</b> ${E(f.txt)}<br><span class="n" style="font-size:11px;color:#47557F">${E(f.cod)}</span></div></div></div>`}).join('')+(l.length>S.lim?`<button class="mais" id="maisL">Mostrar mais ${Math.min(60,l.length-S.lim)}</button>`:'');
 el.querySelector('h4').onclick=e=>{if(e.target.id==='tudoL'){S.lista=null;lista(fs);return}el.classList.toggle('min');lista(fs)};
 el.querySelectorAll('.ficha').forEach(x=>x.onclick=()=>x.classList.toggle('on'));const m=$('#maisL');if(m)m.onclick=()=>{S.lim+=60;lista(fs)}}

/* =================== faixa de alertas, abas, tempo =================== */
// A linha dos alertas (31/12/2026, sem barra de rolagem): mostra os temas que cabem, os de mais fichas e os
// escolhidos primeiro; todos os temas, por etapa, ficam na caixa "todos". A gravidade e a condição ficam à direita.
function faixa(){const el=$('#alertas');const aberta=!!el.querySelector('.tp-mais[open]'),foco=el.contains(document.activeElement)?['t','g','c'].map(k=>document.activeElement.dataset[k]!=null&&`${document.activeElement.closest('.caixa')?'.caixa ':''}[data-${k}="${document.activeElement.dataset[k]}"]`).find(Boolean):null;
 const base=F.filter(f=>S.grav.has(f.gr)&&S.cond.has(f.cd)&&(!f.ms.length||f.ms.some(m=>m>=S.a&&m<=S.b)));const cT=d3.rollup(base,v=>v.length,f=>f.tema);
 const temas=Object.keys(TEMA).filter(t=>fTema.has(t)).sort((a,b)=>TEMA_ET[a]-TEMA_ET[b]);
 const chip=t=>`<button type="button" class="chip ${S.temas.has(t)?'on':''} ${cT.get(t)?'':'zero'}" aria-pressed="${S.temas.has(t)}" data-t="${t}" title="${ETN[TEMA_ET[t]]}"><i style="background:${ETC[TEMA_ET[t]]}"></i>${TEMA[t]}<b>${N(cT.get(t)||0)}</b></button>`;
 const gc=GN.map((g,i)=>`<button type="button" class="chip ${S.grav.has(i)?'on':''}" aria-pressed="${S.grav.has(i)}" data-g="${i}"><i style="background:${GC[i]}"></i>${g}</button>`).join('')+`<button type="button" class="chip ${S.cond.has(0)?'on':''}" aria-pressed="${S.cond.has(0)}" data-c="0"><i style="background:#E07B00;border-radius:2px"></i>alerta</button><button type="button" class="chip ${S.cond.has(1)?'on':''}" aria-pressed="${S.cond.has(1)}" data-c="1"><i style="background:${SDC};border-radius:2px"></i>sem dado</button>`;
 el.innerHTML=`<span class="rot">Alertas</span><details class="tp-mais"${aberta?' open':''}><summary>${S.temas.size?S.temas.size+' de ':'Todos os '}${temas.length} temas</summary><div class="caixa">${[0,1,2,3,4,5].map(e=>[e,temas.filter(t=>TEMA_ET[t]===e)]).filter(x=>x[1].length).map(([e,ts])=>`<div style="--c:${ETC[e]}"><b class="tit">${ETN[e]}</b><div class="chips">${ts.map(chip).join('')}</div></div>`).join('')}<div><b class="tit">Gravidade e condição</b><div class="chips">${gc}</div></div></div></details><div class="chips temas">${temas.map(chip).join('')}</div><span class="div"></span><div class="chips gc">${gc}</div>`+
  (filtroAtivo()?'<button type="button" class="limpar" id="limpa">limpar filtro</button>':'');
 const sai=temas.slice().sort((a,b)=>S.temas.has(a)-S.temas.has(b)||(cT.get(a)||0)-(cT.get(b)||0)),faixaT=el.querySelector('.temas');
 while(sai.length&&el.scrollWidth>el.clientWidth+1){const b=faixaT.querySelector(`[data-t="${sai.shift()}"]`);if(b)b.remove()}
 el.querySelectorAll('[data-t]').forEach(b=>b.onclick=()=>{const t=b.dataset.t;S.temas.has(t)?S.temas.delete(t):S.temas.add(t);tudo(false)});
 el.querySelectorAll('[data-g]').forEach(b=>b.onclick=()=>{const g=+b.dataset.g;if(S.grav.has(g)&&S.grav.size>1)S.grav.delete(g);else S.grav.add(g);tudo(false)});
 el.querySelectorAll('[data-c]').forEach(b=>b.onclick=()=>{const c=+b.dataset.c;if(S.cond.has(c)&&S.cond.size>1)S.cond.delete(c);else S.cond.add(c);tudo(false)});
 const l=$('#limpa');if(l)l.onclick=()=>{S.temas.clear();S.grav=new Set([0,1,2]);S.cond=new Set([0,1]);tudo(false)};
 const f=foco&&el.querySelector(foco);if(f)f.focus()}
// Os botões do topo já vêm prontos na página (pagina.trilha, em Python): aqui só a aba atual e as contagens.
function abas(){const cnt=a=>{const fi=a.et!=null?fEt.get(a.et)||[]:a.id==='inicio'||a.id==='desconf'?F.map(f=>f.i):a.id==='cruzamento'?uniq(...D.grupos.map((g,gi)=>NO.grupo(gi).fi)):null;return fi?fi.filter(passa).length:null};
 document.querySelectorAll('#fluxo [data-aba]').forEach(b=>{const a=ABA(b.dataset.aba);if(!a)return;S.aba===a.id?b.setAttribute('aria-current','step'):b.removeAttribute('aria-current');const n=cnt(a);b.querySelector('.cnt').innerHTML=n==null?'':N(n)+'<span class="sr"> alertas no período</span>'})}
document.querySelectorAll('.topo a[data-aba]').forEach(b=>{if(ABA(b.dataset.aba))b.onclick=e=>{if(e.ctrlKey||e.metaKey||e.shiftKey)return;e.preventDefault();trocaAba(b.dataset.aba)}});
function trocaAba(id){if(!ABA(id))return;S.aba=id;try{history.replaceState(null,'','#'+id)}catch(e){}S.sel=null;S.pilha=[];S.lista=null;S.lim=60;tr=d3.zoomIdentity;d3.select(cv).call(zoom.transform,tr);nodes=[];abas();montarConst();mosaico()}
function tudo(reconst){S.lista=null;abas();faixa();if(reconst)montarConst(false);else desenhar();mosaico()}
let tl,brushG,brush,xT,tocando=null;
function tempo(){const svg=d3.select('#tl');svg.selectAll('*').remove();const w=svg.node().clientWidth,h=96,m={l:16,r:16,t:12,b:20};
 const emp=D.meses.map((_,i)=>d3.sum(Object.values(D.X),mm=>(mm[i]||[0])[0])),con=D.meses.map((_,i)=>d3.sum(D.cont.filter(c=>c[0]===i),c=>c[4])),fic=D.meses.map((_,i)=>F.filter(f=>f.ms.includes(i)).length);
 xT=d3.scaleBand().domain(d3.range(D.meses.length)).range([m.l,w-m.r]).padding(.2);const y=d3.scaleLinear().domain([0,d3.max(emp)]).range([h-m.b,m.t]);const yc=d3.scaleSqrt().domain([0,d3.max(con)]).range([h-m.b,m.t]);
 svg.append('g').selectAll('rect').data(emp).join('rect').attr('x',(d,i)=>xT(i)).attr('width',xT.bandwidth()).attr('y',d=>y(Math.max(0,d))).attr('height',d=>Math.max(0,h-m.b-y(Math.max(0,d)))).attr('fill','#2A3A78').attr('rx',2);
 svg.append('g').selectAll('rect').data(fic).join('rect').attr('x',(d,i)=>xT(i)).attr('width',xT.bandwidth()).attr('y',h-m.b-3).attr('height',d=>d?3:0).attr('fill','#E2580F');
 svg.append('path').datum(con).attr('fill','none').attr('stroke','#F5B82E').attr('stroke-width',1.5).attr('d',d3.line().x((d,i)=>xT(i)+xT.bandwidth()/2).y(d=>yc(d)).curve(d3.curveMonotoneX));
 D.meses.forEach((mm,i)=>{if(mm.endsWith('-01')||mm.endsWith('-07'))svg.append('text').attr('x',xT(i)).attr('y',h-5).attr('fill','#9AA6CF').attr('font-size',10).attr('font-family','IBM Plex Mono').text(mm.endsWith('-01')?mm.slice(0,4):'jul')});
 svg.append('text').attr('x',w-m.r).attr('y',11).attr('text-anchor','end').attr('fill','#9AA6CF').attr('font-size',10.5).text('barras: empenhado · linha dourada: contratado · traço laranja: mês com fichas');
 svg.append('g').selectAll('rect').data(D.meses).join('rect').attr('x',(d,i)=>xT(i)).attr('width',xT.step()).attr('y',m.t).attr('height',h-m.t-m.b).attr('fill','transparent').on('mousemove',(e,d)=>{const i=D.meses.indexOf(d);showTip(e,`<b>${ml(i)}</b><br>empenhado <span class=n>${R(emp[i])}</span><br>contratado <span class=n>${R(con[i])}</span><br>fichas do mês <span class=n>${N(fic[i])}</span>`)}).on('mouseleave',hideTip);
 brush=d3.brushX().extent([[m.l,m.t-4],[w-m.r,h-m.b+2]]).on('end',e=>{if(!e.sourceEvent)return;if(!e.selection){periodo(0,LAST);return}const[a0,a1]=e.selection;const ix=d3.range(D.meses.length).filter(i=>xT(i)+xT.bandwidth()>a0&&xT(i)<a1);if(ix.length)periodo(ix[0],ix[ix.length-1])});
 brushG=svg.append('g').call(brush);brushG.selectAll('.selection').attr('fill','#F5B82E').attr('fill-opacity',.14).attr('stroke','#F5B82E');
 if(!(S.a===0&&S.b===LAST))brushG.call(brush.move,[xT(S.a),xT(S.b)+xT.bandwidth()])}
function periodo(a,b,mover){S.a=a;S.b=b;$('#per').textContent=`${ml(a)} a ${ml(b)}`;A=soma();if(mover)brushG.call(brush.move,[xT(a),xT(b)+xT.bandwidth()]);tudo(true)}
$('#play').onclick=()=>{if(tocando){clearInterval(tocando);tocando=null;$('#play').textContent='▶';return}$('#play').textContent='❚❚';let i=0;tocando=setInterval(()=>{periodo(0,i,true);if(++i>LAST){clearInterval(tocando);tocando=null;$('#play').textContent='▶'}},700)};

/* divisor arrastável */
(()=>{const dv=$('#divisor'),mos=$('#mos');let ini=null;dv.addEventListener('pointerdown',e=>{ini={x:e.clientX,w:mos.getBoundingClientRect().width};dv.setPointerCapture(e.pointerId)});
 dv.addEventListener('pointermove',e=>{if(!ini)return;const w=Math.max(340,Math.min(innerWidth-320,ini.w-(e.clientX-ini.x)));mos.style.width=w+'px';tamanho();desenhar()});
 dv.addEventListener('pointerup',()=>{ini=null;mosaico()});
 dv.addEventListener('keydown',e=>{const w=mos.getBoundingClientRect().width;if(e.key==='ArrowLeft'){mos.style.width=(w+40)+'px'}if(e.key==='ArrowRight'){mos.style.width=Math.max(340,w-40)+'px'}tamanho();desenhar();mosaico()})})();
$('#abreCons').onclick=e=>{e.preventDefault();$('#gav').classList.add('on')};$('#fechaCons').onclick=()=>$('#gav').classList.remove('on');
addEventListener('keydown',e=>{if(e.target.tagName==='INPUT'||!D.meses.length)return;if(e.key==='Escape'){if(S.sel)selecionar(null);$('#gav').classList.remove('on')}const k=+e.key;if(k>=1&&k<=6)trocaAba(ABAS.find(a=>a.et===k-1).id);if(e.key==='0')trocaAba('inicio')});
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('[data-copiar]');if(b&&navigator.clipboard)navigator.clipboard.writeText(b.dataset.copiar).then(()=>{b.textContent='copiado'}).catch(()=>{})});
addEventListener('hashchange',()=>{const h=decodeURIComponent(location.hash.slice(1));if(D.meses.length&&ABA(h)&&h!==S.aba)trocaAba(h)});
let rz;addEventListener('resize',()=>{if(!D.meses.length)return;clearTimeout(rz);rz=setTimeout(()=>{faixa();tamanho();tempo();montarConst(false);mosaico()},150)});

/* início */
// Sem nenhum mês no banco (site gerado antes da primeira coleta), a tela diz isso e não desenha (revisão de 22/12/2026).
if(!D.meses.length){$('#palco').innerHTML='<p style="color:#E9EDFB;padding:32px;font-size:16px">Ainda não há mês coletado no banco: a Constelação e o Mosaico aparecem depois da primeira coleta.</p>';$('#alertas').style.display='none'}
else{tamanho();$('#per').textContent=`${ml(S.a)} a ${ml(S.b)}`;abas();faixa();tempo();montarConst();mosaico();}
setTimeout(()=>{const d=$('#dica');if(d)d.style.opacity=0},9000);
