#!/usr/bin/env python3
"""Build RulesBlocker.plugin and AppAdBlock.plugin.

Sources:
- AWAvenue (upstream, downloaded) + local Block_HTTPDNS.plugin -> RulesBlocker.plugin
- fmz200 blockAds (upstream, downloaded, slim-extracted) + local custom_rules.plugin
  -> AppAdBlock.plugin

Custom overlay (custom_rules.plugin) is kept separate so daily upstream sync
never overwrites local customizations. Fails loudly (non-zero exit) on
download failure or if fmz200 extraction finds <10 app sections, so CI
never pushes broken files.

Usage: python3 build_plugins.py [--offline]
  --offline uses local caches: fmz200-full.plugin and awavenue.module
  (awavenue.module is downloaded once if missing).
"""
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
AWAVENUE_URL = "https://raw.githubusercontent.com/TG-Twilight/AWAvenue-Ads-Rule/main/Filters/AWAvenue-Ads-Rule-Loon.module"
FMZ200_URL = "https://raw.githubusercontent.com/fmz200/wool_scripts/main/Loon/plugin/blockAds.plugin"
# Referenced scripts are mirrored into scripts/ and served via jsDelivr:
# Loon on-device downloads from github.com/raw.githubusercontent.com time out.
SCRIPT_CDN_BASE = "https://cdn.jsdelivr.net/gh/dalalm777/loon-plugins@main/scripts/"
# script resources appear as script-path=URL, script("URL") and jq_file("URL")
SCRIPT_URL_RE = re.compile(r"https?://[^\s\"',)]+\.(?:js|jq)(?:\?[^\s\"',)]*)?")

# app name -> section-title aliases (fmz200 sections are marked `# > App名`)
# exact fmz200 section titles per app (prefix matching would pull in
# sub-apps like 京东云无线宝/滴滴青桔, which the slim version excluded)
APPS = {
    "微博": ["微博去广告&净化"],
    "京东": ["京东"],
    "淘宝": ["淘宝"],
    "拼多多": ["拼多多"],
    "小红书": ["小红书"],
    "知乎": ["知乎"],
    "B站": ["哔哩哔哩"],
    "抖音": ["抖音"],
    "微信": ["微信公众号", "微信解除链接限制"],
    "支付宝": ["支付宝"],
    "航旅纵横": ["航旅纵横"],
    "12306": ["12306"],
    "滴滴": ["滴滴出行"],
    "美团": ["美团", "美团 & 美团外卖"],
    "饿了么": ["饿了么"],
    "什么值得买": ["什么值得买"],
    "酷安": ["酷安"],
    "IT之家": ["IT之家"],
    "夸克": ["夸克"],
}
ALIASES = [a for v in APPS.values() for a in v]


def download_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "loon-plugins-sync"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status != 200:
            raise SystemExit(f"download failed {r.status}: {url}")
        return r.read()


def download(url: str) -> str:
    return download_bytes(url).decode("utf-8", errors="replace")


def mirror_scripts(text: str, offline: bool) -> str:
    """Download every referenced .js/.jq script into scripts/ and rewrite
    its URL to the jsDelivr mirror of this repo. Basename collisions get an
    owner prefix (e.g. fmz200_weibo_main.js vs zmqcherish_weibo_main.js).
    Offline: reuse existing scripts/ files, download only missing ones.
    Fails loudly listing every failed download."""
    urls = sorted(set(SCRIPT_URL_RE.findall(text)))
    # already-mirrored URLs need no work
    urls = [u for u in urls if not u.startswith(SCRIPT_CDN_BASE)]
    if not urls:
        return text
    basenames = Counter(urllib.parse.urlparse(u).path.rsplit("/", 1)[-1] for u in urls)
    scripts_dir = BASE / "scripts"
    scripts_dir.mkdir(exist_ok=True)
    failures = []
    for url in urls:
        path = urllib.parse.urlparse(url).path
        basename = path.rsplit("/", 1)[-1]
        if basenames[basename] > 1:
            owner = path.strip("/").split("/")[0]
            basename = f"{owner}_{basename}"
        dest = scripts_dir / basename
        if offline and dest.exists() and dest.stat().st_size > 0:
            pass
        else:
            try:
                data = download_bytes(url)
                if not data:
                    raise ValueError("empty response")
                dest.write_bytes(data)
            except Exception as e:  # collect all, report together
                failures.append(f"{url}: {e}")
                continue
        text = text.replace(url, SCRIPT_CDN_BASE + basename)
    if failures:
        raise SystemExit("script mirror download failures:\n" + "\n".join(failures))
    print(f"mirrored {len(urls)} scripts into scripts/")
    return text


