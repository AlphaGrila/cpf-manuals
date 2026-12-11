"""10 Dec 2026: suppliers often post last year's catalogue beside this year's (Pat Wilson's catalog2023.pdf and
catalog2025.pdf). Only the newest edition is worth reading. Two PDFs from the same supplier are editions of the
same catalogue when their file names match once years (2000 on) and punctuation are taken out; the edition
year is the latest 20xx found in the link, its upload folder (/uploads/2026/09/) or its label."""
import re
from urllib.parse import urlparse, unquote

YEAR = re.compile(r"(?<!\d)20[0-4]\d(?!\d)")
# a model-year range in a file name ("2005-2014-mustang", "2005-14") names the cars, not the edition: keep it
RANGE = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_ ]+((?:19|20)\d{2}|\d{2})(?!\d)")


def _ranges(name):
    def keep(m):
        a, b = int(m.group(1)), m.group(2)
        b = int(b) if len(b) == 4 else a // 100 * 100 + int(b)
        return f"r{m.group(1)}{m.group(2)}" if a < b <= 2027 else m.group(0)
    return RANGE.sub(keep, name)


def key(url):
    name = unquote(urlparse(url or "").path.rsplit("/", 1)[-1]).lower()
    name = re.sub(r"\.pdf$", "", name)
    return re.sub(r"[^a-z0-9]", "", YEAR.sub("", _ranges(name))) or name


def year(url, label=""):
    ys = [int(y) for y in YEAR.findall(f"{unquote(url or '')} {label or ''}")]
    return max(ys) if ys else 0


def older(rows, url=lambda r: r.get("source_url"), who=lambda r: r.get("holder"), label=lambda r: r.get("title")):
    """Return the set of ids of rows that are an older edition of another row from the same supplier."""
    best, out = {}, set()
    for r in rows:
        k = (who(r) or "", key(url(r)))
        y = year(url(r), label(r))
        if k in best:
            o, oy = best[k]
            if y > oy:
                out.add(o["id"]); best[k] = (r, y)
            else:
                out.add(r["id"])
        else:
            best[k] = (r, y)
    return out
