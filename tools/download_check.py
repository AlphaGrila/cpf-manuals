"""Download check (19 Dec 2026): try the catalogue links that have spaces in their address with the manuals
reader's own downloader and report whether each opens as a PDF. Free, saves nothing."""
import io
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import manual_reader as mr  # noqa: E402
from supabase_client import db  # noqa: E402
from pypdf import PdfReader  # noqa: E402

rows = db.select("staging_documents", "holder,title,source_url", {"source_kind": "eq.supplier_pdf",
                 "source_url": "like.* *"}, limit=100)
ok = 0
for r in rows:
    try:
        data = mr.get(r["source_url"], cap=80_000_000)
        pages = len(PdfReader(io.BytesIO(data), strict=False).pages)
        ok += 1
        print(f"OK      {pages:4d} pages  {r['holder'][:30]:30} {r['source_url'][:90]}", flush=True)
    except Exception as e:
        print(f"FAILED  {str(e)[:60]:60} {r['holder'][:30]:30} {r['source_url'][:90]}", flush=True)
print(f"\n{ok} of {len(rows)} catalogues with spaces in their address now download and open")
