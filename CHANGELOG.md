
## 2026-12-08 - Supplier menu job: not stopped, out of work
- The menu reader only reads sites where the one-off probe (28 Nov) found a vehicle picker. It read all of those by 2 Dec. The 1,041 "waiting" sites had no picker on their home page, so there was nothing to read; they are now marked done (models_found 0) so the daily report stops counting them.
- 522 suppliers added since 28 Nov were never probed. menu_probe.py now probes only suppliers not probed before, marks no-picker sites done, and runs weekly (Sundays 1:23am Pacific) so the daily menu reader gets new work.

## 2026-12-08 - OeParts reader (test only so far)
- New oeparts_loader.py + oeparts.yml (run by hand, free, no AI). Reads OeParts.lt brand lists (OEM number, name, condition, euro price) and keeps only parts whose factory number says the model (Porsche type prefixes 356/644/901/902/914/924/928/930/931/944/951/959/964/965/968/986/993/996; 911 and 999 skipped because Porsche uses them across old and new cars). Steve, 8 Dec: only data we can be reasonably sure of, tied to a make and model; Porsche first, then Mercedes, then VW/Audi.
- Saves only when run with save=yes and OeParts is an approved supplier. Parts get the model fit from the number, "Ships to EU, UK, Norway, Switzerland" in their details.
