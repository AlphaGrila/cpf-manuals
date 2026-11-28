"""Step 11: make-by-make check of each make's model list, on the free Gemini clubs key ($0).

Phase 1 (this file): the AI reads one make's full model list and flags wrong years, wrong names, models under
the wrong make, duplicates, non-production entries (concepts, one-offs, race-only), too-new entries and important
missing models. Flags only: NOTHING in the vehicle list is changed here. Flags go to table model_list_flags with
status "to check"; phase 2 checks each flag against a real source (the model's Wikipedia page) before any change.

Free only: stops when the free allowance is used up and carries on next run (makes already reviewed are skipped).
"""
import json
import os
import re
import sys
import time

from supabase_client import db
import gemini_client as gem

LIMIT = int(os.environ.get("MR_MAKES") or 120)
GAP = float(os.environ.get("MR_GAP") or 7)
ONLY = os.environ.get("MR_ONLY")
DRY = bool(os.environ.get("MR_DRY"))
CHUNK = 350

RULES = """You are a senior classic-vehicle historian checking a reference list for Collector Parts Finder, a parts
search site for classic and vintage vehicle owners. Collectors are very fussy: a wrong year, a wrong name or a
model under the wrong make costs the site its credibility.

Years are production years unless marked as model years (US cars often use model years; that is correct).
Flag ONLY things you are confident about. If unsure, leave it out. Never invent a model. A difference of one
year is NOT an error.

Flag types:
  wrong_years    - production years clearly wrong by more than one year (give the right years)
  wrong_name     - a name collectors would not recognise or that is misleading (give the usual name)
  wrong_make     - the model belongs under another make (say which)
  duplicate      - two rows for the same vehicle (give both ids)
  not_production - concept, show car, prototype, one-off or race-only (not a road vehicle owners restore)
  missing        - an important production model of this make that collectors search for and that is not in
                   the list under any name (give name and years)

Answer with JSON only:
{"flags": [{"type": "...", "ids": ["short id from the list"], "model": "name as listed, or the missing name",
            "listed": "what the list says", "should_be": "correct value", "why": "one short reason",
            "confidence": "high|medium"}],
 "overall": "one sentence on how good this list is"}"""


def lines(models):
    out = []
    for m in models:
        yrs = m.get("years_text") or f"{m.get('year_start') or '?'}-{m.get('year_end') or ''}"
        extra = []
        if m.get("chassis_codes"):
            extra.append("codes " + "/".join(m["chassis_codes"][:6]))
        if m.get("model_year_start"):
            extra.append(f"model years {m['model_year_start']}-{m.get('model_year_end') or ''}")
        out.append(f"{m['id'][:8]} | {m['name']} | {yrs}" + (" | " + "; ".join(extra) if extra else ""))
    return "\n".join(out)


def main():
    if not os.environ.get("GEMINI_API_KEY"):
        print("No free Gemini key - nothing to do.")
        return 0
    brands = db.select("brands", "id,name,country_of_origin,vehicle_type", {"active": "eq.true"}, limit=5000)
    done = {r["brand_id"] for r in db.select("model_review_runs", "brand_id", limit=10000)}
    models = db.select("models", "id,brand_id,name,year_start,year_end,years_text,model_year_start,model_year_end,"
                       "chassis_codes", {"active": "eq.true", "order": "name"}, limit=200000)
    by = {}
    for m in models:
        by.setdefault(m["brand_id"], []).append(m)
    todo = [b for b in brands if by.get(b["id"]) and b["id"] not in done]
    if ONLY:
        wanted = {x.strip().lower() for x in ONLY.split(",")}
        todo = [b for b in brands if b["name"].lower() in wanted and by.get(b["id"])]
    todo.sort(key=lambda b: -len(by[b["id"]]))
    print(f"{len(todo)} makes waiting for the model-list check ({len(done)} already done); up to {LIMIT} this run",
          flush=True)
    fails, total_flags, n = 0, 0, 0
    for b in todo[:LIMIT]:
        ms = by[b["id"]]
        ids = {m["id"][:8]: m["id"] for m in ms}
        flags, overall, ok = [], [], True
        for i in range(0, len(ms), CHUNK):
            part = ms[i:i + CHUNK]
            listing = (f"Make: {b['name']} ({b.get('vehicle_type')}, {b.get('country_of_origin') or 'country unknown'})\n"
                       f"{len(part)} models{' (part of a longer list)' if len(ms) > CHUNK else ''} "
                       f"(short id | name | years | notes):\n{lines(part)}")
            t0 = time.time()
            try:
                txt = gem.message(RULES, listing, 6000)
                fails = 0
            except gem.GeminiUnavailable as e:
                fails += 1
                ok = False
                print(f"  {b['name']}: AI unavailable ({e})", flush=True)
                time.sleep(65)
                break
            try:
                out = json.loads(txt)
            except Exception:
                m = re.search(r"\{.*\}", txt, re.S)
                out = json.loads(m.group(0)) if m else {}
            flags += out.get("flags") or []
            overall.append(out.get("overall") or "")
            time.sleep(max(0, GAP - (time.time() - t0)))
        if fails >= 5:
            print("Free AI allowance used up - stopping; continues next run.", flush=True)
            break
        if not ok:
            continue
        n += 1
        rows = []
        for f in flags:
            if not isinstance(f, dict) or not f.get("type"):
                continue
            fid = next((ids[x] for x in (f.get("ids") or []) if isinstance(x, str) and x[:8] in ids), None)
            rows.append({"brand_id": b["id"], "model_id": fid, "flag_type": str(f["type"])[:30],
                         "model_name": str(f.get("model") or "")[:200], "listed": str(f.get("listed") or "")[:300],
                         "should_be": str(f.get("should_be") or "")[:300], "why": str(f.get("why") or "")[:400],
                         "confidence": str(f.get("confidence") or "")[:10]})
        total_flags += len(rows)
        print(f"  {b['name']}: {len(ms)} models, {len(rows)} flags. {' '.join(overall)[:160]}", flush=True)
        if DRY:
            for r in rows[:5]:
                print(f"     e.g. {r['flag_type']}: {r['model_name']} | listed {r['listed']} -> {r['should_be']} ({r['why'][:80]})")
            continue
        if rows:
            db.insert("model_list_flags", rows)
        db.insert("model_review_runs", [{"brand_id": b["id"], "models": len(ms), "flags": len(rows),
                                         "overall": " ".join(overall)[:500]}])
    print(f"\nModel-list check: {n} makes reviewed, {total_flags} flags{' (dry run)' if DRY else ''}. "
          f"Nothing in the vehicle list was changed.")


if __name__ == "__main__":
    sys.exit(main())
