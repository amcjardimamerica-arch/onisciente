import re,gzip,json,sys,time,hashlib
from html import unescape
from urllib.parse import urljoin
from pathlib import Path
from onisciente.coletores.base import ler
out=Path('sonda/saida'); out.mkdir(exist_ok=True,parents=True)
idx=[]
def pegar(url,**k):
    l=ler(url,tempo=60,**k); n=hashlib.sha1((url+str(k)).encode()).hexdigest()[:10]
    (out/f'{n}.gz').write_bytes(gzip.compress(l.conteudo[:3_000_000]))
    idx.append({'arq':n,'url':url,'k':str(k)[:300],'ok':l.ok,'http':l.http,'erro':l.erro,'bytes':len(l.conteudo)}); print(idx[-1],flush=True); time.sleep(0.7); return l
links=[]
for p in (1,2):
    l=pegar(f'https://www.goiania.go.gov.br/wp-json/wp/v2/sing_transparencia?per_page=100&page={p}&_fields=link,title')
    if l.ok: links+= [(x['link'],x['title']['rendered']) for x in json.loads(l.texto)]
vistos=set(); mapa={}
for u,t in links:
    l=pegar(u); fr=[unescape(x) for x in re.findall(r'<iframe[^>]+src=["\']([^"\']+)',l.texto) if not re.search('youtube|vlibras|audima|google',x)]
    corpo=l.texto; i=corpo.find('<main'); hs=[unescape(h) for h in re.findall(r'href=["\']([^"\']+)',corpo[i:corpo.find('</main')])]
    mapa[u]={'titulo':t,'iframes':fr,'links':[h for h in hs if h.startswith('http')][:80]}
    for f in fr:
        f=urljoin(u,f)
        if f not in vistos: vistos.add(f); pegar(f)
for u in ['https://goiania.nucleogov.com.br/cidadao/','https://goiania.nucleogov.com.br/cidadao/outras_informacoes/acesso_automatizado']:
    l=pegar(u)
    for s in re.findall(r'<script[^>]+src=["\']([^"\']+)',l.texto):
        s=urljoin(u,s)
        if 'nucleogov' in s and s not in vistos: vistos.add(s); pegar(s)
json.dump({'mapa':mapa,'indice':idx},open(out/'indice.json','w'),ensure_ascii=False,indent=1)
