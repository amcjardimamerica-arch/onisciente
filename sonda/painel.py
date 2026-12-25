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
    doc = json.loads(j["exploration"]["explorationContent"]["explorationDocument"])
    print("DOC", {k: type(v).__name__ for k, v in doc.items()})
    def campos(x, ac):
        if isinstance(x, dict):
            if "Property" in x and "Expression" in x:
                e = x["Expression"].get("SourceRef", {}); ac.append((e.get("Entity") or e.get("Source"), x["Property"]))
            for v in x.values(): campos(v, ac)
        elif isinstance(x, list):
            for v in x: campos(v, ac)
        return ac
    def anda(x, cam=""):
        """As paginas e os quadros, onde estiverem."""
        if isinstance(x, dict):
            if "visual" in x and isinstance(x["visual"], dict) and "visualType" in x["visual"]:
                v = x["visual"]; f = list(dict.fromkeys(campos(v.get("query", {}), [])))
                if f: print("  V", v["visualType"], "oculto" if x.get("isHidden") else "", f, "FILTRO", list(dict.fromkeys(campos(x.get("filterConfig", {}), [])))[:0])
                return
            if "displayName" in x and "height" in x: print("== PAG", x["displayName"], x.get("visibility", "visivel"), json.dumps(x.get("filterConfig", {}), ensure_ascii=False)[:400])
            for v in x.values(): anda(v)
        elif isinstance(x, list):
            for v in x: anda(v)
    anda(doc)
