import json, os, sys, urllib.request
sys.path.insert(0, ".")
from supabase_client import db
ids = os.environ["IDS"].split(",")
before = db.select("part_listings", "id,price,in_stock,price_checked_at,url", {"id": "in.(" + ",".join(ids) + ")"})
for b in before: print("BEFORE", b["price"], b["in_stock"], b["price_checked_at"], b["url"][:80])
key = os.environ["SUPABASE_SERVICE_KEY"]
req = urllib.request.Request(db.url + "/functions/v1/check-prices", data=json.dumps({"listing_ids": ids}).encode(),
      headers={"Authorization": "Bearer " + key, "apikey": key, "Content-Type": "application/json"}, method="POST")
print("AFTER", urllib.request.urlopen(req, timeout=60).read().decode()[:3000])
