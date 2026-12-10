"""Which catalogues the paid reader reads first: by collector demand for the vehicle, not by its age
(Steve, 10 Dec 2026: "lets not get too hung up on the date and focus more on the popularity / demand for
parts" - cars, trucks and motorcycles, old or new).

Version 1 (10 Dec 2026): a starting list of high-demand collector vehicles from well-known collector
signals (dedicated clubs, specialist restoration suppliers, collector auctions and price guides). It is
checked and widened with our own data (clubs and parts per model in our database) and Steve's review.
Edit freely: one line per make, model words as a regular expression (case ignored).

priority(doc) -> 1 read now with paid AI; 2 later; 3 free methods only.
"""
import re

HIGH = {
    # American cars
    "Ford": r"mustang|shelby|thunderbird|t-?bird|ford gt\b|gt40|galaxie|fairlane|torino|falcon|ranchero|model [at]\b|"
            r"bronco|f-?1\d0|f-?series|pickup|truck|lightning|svt|raptor|cobra|deluxe|crown victoria \d{2}|woody",
    "Chevrolet": r"corvette|camaro|chevelle|nova|chevy ii|impala|bel air|el camino|monte carlo|c-?10|k-?10|c/k|"
                 r"blazer|k5|suburban|pickup|truck|3100|apache|biscayne|caprice|ss\b|cosworth vega|vega",
    "Pontiac": r"gto|firebird|trans ?am|catalina|bonneville|le ?mans|tempest|grand prix|fiero",
    "Buick": r"grand national|gnx|t-?type|riviera|skylark|gran sport|\bgs\b|wildcat|electra|roadmaster",
    "Oldsmobile": r"442|4-4-2|cutlass|hurst|toronado|starfire|rocket",
    "Cadillac": r"eldorado|deville|series 6\d|fleetwood|allant",
    "GMC": r"syclone|typhoon|jimmy|pickup|truck|sierra classic",
    "Dodge": r"viper|challenger|charger|demon|hellcat|coronet|super bee|dart|power wagon|w-?\d{3}|ram.*(cummins|srt)|"
             r"d-?100|polara|lil red|\b(19[4-7]\d)\b.*(pickup|truck)",
    "Plymouth": r"barracuda|cuda|road runner|gtx|superbird|duster|fury|belvedere|satellite|prowler",
    "Chrysler": r"300[a-z]?\b|letter|new yorker \d{2}|imperial",
    "AMC": r"javelin|amx|rebel|eagle|gremlin|hornet|rambler",
    "Jeep": r"\bcj|willys|wrangler|\byj\b|\btj\b|wagoneer|scrambler|jeepster|gladiator",
    "Willys": r".",
    "International Harvester": r"scout|travelall|pickup",
    "Shelby": r".",
    "Mercury": r"cougar|cyclone|marauder|comet",
    "Lincoln": r"continental mark|continental \d{2}|zephyr",
    "DeLorean": r".",
    # European and Japanese cars
    "Porsche": r".",
    "Ferrari": r".",
    "Lamborghini": r".",
    "Aston Martin": r".",
    "Lotus": r"esprit|elan|europa|seven|elise",
    "Jaguar": r"e-?type|xk|xjs|xj-?s|mk ?2|xj6 series [12]|d-?type",
    "Mercedes-Benz": r"\bsl\b|\d{3} ?sl|pagoda|gullwing|190e? 2\.[35]|cosworth|500e|w12[34]|w11[13]|g-?(class|wagen)|300 ?sel",
    "BMW": r"\bm3\b|\bm5\b|\bm6\b|\bm1\b|2002|3\.0 ?cs|e30|e36 m|e28|e24|e31|z3 m|z8|isetta",
    "Volkswagen": r"beetle|type ?[1234]\b|bus|transporter|kombi|karmann|ghia|thing|vanagon|westfalia|golf (mk ?[12]|gti)|gti|"
                  r"rabbit gti|corrado|scirocco",
    "Audi": r"quattro|\bur-?quattro|rs ?2|sport quattro",
    "Land Rover": r"series|defender|range rover (classic|\d{2})|discovery (1|i\b)",
    "Toyota": r"supra|land ?cruiser|fj ?[2-8]\d|mr-?2|ae86|corolla gt-s|celica|2000gt|hilux|4runner|pickup",
    "Datsun": r".",
    "Nissan": r"skyline|gt-?r|[23]00 ?zx|[23][45]0z|silvia|240sx|s13|s14|patrol|safari|figaro",
    "Honda": r"nsx|s2000|s600|s800|crx|civic (si|type r)|integra type r|prelude si",
    "Acura": r"nsx|integra (type r|gs-r)",
    "Mazda": r"rx-?[2378]|cosmo|miata|mx-?5|\bfd\b|\bfc\b",
    "Mitsubishi": r"lancer evo|evolution|3000 ?gt|gto|starion|pajero",
    "Subaru": r"wrx|sti|svx|brat|22b",
    "MG": r".",
    "Triumph": r"tr[2-8]|spitfire|gt6|stag|herald|vitesse",
    "Austin-Healey": r".",
    "Mini": r".",
    "Alfa Romeo": r"giulia|spider|duetto|gtv|montreal|sz\b",
    "Fiat": r"124 spider|x1/9|500\b|dino|abarth",
    "Volvo": r"p1800|1800|amazon|12[0-3]|240|244|245|pv544",
    "Saab": r"900 turbo|99 turbo|96|sonett",
    "Datsun/Nissan": r".",
    # Motorcycles
    "Harley-Davidson": r".",
    "Indian": r".",
    "Triumph Motorcycles": r".",
    "Norton": r".",
    "BSA": r".",
    "Vincent": r".",
    "Ducati": r".",
    "Moto Guzzi": r".",
    "MV Agusta": r".",
    "Bultaco": r".",
    "Buell": r".",
    "Honda Motorcycles": r"cb ?[3-9]\d0|cb ?1[01]00|cbx|cbr|rc ?30|rc ?45|vfr|gold ?wing|gl ?1000|ct ?70|z50|mini ?trail|elsinore|xr|atc",
    "Kawasaki": r"\bz1\b|z900|kz ?[49]00|kz ?1000|h[12]\b|mach|gpz|ninja|zx-?\d|w650",
    "Suzuki": r"gsx-?r|katana|hayabusa|gt ?[3-7]50|rg ?500|water ?buffalo",
    "Yamaha": r"rd ?[23-4]\d0|rz ?350|xs ?650|v-?max|tz|dt ?[12]|yz|sr ?500|xs ?1100|fz ?750",
    "BMW Motorrad": r"r ?[5-9]\d|r ?\d{2,3}/\d|airhead|gs\b|r90s|k1\b",
}
# Makes whose motorcycles share the car make's name in our data
HIGH["Honda"] += "|" + HIGH["Honda Motorcycles"]
HIGH["BMW"] += "|" + HIGH["BMW Motorrad"]

_RX = {k.lower(): re.compile(v, re.I) for k, v in HIGH.items()}


def high_demand(make, text):
    rx = _RX.get((make or "").lower())
    return bool(rx and rx.search(text or ""))


def priority(doc, make):
    """1 = read now with paid AI, 3 = wait for free methods. Supplier catalogues are always 1: restoration
    suppliers only print catalogues for vehicles people restore. Others: 1 when the title names a
    high-demand vehicle (any year)."""
    if doc.get("source_kind") == "supplier_pdf":
        return 1
    text = " ".join(str(doc.get(k) or "") for k in ("title", "model_text", "summary"))
    if high_demand(make, text):
        return 1
    # Classic-era dealer catalogues of the most-collected makes (whole-range books: "1963 Oldsmobile Parts
    # Catalog") - every year in the title 1975 or earlier.
    import demand_makes
    yrs = [int(y) for y in re.findall(r"\b(19[0-9]{2}|20[0-2][0-9])\b", text)]
    if doc.get("year_start"):
        yrs.append(int(doc["year_start"]))
    if yrs and max(yrs) <= 1975 and demand_makes.tier(make) <= 1:
        return 1
    # a make whose whole range is collected (rx ".") matched above; anything else waits for the demand list
    return 3
