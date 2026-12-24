import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import tracker as t
import enrich as e
from test_tracker import payload, RIGHTS
class V02(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)
        self.db=e.db_open(self.path/"test.sqlite")
        t.ingest(self.db,payload(title="Example (Online Multiplayer)"),RIGHTS)
    def tearDown(self):
        self.db.close();self.temp.cleanup()
    def test_scope_and_edition(self):
        self.assertIn("Dark Souls III",e.variants("Dark Souls III (online services)"))
        self.assertNotIn("Shadowrun",e.variants("Shadowrun (2007)"))
        self.assertIn("Scrolls",e.variants("Caller's Bane (previously known as Scrolls)"))
        self.assertIn("Modern Warfare 3",e.variants("Modern Warfare 3 (PC)"))
    def test_identifier_domains(self):
        self.assertEqual(e.identifiers("https://store.steampowered.com/app/1234/game"),[("steam","1234")])
        self.assertEqual(e.identifiers("https://www.gog.com/en/game/test_game"),[("gog","test_game")])
        for url in ["https://store.steampowered.com.evil.example/app/1234","https://web.archive.org/web/2020/https://store.steampowered.com/app/123","javascript:alert(1)","https://user@store.steampowered.com/app/123"]:
            self.assertEqual(e.identifiers(url),[])
    def test_idempotent_stage(self):
        self.assertEqual(e.stage(self.db)["provisional_release_candidates"],1)
        self.assertEqual(e.stage(self.db)["provisional_release_candidates"],1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM release_candidate").fetchone()[0],1)
    def test_query_safely_escapes(self):
        q=e.make_query(['Game "quoted" (online services)'],{})
        self.assertIn('Game \\"quoted\\"',q);self.assertIn("skos:altLabel",q)
    def evidence_item(self):
        return dict(revision=1,row_number=1,game="Example (Online Multiplayer)",variant={"name":"Example PC original","platform":"PC","edition":"original","store":"unknown","region":"unspecified"},
            dimension="official_service",value="retired_reported",scope="online services only",effective_date="2020-05-01",
            url="https://example.com/retirement",title="Service notice",publisher="Example Publisher",kind="publisher",
            publication_date=None,accessed_date="2026-12-22",rationale="Report concerns service only.",verification="reviewed_documentary")
    def write_evidence(self,items):
        path=self.path/"evidence.json";path.write_text(json.dumps(items));return path
    def test_evidence_scope_and_idempotence(self):
        f=self.write_evidence([self.evidence_item()])
        self.assertEqual(e.import_evidence(self.db,f)["inserted"],1)
        self.assertEqual(e.import_evidence(self.db,f)["inserted"],0)
        e.export(self.db,self.path/"out")
        p=json.loads((self.path/"out"/"profiles.json").read_text())["profiles"][0]
        self.assertEqual(p["dimensions"]["offline_play"],"unknown")
        self.assertEqual(p["observations"][0]["value"],"retired_reported")
        self.assertEqual(p["variants"][0]["id"],p["observations"][0]["variant_id"])
        self.assertEqual(p["scope_status"],"provisional")
    def test_wrong_title_rolls_back(self):
        item=self.evidence_item();bad=dict(item,game="Different")
        with self.assertRaises(ValueError):e.import_evidence(self.db,self.write_evidence([item,bad]))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM observation").fetchone()[0],0)
    def test_hands_on_guard(self):
        item=self.evidence_item();item["verification"]="reviewed_hands_on"
        with self.assertRaises(ValueError):e.import_evidence(self.db,self.write_evidence([item]))
    def test_unknown_not_overwritten(self):
        e.stage(self.db);e.export(self.db,self.path/"out")
        p=json.loads((self.path/"out"/"profiles.json").read_text())["profiles"][0]
        self.assertTrue(all(v=="unknown" for v in p["dimensions"].values()))
    def test_score_explainable(self):
        row={"release_date":"2004-01-01"}
        score,reason=e.candidate_score({"release_dates":["2004-01-01"],"steam_ids":["123"]},["exact"],row,[("steam","123")])
        self.assertEqual(score,12);self.assertEqual(len(reason),3)
    def test_matching_and_manual_review(self):
        result={"results":{"bindings":[{"title":{"value":"Example (Online Multiplayer)"},"game":{"value":"http://www.wikidata.org/entity/Q1"},"method":{"value":"scope_stripped"}},
             {"title":{"value":"Example (Online Multiplayer)"},"game":{"value":"http://www.wikidata.org/entity/Q2"},"method":{"value":"alias:exact"}}]}}
        props={"results":{"bindings":[]}}
        with patch("tracker.request_json",side_effect=[result,props]),patch("enrich.time.sleep"):
            r=e.run_match(self.db,"test",count=1)
        self.assertEqual(r["matching"]["ambiguous"],1)
        rid="pc:1:1";e.decide(self.db,rid,1,"Q1","confirmed","https://example.com","reviewed")
        with self.assertRaises(ValueError):e.decide(self.db,rid,1,"Q2","confirmed","https://example.com","reviewed")
        e.decide(self.db,rid,1,"Q2","rejected","https://example.com","different title")
        self.assertEqual(e.report(self.db)["matching"]["confirmed_identity_links"],1)
        e.export(self.db,self.path/"out")
        p=json.loads((self.path/"out"/"profiles.json").read_text())["profiles"][0]
        self.assertEqual(p["confirmed_identity"]["qid"],"Q1")
        self.assertEqual(p["confirmed_identity"]["review_scope"],"base_game_entity_not_edition")
    def test_pending_not_public(self):
        item=self.evidence_item();item["verification"]="pending"
        e.import_evidence(self.db,self.write_evidence([item]));e.export(self.db,self.path/"out")
        p=json.loads((self.path/"out"/"profiles.json").read_text())["profiles"][0]
        self.assertFalse(p["observations"])
if __name__=="__main__":unittest.main()
