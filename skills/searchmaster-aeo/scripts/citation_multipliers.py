#!/usr/bin/env python3
"""Score saved AI answers and find citation multipliers.

Usage: python3 citation_multipliers.py searchmaster-aeo [--answers searchmaster-aeo/answers]

Reads <dir>/brand.json, <dir>/prompts.md and <dir>/answers/<engine>/<id>.md.
Writes <dir>/citations.json and <dir>/citations.md. Standard library only; sends nothing.

prompts.md rows:  | p01 | best | category | best email API for startups |
             or:  p01 [best] [category] best email API for startups
brand.json: {"brand": "...", "aliases": [...], "domain": "...",
             "competitors": {"Name": "domain"} or {"Name": {"domain": "...", "aliases": [...]}},
             "not_confused_with": [{"name": "...", "terms": ["..."]}]}
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s)\]>\"'<]+")
MD_LINK_RE = re.compile(r"\]\((https?://[^)\s]+)\)")
BARE_HOST_RE = re.compile(r"(?<![@\w.-])((?:[a-z0-9-]+\.)+[a-z]{2,})(/[^\s)\]>,\"']*)?", re.I)
PROMPT_ROW_RE = re.compile(
    r"^\s*\|?\s*(?P<id>[bp]\d{1,3})\s*\|?\s*\[?(?P<type>[a-z]+)\]?\s*\|?\s*\[?(?P<words>category|buyer|brand|-)\]?\s*\|\s*(?P<text>.+?)\s*\|?\s*$",
    re.I,
)
PROMPT_ALT_RE = re.compile(
    r"^\s*(?P<id>[bp]\d{1,3})\s+\[(?P<type>[a-z]+)\]\s+\[(?P<words>category|buyer|brand|-)\]\s+(?P<text>.+?)\s*$",
    re.I,
)
FILE_EXTS = {"md", "html", "htm", "php", "aspx", "txt"}


def host_of(value):
    value = (value or "").strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", value, re.I):
        value = "https://" + value.lstrip("/")
    host = (urlparse(value).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def norm_url(url):
    url = url.rstrip(".,;:!?'\"")
    p = urlparse(url)
    host = (p.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    path = (p.path or "/").rstrip("/") or "/"
    return host + path


def owned(domain, host):
    return bool(domain) and (host == domain or host.endswith("." + domain))


def load_prompts(path):
    prompts = {}
    if not os.path.exists(path):
        return prompts
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = PROMPT_ALT_RE.match(line) or PROMPT_ROW_RE.match(line)
            if m and m.group("id").lower() not in ("id",):
                prompts[m.group("id").lower()] = {
                    "type": m.group("type").lower(),
                    "words": m.group("words").lower(),
                    "text": m.group("text").strip(),
                }
    return prompts


def load_brand(path):
    with open(path, encoding="utf-8") as f:
        b = json.load(f)
    names = [(b["brand"], [b["brand"]] + list(b.get("aliases") or []), host_of(b.get("domain", "")), True)]
    comps = b.get("competitors") or {}
    if isinstance(comps, list):
        comps = {c if isinstance(c, str) else c.get("name", ""): c for c in comps}
    for name, info in comps.items():
        if isinstance(info, dict):
            dom = host_of(info.get("domain", "") if "." in str(info.get("domain", "")) else "")
            aliases = [name] + list(info.get("aliases") or [])
            if not dom and "." in name:
                dom, aliases = host_of(name), list(info.get("aliases") or [])
        else:
            dom = host_of(info) if info and "." in str(info) else ""
            aliases = [name] if "." not in name else []
        names.append((name, aliases, dom, False))
    confuse = []
    for c in b.get("not_confused_with") or []:
        confuse.extend(t.lower() for t in (c.get("terms") or []))
    return names, confuse


def name_regex(alias):
    return re.compile(r"(?<![\w])" + re.escape(alias) + r"(?![\w])", re.I)


def sentence_at(text, pos):
    start = max(text.rfind(".", 0, pos), text.rfind("\n", 0, pos)) + 1
    ends = [i for i in (text.find(".", pos), text.find("\n", pos)) if i != -1]
    end = min(ends) if ends else len(text)
    return text[start:end].lower()


def mentions(text, aliases, confuse, is_brand):
    stripped = URL_RE.sub(" ", text)
    first = None
    for a in aliases:
        if not a:
            continue
        for m in name_regex(a).finditer(stripped):
            if is_brand and confuse and any(t in sentence_at(stripped, m.start()) for t in confuse):
                continue
            first = m.start() if first is None else min(first, m.start())
    return first


def cited(text, name_domains=()):
    """Return {normalized url: host} for citations in one answer.

    name_domains: domains that double as brand names (e.g. monday.com). A bare
    mention of such a domain inside a sentence or table row is the brand name,
    not a citation, unless it is written as a URL or shown as a citation chip
    (a line holding only the domain).
    """
    urls = set(MD_LINK_RE.findall(text)) | set(URL_RE.findall(text))
    out = {}
    for u in urls:
        n = norm_url(u)
        if n and "." in n.split("/")[0]:
            out[n] = n.split("/")[0]
    name_domains = {d for d in name_domains if d}
    chips = set()
    for line in text.split("\n"):
        chip = line.strip().lower()
        chip = chip[4:] if chip.startswith("www.") else chip
        if chip:
            chips.add(chip.rstrip("/"))
    bare = []
    for m in BARE_HOST_RE.finditer(URL_RE.sub(" ", text)):
        host = m.group(1).lower()
        host = host[4:] if host.startswith("www.") else host
        tld = host.rsplit(".", 1)[-1]
        if tld in FILE_EXTS:
            continue
        path = (m.group(2) or "/").rstrip("/.,;:") or "/"
        if host in name_domains and path == "/" and host not in chips:
            continue
        bare.append((host, path))
    # A bare-domain citation chip ("cloudwards.net") next to a full URL on the
    # same host in the same answer points at that page; don't collapse it to host/.
    for host, path in bare:
        if path == "/":
            pages = sorted(n for n, h in out.items() if h == host and n != host + "/")
            if pages:
                continue
        out.setdefault(host + path, host)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--answers", default=None)
    ap.add_argument("--min-prompts", type=int, default=2)
    a = ap.parse_args()
    answers_dir = a.answers or os.path.join(a.dir, "answers")
    names, confuse = load_brand(os.path.join(a.dir, "brand.json"))
    prompts = load_prompts(os.path.join(a.dir, "prompts.md"))
    brand_domain = names[0][2]

    rows = []
    url_prompts = defaultdict(set)
    url_engines = defaultdict(set)
    url_names = defaultdict(set)
    domain_prompts = defaultdict(set)

    for engine in sorted(os.listdir(answers_dir)) if os.path.isdir(answers_dir) else []:
        edir = os.path.join(answers_dir, engine)
        if not os.path.isdir(edir):
            continue
        for fn in sorted(os.listdir(edir)):
            if not fn.endswith((".md", ".txt")):
                continue
            pid = os.path.splitext(fn)[0].lower()
            with open(os.path.join(edir, fn), encoding="utf-8") as f:
                text = f.read()
            text = "\n".join(l for l in text.split("\n") if not re.match(r"^(Prompt|Engine):", l))
            meta = prompts.get(pid, {"type": "unknown", "words": "-", "text": ""})
            found = []
            for name, aliases, dom, is_brand in names:
                pos = mentions(text, aliases, confuse, is_brand)
                if pos is not None:
                    found.append((pos, name))
            found.sort()
            cites = cited(text, [dom for _, _, dom, _ in names])
            hosts = set(cites.values())
            discovery = meta["type"] != "branded" and not pid.startswith("b")
            for n, h in cites.items():
                if discovery:
                    url_prompts[n].add(pid)
                    url_engines[n].add(engine)
                    domain_prompts[h].add(pid)
                    for _, nm in found:
                        url_names[n].add(nm)
            rows.append({
                "engine": engine,
                "prompt": pid,
                "type": meta["type"],
                "words": meta["words"],
                "discovery": discovery,
                "named_in_order": [nm for _, nm in found],
                "brand_mentioned": any(nm == names[0][0] for _, nm in found),
                "brand_site_cited": any(owned(brand_domain, h) for h in hosts),
                "cited_urls": sorted(cites),
            })

    disc = [r for r in rows if r["discovery"]]
    per_engine = {}
    for r in disc:
        e = per_engine.setdefault(r["engine"], {"answers": 0, "brand_mentioned": 0, "brand_site_cited": 0, "names": defaultdict(int)})
        e["answers"] += 1
        e["brand_mentioned"] += int(r["brand_mentioned"])
        e["brand_site_cited"] += int(r["brand_site_cited"])
        for nm in r["named_in_order"]:
            e["names"][nm] += 1
    for e in per_engine.values():
        e["names"] = dict(sorted(e["names"].items(), key=lambda kv: -kv[1]))

    multipliers = []
    for n, pids in url_prompts.items():
        if len(pids) >= a.min_prompts:
            host = n.split("/")[0]
            multipliers.append({
                "url": n,
                "distinct_prompts": len(pids),
                "prompts": sorted(pids),
                "engines": sorted(url_engines[n]),
                "brands_named_in_citing_answers": sorted(url_names[n]),
                "brand_named_in_citing_answers": names[0][0] in url_names[n],
                "own_site": owned(brand_domain, host),
            })
    multipliers.sort(key=lambda m: (-m["distinct_prompts"], m["url"]))
    domains = sorted(
        ({"domain": d, "distinct_prompts": len(p), "prompts": sorted(p), "own_site": owned(brand_domain, d)} for d, p in domain_prompts.items()),
        key=lambda x: (-x["distinct_prompts"], x["domain"]),
    )

    words_gap = {}
    for w in ("category", "buyer"):
        sub = [r for r in disc if r["words"] == w]
        words_gap[w] = {"answers": len(sub), "brand_mentioned": sum(r["brand_mentioned"] for r in sub)}

    result = {
        "brand": names[0][0],
        "answers_scored": len(rows),
        "discovery_answers": len(disc),
        "per_engine": per_engine,
        "words_gap": words_gap,
        "citation_multipliers": multipliers,
        "cited_domains": domains,
        "answers": rows,
        "note": "Mentions are name matches, not recommendations. Read each answer to judge recommendations. One run per prompt is one sample.",
    }
    suffix = "" if not a.answers else "-" + os.path.basename(os.path.normpath(a.answers)).replace("answers", "").strip("-")
    suffix = suffix if suffix != "-" else ""
    with open(os.path.join(a.dir, f"citations{suffix}.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    lines = [f"# Citations for {names[0][0]}", "", f"Discovery answers scored: {len(disc)}", "", "## Brand mentions per engine", "", "| Engine | Answers | Brand mentioned | Brand site cited |", "|---|---|---|---|"]
    for e, v in sorted(per_engine.items()):
        lines.append(f"| {e} | {v['answers']} | {v['brand_mentioned']} | {v['brand_site_cited']} |")
    lines += ["", "## Category words vs buyer words", "", "| Words | Answers | Brand mentioned |", "|---|---|---|"]
    for w, v in words_gap.items():
        lines.append(f"| {w} | {v['answers']} | {v['brand_mentioned']} |")
    lines += ["", f"## Citation multipliers (cited in {a.min_prompts}+ distinct discovery prompts)", "", "| URL | Prompts | Engines | Brand named in citing answers | Brands named in citing answers |", "|---|---|---|---|---|"]
    for m in multipliers:
        lines.append(f"| {m['url']} | {m['distinct_prompts']} ({', '.join(m['prompts'])}) | {', '.join(m['engines'])} | {'yes' if m['brand_named_in_citing_answers'] else 'no'} | {', '.join(m['brands_named_in_citing_answers']) or '-'} |")
    if not multipliers:
        lines.append("| none | | | | |")
    lines += ["", result["note"], ""]
    with open(os.path.join(a.dir, f"citations{suffix}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
