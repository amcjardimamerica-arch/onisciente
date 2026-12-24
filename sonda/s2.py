"""Exportação CSV de cada consulta do TransWeb: ano inteiro (sem mês) e mês a mês."""
import gzip,json,time,re,sys
from pathlib import Path
from onisciente.coletores.base import ler
from onisciente.coletores import goiania_transweb as g
out=Path('sonda/saida2'); out.mkdir(exist_ok=True,parents=True); idx=[]
B='https://www10.goiania.go.gov.br/TransWeb/'
def exportar(pag,sel,rot,formato='CSV'):
    r={'pag':pag,'rot':rot,'sel':sel}
    a=ler(B+pag,tempo=90)
    if not a.ok: r['erro']=a.erro; return r
    fs=[f for f in g.formularios(a.conteudo) if f.achar(['wtselExportar'])]
    if not fs: r['erro']='sem formulario'; return r
    f=fs[0]; v={}
    for campo,val in sel.items():
        n=f.achar([campo]); 
        if n is None: r['erro']='campo '+campo; return r
        ops=f.opcoes.get(n) or []
        if val is None: v[n]=ops[0][0]
        else:
            c=[o for o,t in ops if t.strip()==str(val)]
            if not c: r['erro']=f'opcao {campo}={val}'; return r
            v[n]=c[0]
    e=f.achar(['wtselExportar']); v[e]=f.valor_de_opcao(e,formato)
    corpo=f.envio(v,botao=f.botao(['wtbtnExportar'])); corpo['__EVENTTARGET']=''
    for k in('__AJAX','__AJAXEVENT'): corpo.pop(k,None)
    t0=time.time(); l=ler(B+pag,formulario=corpo,tempo=150)
    n=re.sub(r'\W+','_',pag+'_'+rot); (out/f'{n}.gz').write_bytes(gzip.compress(l.conteudo[:8_000_000]))
    txt=l.conteudo[:3000].decode('utf-8','replace')
    r.update(ok=l.ok,http=l.http,erro=l.erro,bytes=len(l.conteudo),linhas=l.conteudo.count(b'\n'),seg=round(time.time()-t0,1),ini=(g.motivo_da_resposta(l.conteudo) if '<html' in txt.lower() or '<!doc' in txt.lower() else txt[:500]))
    return r
P=[('Portal_DespesasOrdemCronologica.aspx',{'wtcboMes':None,'wtcboAno':2025},'2025'),
('Portal_DespesasOrdemCronologica.aspx',{'wtcboMes':'Novembro','wtcboAno':2026},'2026-11'),
('Portal_DespesasTransferencias.aspx',{'wtcboMes':None,'wtcboAno':2026},'2026'),
('Portal_DespesasTransferencias.aspx',{'wtcboMes':None,'wtcboAno':2024},'2024'),
('Portal_AcordoseParcerias.aspx',{'wtcboMes':None,'wtcboAno':None},'tudo'),
('Portal_AcordoseParcerias.aspx',{'wtcboMes':None,'wtcboAno':2026},'2026'),
('Portal_DividaAtiva.aspx',{'wt23':2025},'2025'),('Portal_DividaAtiva.aspx',{'wt23':2024},'2024'),
('Portal_ListaSancoes.aspx',{'wtcboMes':None,'wt88':2033},'2033'),
('Portal_ContratoseConveniosFiscais.aspx',{'wtcboMes':None,'wtcboAno':2026},'2026'),
('Portal_ContratoseConveniosFiscais.aspx',{'wtcboMes':'Outubro','wtcboAno':2026},'2026-10'),
('Portal_ProcessosAquisicao.aspx',{'wtcboAno':2025},'2025'),
('Portal_DiariasPassagens.aspx',{'wtcboMes':None,'wtcboAno':2026},'2026'),
('Portal_DiariasPassagens.aspx',{'wtcboMes':None,'wtcboAno':2025},'2025'),
('Portal_ContratoseConvenios.aspx',{'wtcboOrgao':None},'tudo'),
('Portal_Licitacoes.aspx',{'wtcboMes':None,'wtcboAno':2026},'2026'),
('Portal_Licitacoes.aspx',{'wtcboMes':None,'wtcboAno':2024},'2024'),
('Portal_Receitas.aspx',{'wtcboMes':None,'wtcboAno':2026},'2026'),
('Portal_Receitas.aspx',{'wtcboMes':'Novembro','wtcboAno':2026},'2026-11'),
('portal_despesasemergencial.aspx',{'wtcboOrgao':None},'tudo')]
for p,s,r in P:
    with g.contextmanager(g.sessao_de_cookies)() if not hasattr(g.sessao_de_cookies,'__wrapped__') else g.sessao_de_cookies():
        try: x=exportar(p,s,r)
        except Exception as e: x={'pag':p,'rot':r,'erro':repr(e)}
    idx.append(x); print(json.dumps(x,ensure_ascii=False)[:900],flush=True); time.sleep(1)
json.dump(idx,open(out/'indice.json','w'),ensure_ascii=False,indent=1)
