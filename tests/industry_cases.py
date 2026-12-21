"""Run from any directory with Python 3. No external packages required."""
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

docs = Path(__file__).resolve().parents[1] / "docs"
cases = docs / "cases"
urls = [e.text for e in ET.parse(docs / "sitemap.xml").iter() if e.tag.endswith("}loc")]
expected = {
    "people": "1 1",
    "warehouse": "A True\nB False",
    "robotics": "0.0 0.49",
    "measurement": "1.02",
    "traffic": "2 lane_1 14.4\n4 lane_2 10.8\n6 lane_1 18\n8 lane_1 14.4",
    "safety": "5.0",
}
for name, value in expected.items():
    result = subprocess.check_output([sys.executable, "-I", str(cases / (name + ".py"))],
                                     cwd=docs / "apps", universal_newlines=True)
    assert result.strip() == value, (name, result)
pages = sorted(cases.glob("*.html"))
assert len(pages) == 7
for page in pages:
    slug = "" if page.name == "index.html" else page.name
    url = "https://makephysical-netizen.github.io/sr18-studio/cases/" + slug
    assert urls.count(url) == 1 and f'rel="canonical" href="{url}"' in page.read_text(encoding="utf8")
print("PASS six CSV checks and seven canonical URLs")
