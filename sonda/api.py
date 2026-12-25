import json,urllib.request,urllib.error,re
def g(u,n=1500):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (compatible; dados-abertos)'}),timeout=60) as r: return r.status,r.read().decode('utf-8','replace')
    except urllib.error.HTTPError as e: return e.code,e.read(200).decode('utf-8','replace')
    except Exception as e: return None,repr(e)
i=json.load(open('sonda/id.json')); out=[]
s,b=g(f'https://mapaosc.ipea.gov.br/detalhar/{i}'); out.append(f'detalhar {s} {len(b)}\n'+'\n'.join(sorted(set(re.findall(r'["\'`]([^"\'`\s]*api/[^"\'`\s]*)',b)))[:80])+'\n'+'\n'.join(re.findall(r'<script[^>]+src="([^"]+)"',b)))
for js in re.findall(r'<script[^>]+src="([^"]+)"',b):
    if 'google' in js or 'cdn' in js: continue
    u=js if js.startswith('http') else 'https://mapaosc.ipea.gov.br/'+js.lstrip('/')
    s2,b2=g(u); out.append(f'{u} {s2} {len(b2)} '+' '.join(sorted(set(re.findall(r'api/[A-Za-z_/\-]+',b2)))[:80]))
for e in ['cabecalho','dados_gerais','descricao','areas_atuacao','certificados','certificado','relacoes_trabalho','relacoes_trabalho_governanca','governanca','quadro_societario','contato','localizacao','participacao_social','objetivos','recursos']:
    s,b=g(f'https://mapaosc.ipea.gov.br/api/api/osc/{e}/{i}'); out.append(f'== {e} {s}\n{b[:900]}')
open('sonda/saida/api.txt','w').write('\n'.join(out))
