import re, sys, json
sys.path.insert(0, ".")
import site_probe as sp
_, js = sp.get("https://corvetteguys.myconvermax.com/static/search.min.js", 8_000_000)
for m in list(re.finditer(r"[(,]Fo[,)]", js))[:6]:
    print(f"[Fo] ...{js[max(0,m.start()-400):m.end()+400]!r}")
for u in ["https://corvetteguys.myconvermax.com/ymm/fitments.json",
          "https://corvetteguys.myconvermax.com/ymm/fitments.json?field=Make",
          "https://corvetteguys.myconvermax.com/ymm/fitments.json?Year=1967"]:
    try:
        _, b = sp.get(u, 3_000_000); print("\nURL", u, len(b), b[:800])
    except Exception as e:
        print("URL", u, "failed", e)
