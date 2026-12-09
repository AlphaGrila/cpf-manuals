
## 2026-12-08 - Supplier menu job: not stopped, out of work
- The menu reader only reads sites where the one-off probe (28 Nov) found a vehicle picker. It read all of those by 2 Dec. The 1,041 "waiting" sites had no picker on their home page, so there was nothing to read; they are now marked done (models_found 0) so the daily report stops counting them.
- 522 suppliers added since 28 Nov were never probed. menu_probe.py now probes only suppliers not probed before, marks no-picker sites done, and runs weekly (Sundays 1:23am Pacific) so the daily menu reader gets new work.