def parse_sections(text: str) -> dict:
    """Return {normalized_section_name: [lines]}; header lines under ''."""
    sections, current = {"": []}, ""
    for line in text.splitlines():
        m = re.match(r"^\[([^\]]+)\]\s*$", line.strip())
        if m:
            current = m.group(1).strip().lower()
            sections.setdefault(current, [])
        else:
            sections[current].append(line)
    return sections


def dedupe(lines):
    seen, out = set(), []
    for line in lines:
        key = line.strip()
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return out


def extract_fmz200(text: str):
    """Slim-extract kept apps from fmz200 full plugin. Returns (sections, apps_found)."""
    src = parse_sections(text)
    kept = {"argument": [], "rule": [], "rewrite": [], "script": [], "mitm": []}
    apps_found = set()

    for sec in ("rule", "rewrite", "script"):
        keeping = False
        for line in src.get(sec, []):
            m = re.match(r"^#\s*>\s*(.+?)\s*$", line)
            if m and not line.startswith("# >>"):
                title = m.group(1)
                keeping = title in ALIASES
                if keeping:
                    for app, aliases in APPS.items():
                        if title in aliases:
                            apps_found.add(app)
            elif line.startswith("# >>"):
                keeping = False
                continue
            if keeping:
                kept[sec].append(line)

    # Argument switches: keep if tag mentions a kept app, or referenced via ${name}
    body = "\n".join(kept["rule"] + kept["rewrite"] + kept["script"])
    referenced = set(re.findall(r"\$\{([A-Za-z0-9_]+)\}", body))
    for line in src.get("argument", []):
        m = re.match(r"^([A-Za-z0-9_]+)\s*=", line)
        if not m:
            continue
        if m.group(1) in referenced:  # tag matching pulls sub-apps (e.g. 哔哩哔哩漫画)
            kept["argument"].append(line)

    # MITM hostname: keep full upstream line(s); cannot split per app reliably
    kept["mitm"] = [l for l in src.get("mitm", []) if l.strip()]
    return kept, apps_found


def merge_mitm(*line_groups):
    hosts, seen = [], set()
    for group in line_groups:
        for line in group:
            m = re.match(r"^\s*hostname\s*=\s*(.+)$", line, re.I)
            if not m:
                continue
            for h in m.group(1).split(","):
                h = h.strip()
                if h and h not in seen:
                    seen.add(h)
                    hosts.append(h)
    return [f"hostname = {', '.join(hosts)}"] if hosts else []


