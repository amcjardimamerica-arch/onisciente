import json,urllib.request,urllib.error
UA={'User-Agent':'Mozilla/5.0 (compatible; dados-abertos)'}
def g(u,h=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers={**UA,**(h or {})}),timeout=40) as r: return r.status,dict(r.headers),r.read(4000).decode('utf-8','replace')
    except urllib.error.HTTPError as e: return e.code,{},e.read(300).decode('utf-8','replace')
    except Exception as e: return None,{},repr(e)
out=[]
for u in ['https://mapaosc.ipea.gov.br/','https://mapaosc.ipea.gov.br/base-dados','https://mapaosc.ipea.gov.br/robots.txt','https://mapaosc.ipea.gov.br/api/api/search/osc/autocomplete/00799205000189/10/0','https://mapaosc.ipea.gov.br/api/api/osc/cabecalho/00799205000189','https://mapaosc.ipea.gov.br/api/documentation','https://dadosabertos.ipea.gov.br/','https://dados.gov.br/dados/conjuntos-dados/mapa-das-organizacoes-da-sociedade-civil']:
    s,h,b=g(u); out.append(f'== {u}\n{s} {h.get("Content-Type")}\n{b[:2500]}\n')
open('sonda/saida/osc.txt','w').write('\n'.join(out))
