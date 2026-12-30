"""Check public URLs, crawlable links and preview images without a network connection."""
from collections import deque
from html.parser import HTMLParser
from pathlib import Path
from struct import unpack
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1] / "docs"
BASE = "https://makephysical-netizen.github.io/sr18-studio/"
CHECKS = {"", "doorway-counts.html", "pallet-bays.html", "route-error.html",
          "volume-change.html", "lane-counts.html", "zone-events.html"}


def local(url):
    if not url.startswith(BASE) or urlsplit(url).query or urlsplit(url).fragment:
        raise ValueError(url)
    file = (ROOT / url[len(BASE):]).resolve()
    file.relative_to(ROOT)
    return file / "index.html" if url.endswith("/") else file


class Page(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.meta, self.canonical, self.links = {}, [], set()
        self.in_head = False
        self.head_tags = []
        self.h1_count = 0
        self.in_title = False
        self.titles = []
        self.preview_labels = {}
        self.description_count = 0
        self.url = url
        self.feed(local(url).read_text(encoding="utf-8"))
        self.close()

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "head":
            self.in_head = False
            self.head_tags.append("/head")

    def handle_data(self, text):
        if self.in_title:
            self.titles[-1] += text

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
            self.head_tags.append("head")
        if tag == "title" and self.in_head:
            self.in_title = True
            self.titles.append("")
        if tag == "body":
            self.head_tags.append("body")
        props = dict(attrs)
        href = props.get("href", "")
        if tag == "link" and "canonical" in props.get("rel", "").split():
            assert self.in_head, ("canonical outside head", self.url)
            self.canonical.append(href)
        if tag == "meta":
            assert self.in_head, ("metadata outside an explicit head", self.url)
            self.meta[props.get("name") or props.get("property")] = props.get("content", "")
            if props.get("name") == "description":
                self.description_count += 1
        if tag == "img":
            assert "alt" in props, (self.url, props.get("src"))
            src = props.get("src", "")
            if self.url == BASE and src.startswith("apps/") and src.endswith(".png"):
                self.preview_labels[src] = (props["alt"] or "").strip()
        if tag == "h1":
            self.h1_count += 1
        if tag == "a" and href:
            target = urljoin(self.url, href).split("#")[0].split("?")[0]
            if target.endswith("/index.html"):
                target = target[:-len("index.html")]
            self.links.add(target)


def check_previews(pages):
    # The overview for each collection must show all six tasks. It cannot
    # silently fall back to one doorway or one robot image.
    previews = set()
    for folder in ("apps/", "checks/", "cases/"):
        urls = [url for url in pages if url.startswith(BASE + folder)]
        assert len(urls) == 7, folder
        for url in urls:
            meta = pages[url].meta
            assert meta["og:url"] == url and meta["og:type"] == "website", url
            assert meta["og:title"].strip() and meta["og:description"].strip(), url
            assert meta["twitter:card"] == "summary_large_image", url
            assert meta["og:image:alt"].strip(), url
            image = local(meta["og:image"])
            with image.open("rb") as src:
                data = src.read(24)
            assert data[:8] == bytes.fromhex("89504e470d0a1a0a"), image
            size = unpack(">II", data[16:24])
            assert size == (int(meta["og:image:width"]), int(meta["og:image:height"])), image
            if url == BASE + folder:
                assert size == (1200, 630) and image.name.startswith("six-"), image
                assert image not in previews, image
                previews.add(image)
    assert len(previews) == 3


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to keep assertions enabled.")
    urls = [n.text for n in ET.parse(ROOT / "sitemap.xml").iter() if n.tag.endswith("}loc")]
    assert len(urls) == len(set(urls)) and BASE in urls
    pages = {url: Page(url) for url in urls}
    labels = pages[BASE].preview_labels
    assert set(labels) == {f"apps/{key}.png" for key in
                           ("people", "warehouse", "robotics", "measurement", "traffic", "safety")}
    assert all(labels.values()) and len(set(labels.values())) == 6
    descriptions, titles = set(), set()
    for url, page in pages.items():
        assert page.canonical == [url], (url, page.canonical)
        assert page.head_tags == ["head", "/head", "body"], url
        assert page.h1_count == page.description_count == 1, url
        assert len(page.titles) == 1, url
        title = page.titles[0].strip()
        assert title and title not in titles, url
        titles.add(title)
        text = page.meta["description"].strip()
        # Keep search summaries within Bing Webmaster Tools' suggested range.
        assert 25 <= len(text) <= 160, (url, len(text))
        assert text not in descriptions, ("repeated description", url)
        descriptions.add(text)
        for key in ("robots", "googlebot", "bingbot"):
            assert "noindex" not in page.meta.get(key, "").lower(), url
    check_previews(pages)
    depths, queue = {BASE: 0}, deque([BASE])
    while queue:
        url = queue.popleft()
        for target in pages[url].links:
            if target in pages and target not in depths:
                depths[target] = depths[url] + 1
                queue.append(target)
    assert depths.keys() == pages.keys(), set(pages) - set(depths)
    for part in CHECKS:
        url = BASE + "checks/" + part
        assert depths[url] == 1, url
        page = pages[url]
        assert page.meta["og:url"] == url and local(page.meta["og:image"]).is_file(), url
        if part:
            assert url[:-5] + ".zip" in page.links, url
            assert local(url[:-5] + ".zip").is_file(), url
    print(f"PASS {len(urls)} discoverable pages, 21 sharing previews, {len(CHECKS)} direct links, six tool downloads")


if __name__ == "__main__":
    main()