def render(header, ordered_sections):
    out = header.rstrip().splitlines() + [""]
    for name, lines in ordered_sections:
        lines = dedupe([l for l in lines])
        if not any(l.strip() for l in lines):
            continue
        out.append(f"[{name}]")
        out.extend(lines)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main():
    offline = "--offline" in sys.argv

    # --- fetch sources ---
    if offline:
        fmz_text = (BASE / "fmz200-full.plugin").read_text(encoding="utf-8", errors="replace")
        cache = BASE / "awavenue.module"
        if cache.exists():
            awa_text = cache.read_text(encoding="utf-8", errors="replace")
        else:
            awa_text = download(AWAVENUE_URL)
            cache.write_text(awa_text, encoding="utf-8")
    else:
        awa_text = download(AWAVENUE_URL)
        fmz_text = download(FMZ200_URL)
        (BASE / "awavenue.module").write_text(awa_text, encoding="utf-8")
        (BASE / "fmz200-full.plugin").write_text(fmz_text, encoding="utf-8")

    if len(awa_text) < 1000 or len(fmz_text) < 50000:
        raise SystemExit("downloaded source suspiciously small; aborting")

    # --- RulesBlocker: AWAvenue rules + HTTPDNS rule/rewrite/mitm ---
    awa = parse_sections(awa_text)
    httpdns = parse_sections((BASE / "Block_HTTPDNS.plugin").read_text(encoding="utf-8", errors="replace"))
    if not awa.get("rule"):
        raise SystemExit("AWAvenue [Rule] section empty; aborting")
    rules_plugin = render(
        "#!name=规则拦截器\n"
        "#!desc=AWAvenue秋风广告规则 + HTTPDNS拦截器（GitHub Actions每日自动同步上游）\n"
        "#!author=TG-Twilight, fmz200, dalalm777\n"
        "#!icon=https://raw.githubusercontent.com/dalalm777/loon-plugins/main/icons/RulesBlocker.png\n"
        "#!homepage=https://github.com/dalalm777/loon-plugins\n"
        "#!tag=去广告, 规则, HTTPDNS",
        [
            ("Rule", awa.get("rule", []) + ["", "# > HTTPDNS拦截器"] + httpdns.get("rule", [])),
            ("Rewrite", httpdns.get("rewrite", [])),
            ("MitM", merge_mitm(httpdns.get("mitm", []))),
        ],
    )

    # --- AppAdBlock: fmz200 slim + custom overlay ---
    slim, apps_found = extract_fmz200(fmz_text)
    print(f"fmz200 slim apps found ({len(apps_found)}): {sorted(apps_found)}")
    missing = sorted(set(APPS) - apps_found)
    if missing:
        print(f"apps not in upstream (skipped): {missing}")
    if len(apps_found) < 10:
        raise SystemExit(f"extraction found only {len(apps_found)} apps (<10); aborting")

    custom = parse_sections((BASE / "custom_rules.plugin").read_text(encoding="utf-8", errors="replace"))
    app_plugin = render(
        "#!name=常用App去广告合集\n"
        "#!desc=fmz200常用App精简提取 + 自用规则（亲邻开门/星星充电），GitHub Actions每日自动同步上游\n"
        "#!author=奶思[https://github.com/fmz200], dalalm777\n"
        "#!icon=https://raw.githubusercontent.com/dalalm777/loon-plugins/main/icons/AppAdBlock.png\n"
        "#!homepage=https://github.com/dalalm777/loon-plugins\n"
        "#!tag=去广告, fmz200, 自用",
        [
            ("Argument", slim["argument"] + custom.get("argument", [])),
            ("Rule", slim["rule"] + ["", "# > 自用规则（亲邻开门/星星充电）"] + custom.get("rule", [])),
            ("Rewrite", slim["rewrite"] + ["", "# > 自用规则（星星充电）"] + custom.get("rewrite", [])),
            ("Script", slim["script"] + ["", "# > 自用规则（星星充电）"] + custom.get("script", [])),
            ("MitM", merge_mitm(slim["mitm"], custom.get("mitm", []))),
        ],
    )
    app_plugin = mirror_scripts(app_plugin, offline)

    (BASE / "RulesBlocker.plugin").write_text(rules_plugin, encoding="utf-8")
    (BASE / "AppAdBlock.plugin").write_text(app_plugin, encoding="utf-8")
    for name in ("RulesBlocker.plugin", "AppAdBlock.plugin"):
        p = BASE / name
        print(f"{name}: {p.stat().st_size} bytes, {len(p.read_text(encoding='utf-8').splitlines())} lines")


if __name__ == "__main__":
    main()
