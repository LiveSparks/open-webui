import sys, json
d = json.load(sys.stdin)
jobs = ";".join("%s|s=%s|c=%s" % (j["name"], j["status"], j["conclusion"] or "-") for j in d.get("jobs", []))
print("run=status=%s conclusion=%s jobs=%s" % (d.get("status"), d.get("conclusion") or "-", jobs))
