#!/usr/bin/env python3
"""Capture the public documentation frontier; never execute page content.

Audit utility, not a Tinybrain runtime or importer. Writes only to --output.
"""
import argparse
import concurrent.futures
import hashlib
import json
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

BASE = "https://rainmana.github.io/tinybrain/"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag == "a":
            self.links.extend(v for k, v in attrs if k == "href")
        if tag in ("p", "li", "h1", "h2", "h3", "h4", "pre", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def fetch(url):
    try:
        with urlopen(Request(url, headers={"User-Agent": "Tinybrain-phase-zero-audit"}), timeout=30) as r:
            return r.status, r.read(), r.geturl()
    except HTTPError as e:
        return e.code, b"", url
    except Exception as e:
        return str(e), b"", url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    code, sitemap, _ = fetch(BASE + "sitemap.xml")
    if code != 200:
        raise SystemExit(f"sitemap unavailable: {code}")
    (args.output / "sitemap.xml").write_bytes(sitemap)
    seeds = {e.text for e in ET.fromstring(sitemap).iter() if e.tag.endswith("}loc")}
    pending, seen, rows = seeds | {BASE}, set(), []
    while pending:
        batch = sorted(pending - seen)
        pending = set()
        if not batch:
            break
        if len(seen) + len(batch) > 250:
            raise SystemExit("Unexpectedly large frontier; inspect before continuing")
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            for url, (status, body, final) in zip(batch, pool.map(fetch, batch)):
                seen.add(url)
                name = hashlib.sha256(url.encode()).hexdigest()[:16]
                row = {"url": url, "status": status, "final_url": final,
                       "in_sitemap": url in seeds, "bytes": len(body),
                       "sha256": hashlib.sha256(body).hexdigest() if body else None}
                if status == 200:
                    (args.output / f"{name}.html").write_bytes(body)
                    page = Page()
                    page.feed(body.decode("utf-8", errors="replace"))
                    (args.output / f"{name}.txt").write_text("".join(page.parts))
                    row["capture"] = f"{name}.html"
                    for href in page.links:
                        target = urldefrag(urljoin(url, href))[0]
                        parsed = urlparse(target)
                        if target.startswith(BASE) and not parsed.query and (parsed.path.endswith(("/", ".html", ".md"))):
                            pending.add(target)
                rows.append(row)
    manifest = {"retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                "sitemap_sha256": hashlib.sha256(sitemap).hexdigest(),
                "pages": sorted(rows, key=lambda x: x["url"])}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"requested": len(rows), "sitemap_pages": len(seeds),
                      "ok": sum(r["status"] == 200 for r in rows),
                      "failures": [r["url"] for r in rows if r["status"] != 200]}, indent=2))


if __name__ == "__main__":
    main()
