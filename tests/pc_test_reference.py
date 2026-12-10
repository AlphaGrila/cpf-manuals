"""Reference answers for the free PC test (9 Dec 2026): reads the same 10 pages with paid Gemini and Grok,
prints each reader's checked part numbers per page as JSON. Saves nothing. Cost: a few cents."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MR_HAIKU_USD", "0")
import gemini_client, xai_client
import manual_reader as mr
from compare_readers import kept, ask

data = json.load(open(os.path.join(os.path.dirname(__file__), "pc_test_pages.json")))
out = []
for p in data["pages"]:
    row = {"source": p["source"], "page": p["page"]}
    for name, fn in [("paid Gemini", gemini_client.paid_message), ("Grok", xai_client.message)]:
        try:
            row[name] = sorted(kept(ask(fn, p["text"]), p["text"]))
        except Exception as e:
            row[name] = None
            print(f"{name} failed on {p['source']} p{p['page']}: {str(e)[:80]}")
    print(f"{p['source'][:30]} p{p['page']}: paid Gemini {len(row['paid Gemini'] or [])}, Grok {len(row['Grok'] or [])}")
    out.append(row)
print("REFJSON " + json.dumps(out))
print(gemini_client.paid_summary()); print(xai_client.summary())
