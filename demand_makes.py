"""Makes in order of what collectors search for most (Steve, 9 Dec 2026: "follow the main demand and the
money"; start with Ford, Chevrolet, Dodge / Mopar, GM, then work outward). Built from public
collector-search data: ClassicCars.com most-searched makes and models (Chevrolet, Mustang/Ford, Dodge
Charger, VW bus, Chevrolet C-10, Bronco, Willys Jeep), Hagerty valuation-tool searches, and our own
search log. Makes not listed here still get done, after these. Edit freely.
"""
TIER1 = ["Chevrolet", "Ford", "Dodge", "Plymouth", "Chrysler", "Pontiac", "Buick", "Oldsmobile", "Cadillac",
         "GMC", "Jeep", "Willys", "Mercury", "Lincoln", "Shelby"]
TIER2 = ["Volkswagen", "Porsche", "Mercedes-Benz", "AMC", "American Motors Corporation", "International Harvester",
         "Studebaker", "Toyota", "Datsun", "Nissan", "BMW", "MG", "Triumph", "Jaguar", "Austin-Healey", "Land Rover",
         "Ford Australia", "Holden", "Packard", "DeSoto", "Edsel", "Nash", "Hudson", "Mini", "Volvo", "Alfa Romeo",
         "Fiat", "Honda", "Mazda", "Harley-Davidson", "Triumph Motorcycles", "BSA", "Norton"]
ORDER = {m.lower(): i for i, m in enumerate(TIER1 + TIER2)}


def tier(name):
    """0 = top demand, 1 = next, 2 = everything else."""
    n = (name or "").lower()
    if n in {m.lower() for m in TIER1}:
        return 0
    if n in {m.lower() for m in TIER2}:
        return 1
    return 2


def rank(name):
    return ORDER.get((name or "").lower(), 999)
