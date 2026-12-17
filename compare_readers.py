"""Side-by-side test of the catalogue readers on the same pages (9 Dec 2026). Saves nothing.
Readers: free Gemini, Grok, and (when GEMINI_PAID_API_KEY is set) paid Gemini on the Flex tier.
16 Dec 2026: also Steve's PC (Gemma, free) when CR_PC=yes. The PC gets smaller pieces (CR_PC_PIECE characters,
default 2,500) because it allows itself 170 s per answer.

For CR_MANUALS manuals (parts catalogues, most-searched makes first; supplier PDFs and Archive books),
takes the CR_PAGES most parts-heavy pages of each, reads every page with both models, applies the same
check as the real reader (part number and a description word must be on the page), and prints how many
lines each kept, plus lines only one of them found.
"""
import os
import re
import time

os.environ.setdefault("MR_HAIKU_USD", "0")
import gemini_client
import manual_reader as mr
import pc_client
import xai_client
from supabase_client import db

N = int(os.environ.get("CR_MANUALS") or 5)
P = int(os.environ.get("CR_PAGES") or 4)


def kept(lines, page):
    sq, words = mr.squash(page), set(re.findall(r"[a-z]{4,}", page.lower()))
    out = set()
    for ln in lines:
        pn, desc = (ln.get("part_number") or "").strip(), (ln.get("description") or "").strip()
        if len(mr.squash(pn)) >= 4 and mr.squash(pn) in sq and any(w in words for w in re.findall(r"[a-z]{4,}", desc.lower())):
            out.add(mr.squash(pn))
    return out


PC_PIECE = int(os.environ.get("CR_PC_PIECE") or 2500)


def pc_message(system, user, max_tokens=8000):
    return pc_client.message(system, user, max_tokens=min(max_tokens, 4000), kind="catalogue reader test")


def ask(fn, page):
    out = []
    piece = PC_PIECE if fn is pc_message else 6000
    for i in range(0, min(len(page), 12000), piece):
        raw = fn(mr.SYSTEM, "Page text:\n\n" + page[i:i + piece + 100], max_tokens=8000)
        raw = re.sub(r"^```(json)?|```$", "", raw.strip()).strip()
        data = mr.json.loads(raw)
        out += [l for l in (data if isinstance(data, list) else data.get("lines", [])) if isinstance(l, dict)]
    return out


SECS = {}
READERS = [("free Gemini", gemini_client.message), ("Grok", xai_client.message)]
if gemini_client.paid_enabled():
    READERS.append(("paid Gemini", gemini_client.paid_message))
if os.environ.get("CR_PC", "").lower() in ("yes", "1", "true"):
    READERS.append(("PC", pc_message))
if os.environ.get("CR_ONLY"):
    READERS = [r for r in READERS if r[0] in os.environ["CR_ONLY"].split(",")]


def main():
    import demand_makes
    docs = db.select("staging_documents", "id,title,source_url,source_kind,brand_text,document_type",
                     {"validation_status": "eq.pending", "document_type": "eq.parts catalogue"}, limit=2000)
    docs.sort(key=lambda d: (demand_makes.tier(d.get("brand_text")), d.get("source_kind") != "supplier_pdf"))
    tot = {"pages": 0}
    used = 0
    for d in docs:
        if used >= N:
            break
        try:
            text = mr.pdf_text(d["source_url"]) if d["source_kind"] == "supplier_pdf" else mr.archive_text(d["source_url"].rsplit("/", 1)[1])[0]
        except Exception as e:
            print(f"  skip {d['title'][:60]}: {str(e)[:60]}")
            continue
        if not text:
            continue
        pages = text.split("\f") if "\f" in text else [text[i:i + 4000] for i in range(0, len(text), 4000)]
        best = sorted(range(len(pages)), key=lambda i: -len(mr.NUMBERISH.findall(pages[i].upper())))[:P]
        best = [i for i in best if len(mr.NUMBERISH.findall(pages[i].upper())) >= 5]
        if not best:
            continue
        used += 1
        print(f"\n{d['brand_text'][:20]:20} {d['title'][:70]}")
        for i in best:
            got = {}
            for name, fn in READERS:
                t0 = time.time()
                try:
                    got[name] = kept(ask(fn, pages[i]), pages[i])
                except Exception as e:
                    got[name] = None
                    print(f"    page {i + 1}: {name} failed ({str(e)[:60]})")
                SECS[name] = SECS.get(name, 0) + time.time() - t0
            ok = {k: v for k, v in got.items() if v is not None}
            union = set().union(*ok.values()) if ok else set()
            tot["pages"] += 1
            for k, v in ok.items():
                tot.setdefault(k, [0, 0, 0])
                tot[k][0] += len(v); tot[k][1] += len(union - v); tot[k][2] += 1
            print(f"    page {i + 1}: " + ", ".join(f"{k} {len(v)}" for k, v in ok.items())
                  + f" (all readers together {len(union)})")
    print(f"\nTOTAL over {tot['pages']} pages (checked lines = part number and a description word found on the page):")
    for k in [n for n, _ in READERS]:
        if k in tot:
            kept_n, missed, n = tot[k]
            print(f"  {k:12} read {n} pages, kept {kept_n} lines, missed {missed} lines another reader found, {SECS.get(k, 0) / max(1, n):.1f} s a page")
    print(xai_client.summary())
    print(gemini_client.summary())
    print(gemini_client.paid_summary())
    print(pc_client.summary())


if __name__ == "__main__":
    main()
