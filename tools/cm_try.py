import json, sys
sys.path.insert(0, ".")
import site_probe as sp
base = "https://corvetteguys.myconvermax.com/search.json?pageSize=0"
def facets(u):
    try:
        _, b = sp.get(u, 5_000_000); d = json.loads(b)
    except Exception as e:
        print(u, "failed", e); return {}
    return {f["FieldName"]: [v["Value"] for v in f.get("Values", [])] for f in d.get("Facets", [])}, d.get("TotalHits")
f, n = facets(base)
print("fields:", list(f)); print("hits", n)
for k in ("Make", "Model", "Year"):
    print(k, len(f.get(k, [])), f.get(k, [])[:15])
for v in ["&selection=Make:Chevrolet", "&Make=Chevrolet", "&facet.Make=Chevrolet", "&selection=Make%3AChevrolet&selection=Year%3A1967"]:
    r = facets(base + v)
    if r:
        ff, nn = r
        print("\nTRY", v, "hits", nn, "models", len(ff.get("Model", [])), ff.get("Model", [])[:12], "makes", ff.get("Make", [])[:5])
