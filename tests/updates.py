"""Check the links between the task gallery, example pages and RSS feed offline."""
from datetime import timedelta
from email.utils import format_datetime, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
import re
import xml.etree.ElementTree as ET

DOCS = Path(__file__).resolve().parents[1] / "docs"
SITE = "https://makephysical-netizen.github.io/sr18-studio/"
GITHUB = "https://github.com/makephysical-netizen/sr18-studio"
FEED = SITE + "updates.xml"
ATOM = "{http://www.w3.org/2005/Atom}"
KINDS = ("Interactive demo", "Short CSV", "Industry case")
TASKS = {
    "People counting": ("lidar-people-counting", "doorway-counts", "retail-footfall"),
    "Warehouse occupancy": ("warehouse-bay-occupancy", "pallet-bays", "pallet-bay-dwell"),
    "Robot mapping": ("robot-loop-closure", "route-error", "slam-heading-error"),
    "Stockpile volume": ("stockpile-volume", "volume-change", "aggregate-stockpile-volume"),
    "Traffic counting": ("traffic-counting", "lane-counts", "two-lane-vehicle-counts"),
    "Zone dwell time": ("zone-dwell-time", "zone-events", "zone-dwell-events"),
}
# A gallery picture opens the illustrated reading. The feed and sitemap
# still point to the canonical page, which starts the exercise at zero.
FRAMES = {
    "lidar-people-counting": "#t=3.9&p=0",
    "warehouse-bay-occupancy": "#t=5.0&p=2",
    "robot-loop-closure": "#t=5.0&p=5",
    "stockpile-volume": "#t=10.0&p=1.3",
    "traffic-counting": "#t=3.6&p=0",
    "zone-dwell-time": "#t=5.0&p=3",
}


class Gallery(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.cards, self.links, self.rss, self.ids = [], [], [], []
        self.card = None
        self.in_head = False
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "head":
            self.in_head = True
        if tag == "link" and a.get("type") == "application/rss+xml":
            assert self.in_head and a["rel"] == "alternate" and a["title"].strip()
            self.rss.append(a["href"])
        if tag == "article" and "task" in a.get("class", "").split():
            assert self.card is None and a["aria-label"].strip()
            self.card = []
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
            if self.card is not None:
                self.card.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        if tag == "article" and self.card is not None:
            self.cards.append(tuple(self.card))
            self.card = None


def as_utc(value):
    moment = parsedate_to_datetime(value)
    assert moment.utcoffset() == timedelta(0)
    assert format_datetime(moment, usegmt=True) == value
    return moment


def check(docs=DOCS):
    gallery = Gallery((docs / "index.html").read_text(encoding="utf-8"))
    readme = (docs.parent / "README.md").read_text(encoding="utf-8")
    assert gallery.rss == [FEED] and gallery.links.count("updates.xml") == 1
    for address in (FEED, GITHUB + "/releases.atom", SITE + "#applications", SITE + "#follow"):
        assert "(" + address + ")" in readme, address
    assert GITHUB + "/releases.atom" in gallery.links
    for section in ("applications", "follow"):
        assert gallery.ids.count(section) == 1 and "#" + section in gallery.links
    urls = {node.text for node in ET.parse(docs / "sitemap.xml").iter() if node.tag.endswith("}loc")}
    expected = {}
    for topic, (demo, quick, case) in TASKS.items():
        files = (f"apps/{demo}.html", f"checks/{quick}.html", f"cases/{case}.html")
        assert gallery.cards.count((files[0] + FRAMES[demo], files[1] + "#first-csv", files[2])) == 1, topic
        for kind, path in zip(KINDS, files):
            address = SITE + path
            assert address in urls and address not in expected, path
            page = (docs / path).read_text(encoding="utf-8")
            assert f'<link rel="canonical" href="{address}">' in page, path
            if kind == "Short CSV":
                assert page.count('id="first-csv"') == 1
            expected[address] = (topic, kind)
    assert len(gallery.cards) == len(TASKS)
    root = ET.parse(docs / "updates.xml").getroot()
    assert root.tag == "rss" and root.get("version") == "2.0" and len(root) == 1
    channel = root.find("channel")
    assert channel.findtext("language") == "en" and channel.findtext("link") == SITE
    assert channel.findtext("title").strip() and channel.findtext("description").strip()
    assert len(channel.findall(ATOM + "link")) == 1
    assert channel.find(ATOM + "link").attrib == {
        "href": FEED, "rel": "self", "type": "application/rss+xml"
    }
    dates, identifiers, seen = [], set(), set()
    for item in channel.findall("item"):
        address = item.findtext("link")
        assert address in expected, address
        assert tuple(node.text for node in item.findall("category")) == expected[address], address
        for field in ("title", "description", "link", "guid", "pubDate"):
            assert len(item.findall(field)) == 1 and item.findtext(field).strip(), (address, field)
        guid = item.find("guid")
        path = address[len(SITE):]
        assert guid.get("isPermaLink") == "false" and guid.text not in identifiers
        assert re.fullmatch(re.escape(GITHUB) + "/blob/[0-9a-f]{40}/docs/" + re.escape(path), guid.text)
        identifiers.add(guid.text)
        dates.append(as_utc(item.findtext("pubDate")))
        seen.add(address)
    assert seen == set(expected) and dates == sorted(dates, reverse=True)
    assert as_utc(channel.findtext("lastBuildDate")) >= dates[0]
    print(f"PASS {len(TASKS)} application cards, {len(seen)} destinations, {len(dates)} RSS entries")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to keep assertions enabled.")
    check()
