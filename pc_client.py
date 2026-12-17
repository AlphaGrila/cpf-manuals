"""
CPF - ask the AI on Steve's PC (15 Dec 2026, Steve approved 14 Dec).
Agent 1 and Agent 4 put a question in the table pc_ai_jobs; Steve's PC (part_typing.ps1, which is always
running) answers it between part-typing batches and saves the answer. Free.

message() returns the PC's answer text, or raises PCUnavailable so the caller goes on to the free Google key
and then the paid model, exactly as before. It only waits when the PC has been seen in the last 3 minutes,
so an agent never sits waiting for a PC that is off.

Turn off with CPF_USE_PC=no (the workflows set it to yes for Agent 1 and Agent 4 only).
"""
import atexit
import os
import time
from datetime import datetime, timedelta, timezone

MODEL = "PC (Gemma)"
STATS = {"asked": 0, "answered": 0, "skipped_offline": 0, "timed_out": 0, "failed": 0, "seconds": 0.0}
WAIT_SECONDS = int(os.environ.get("CPF_PC_WAIT", "170"))   # a job is given up after 3 minutes
MAX_PROMPT_CHARS = 14000          # the PC's model works with a shorter text than Gemini
_seen = {"at": None, "checked": 0.0}


class PCUnavailable(Exception):
    pass


def enabled() -> bool:
    return os.environ.get("CPF_USE_PC", "no").lower() in ("yes", "on", "1", "true")


def _db():
    from supabase_client import db
    return db


def online() -> bool:
    """Has the PC asked for work in the last 3 minutes? (checked at most once a minute)"""
    if time.time() - _seen["checked"] < 60 and _seen["at"] is not None:
        return _seen["at"] > datetime.now(timezone.utc) - timedelta(minutes=3)
    _seen["checked"] = time.time()
    try:
        rows = _db().select("pc_worker_tokens", columns="last_used_at,allowed",
                            filters={"revoked_at": "is.null"}, limit=5)
        times = [datetime.fromisoformat(r["last_used_at"].replace("Z", "+00:00"))
                 for r in rows if r.get("last_used_at") and "ai_jobs" in (r.get("allowed") or [])]
        _seen["at"] = max(times) if times else datetime(2000, 1, 1, tzinfo=timezone.utc)
    except Exception as e:
        print(f"  [PC] could not check whether the PC is on ({str(e)[:80]})")
        _seen["at"] = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return _seen["at"] > datetime.now(timezone.utc) - timedelta(minutes=3)


def message(system: str, user: str, max_tokens: int = 1500, kind: str = "agent question") -> str:
    if not enabled():
        raise PCUnavailable("PC not in use for this job")
    if not online():
        STATS["skipped_offline"] += 1
        raise PCUnavailable("PC is off or Bionic is closed")
    STATS["asked"] += 1
    db = _db()
    if len(user) > MAX_PROMPT_CHARS:
        user = user[:MAX_PROMPT_CHARS] + "\n[page text cut short]"
    try:
        row = db.insert("pc_ai_jobs", {"kind": kind[:60], "system": system, "prompt": user,
                                       "max_tokens": int(max_tokens)})
        job = (row[0] if isinstance(row, list) else row)["id"]
    except Exception as e:
        STATS["failed"] += 1
        raise PCUnavailable(f"could not queue the question ({str(e)[:80]})")
    start = time.time()
    while time.time() - start < WAIT_SECONDS:
        time.sleep(3)
        try:
            r = db.select("pc_ai_jobs", columns="status,answer,error,seconds", filters={"id": f"eq.{job}"}, limit=1)
        except Exception:
            continue
        if not r:
            break
        st = r[0]["status"]
        if st == "done" and r[0].get("answer"):
            STATS["answered"] += 1
            STATS["seconds"] += float(r[0].get("seconds") or 0)
            return r[0]["answer"]
        if st in ("failed", "expired"):
            STATS["failed"] += 1
            raise PCUnavailable(f"PC could not answer ({(r[0].get('error') or st)[:80]})")
    STATS["timed_out"] += 1
    try:      # nobody answered: take the question back so the PC does not answer it later for nothing
        db.update("pc_ai_jobs", {"status": "expired"}, {"id": f"eq.{job}", "status": "eq.queued"})
    except Exception:
        pass
    raise PCUnavailable(f"PC did not answer in {WAIT_SECONDS} s")


def summary() -> str:
    if not (STATS["asked"] or STATS["skipped_offline"]):
        return ""
    avg = STATS["seconds"] / STATS["answered"] if STATS["answered"] else 0
    return (f"[PC AI] asked {STATS['asked']}, answered {STATS['answered']} (about {avg:.0f} s each), "
            f"timed out {STATS['timed_out']}, could not answer {STATS['failed']}, "
            f"skipped while the PC was off {STATS['skipped_offline']}")


atexit.register(lambda: print(summary()) if (STATS["asked"] or STATS["skipped_offline"]) else None)
