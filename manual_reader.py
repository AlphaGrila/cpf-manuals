"""
CPF - Read part lines out of freely posted manuals (24 Nov 2026)
================================================================
Fit system, Step 3. Takes manuals the finder put in staging_documents (Internet Archive),
downloads the text the Archive already made from the scans (free, no OCR cost), and reads
the part-number lines with the free Gemini model (Haiku as backup).

Every line is checked against the page before it is saved: the part number and at least
one word of its description must appear on that page. Lines that fail are dropped.
The manual is then added to the Knowledge Library (documents) with its source and page
count, and its lines go to manual_lines with page numbers.

Parts catalogues and interchange manuals first; shop and owner manuals later.
Run:  python manual_reader.py      (MR_LIMIT=5 manuals, MR_PAGES=40 pages each, MR_DRY=1)
"""
import json
import os
import re
import sys
import urllib.request

import gemini_client
import xai_client
if os.environ.get("ANTHROPIC_API_KEY"):
    from anthropic_client import claude
else:                                     # free-only copy: no Claude key, so no paid backup
    class _NoClaude:
        spent_usd = 0.0
        def message(self, *a, **k):
            raise RuntimeError("no Claude key: free-only")
    claude = _NoClaude()
from config import MODEL_CLASSIFIER

SYSTEM = """You read one page of a vehicle parts catalogue or interchange manual (scanned, so the text can be messy).
List every part line you can read: the part number, its description, and what it fits as printed (models, years, notes).
Copy part numbers EXACTLY as printed. Do not invent or complete anything. Skip lines without a part number.
Return JSON only: {"lines":[{"part_number":"...","description":"...","fits":"...","year_start":null,"year_end":null}]}"""
DOC_TYPE = {"parts catalogue": "parts_catalog", "interchange manual": "interchange",
            "shop manual": "workshop_manual", "owner manual": "owners_manual"}
NUMBERISH = re.compile(r"\b(?=[A-Z0-9.\- ]{4,20}\b)(?=[^ ]*\d)[A-Z0-9]{1,5}[-. ]?[A-Z0-9]{2,7}(?:[-. ][A-Z0-9]{1,4}){0,2}\b")


def get(url, cap=8_000_000, tries=4):
    import time
    import urllib.parse
    # 19 Dec 2026: suppliers' catalogue links often have spaces ("/files/Trade Pricelist 2026.pdf"); unencoded they
    # failed with "URL can't contain control characters", about half the PC lane's catalogues every run
    url = urllib.parse.quote(url.strip(), safe=":/?#[]@!$&'()*+,;=%~")
    req = urllib.request.Request(url, headers={"User-Agent": "CollectorPartsFinder/1.0 (manuals library)"})
    for n in range(tries):          # the Archive sometimes drops the connection; try again
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(cap)
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(5 * (n + 1))


def archive_text(identifier):
    import urllib.parse
    meta = json.loads(get(f"https://archive.org/metadata/{urllib.parse.quote(identifier)}"))
    files = [f["name"] for f in meta.get("files", []) if f["name"].endswith("_djvu.txt")]
    if not files:
        return None, meta
    import urllib.parse
    return get(f"https://archive.org/download/{identifier}/{urllib.parse.quote(files[0])}").decode("utf-8", "replace"), meta


def pdf_text(url):
    """A supplier's catalogue PDF as page texts joined by form feeds (9 Dec 2026). Free: pypdf, no OCR."""
    import io
    # Catalogues Steve downloaded by hand (the supplier's site blocks robots or the file is too big) are kept
    # as page texts in catalog_texts/ (9 Dec 2026), listed in catalog_texts/index.json by their web address.
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalog_texts")
    try:
        local = json.load(open(os.path.join(here, "index.json"))).get(url)
    except Exception:
        local = None
    if local:
        import gzip
        return gzip.open(os.path.join(here, local), "rt", encoding="utf-8").read()
    from pypdf import PdfReader
    import signal
    data = get(url, cap=80_000_000)

    # 10 Dec 2026: a broken PDF (Snyder's, from their site) sent pypdf into a repair loop that never ended and
    # held up a whole run for 5 hours. Each PDF now gets at most 3 minutes; past that it is skipped.
    def _stop(*_):
        raise TimeoutError("PDF took over 3 minutes to open - skipped")
    old = signal.signal(signal.SIGALRM, _stop)
    signal.alarm(180)
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        pages = []
        for pg in reader.pages[:600]:
            try:
                pages.append(pg.extract_text() or "")
            except TimeoutError:
                raise
            except Exception:
                pages.append("")
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
    return "\f".join(pages)


