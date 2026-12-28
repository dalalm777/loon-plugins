#!/usr/bin/env python3
"""Convert MetaCubeX geosite lists to Loon .list rule sets. Stdlib only, idempotent, cron-safe."""
import sys, urllib.request, pathlib, datetime

BASE = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/meta/geo/geosite/{}.list"
OUT = pathlib.Path(__file__).resolve().parent
# output name -> (upstream category, min lines)
MAP = {
    "Microsoft": ("microsoft", 100),
    "OneDrive": ("onedrive", 5),
    "Apple": ("apple", 100),
    "WeChat": ("tencent", 100),   # no geosite:wechat; tencent covers WeChat/QQ domains
    "Google": ("google", 100),
    "YouTube": ("youtube", 50),
    "Proxy": ("geolocation-!cn", 1000),  # non-CN sites -> proxy (replaces blackmatrix7 Proxy)
}

def fetch(cat):
    url = BASE.format(urllib.request.quote(cat))
    req = urllib.request.Request(url, headers={"User-Agent": "sync_rules"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status != 200:
            raise RuntimeError(f"{cat}: HTTP {r.status}")
        return r.read().decode("utf-8", "replace")

def convert(text):
    rules = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("+."):
            rules.append(f"DOMAIN-SUFFIX,{line[2:]}")
        elif line.startswith("."):
            rules.append(f"DOMAIN-SUFFIX,{line[1:]}")
        else:
            rules.append(f"DOMAIN,{line}")
    return sorted(set(rules))

def main():
    today = datetime.date.today().isoformat()
    for name, (cat, minimum) in MAP.items():
        rules = convert(fetch(cat))
        if len(rules) < minimum:
            print(f"FAIL {name}: only {len(rules)} rules from geosite:{cat}", file=sys.stderr)
            return 1
        header = (f"# NAME: {name}\n# SOURCE: MetaCubeX/meta-rules-dat geosite:{cat}\n"
                  f"# UPDATED: {today}\n# TOTAL: {len(rules)}\n")
        (OUT / f"{name}.list").write_text(header + "\n".join(rules) + "\n")
        print(f"{name}.list: {len(rules)} rules (geosite:{cat})")
    # CN: geosite:cn is ~108k domains; GEOIP is the sane equivalent (matches old GEOIP_CN).
    (OUT / "CN.list").write_text(
        f"# NAME: CN\n# SOURCE: GEOIP (geosite:cn too large for Loon)\n# UPDATED: {today}\nGEOIP,cn\n")
    print("CN.list: GEOIP,cn")
    return 0

if __name__ == "__main__":
    sys.exit(main())
