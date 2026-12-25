## 2026-12-16 - Manuals reader in two lanes: Google for Ford, Chevrolet and big catalogues; Steve's PC for the rest
- Steve (16 Dec): prepay CA$50 on the paid Google key for the larger catalogues; his PC reads the smaller ones that are not Ford or Chevrolet, in the background, after its other tasks.
- manual_reader.py: MR_LANE main (Ford, Chevrolet, or 100+ parts pages; free Google key, then paid Google, Grok as backup) or pc (the rest; PC only, pieces of about 2,500 characters, one page at a time; stops for the run when the PC is off). The two lanes never take the same catalogue.
- New workflow manual_reader_pc.yml, four runs a day on this public repository (no GitHub cost). Reader stats record the PC as reader "pc".
- Side-by-side test on 20 pages (16 Dec): free Google kept 889 checked lines at 10 s a page; the PC kept 882 at 156 s a page (about 550 pages a day if it did nothing else).

## 2026-12-14 - Picker probe fix
- Weekly picker probe (menu_probe.yml) crashed saving: rows with no picker had two extra fields, and a batch save needs the same fields on every row. All rows now carry them (empty where not read).

## 2026-12-10 (afternoon) - Newest catalogue edition only
- New editions.py: two PDFs from the same supplier whose file names match once the edition year is taken out (catalog2023.pdf / catalog2025.pdf, or the same file under www. and no-www.) are one catalogue; only the newest is read. Model-year ranges in names (2005-2014-mustang) are kept, so they are not mixed up.
- Years are not part numbers: 1,212 saved lines whose "part number" was a year or year range (1958-1960) were deleted - 930 of the 1,030 Pat Wilson's lines, 221 Midwest Early Ford, 25 Joe's, 28 Lang's and a few others. The reader now drops such lines.
- Archive finder no longer picks up borrow-only library books (collections inlibrary / printdisabled): they cannot be downloaded (e.g. Herd 1999 Chevrolet pickup interchange, skipped on Steve's call).
- The reader skips older editions and repeat links (today: Pat Wilson's 2023 was read beside the 2025, about 30 cents). The catalogue finder keeps only the newest edition per supplier and skips links labelled "previous edition".

## 2026-12-10 (day) - Read by collector demand (Steve)
- New demand_models.py: the paid reader now reads Priority 1 only - supplier catalogues (restoration suppliers only print catalogues for vehicles people restore), any catalogue whose title names a high-demand vehicle of any year (Mustang, Corvette, Camaro, Viper, Challenger/Demon, Porsche, Ferrari, Bronco, Wrangler, Supra, NSX, RX-7, M3 ... and motorcycles: Harley, Indian, Triumph, Ducati, Honda CB/CBR, Kawasaki Z, GSX-R ...), and classic-era (all years 1975 or earlier) catalogues of the most-collected makes. Everything else (e.g. 1990s Neon, Dakota, minivans, Sebring, Durango, Cherokee XJ) is held for free methods later. Version 1 of the list; to be checked against our own club and parts data and Steve's review. MR_PRIORITY=3 reads everything.
- Grok is now a backup only (pages Gemini fails on), not extra spending when Gemini's US$5 for the run is used up. When the run budget runs out mid-catalogue, the pages already read are saved and the rest of that catalogue is read next run.
- 17 more non-vehicle items set aside and hidden from the library (hedge trimmer, battery boosters, label printers, machine-gun parts list, highway studies ...).

## 2026-12-10 (overnight)
- First paid reading run (08:55-14:35 UTC, stopped at the 5h40m limit): 7 catalogues, about 724 pages, 12,797 part lines saved (Snyder's 8,032, Dakota 1,868, Jeep ZJ 1,336, Neon 1,119, East Coast Chevy 384, Retro Gear 58). Spot check: 10 random Snyder's lines all on their page. Problem: Google's cheap Flex tier refused 627 pieces with "503 high demand"; each waited 3-4 minutes of retries, then Grok read it. Fix: one quick Flex try, then the same request goes straight to Gemini's standard tier (twice the Flex price, still cheaper than Grok); short waits only. The summary now shows how many pieces went Flex vs standard.
- 18 more non-vehicle "parts catalogues" set aside (CIA reports, graders, sewing machines, TVs, servo motors); the CIA one already read was hidden from the library.
- Free pattern reader for supplier price lists ("PART-NO  variant . . . pr. 78.50" under a section heading). Used only when it explains 90% or more of a page's part lines. Measured on the 7 Concours/Snyder's catalogues: 23 of 815 pages (3%) can be read free; on the 10 test pages it found no number that paid Gemini didn't. The saving is small (supplier catalogues vary too much in layout), so the AI still reads 97% of supplier pages.
- Hang fix: the free pattern reader's line pattern could spend forever on dot-leader lines ("20 pc. set ....... $16.50", Snyder's pages 85-86), which would freeze a reading run. Leaders are now squeezed to a space and lines over 200 characters skipped; all 7 Concours/Snyder's catalogues now pattern-check in under a second each.
- The backlog count run never got past opening one broken PDF (Snyder's copy from their website): pypdf went into a repair loop and the run was cancelled at the 5h40m limit with nothing counted, which also held the first paid reading run back until 08:02 UTC. Fixes: each PDF now gets at most 3 minutes to open (then it is skipped and the run carries on); Snyder's is read from Steve's own copy; and the reader and catalogue finder print as they go (python -u), so a stuck run shows where it is stuck.

## 2026-12-09 (evening) - fixes and shop manuals in the library
- Bug fix: the new "done_full" status broke saving (the database only allowed pending/processing/done/failed/not_applicable). The 23:42 UTC run crashed after reading East Coast Chevy and left an empty document row; that row was removed and the allowed list widened. A failed save now removes its half-saved document.
- Owned mistake: the 25-manual test run on 9 Dec was a dry run (the dispatch default is dry=yes), so its $2.81 of Grok reading saved nothing. Its numbers are used as a measurement only.
- New dry=count mode measures the backlog (pages with part numbers, and how many need the AI) with no AI and nothing saved.
- 600 shop manuals added to the Knowledge Library as links only (document_type workshop_manual, permission link_only), not read for part numbers. 248 left out: non-vehicle items caught by loose brand names (Viking sewing machines, Argus pumps, "RAM" computer memory and similar), loaders/forklifts, and duplicates.
- Paid Gemini set up by Steve: separate billing account ("My Billing Account 1") linked only to project CPF Paid Reader, CA$50 prepaid, auto-reload off, Google monthly spend cap CA$200. Our own caps now in US$ to match: US$140 a month (about CA$195) and US$5 a run.
- Reader quality test with the new paid key (20 dense catalogue pages, same check for all): free Gemini kept 1,022 lines, Grok 1,004, paid Gemini (3.1 Flash-Lite, Flex) 987 - it left one page empty, otherwise matched free Gemini. Paid Gemini cost $0.060 for the 20 pages (0.3 cents a page on these dense pages) against Grok's $0.176; 24 seconds a page (Flex is slower). New safeguard: a page full of part numbers that paid Gemini returns empty gets a second read by Grok.
- Concours Parts (6 catalogues) and Snyder's (Model T/A, 263 pages) downloaded by Steve: page texts kept in catalog_texts/ (pdf_text uses them by web address), vehicle years set (Snyder's 1909-1931). Supplier catalogue years from 2000 on were edition years, not vehicle years: cleared on 43 rows, and supplier_catalogs.py no longer reads them.
- Prices re-checked on Google's pricing page: Gemini 3.1 Flash-Lite Flex is $0.125 in / $0.75 out per 1M tokens.

## 2026-12-09 - Catch up the catalogue backlog in about two weeks (Steve: up to $200 a month)
- Paid Gemini key added as a reader (GEMINI_PAID_API_KEY, a separate Google project with billing). Order is now: free pattern reader, free Gemini, paid Gemini on Google's Flex tier (half price, about 0.2 cents a page with gemini-3.1-flash-lite), then Grok as backup. Unused until the key is added.
- Spending limits: $7 a run on paid Gemini, and a $200 monthly ceiling worked out from reader_runs before each run. The reader runs twice a day (12:47am and 12:47pm Pacific), never two at once.
- Each catalogue is now read in full (up to 600 pages with part numbers) instead of only its 120 busiest pages.
- Owner's handbooks (165) taken out of the reading queue: they carry no part numbers (marked needs_review, "skipped: owner manual").
- The "interchange manual" queue was mostly not about vehicles: 209 of 219 were data, road, railway and similar books. They are set aside; 10 real ones stay (Hollander, Chevrolet small and big block, Chevy pickup, Fiero, Timken bearings and seals, paint codes). The finder now needs a vehicle or parts word in an interchange title and skips data/traffic/railway titles.
- New shop_vs_parts.py + workflow (free, saves nothing): compares the part numbers in 10 shop manuals with the parts book for the same make, model and years.
- Shop manual test result (9 pairs read; 2 had no free text): 1,628 part-number-like codes in the shop manuals, 16% already in the matching parts book. The rest were mostly special tools (Ford T-/0xxL tools, Kawasaki 57001-), sealers and greases, figure codes, label and wiring codes; only a handful per manual were real parts. Jeep factory manuals: 600-800 pages with 3-15 numbers each. So the 848 shop manuals are taken out of part-number reading (needs_review, reason recorded).
- Catalogues read before 9 Dec (118) were read only on their 40-120 busiest pages. Once the new queue is empty, the reader goes back and reads their remaining pages (pages that already gave lines are skipped), most-searched makes first. Finished catalogues are marked ocr_status done_full.
- Supplier catalogue PDFs are now saved with their own source and holder, not "Internet Archive".


## 2026-12-08 - Supplier menu job: not stopped, out of work
- The menu reader only reads sites where the one-off probe (28 Nov) found a vehicle picker. It read all of those by 2 Dec. The 1,041 "waiting" sites had no picker on their home page, so there was nothing to read; they are now marked done (models_found 0) so the daily report stops counting them.
- 522 suppliers added since 28 Nov were never probed. menu_probe.py now probes only suppliers not probed before, marks no-picker sites done, and runs weekly (Sundays 1:23am Pacific) so the daily menu reader gets new work.

## 2026-12-08 - OeParts reader (test only so far)
- New oeparts_loader.py + oeparts.yml (run by hand, free, no AI). Reads OeParts.lt brand lists (OEM number, name, condition, euro price) and keeps only parts whose factory number says the model (Porsche type prefixes 356/644/901/902/914/924/928/930/931/944/951/959/964/965/968/986/993/996; 911 and 999 skipped because Porsche uses them across old and new cars). Steve, 8 Dec: only data we can be reasonably sure of, tied to a make and model; Porsche first, then Mercedes, then VW/Audi.
- Saves only when run with save=yes and OeParts is an approved supplier. Parts get the model fit from the number, "Ships to EU, UK, Norway, Switzerland" in their details.
- 9 Dec: Porsche test run (dry): 68,628 parts read; 12,991 tied to a model by their number (928 5,580; 944 3,662; 911 1974-89/930 1,879; 959 677; 944 Turbo 659; 914 368; 924 Turbo 160; 924 6); 3,992 of those have no name, leaving about 9,000 to load. None found for 356, 901, 964, 993, 986, 996. Spot check of 3 parts against their pages: numbers and names match; prices on the part page include 21% VAT, so the loader now saves the page price. Most names are German dealer terms (Dichtung, Kettenspanner): need English names before loading, or customers won't find them by typing.
- 9 Dec: OeParts approved by Steve. Loader now translates the German catalogue names to plain English once per distinct name (free Gemini key), keeps the German name in the description and details, and only then saves. Small test (100 pages) before the full Porsche load.
- 9 Dec: saving test (pages 1-100): 368 Porsche 914 parts live with English names (e.g. GELENKBUCHSE -> Joint Bushing, FENSTERFUEHRUNG -> Window Guide), German name kept in the description, fit 914 1969-1976, page price incl. VAT. Full load of the remaining pages started.
- 9 Dec: full Porsche load done: 66,588 parts read, 12,991 live with English names and a model fit (928 5,580; 944 incl. Turbo 4,321; 911 1974-89/930 1,879; 959 677; 914 368; 924 166). 3,786 tied to a model but nameless were skipped. Pages after ~1,300 held newer Porsches only, so the count stopped growing there. About 4 names left half-German (e.g. Rohrhalter). They join search after the search index refresh.

## 2026-12-09 - Manuals push, most-searched makes first (Steve approved)
- New demand_makes.py: makes in order of collector search demand (Ford, Chevrolet, Dodge, Plymouth, Chrysler, Pontiac, Buick, Oldsmobile, Cadillac, GMC, Jeep/Willys, Mercury, Lincoln, Shelby; then VW, Porsche, Mercedes, AMC, IH, Studebaker, Toyota, Datsun, BMW, British makes and more). Everything else still follows.
- archive_manuals.py: searches the Internet Archive in that order (fresh sweep started; finds already saved are skipped). Before, the order put makes named after common words first (Federal, Standard, Viking...).
- manual_reader.py: reads parts catalogues of the top makes first, then interchange manuals, then the rest; can now also read supplier catalogue PDFs (pypdf, free).
- New supplier_catalogs.py + supplier_catalogs.yml (nightly 11:37pm Pacific, free): visits our live suppliers that specialise in the most-searched makes, finds their free catalogue PDFs and queues them for the manual reader.
- Library before this: 1,442 manuals found, 118 parts catalogues read, about 47,000 part lines (mostly Chrysler, Dodge, Jeep, Oldsmobile).
- 9 Dec tests: supplier catalogue finder read 600 suppliers (Chevrolet and Ford specialists first) and queued 150 catalogue PDFs (e.g. East Coast Chevy 16, John's Classic Cars 4, Dixie Restoration Depot 3). The reader opens them and reads their text (pypdf). The reader's limit is Google's free daily allowance: about 50 pages a run before Gemini says "unavailable" (the paid backup is set to $0, so it stops). 5 manuals read in the test: 2001 Neon and 1997 Grand Cherokee parts manuals, 185 and 139 part lines.
- Grok (xAI) catalogue reading, ready for Steve's key (9 Dec): xai_client.py (Grok 4.1 Fast, $0.20 / $0.50 per million tokens, prepaid). manual_reader.py tries Grok first when XAI_API_KEY is set, free Gemini as the backup; nightly Grok cap $1 (about 1,300 pages, ~$30 a month), pages per catalogue raised 30 -> 120. compare_readers.py + compare_readers.yml: side-by-side test on the same pages, same line check, saves nothing.
- New table reader_runs (9 Dec, Steve: compare Grok and Gemini on accuracy, speed and cost): each manual_reader run saves, per reader (grok / gemini / pattern / haiku), pages read, part lines kept, lines thrown out by the on-the-page check, seconds and cost. A weekly scheduled task reports the comparison in the Daily Update doc.
- 9 Dec side-by-side test (compare_readers, 20 pages from 5 catalogues: East Coast Chevy x2, Midwest Early Ford, Joe's Antique Auto Parts, Retro Gear): Gemini kept 746 checked lines, Grok 4.20 717, 714 found by both (Grok's are 99.6% the same as Gemini's; Gemini found about 4% more). Cost for 22 pages: Grok $0.129 (about 0.6 cents a page; the cheap 4.1 Fast model was not offered on Steve's key), Gemini $0 on the free key ($0.157 at its list price). So the reader now uses the free Gemini allowance first each night and Grok carries on when Google's allowance is used up; nightly Grok cap $5 (about 850 pages, 7-9 catalogues), 6 pages at a time. Two catalogue sites refused downloads (Concours Parts: 403) and one PDF was broken (Snyder's).

## 11 Dec 2026 — free PC test result (Steve's PC, Bionic app, Gemma 4 12B QAT, thinking off)
- Same 10 catalogue pages as the 9 Dec reference run. Checked part numbers kept: PC 334, paid Gemini 350, Grok 338. Part numbers not on the page: 0.
- 880.8 seconds for 10 pages = 88 s a page, about 327 pages in an 8-hour night. With thinking on, page 1 came back empty after 262 s (all output spent thinking), so thinking must be off.
- Test files: C:\Users\Walsh\classic-car-parts\pc_test (START_PC_TEST.bat, run_pc_test.ps1). Bionic's local server is http://localhost:1235/v1.

## 18 Dec 2026 - Page reader keeps the page's fit lines
- ai_reader.py: fit lines ("Model: ...", "Fits ...", "Suitable for ...", "Application", "Compatible with") are pulled to the top of the page text before the 9,000-character cut, and the reader is asked to copy them word for word into vehicles (model_text). Found by Steve: Alfastop "Spider Front Inner Wing" page says "Model: Guilia 101 Series, Giulietta 750 & 101" but was saved as just "Spider".
- Same day: also reads JavaScript shops' hidden product description (Wix, Shopify) and fitment table rows (make | model | series | years); keeps up to 2,000 characters of fit text (was 300).

## 19 Dec 2026 - Heavy jobs moved to night (Steve)
- Searches were timing out because the database (about 2 GB of memory for 12 GB of data) loses the search data from memory while heavy jobs run. Steve chose the free option for now (bigger database at launch). Timers moved into 9pm-7am Pacific: ai_reader 8:23am -> 9:23pm, feed_loader 10:37am -> 4:37am (its other run stays at 10:37pm), jsonld_loader 5:17am -> 10:17pm, manual_reader 12:47pm -> 5:47am (other run 12:47am stays), price_refresh pages 7:11am -> 5:11am (shop feeds 1:41am stay). manual_reader_pc keeps its times (needs Steve's PC on).

## 19 Dec 2026 - Catalogue downloads with spaces in the address (Steve: why did catalogue reading drop?)
- Not the PC: in every PC-lane run the PC answered all its pages (0 missed, about 22-48 s a page). But about half the catalogues failed to download before reaching it: supplier links with spaces ("/files/Trade Pricelist 2026.pdf", "/190 Catalog.pdf") gave "URL can't contain control characters". manual_reader.get() now encodes the address. Other failures (sites sending a web page instead of the PDF, broken PDFs) are unchanged.

## 19 Dec 2026 (late) - Vehicle menu browser: lists of makes or years are not models
- Two shops' menus were saved as "models" under every make: Classic 2 Current Fabrication's list of makes
  (Acura, Audi, BMW ...) and pre60s' years (1929, 1930, 1931). 1,433 such rows had their make link
  cleared in the database (copy kept in menu_cleanup_20261219; nothing deleted).
- menu_browser.py now skips a menu list when half or more of it is make names, years or headings such
  as "Automotive Brand", and drops single years and headings from model lists. Single make names in a
  real model list are kept (Rambler, Imperial are real models).

## 23 Dec 2026 - Grok reader switched off (Steve)
- manual_reader.yml: XAI_API_KEY is now empty, so the nightly reader no longer uses Grok. Steve chose not to top up the $50 Grok credit (about $12 left); paid Gemini already reads the same pages at about a third of the cost, and pages it cannot read wait for the next run. compare_readers.yml and pc_test_reference.yml (run by hand only) are unchanged.

## 24 Dec 2026 - Price refresh split into 7 daily slices, small saves (Steve)
- Cause of the 22-23 Dec failures: price_refresh.py saved 500 prices per database call, matching them by web address; for a
  big shop one call took longer than the database's 8-second limit ("statement timeout"), and that single error stopped the
  whole run. On days it did run, the 5-hour limit covered only about 1/3 of the 1,085 feed shops (2.9 million listings).
- Feeds: each night now does 1/7 of the feed shops (fixed split by supplier id, so every shop is refreshed once a week).
  Workflow inputs: slice (blank = today, 0-6, or all) and cycle (7, or 14 for two weeks).
- Prices are saved 250 at a time, matched by listing id (fast). A slow batch is split in half and retried; a batch that
  still fails is reported and skipped, never stopping the run.
- Database: cpf_refresh_prices accepts listing ids and may run up to 30 seconds; cpf_record_rechecks 30 seconds;
  cpf_listings_to_recheck now picks listings not tried for 7 days (was 28).
- Pages: the 5:11am run never ran in "pages" mode because the workflow checked for the old 7:11am schedule; fixed. It now
  aims at 1/7 of the other suppliers' 124,600 listings per day (was 1/28); what does not fit in the time limit waits for
  the next day, oldest first.