def archive_rows(identifier, meta, want):
    """Rebuild each page's rows from the word positions in the Archive's _djvu.xml.
    The plain text version lists table columns one after another, so a part number and its
    description end up far apart. Putting words back in rows (same height on the page) fixes that."""
    import urllib.parse
    import xml.etree.ElementTree as ET
    import io
    files = [f["name"] for f in meta.get("files", []) if f["name"].endswith("_djvu.xml")]
    if not files:
        return None
    raw = get(f"https://archive.org/download/{identifier}/{urllib.parse.quote(files[0])}", cap=150_000_000)
    pages, n = {}, -1
    try:
        for ev, el in ET.iterparse(io.BytesIO(raw), events=("end",)):
            if el.tag != "OBJECT":
                continue
            n += 1
            if n in want:
                words = []
                for w in el.iter("WORD"):
                    try:
                        l, b, r, t = (int(x) for x in (w.get("coords") or "").split(",")[:4])
                    except ValueError:
                        continue
                    if (w.text or "").strip():
                        words.append((l, min(b, t), r, max(b, t), w.text.strip()))
                pages[n] = rows_text(words)
            el.clear()
    except ET.ParseError:
        return None
    return pages


START_PN = re.compile(r"^[A-Z]{0,4}\d[A-Z0-9\-]{3,}$")


