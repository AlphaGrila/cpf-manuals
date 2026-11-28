import re, sys
sys.path.insert(0, ".")
import site_probe as sp
_, js = sp.get("https://corvetteguys.myconvermax.com/static/search.min.js", 8_000_000)
print("len", len(js))
for pat in [r"search\.json", r"selection", r"fitments?\.json", r"\.json\?", r"vehicle\.json", r"/api/"]:
    for m in list(re.finditer(pat, js))[:5]:
        print(f"[{pat}] ...{js[max(0,m.start()-200):m.end()+200]!r}")
