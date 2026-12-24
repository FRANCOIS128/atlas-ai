import json
from xml.etree import ElementTree

from visual.chart import TARGET, chart
from visual.protocol import ROOT


def test_svg_replays_measurements():
    report = json.loads((ROOT / "comparison.json").read_text())
    svg = chart(report)
    assert TARGET.read_text(encoding="utf-8") == svg
    root = ElementTree.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert not any("href" in attr for node in root.iter() for attr in node.attrib)
    text = set(root.itertext())
    assert {"6/12", "12/12", "4/12", "9/12", "2/2", "3.19 s"} <= text
    assert "A3" in svg
    report["ocr"]["total"].update(localized=7, p95_ms=4210)
    changed = chart(report)
    assert "7/12" in changed and "4.21 s" in changed
    assert "3.19 s" not in changed
