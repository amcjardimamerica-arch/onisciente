import json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,'.')
from onisciente.coletores import cnpj as rf
i=sys.argv[1]; mes='2026-12'
alvo=set(json.load(open('sonda/alvo.json'))); bas={c[:8] for c in alvo}
for porta in [rf.portas()[0]]*6:
    t=time.time(); d=Path(tempfile.mkdtemp())/'x.zip'
    ok,n,erro=rf.baixar(porta.url(mes,f'Estabelecimentos{i}.zip'),d,cabecalhos=porta.cabecalhos)
    print(porta.nome,ok,n,erro,round(time.time()-t),flush=True)
    if ok: break
    time.sleep(20)
if not ok: sys.exit(1)
out=[]
for e in rf.linhas_do_zip(d,rf.ESTABELECIMENTOS,bas):
    c=rf.so_cnpj(e['cnpj_basico']+e['cnpj_ordem']+e['cnpj_dv'])
    if c in alvo:
        r=rf._registro_estabelecimento(e,None,None,{},rf.FONTE_BASE,mes,'2026-12-25')
        out.append({k:r[k] for k in ('cnpj','email','telefone','nome_fantasia','situacao','cnaes_secundarios','matriz')})
json.dump(out,open(f'sonda/saida/est{i}.json','w'),ensure_ascii=False); print(len(out),sum(bool(x['email']) for x in out),round(time.time()-t))
