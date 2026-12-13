from datetime import datetime, timezone
from pathlib import Path

from radar import feeds, rules, sources

FIXTURES = Path(__file__).parent / "fixtures"
SINCE = datetime(2026, 12, 1, tzinfo=timezone.utc)


class FakeResponse:
    def __init__(self, text="", json_data=None, status=200):
        self.text, self._json, self.status_code = text, json_data, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._json


class FakeHTTP:
    def __init__(self, response):
        self.response = response

    def get(self, url, **kw):
        return self.response


def test_rss_items_filters_old_and_undated():
    items = list(feeds.rss_items((FIXTURES / "recalls.xml").read_text(), SINCE))
    assert [i["url"] for i in items] == ["https://example.gov/a", "https://example.gov/b"]
    assert items[0]["description"] == "The mix may contain undeclared milk ."


def test_fda_recalls_keeps_food_only():
    http = FakeHTTP(FakeResponse((FIXTURES / "recalls.xml").read_text()))
    out = sources.fda_recalls(http, SINCE)
    assert len(out) == 1
    assert out[0]["company"] == "Sunflower Food Company"
    assert out[0]["date"] == "2026-12-09"


def test_openfda_groups_products_by_event():
    rec = {"recalling_firm": "Acme Foods", "event_id": "9001", "report_date": "20261209",
           "reason_for_recall": "Listeria", "classification": "Class I"}
    data = {"results": [{**rec, "product_description": "Bar A"}, {**rec, "product_description": "Bar B"},
                        {**rec, "event_id": "9002", "product_description": "Soup"}]}
    out = sources.openfda_enforcement(FakeHTTP(FakeResponse(json_data=data)), SINCE)
    assert len(out) == 2
    assert out[0]["detail"]["products"] == 2
    assert out[0]["date"] == "2026-12-09"


def test_openfda_404_means_nothing_new():
    assert sources.openfda_enforcement(FakeHTTP(FakeResponse(status=404)), SINCE) == []


def test_company_extraction():
    assert rules.recall_company("ZENITH FOODS LLC ISSUES ALERT ON DRIED GOBY") == "ZENITH FOODS LLC"
    assert rules.recall_company("Paras brand Wheat Free Flour recalled") == "Paras"
    assert rules.warning_company("FDA sends warning letter to Blue Ridge Dairy, citing sanitation") == "Blue Ridge Dairy"
    assert rules.hire("Acme Foods Names Jo Ray as VP of Food Safety - Food Dive") == ("Acme Foods", "VP of Food Safety")


def test_dedupe_by_headline():
    a = {"id": "1", "title": "Tea recalled because of Salmonella"}
    b = {"id": "2", "title": "Tea Recalled Because of Salmonella!"}
    assert sources.dedupe([a, b]) == [a]
