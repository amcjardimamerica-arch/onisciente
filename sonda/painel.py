"""Sonda: os dados que o painel público de emendas da Prefeitura mostra a qualquer visitante. Só lê."""
import base64, gzip, html, json, re, urllib.request, uuid
from urllib.parse import urlparse, parse_qs, unquote
PAGINA = "https://www.goiania.go.gov.br/sing_transparencia/painel-emendas-parlamentares-2026/"
UA = {"User-Agent": "Mozilla/5.0 (Onisciente; leitura de dados publicos)"}
def abrir(url, cab=None, corpo=None):
    r = urllib.request.Request(url, headers={**UA, **(cab or {})}, data=corpo)
    with urllib.request.urlopen(r, timeout=90) as x:
        b = x.read()
        return x.status, gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b
st, b = abrir(PAGINA); t = html.unescape(b.decode("utf-8", "replace"))
print("pagina", st, len(b))
links = re.findall(r"https://app\.powerbi\.com/view\?r=[^\"'\s<>]+", t)
print("paineis", len(links), [l[:45] for l in links])
print("iframes", re.findall(r"<iframe[^>]+src=[\"']([^\"']{0,90})", t))
for l in dict.fromkeys(links):
    r = parse_qs(urlparse(l).query)["r"][0]
    d = json.loads(base64.b64decode(r + "=" * (-len(r) % 4)))
    st, b = abrir(l); v = b.decode("utf-8", "replace")
    m = re.search(r"resolvedClusterUri\s*=\s*'([^']+)'", v) or re.search(r"https://wabi-[a-z0-9-]+\.analysis\.windows\.net", v)
    uri = m.group(1) if m and m.groups() else (m.group(0) if m else "")
    print("view", st, len(v), uri)
    api = uri.rstrip("/").replace("-redirect", "-api")
    cab = {"X-PowerBI-ResourceKey": d["k"], "ActivityId": str(uuid.uuid4()), "RequestId": str(uuid.uuid4()), "Accept": "application/json"}
    st, b = abrir(f"{api}/public/reports/{d['k']}/modelsAndExploration?preferReadOnlySession=true", cab)
    j = json.loads(b); print("modelo", st, len(b), list(j))
    for mm in j["models"]: print("MODELO", {k: mm.get(k) for k in ("id", "dbName", "LastRefreshTime", "lastRefreshTime", "displayName")})
    for s in j["exploration"]["sections"]:
        print("== PAGINA", s.get("displayName"), {k: (v if isinstance(v, (int, str)) and len(str(v)) < 200 else type(v).__name__) for k, v in s.items()})
        for vc in s["visualContainers"]:
            print("  K", list(vc), flush=True)
            for k in ("query", "singleVisual", "visual", "config"):
                q = vc.get(k)
                if isinstance(q, str): q = json.loads(q)
                if q: print("  V", k, json.dumps(q, ensure_ascii=False)[:1800])
