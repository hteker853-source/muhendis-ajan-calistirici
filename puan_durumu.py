"""results.json içinde hakem yüzünden puansız kalan görevleri yazar (boşluklu)."""
import json, sys
try:
    g = json.load(open(sys.argv[1] + "/results.json"))["tasks"]
except (OSError, ValueError, KeyError):
    g = []
print(" ".join(t["id"] for t in g if not t.get("measured") and str(t.get("status")).startswith("grader failed")))