def rows_text(words):
    if not words:
        return ""
    hs = sorted(w[3] - w[1] for w in words)
    h = max(hs[len(hs) // 2], 1)
    words.sort(key=lambda w: (w[1] + w[3]) / 2)
    rows, cur, cy = [], [], None
    for w in words:
        c = (w[1] + w[3]) / 2
        if cur and c - cy > 0.55 * h:
            rows.append(cur)
            cur = []
        cur.append(w)
        cy = sum((x[1] + x[3]) / 2 for x in cur) / len(cur)
    rows.append(cur)
    out = []
    for row in rows:
        row.sort(key=lambda w: w[0])
        seg, prev = [], None
        for w in row:
            # a wide gap followed by a new part number = the next column of entries: start a new line
            if prev is not None and w[0] - prev > 3 * h and START_PN.match(w[4].upper()):
                out.append(" ".join(x[4] for x in seg))
                seg = []
            seg.append(w)
            prev = w[2]
        out.append(" ".join(x[4] for x in seg))
    return "\n".join(out)


STATS_P = {"pattern": 0, "ai": 0, "rows": 0}
YEAR_PN = re.compile(r"^\s*(?:19|20)\d{2}(\s*[-/]\s*(?:19|20)?\d{2})?\s*$")

# per reader: pages, lines kept, lines dropped by the check, seconds (Steve, 9 Dec 2026: compare Grok and Gemini)
PER = {}


def reader_of(by):
    return "pc" if "+ pc" in by else "grok" if "grok" in by else "gemini paid" if "gemini paid" in by else "gemini" if "gemini" in by else "haiku" if "haiku" in by else "pattern" if "pattern" in by else "other"

HAIKU_CAP = float(os.environ.get("MR_HAIKU_USD", "1.00"))   # most Claude may spend in one run
# 16 Dec 2026 (Steve): two lanes that never read the same catalogue.
#   main: Ford and Chevrolet catalogues, and any catalogue with MR_BIG or more parts pages -> free Google key, then paid Google
#   pc:   the smaller catalogues of other makes -> Steve's PC (Gemma, free), one page at a time, in the background
LANE = os.environ.get("MR_LANE", "main")
BIG = int(os.environ.get("MR_BIG", "100"))
FIRST_MAKES = {"ford", "chevrolet", "chevy"}
PC_PIECE = 2500                                   # the PC allows itself 170 s an answer, so it gets smaller pieces
GEMINI_OUT = {"hit": False}
GROK_OUT = {"hit": False}
PAID_OUT = {"hit": False}
STOP_NOW = {"hit": False}                                 # run budget used up: finish saving, then stop                                 # paid Gemini spend cap for this run reached


class BudgetStop(Exception):
    """Free Gemini allowance used up and the Claude cap reached: stop, finish tomorrow."""


def read_page(text):
    """Pages are read in pieces of about 6,000 characters: fewer calls, answers never cut off."""
    out, by = [], ""
    step = PC_PIECE if LANE == "pc" else 6000
    for i in range(0, min(len(text), 12000), step):
        lines, by = read_piece(text[i:i + step + 100])
        out += lines
    return out, by


def read_piece(text, depth=0):
    """If the answer comes back cut short (a very dense page), read each half separately."""
    try:
        return _read_piece_once(text)
    except ValueError:
        if depth >= 2 or len(text) < 1500:
            raise
        cut = text.rfind("\n", 0, len(text) // 2) + 1 or len(text) // 2
        a, by = read_piece(text[:cut], depth + 1)
        b, by = read_piece(text[cut:], depth + 1)
        return a + b, by


def _read_piece_once(text):
    user = "Page text:\n\n" + text
    raw, by = None, "archive text + gemini"
    if LANE == "pc":                                  # PC lane: the PC only; when it is off or busy, stop and carry on next run
        import pc_client
        try:
            raw, by = pc_client.message(SYSTEM, user, max_tokens=4000, kind="catalogue page"), "text + pc"
        except pc_client.PCUnavailable as e:
            raise BudgetStop(f"PC not available ({str(e)[:60]})")
        raw = re.sub(r"^```(json)?|```$", "", raw.strip()).strip()
        data = json.loads(raw)
        return [l for l in (data if isinstance(data, list) else data.get("lines", [])) if isinstance(l, dict)], by
    # 9 Dec 2026 side-by-side test (20 pages): Gemini kept 746 checked lines, Grok 717 (714 the same), so the
    # free Gemini allowance is used first each night and Grok (paid, prepaid credit) carries on when it runs out.
    if gemini_client.enabled() and not GEMINI_OUT["hit"]:
        import time
        for attempt in range(3):          # a per-minute limit clears in seconds; the daily one does not
            try:
                raw = gemini_client.message(SYSTEM, user, max_tokens=8000)
                break
            except Exception as e:
                if not re.search(r"429|RESOURCE_EXHAUSTED|quota|unavailable|HTTP 5", str(e), re.I):
                    break
                if attempt == 2:
                    GEMINI_OUT["hit"] = True
                    print("      Google's free daily allowance looks used up for today - Grok carries on")
                else:
                    time.sleep(20)
    # 9 Dec 2026 (Steve): paid Gemini (Flex, half price) reads the bulk once the free allowance is used up;
    # about 0.2 cents a page against Grok's 0.6. Grok stays as the backup.
    if not raw and gemini_client.paid_enabled() and not PAID_OUT["hit"]:
        try:
            raw, by = gemini_client.paid_message(SYSTEM, user, max_tokens=8000), "text + gemini paid"
        except gemini_client.GeminiBudget as e:
            # 10 Dec 2026 (Steve): Grok is a backup for pages Gemini can't read, not extra spending when
            # Gemini's budget for the run is used up. The run stops here; the rest waits for the next run.
            PAID_OUT["hit"] = True
            raise BudgetStop(str(e))
        except gemini_client.GeminiUnavailable as e:
            print(f"      paid Gemini could not read this piece ({str(e)[:80]}) - Grok tries it")
    if not raw and xai_client.enabled() and not GROK_OUT["hit"]:
        try:
            raw, by = xai_client.message(SYSTEM, user, max_tokens=8000), "text + grok"
        except xai_client.XaiUnavailable as e:
            GROK_OUT["hit"] = True
            print(f"      Grok stopped ({str(e)[:80]})")
    if not raw:
        if claude.spent_usd >= HAIKU_CAP:
            raise BudgetStop(f"Claude cap ${HAIKU_CAP:.2f} reached")
        raw, by = claude.message(MODEL_CLASSIFIER, SYSTEM, user, max_tokens=8000), "archive text + haiku"
    raw = re.sub(r"^```(json)?|```$", "", raw.strip()).strip()
    data = json.loads(raw)
    lines = [l for l in (data if isinstance(data, list) else data.get("lines", [])) if isinstance(l, dict)]
    # 9 Dec 2026 test: paid Gemini (Flex) once answered a page full of part numbers with nothing. When that
    # happens Grok gets a second look, so a page is not lost.
    if (not lines and by == "text + gemini paid" and len(NUMBERISH.findall(text.upper())) >= 15
            and xai_client.enabled() and not GROK_OUT["hit"]):
        try:
            raw2 = re.sub(r"^```(json)?|```$", "", xai_client.message(SYSTEM, user, max_tokens=8000).strip()).strip()
            d2 = json.loads(raw2)
            lines = [l for l in (d2 if isinstance(d2, list) else d2.get("lines", [])) if isinstance(l, dict)]
            by = "text + grok"
        except Exception:
            pass
    return lines, by


# ── Free pattern reader (no AI) ─────────────────────────────────────────────
# Factory parts catalogues usually print one part per line: NUMBER, then a DESCRIPTION in capitals
# ("4573 761   BRACKET, Torque Reaction, Front"). Those lines are read with a pattern for free. A page
# goes to the AI only when the pattern can't account for most of its part numbers.
PN = r"(?:[A-Z]{0,4}\d[A-Z0-9]{1,9}(?:-[A-Z]{1,3}\b|[- .][A-Z]{0,3}\d[A-Z0-9]{0,5}){0,3})"   # later parts need a digit, except a Ford-style -A suffix
LINE = re.compile(r"^\s*(?:\d{1,3}[.)]?\s+)?(" + PN + r")\s+([A-Z][A-Z0-9&/'\-]*(?:[ ,.;:\-]+[A-Z0-9&/'\-().\"=<>]+){0,20})[ .,]*$")


def pattern_page(page):
    """Return (lines, share of the page's part numbers the pattern explained)."""
    heading = " ".join(l.strip() for l in page.strip().splitlines()[:2] if l.strip())[:120]
    found, seen = [], set()
    for raw in page.splitlines():
        # 10 Dec 2026: dot leaders ("20 pc. set ........ $16.50") made the line pattern try billions of ways
        # and hang the reader. Leaders are squeezed to one space and very long lines are skipped.
        raw = re.sub(r"(?:\s*\.){3,}", " ", raw.replace("\t", " "))
        if len(raw) > 200:
            continue
        m = LINE.match(raw.upper())
        if not m:
            continue
        pn, desc = m.group(1).strip(), raw[m.start(2):m.end(2)].strip()
        while True:                     # "3491 621 1" / "5517 4970 1 EN0": quantity and sales codes, not the number
            q = re.match(r"^(.*\d.*?)\s+(\d{1,2}|AR|[A-Z]{2,3}\d)$", pn.upper())
            if not (q and len(re.sub(r"[^A-Z0-9]", "", q.group(1))) >= 6):
                break
            pn = pn[:len(q.group(1))]
        desc = re.sub(r"^(?:(?:\d{1,2}|AR|A/R|[A-Z]{2}\d)\s+)+", "", desc)   # quantity / sales codes before the name
        if re.match(r"(REFER|SEE|USE)\b", desc.upper()):
            continue
        if not re.search(r"\d", pn) or len(re.sub(r"[^A-Z0-9]", "", pn)) < 5 or not re.search(r"[A-Za-z]{3}", desc):
            continue
        if re.fullmatch(r"(19|20)\d\d", re.sub(r"[^0-9]", "", pn)):
            continue                                   # a year, not a part number
        key = re.sub(r"[^A-Z0-9]", "", pn)
        if key in seen:
            continue
        seen.add(key)
        found.append({"part_number": pn, "description": desc[:200],
                      "fits": f"Page heading: {heading}" if heading else None})
    # lines that look like part lines (start with a number-like code) are what the pattern must explain
    cand = sum(1 for l in page.splitlines()
               if re.match(r"^\s*(?:\d{1,3}[.)]?\s+)?[A-Z]{0,4}\d[A-Z0-9]{3,}", l.upper())
               and not re.match(r"^\s*(19|20)\d\d\b", l))
    return found, (len(found) / cand if cand else 0)


# ── Free pattern reader for supplier catalogues (10 Dec 2026) ─────────────────
# Supplier price lists print "PART-NO   variant . . . . pr. 78.50" under a section heading
# ("PADDED SUN VISORS" / "69/70 COUPE"). The description is the headings plus the variant. Used only
# when it explains at least 90% of the page's part lines; on the 10 test pages every number it found
# was also found by paid Gemini.
PRICE = r"\$?\s?(\d{1,4}(?:,\d{3})*\.\d\d|Disc\.?|N/?A)"
SUP_LINE = re.compile(r"^\s*([A-Z0-9][A-Z0-9]*(?:[-/.][A-Z0-9]+){0,4})\s+(.{2,140}?)\s+(?:pr\.?|ea\.?|set\.?|kit\.?|pk\.?|ft\.?|pc\.?|pcs\.?|pair|each)?\s*" + PRICE + r"\s*_*\s*$", re.I)
def is_heading(l):
    t = l.strip()
    if not (3 <= len(t) <= 70): return False
    letters = re.sub(r"[^A-Za-z]", "", t)
    if len(letters) < 3 or sum(c.isupper() for c in letters) / len(letters) < 0.8: return False
    if re.search(r"\d+\.\d\d\s*$", t): return False
    if re.match(r"^[A-Z0-9]*\d[A-Z0-9]*[-/][A-Z0-9]", t) and not re.match(r"^\d{2}\s*[/-]\s*\d{2}\b", t):
        return False                    # starts with a part number (but "69/70 COUPE" is a heading)
    return True
def supplier_pattern_page(page):
    found, seen, heads = [], set(), []
    cand = 0
    for raw in page.splitlines():
        raw = re.sub(r"(?:\s*\.){2,}(?=\s*(?:pr|ea|set|kit|pk|ft|pc|pcs|pair|each)?\.?\s*\$?\d)", " ", re.sub(r"(?:\s*\.){3,}", " ", raw.replace("\t", " "))).rstrip()
        if len(raw) > 200 or not raw.strip():
            continue
        m = SUP_LINE.match(raw)
        if m:
            cand += 1
            pn, rest = m.group(1), m.group(2).strip(" ,.-")
            key = re.sub(r"[^A-Z0-9]", "", pn.upper())
            if not re.search(r"\d", pn) or len(key) < 5 or re.fullmatch(r"(19|20)\d\d", key) or key in seen:
                continue
            seen.add(key)
            head = " - ".join(h.title() for h in heads[-2:])
            desc = (head + " - " + rest) if head else rest
            if not re.search(r"[A-Za-z]{3}", desc):
                continue
            found.append({"part_number": pn, "description": desc[:200], "fits": (" ".join(heads[-2:]) or None)})
        elif is_heading(raw):
            # a new section title clears the old sub-heading
            if heads and not re.search(r"\d", raw) and not re.search(r"\d", heads[-1]):
                heads = [raw.strip()]
            else:
                heads = (heads + [raw.strip()])[-2:]
        elif re.match(r"^\s*[A-Z0-9]*\d[A-Z0-9]*[-/][A-Z0-9-]+(?:\s|$)", raw) or re.match(r"^\s*[A-Z]{1,3}-\d[A-Z0-9-]+(?:\s|$)", raw):
            cand += 1                   # a part number the pattern could not read (e.g. on a line of its own)
    return found, (len(found) / cand if cand else 0)


def squash(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def main():
    from supabase_client import db
    if gemini_client.paid_enabled():         # monthly ceiling for the paid key (Steve: about $200 a month)
        import datetime
        month = datetime.date.today().replace(day=1).isoformat()
        used = sum(float(r.get("usd") or 0) for r in db.select("reader_runs", "usd",
                   {"reader": "eq.gemini paid", "run_at": f"gte.{month}"}, limit=5000))
        left = float(os.environ.get("GEMINI_MONTH_USD", "140")) - used
        os.environ["GEMINI_RUN_USD"] = f"{max(0.0, min(float(os.environ.get('GEMINI_RUN_USD', '8')), left)):.2f}"
        print(f"Paid Gemini: ${used:.2f} used this month; this run may spend up to ${os.environ['GEMINI_RUN_USD']}")
    limit, max_pages, dry = int(os.environ.get("MR_LIMIT", "5")), int(os.environ.get("MR_PAGES", "40")), bool(os.environ.get("MR_DRY"))
    staged = db.select("staging_documents", "id,title,document_type,brand_text,resolved_brand_id,year_start,year_end,source_url,summary,validation_status,source_kind,holder",
                       {"validation_status": "eq.pending",
                        "source_kind": f"eq.{os.environ['MR_SOURCE']}" if os.environ.get("MR_SOURCE") else "in.(archive,supplier_pdf)"},
                       limit=50000)
    order = {"parts catalogue": 0, "interchange manual": 1, "shop manual": 2, "owner manual": 3}
    # one manual per make in turn, so the library covers many makes rather than one uploader's set
    staged.sort(key=lambda r: (order.get(r.get("document_type"), 9), r.get("brand_text") or ""))
    turn, rank = {}, {}
    for r in staged:
        k = (order.get(r.get("document_type"), 9), r.get("brand_text"))
        turn[k] = turn.get(k, 0) + 1
        rank[r["id"]] = turn[k]
    # 9 Dec 2026 (Steve): most-searched makes first (Ford, Chevrolet, Dodge/Mopar, GM ...), then the rest
    import demand_makes
    bnames = {b["id"]: b["name"] for b in db.select("brands", "id,name", limit=5000)}
    mk = lambda r: bnames.get(r.get("resolved_brand_id")) or r.get("brand_text") or ""
    staged.sort(key=lambda r: (order.get(r.get("document_type"), 9) > 1, demand_makes.tier(mk(r)),
                               order.get(r.get("document_type"), 9), rank[r["id"]], demand_makes.rank(mk(r))))
    # 9 Dec 2026: catalogues read before today were read only on their 40-120 busiest pages. Once the queue is
    # empty, go back and read the rest of their pages (pages that already have lines are skipped).
    if not os.environ.get("MR_NO_FINISH"):
        old = db.select("document_files", "document_id", {"file_type": "eq.archive_text", "ocr_status": "eq.done"}, limit=5000)
        old_ids = {r["document_id"] for r in old}
        if old_ids:
            again = db.select("staging_documents", "id,title,document_type,brand_text,resolved_brand_id,year_start,year_end,"
                              "source_url,summary,validation_status,source_kind,holder,promoted_id",
                              {"validation_status": "eq.passed", "document_type": "in.(parts catalogue,interchange manual)"}, limit=5000)
            again = [dict(r, _finish=r["promoted_id"]) for r in again if r.get("promoted_id") in old_ids]
            again.sort(key=lambda r: (demand_makes.tier(mk(r)), demand_makes.rank(mk(r))))
            staged += again
            print(f"{len(staged) - len(again)} new manuals waiting; {len(again)} read earlier only in part, to finish after them")
    # 10 Dec 2026 (Steve): read by collector demand, not by age. Priority 1 (supplier catalogues, high-demand
    # vehicles of any year, classic-era catalogues of the most-collected makes) is read with paid AI now;
    # the rest waits for free methods. MR_PRIORITY=3 reads everything.
    # 10 Dec 2026: read only the newest edition of a supplier's catalogue (Pat Wilson's posted 2023 and 2025)
    import editions
    sup_all = db.select("staging_documents", "id,holder,source_url,title,validation_status",
                        {"source_kind": "eq.supplier_pdf", "validation_status": "in.(pending,passed)"}, limit=50000)
    old_ed = editions.older(sorted(sup_all, key=lambda r: r["validation_status"] != "passed"))
    if old_ed:
        n0 = len(staged)
        staged = [r for r in staged if r.get("_finish") or r["id"] not in old_ed]
        print(f"Older editions or repeat links skipped: {n0 - len(staged)}")
    import demand_models
    want = int(os.environ.get("MR_PRIORITY", "1"))
    held = [r for r in staged if demand_models.priority(r, mk(r)) > want]
    staged = [r for r in staged if demand_models.priority(r, mk(r)) <= want]
    print(f"Collector demand: {len(staged)} catalogues to read now, {len(held)} held for free methods later")
    done = 0
    COUNT = {"manuals": 0, "pages": 0, "todo": 0, "ai": 0}
    for s in staged:
        if done >= limit:
            break
        ident = s["source_url"].rsplit("/", 1)[1]
        is_pdf = s.get("source_kind") == "supplier_pdf"
        try:
            text, meta = (pdf_text(s["source_url"]), None) if is_pdf else archive_text(ident)
        except Exception as e:
            print(f"  {s['title'][:60]}: download failed {str(e)[:80]}")
            continue
        if not text:
            print(f"  {s['title'][:60]}: no text version on the Archive; left for OCR later")
            if not dry:
                db.update("staging_documents", {"validation_status": "needs_review",
                                                "validation_errors": ["no text version; needs OCR"]}, {"id": f"eq.{s['id']}"})
            continue
        pages = text.split("\f") if "\f" in text else [text[i:i + 4000] for i in range(0, len(text), 4000)]
        # pages with the most number-like tokens are the parts pages
        scored = sorted(range(len(pages)), key=lambda i: -len(NUMBERISH.findall(pages[i].upper())))[:max_pages]
        kept, dropped, by = [], 0, ""
        todo_pages = [i for i in sorted(scored) if len(NUMBERISH.findall(pages[i].upper())) >= 5]
        if s.get("_finish"):               # finishing an earlier read: skip pages that already gave lines
            have = {r["page"] for r in db.select("manual_lines", "page", {"document_id": f"eq.{s['_finish']}"}, limit=100000)}
            todo_pages = [i for i in todo_pages if i + 1 not in have]
        first = (mk(s) or "").strip().lower() in FIRST_MAKES
        mine = (first or len(todo_pages) >= BIG) if LANE == "main" else (not first and len(todo_pages) < BIG)
        if not mine:                                  # the other lane reads this one
            continue
        if os.environ.get("MR_COUNT_ONLY"):        # measure the backlog: no AI, saves nothing
            free = sum(1 for i in todo_pages if (lambda r: len(r[0]) >= 12 and r[1] >= 0.5)(pattern_page(pages[i]))
                       or (is_pdf and (lambda r: len(r[0]) >= 12 and r[1] >= 0.9)(supplier_pattern_page(pages[i]))))
            COUNT["manuals"] += 1
            COUNT["pages"] += len(pages)
            COUNT["todo"] += len(todo_pages)
            COUNT["ai"] += len(todo_pages) - free
            kind = "finish" if s.get("_finish") else s.get("source_kind") or "archive"
            COUNT.setdefault("by_" + kind, [0, 0])
            COUNT["by_" + kind][0] += 1
            COUNT["by_" + kind][1] += len(todo_pages) - free
            print(f"  COUNT {kind:12} {len(pages):5} pages, {len(todo_pages):4} with part numbers, "
                  f"{len(todo_pages) - free:4} need the AI | {s['title'][:60]}")
            done += 1
            continue
        if todo_pages and not os.environ.get("MR_NO_ROWS") and not is_pdf:
            try:
                rebuilt = archive_rows(ident, meta, set(todo_pages))
            except Exception as e:
                rebuilt, _ = None, print(f"      word positions not available ({str(e)[:60]})")
            if rebuilt and len(rebuilt) == len(todo_pages):
                for i in todo_pages:
                    if rebuilt[i].strip():
                        pages[i] = rebuilt[i]
                STATS_P["rows"] += 1
        if os.environ.get("MR_SHOW_PAGE") and todo_pages:          # show raw text so the pattern can be tuned
            for i in todo_pages[:2]:
                print(f"----- raw page {i + 1} (first 25 lines) -----")
                for l in pages[i].splitlines()[:25]:
                    print("      |" + l[:110])

        def one(i):
            import time as _t
            t0 = _t.time()
            res = _one(i)
            if res[1] and res[1][1]:
                PER.setdefault(reader_of(res[1][1]), {"pages": 0, "kept": 0, "dropped": 0, "secs": 0.0})["secs"] += _t.time() - t0
            return res

        def _one(i):
            lines, share = pattern_page(pages[i])
            if len(lines) >= 12 and share >= 0.5:          # the pattern explains this page: no AI needed
                return i, (lines, "archive text + pattern"), None
            if is_pdf:
                lines, share = supplier_pattern_page(pages[i])
                if len(lines) >= 12 and share >= 0.9:
                    return i, (lines, "archive text + pattern"), None
            if os.environ.get("MR_NO_AI"):
                return i, ([], ""), "left for the AI"
            if STOP_NOW["hit"]:
                return i, ([], ""), "BUDGET"
            try:
                return i, read_page(pages[i]), None
            except BudgetStop:
                STOP_NOW["hit"] = True          # keep what this manual has read so far; the rest is read later
                return i, ([], ""), "BUDGET"
            except Exception as e:
                return i, ([], ""), str(e)[:60]

        from concurrent.futures import ThreadPoolExecutor
        try:
            with ThreadPoolExecutor(int(os.environ.get("MR_THREADS", "3"))) as ex:   # 3 pages at a time
                results = list(ex.map(one, todo_pages))
        except BudgetStop as e:
            print(f"  STOP: {e}. Unread manuals stay in the queue for the next run.")
            break
        partial = any(err == "BUDGET" for _, _, err in results)
        for i, (lines, by_i), err in results:
            page = pages[i]
            if err == "BUDGET":
                continue
            if err:
                print(f"      page {i + 1}: could not read ({err})")
                continue
            by = by_i or by
            STATS_P["pattern" if by_i == "archive text + pattern" else "ai"] += 1
            st = PER.setdefault(reader_of(by_i or ""), {"pages": 0, "kept": 0, "dropped": 0, "secs": 0.0})
            st["pages"] += 1
            sq = squash(page)
            words = set(re.findall(r"[a-z]{4,}", page.lower()))
            for ln in lines:
                pn, desc = (ln.get("part_number") or "").strip(), (ln.get("description") or "").strip()
                ok = len(squash(pn)) >= 4 and squash(pn) in sq and any(w in words for w in re.findall(r"[a-z]{4,}", desc.lower()))
                # 10 Dec 2026: a year or year range ("1958-1960") is the fit, not a part number (Pat Wilson's catalogue)
                if YEAR_PN.match(pn) and (YEAR_PN.match(pn).group(1) or pn in (ln.get("fits") or "") + " " + desc):
                    ok = False
                if not ok:
                    dropped += 1
                    st["dropped"] += 1
                    continue
                st["kept"] += 1
                kept.append({"page": i + 1, "make": s.get("brand_text"), "part_number": pn[:60], "description": desc[:300],
                             "fits_text": (ln.get("fits") or "")[:300] or None,
                             "year_start": ln.get("year_start") if isinstance(ln.get("year_start"), int) else None,
                             "year_end": ln.get("year_end") if isinstance(ln.get("year_end"), int) else None,
                             "raw_text": None, "read_by": by})
        print(f"  {s['title'][:70]:70} {len(pages)} pages; {len(kept)} part lines kept, {dropped} dropped (not on the page)")
        for k in kept[:5]:
            print(f"      p{k['page']}: {k['part_number']} | {k['description'][:50]} | {(k['fits_text'] or '')[:40]}")
        done += 1
        if dry:
            continue
        if s.get("_finish"):
            for j in range(0, len(kept), 500):
                db.insert("manual_lines", [{**k, "document_id": s["_finish"]} for k in kept[j:j + 500]])
            db.update("document_files", {"ocr_status": "done" if partial else "done_full"},
                      {"document_id": f"eq.{s['_finish']}"})
            if partial:
                print("  STOP: paid budget for this run used up. The rest of this manual is read next run.")
                break
            continue
        doc = db.insert("documents", {"title": s["title"], "entry_type": "manual",
                                      "document_type": DOC_TYPE.get(s["document_type"], "parts_manual"),
                                      "brand_id": s.get("resolved_brand_id"), "year_start": s.get("year_start"),
                                      "year_end": s.get("year_end"), "summary": s.get("summary"),
                                      "keywords": [s.get("brand_text") or "", s["document_type"]],
                                      "reference_links": [s["source_url"]], "verified": False, "active": True,
                                      "source_kind": s.get("source_kind") or "archive", "source_url": s["source_url"],
                                      "holder": s.get("holder") or ("Internet Archive" if not is_pdf else None),
                                      "permission": "public_posting"})
        doc_id = doc[0]["id"]
        try:
            db.insert("document_files", {"document_id": doc_id, "file_url": s["source_url"], "file_type": "archive_text",
                                         "page_count": len(pages), "ocr_status": "done" if partial else "done_full"})
        except Exception:
            db.delete("documents", {"id": f"eq.{doc_id}"})     # never leave a half-saved manual behind
            raise
        for j in range(0, len(kept), 500):
            db.insert("manual_lines", [{**k, "document_id": doc_id} for k in kept[j:j + 500]])
        db.update("staging_documents", {"validation_status": "passed", "promoted_id": doc_id}, {"id": f"eq.{s['id']}"})
        if partial:
            print("  STOP: paid budget for this run used up. The rest of this manual is read next run.")
            break
    if os.environ.get("MR_COUNT_ONLY"):
        print(f"\nCOUNT TOTAL: {COUNT}")
        return
    print(f"\nPattern reader: {STATS_P['pattern']} pages read free, {STATS_P['ai']} pages needed the AI; rows rebuilt for {STATS_P['rows']} manuals")
    if not dry and PER:
        g_usd = (gemini_client.STATS["in"] * gemini_client.PRICE[0] + gemini_client.STATS["out"] * gemini_client.PRICE[1]) / 1e6
        cost = {"pc": 0.0, "grok": xai_client.spent(), "gemini": 0.0, "gemini paid": gemini_client.paid_spent(), "haiku": claude.spent_usd, "pattern": 0.0}
        try:
            db.insert("reader_runs", [{"reader": r, "pages": v["pages"], "lines_kept": v["kept"], "lines_dropped": v["dropped"],
                                       "seconds": round(v["secs"], 1), "usd": round(cost.get(r, 0.0), 4), "manuals": done,
                                       "model": (xai_client.STATS["model"] if r == "grok" else gemini_client.MODEL if r == "gemini"
                                                 else gemini_client.PAID_MODEL if r == "gemini paid"
                                                 else "PC (Gemma)" if r == "pc" else None)} for r, v in PER.items()])
        except Exception as e:
            print(f"  (could not save reader stats: {str(e)[:80]})")
        print("Reader comparison this run: " + "; ".join(
            f"{r} {v['pages']} pages, {v['kept']} lines kept, {v['dropped']} dropped, {v['secs'] / max(1, v['pages']):.1f}s a page"
            for r, v in PER.items()) + f" (Gemini at list price would be ${g_usd:.3f}; free tier $0)")
    print(f"\n{done} manuals read. {xai_client.summary()}  {gemini_client.paid_summary()}  Gemini: {gemini_client.summary()}  Claude: ${claude.spent_usd:.2f}")


if __name__ == "__main__":
    main()
    sys.exit(0)
