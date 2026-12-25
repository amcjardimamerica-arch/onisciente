import json,sys,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'.')
from onisciente.coletores import cnpj as rf
from pathlib import Path
porta=rf.portas()[0]; u=porta.url('2026-12','Estabelecimentos0.zip'); t=time.time()
def pega(a,b,d):
    for n in range(8):
        try:
            tem=d.stat().st_size if d.exists() else 0
            if tem>=b-a+1: return
            with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'onisciente/1.0',**porta.cabecalhos,'Range':f'bytes={a+tem}-{b}'}),timeout=120) as r, open(d,'ab') as f:
                assert r.status==206, r.status
                while (x:=r.read(1<<20)): f.write(x)
        except AssertionError: raise
        except Exception as e: print(a,n,repr(e),flush=True); time.sleep(8*(n+1))
    if d.stat().st_size<b-a+1: raise RuntimeError(a)
T=2354172516; N=8; p=T//N+1; fs=[Path(f'/tmp/p{i}') for i in range(N)]
with ThreadPoolExecutor(N) as ex: list(ex.map(lambda i:pega(i*p,min(T,(i+1)*p)-1,fs[i]),range(N)))
z=Path('/tmp/x.zip')
with open(z,'wb') as o:
    for f in fs:
        with open(f,'rb') as i:
            while (x:=i.read(1<<24)): o.write(x)
        f.unlink()
print(z.stat().st_size,round(time.time()-t),flush=True)
alvo=set(json.load(open('sonda/alvo.json'))); bas={c[:8] for c in alvo}; out=[]
for e in rf.linhas_do_zip(z,rf.ESTABELECIMENTOS,bas):
    c=rf.so_cnpj(e['cnpj_basico']+e['cnpj_ordem']+e['cnpj_dv'])
    if c in alvo:
        r=rf._registro_estabelecimento(e,None,None,{},rf.FONTE_BASE,'2026-12','2026-12-25'); out.append({k:r[k] for k in ('cnpj','email','telefone')})
json.dump(out,open('sonda/saida/est0.json','w'),ensure_ascii=False); print(len(out),round(time.time()-t))
