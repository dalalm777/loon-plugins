#!/usr/bin/env python3
"""Convert MetaCubeX geosite lists to Loon .list rule sets. Stdlib only, idempotent, cron-safe."""
import sys, urllib.request, pathlib, datetime

BASE = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/meta/geo/geosite/{}.list"
OUT = pathlib.Path(__file__).resolve().parent
# output name -> (upstream categories, min lines, strip substrings, manual additions)
# Strip/manual exist because upstream categories are by company, not by routing
# intent: geosite:microsoft contains github.com/copilot.com (would go DIRECT
# with the Micro rule), and geosite:onedrive/apple miss domains the user needs.
MAP = {
    "Microsoft": (["microsoft"], 100, ("github", "copilot"), ()),
    "OneDrive": (["onedrive"], 5, (), (
        "DOMAIN-SUFFIX,sharepoint.com",
        "DOMAIN-SUFFIX,sharepointonline.com",
        "DOMAIN-SUFFIX,office.com",
        "DOMAIN-SUFFIX,office365.com",
        "DOMAIN-SUFFIX,microsoftonline.com",
        # live.com deliberately not added: too broad, and already covered
        # DIRECT by Microsoft.list; onedrive.live.com/storage.live.com are
        # already in geosite:onedrive.
    )),
    "Apple": (["apple"], 100, (), (
        "DOMAIN-SUFFIX,account.apple.com",
        "DOMAIN-SUFFIX,idmsa.apple.com",
        "DOMAIN-SUFFIX,appleid.apple.com",
        "DOMAIN-SUFFIX,icloud.com",
        "DOMAIN-SUFFIX,icloud-content.com",
        "DOMAIN-SUFFIX,mzstatic.com",
    )),
    "WeChat": (["tencent"], 100, (), ()),  # no geosite:wechat; tencent covers WeChat/QQ
    # Common overseas services unified under the Google/AIs rule so GitHub and
    # Telegram do not fall through to DIRECT lists or FINAL by accident.
    "Google-GitHub-Telegram": (["google", "github", "telegram"], 100, (), ()),
    "YouTube": (["youtube"], 50, (), ()),
    "Proxy": (["geolocation-!cn"], 1000, (), ()),  # non-CN sites -> proxy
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
    for name, (cats, minimum, strip, manual) in MAP.items():
        merged = set(manual)
        for cat in cats:
            merged.update(convert(fetch(cat)))
        if strip:
            before = len(merged)
            merged = {r for r in merged
                      if not any(s in r.split(",", 1)[1] for s in strip)}
            print(f"{name}: stripped {before - len(merged)} rules matching {strip}")
        rules = sorted(merged)
        if len(rules) < minimum:
            print(f"FAIL {name}: only {len(rules)} rules from geosite:{','.join(cats)}",
                  file=sys.stderr)
            return 1
        src = ",".join(cats)
        if strip:
            src += f" minus {','.join(strip)}"
        if manual:
            src += " + manual"
        header = (f"# NAME: {name}\n# SOURCE: MetaCubeX/meta-rules-dat geosite:{src}\n"
                  f"# UPDATED: {today}\n# TOTAL: {len(rules)}\n")
        (OUT / f"{name}.list").write_text(header + "\n".join(rules) + "\n")
        print(f"{name}.list: {len(rules)} rules (geosite:{src})")
    # China: common Chinese app/company geosite categories merged (domain direct,
    # complements GEOIP which misses CN domains resolving to overseas CDN IPs).
    # Full geosite:cn is ~108k lines, too heavy; this stays a few thousand.
    china_cats = ["alibaba", "tencent", "baidu", "bytedance", "jd", "meituan",
                  "didi", "netease", "bilibili", "xiaohongshu", "zhihu",
                  "pinduoduo", "amap", "category-social-media-cn",
                  "weibo", "12306", "china-railway", "alipay", "taobao"]
    china_rules, used = set(), []
    for cat in china_cats:
        try:
            rules = convert(fetch(cat))
        except Exception as e:
            print(f"China: skip geosite:{cat} ({e})")
            continue
        if not rules:
            print(f"China: skip geosite:{cat} (empty)")
            continue
        used.append(cat)
        china_rules.update(rules)
    # Manual additions for categories MetaCubeX lacks.
    china_rules.update({"DOMAIN-SUFFIX,weibo.com", "DOMAIN-SUFFIX,12306.cn"})
    china_rules = sorted(china_rules)
    if len(china_rules) < 500:
        print(f"FAIL China: only {len(china_rules)} rules", file=sys.stderr)
        return 1
    header = (f"# NAME: China\n# SOURCE: MetaCubeX/meta-rules-dat geosite:"
              f"{','.join(used)} + manual weibo.com,12306.cn\n"
              f"# UPDATED: {today}\n# TOTAL: {len(china_rules)}\n")
    (OUT / "China.list").write_text(header + "\n".join(china_rules) + "\n")
    print(f"China.list: {len(china_rules)} rules (geosite:{','.join(used)})")
    # CN: geosite:cn is ~108k domains; GEOIP is the sane equivalent (matches old GEOIP_CN).
    (OUT / "CN.list").write_text(
        f"# NAME: CN\n# SOURCE: GEOIP (geosite:cn too large for Loon)\n# UPDATED: {today}\nGEOIP,cn\n")
    print("CN.list: GEOIP,cn")
    return 0

if __name__ == "__main__":
    sys.exit(main())
