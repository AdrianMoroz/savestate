import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tracker import *

def payload(revision=1, title="Example", platform="PC, PS4", state="Dead", release="2010-??-??", shutdown="2020-05-??", extra=""):
    values = [state, "Yes", "No", title, "Example Publisher", platform, release, shutdown, "", "Reported note"]
    head = "".join(f"<th>{html.escape(v)}</th>" for v in HEADER)
    cells = "".join(f"<td>{html.escape(v)}</td>" for v in values)
    return {"parse":{"revid":revision,"text":{"*":f'<table id="dead-game-table"><tr>{head}</tr><tr>{cells}</tr>{extra}</table>'}}}

RIGHTS={"query":{"rightsinfo":{"url":LICENSE_URL}}}

class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)
        self.db=connect(self.path/"test.sqlite")
    def tearDown(self):
        self.db.close()
        self.temp.cleanup()
    def test_ingest_idempotence(self):
        p=payload()
        self.assertEqual(ingest(self.db,p,RIGHTS)["inserted"],1)
        self.assertEqual(ingest(self.db,p,RIGHTS)["inserted"],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_record").fetchone()[0],1)
    def test_license_guard(self):
        with self.assertRaises(ValueError):ingest(self.db,payload(),{"query":{"rightsinfo":{"url":"https://unknown.example"}}})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM snapshot").fetchone()[0],0)
    def test_schema_drift(self):
        p=payload()
        p["parse"]["text"]["*"]=p["parse"]["text"]["*"].replace("Death date","Other")
        with self.assertRaises(ValueError):ingest(self.db,p,RIGHTS)
    def test_span_rejected(self):
        p=payload()
        p["parse"]["text"]["*"]=p["parse"]["text"]["*"].replace("<td>Dead","<td colspan='2'>Dead")
        with self.assertRaises(ValueError):parse_table(p["parse"]["text"]["*"])
    def test_same_revision_mutation(self):
        ingest(self.db,payload(),RIGHTS)
        with self.assertRaises(ValueError):ingest(self.db,payload(title="Changed"),RIGHTS)
    def test_date_precision(self):
        for raw,expected in [("2010-??-??",("2010","year")),("2020-05-??",("2020-05","month")),("2020-02-29",("2020-02-29","day")),
                             ("2021-02-29",(None,None)),("1/2/2020",(None,None)),("2020-13",(None,None)),("",(None,None))]:
            self.assertEqual(parse_date(raw),expected)
    def test_pc_filter(self):
        self.assertTrue(is_pc("Xbox, PC"))
        self.assertTrue(is_pc("Windows, Linux"))
        self.assertFalse(is_pc("PS4, Xbox"))
        self.assertFalse(is_pc("PCVR"))
    def test_no_assumption_in_export(self):
        ingest(self.db,payload(),RIGHTS)
        export(self.db,self.path/"out")
        r=json.loads((self.path/"out"/"records.json").read_text())["records"][0]
        self.assertEqual(r["source_state"],"Dead")
        self.assertEqual(r["pc_playability"],"unknown")
        self.assertIsNone(r["wikidata_identity"])
        self.assertEqual(r["source_license"],LICENSE)
        self.assertIn("oldid=1",r["source_url"])
    def test_revision_diff(self):
        ingest(self.db,payload(1),RIGHTS)
        ingest(self.db,payload(2,state="Fan-Resurrected"),RIGHTS)
        self.assertEqual(changes(self.db)["added_or_changed_rows"],1)
        self.assertEqual(changes(self.db)["removed_or_changed_rows"],1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_record").fetchone()[0],2)
    def test_links(self):
        self.assertIsNone(safe_link("javascript:alert(1)"))
        self.assertIsNone(safe_link("https://user:pass@example.com"))
        self.assertTrue(safe_link("/wiki/Example").startswith("https://stopkillinggames.wiki.gg/"))
    def test_match_and_review(self):
        ingest(self.db,payload(),RIGHTS)
        data={"results":{"bindings":[{"title":{"value":"Example"},"game":{"value":"http://www.wikidata.org/entity/Q123"},
                "p":{"value":"http://www.wikidata.org/prop/direct/P1733"},"value":{"value":"123"}}]}}
        with patch("tracker.request_json",return_value=data):
            run=match(self.db,"test",1)
        self.assertEqual(run["unique"],1)
        export(self.db,self.path/"out")
        self.assertIsNone(json.loads((self.path/"out"/"records.json").read_text())["records"][0]["wikidata_identity"])
        with self.assertRaises(ValueError):review(self.db,1,1,"Q999","confirmed","https://example.com","bad")
        review(self.db,1,1,"Q123","confirmed","https://example.com","Title and release verified")
        export(self.db,self.path/"out")
        self.assertEqual(json.loads((self.path/"out"/"records.json").read_text())["records"][0]["wikidata_identity"]["qid"],"Q123")
    def test_csv_formula_defense(self):
        ingest(self.db,payload(title="=malicious()"),RIGHTS)
        export(self.db,self.path/"out")
        with (self.path/"out"/"records.csv").open(encoding="utf-8-sig") as f:r=next(csv.DictReader(f))
        self.assertEqual(r["title"],"'=malicious()")
    def test_no_partial_insert_on_bad_row(self):
        with self.assertRaises(ValueError):ingest(self.db,payload(extra="<tr><td>bad</td></tr>"),RIGHTS)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM snapshot").fetchone()[0],0)

if __name__=="__main__":unittest.main()

class SecurityRegressionTests(unittest.TestCase):
    def test_bad_url_schemes_authorities_and_controls(self):
        for url in ("javascript:alert(1)", "data:text/html,test", "https:///bad", "https://@example.org", "https://[bad", "https://example.org:99999", "https://example.org/\nabc", "https://example.org\\evil"):
            self.assertIsNone(safe_link(url),url)
        self.assertEqual(safe_link("https://example.org/evidence"),"https://example.org/evidence")
    def test_injection_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=connect(Path(tmp)/"test.sqlite")
            for i,title in enumerate(["Robert'); DROP TABLE source_record;--","=1+1","<script>alert(1)</script>"],1):
                ingest(db,payload(i,title=title),RIGHTS)
                export(db,Path(tmp)/"out")
                self.assertEqual(db.execute("SELECT COUNT(*) FROM source_record").fetchone()[0],i)
                record=json.loads((Path(tmp)/"out/records.json").read_text())["records"][0]
                self.assertEqual(record["title"],title)
                with (Path(tmp)/"out/records.csv").open(encoding="utf-8-sig") as f:
                    self.assertEqual(next(csv.DictReader(f))["title"],"'"+title if title.startswith("=") else title)
            db.close()
