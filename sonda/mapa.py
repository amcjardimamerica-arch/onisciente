import csv,io,json,re,sys,time,urllib.request
from pathlib import Path
B='https://mapaosc.ipea.gov.br/'
ARQ={'base':'download/20260806_MOSC_baseDivulgacao.csv','dic':'arquivos/subitems/4038-dicionario-de-dados-mapa-oscs.xlsx','area':'download/area_subarea.xlsx',
'cons':'arquivos/subitems/4600-conselhoconferencia.xls','ceb_edu':'arquivos/subitems/8420-cebaseducacao.xlsx','ceb_sau':'arquivos/subitems/1434-cebassaude.xlsx','ceb_suas':'arquivos/subitems/7684-cebassuas.xlsx',
'tit':'arquivos/subitems/6793-certificadolistaantiga.xls','proj':'arquivos/subitems/4168-baseprojetososcantiga.xlsx','rec':'arquivos/subitems/4786-recursososc.xls','dic2':'download/Dicionario_Dados.xls'}
alvo=set(json.load(open('sonda/alvo.json')))
k=sys.argv[1]; t=time.time()
p=Path('/tmp/a'+Path(ARQ[k]).suffix)
for n in range(6):
    try:
        with urllib.request.urlopen(urllib.request.Request(B+ARQ[k],headers={'User-Agent':'Mozilla/5.0 (compatible; dados-abertos)'}),timeout=90) as r, open(p,'wb') as f:
            lm=r.headers.get('Last-Modified')
            while (b:=r.read(1<<20)): f.write(b)
        break
    except Exception as e:
        print(n,repr(e),flush=True); time.sleep(10*(n+1))
else: sys.exit(1)
print(k,p.stat().st_size,lm,round(time.time()-t))
def cel(v):
    if v is None: return ''
    if isinstance(v,float) and v==int(v): v=int(v)
    return str(v).strip()
def linhas():
    if p.suffix=='.csv':
        raw=open(p,'rb').read(200000); enc='utf-8'
        try: raw[:199000].decode('utf-8')
        except UnicodeDecodeError as e:
            if e.start<198000: enc='latin-1'
        cab=raw.decode(enc,'replace').split('\n')[0]; sep=max(';,|\t',key=cab.count)
        for l in csv.reader(open(p,encoding=enc,errors='replace',newline=''),delimiter=sep): yield 'csv',l
    elif p.suffix=='.xlsx':
        import openpyxl
        w=openpyxl.load_workbook(p,read_only=True)
        for s in w: 
            for l in s.iter_rows(values_only=True): yield s.title,[cel(v) for v in l]
    else:
        import xlrd
        try: w=xlrd.open_workbook(p)
        except Exception as e:
            print('xls?',e,open(p,'rb').read(300)); return
        for s in w.sheets():
            for i in range(s.nrows): yield s.name,[cel(v) for v in s.row_values(i)]
out={'arquivo':ARQ[k],'last_modified':lm,'cab':{},'linhas':[],'n':0}; tudo=k.startswith('dic')
for ab,l in linhas():
    out['n']+=1
    c=out['cab'].setdefault(ab,[])
    if len(c)<3: c.append(l)
    if tudo: out['linhas'].append(l); continue
    for v in l:
        d=re.sub(r'\D','',v) if 8<=len(v)<=20 else ''
        if len(d) in (12,13,14) and d.zfill(14) in alvo: out['linhas'].append([ab]+l); break
json.dump(out,open(f'sonda/saida/{k}.json','w'),ensure_ascii=False)
print(out['n'],len(out['linhas']),round(time.time()-t)); print(json.dumps(out['cab'],ensure_ascii=False)[:3000])
