
## 2026-12-08 - Supplier menu job: not stopped, out of work
- The menu reader only reads sites where the one-off probe (28 Nov) found a vehicle picker. It read all of those by 2 Dec. The 1,041 "waiting" sites had no picker on their home page, so there was nothing to read; they are now marked done (models_found 0) so the daily report stops counting them.
- 522 suppliers added since 28 Nov were never probed. menu_probe.py now probes only suppliers not probed before, marks no-picker sites done, and runs weekly (Sundays 1:23am Pacific) so the daily menu reader gets new work.

## 2026-12-08 - OeParts reader (test only so far)
- New oeparts_loader.py + oeparts.yml (run by hand, free, no AI). Reads OeParts.lt brand lists (OEM number, name, condition, euro price) and keeps only parts whose factory number says the model (Porsche type prefixes 356/644/901/902/914/924/928/930/931/944/951/959/964/965/968/986/993/996; 911 and 999 skipped because Porsche uses them across old and new cars). Steve, 8 Dec: only data we can be reasonably sure of, tied to a make and model; Porsche first, then Mercedes, then VW/Audi.
- Saves only when run with save=yes and OeParts is an approved supplier. Parts get the model fit from the number, "Ships to EU, UK, Norway, Switzerland" in their details.
- 9 Dec: Porsche test run (dry): 68,628 parts read; 12,991 tied to a model by their number (928 5,580; 944 3,662; 911 1974-89/930 1,879; 959 677; 944 Turbo 659; 914 368; 924 Turbo 160; 924 6); 3,992 of those have no name, leaving about 9,000 to load. None found for 356, 901, 964, 993, 986, 996. Spot check of 3 parts against their pages: numbers and names match; prices on the part page include 21% VAT, so the loader now saves the page price. Most names are German dealer terms (Dichtung, Kettenspanner): need English names before loading, or customers won't find them by typing.
- 9 Dec: OeParts approved by Steve. Loader now translates the German catalogue names to plain English once per distinct name (free Gemini key), keeps the German name in the description and details, and only then saves. Small test (100 pages) before the full Porsche load.
- 9 Dec: saving test (pages 1-100): 368 Porsche 914 parts live with English names (e.g. GELENKBUCHSE -> Joint Bushing, FENSTERFUEHRUNG -> Window Guide), German name kept in the description, fit 914 1969-1976, page price incl. VAT. Full load of the remaining pages started.

## 2026-12-09 - Manuals push, most-searched makes first (Steve approved)
- New demand_makes.py: makes in order of collector search demand (Ford, Chevrolet, Dodge, Plymouth, Chrysler, Pontiac, Buick, Oldsmobile, Cadillac, GMC, Jeep/Willys, Mercury, Lincoln, Shelby; then VW, Porsche, Mercedes, AMC, IH, Studebaker, Toyota, Datsun, BMW, British makes and more). Everything else still follows.
- archive_manuals.py: searches the Internet Archive in that order (fresh sweep started; finds already saved are skipped). Before, the order put makes named after common words first (Federal, Standard, Viking...).
- manual_reader.py: reads parts catalogues of the top makes first, then interchange manuals, then the rest; can now also read supplier catalogue PDFs (pypdf, free).
- New supplier_catalogs.py + supplier_catalogs.yml (nightly 11:37pm Pacific, free): visits our live suppliers that specialise in the most-searched makes, finds their free catalogue PDFs and queues them for the manual reader.
- Library before this: 1,442 manuals found, 118 parts catalogues read, about 47,000 part lines (mostly Chrysler, Dodge, Jeep, Oldsmobile).
