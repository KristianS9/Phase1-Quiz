"""Run with: python3 -m unittest discover tests"""
import datetime
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import quiz_audit as qa  # noqa: E402

TEXT = (ROOT / "script.js").read_text("utf-8")
BANK = qa.read_bank(TEXT)

SAMPLE = '''const BLOCKS = {
  "1": {
    lectures: {
      "Lecture": [
        ["Which hormone is secreted by the beta cells of the pancreatic islets?",["Insulin","Glucagon","Somatostatin","Ghrelin","Gastrin"],"B","Beta cells recieve glucose and secrete insulin."],
        ["Second question?", ["One", "Two", "Three", "Four", "Five"], "A", "Because one."]],
    }
  }
};
const OTHER = 1;'''
STEM = "Which hormone is secreted by the beta cells of the pancreatic islets?"


def fix(**kw):
    return {"stem": STEM, "reason": "test", **kw}


class ReadingTheBank(unittest.TestCase):
    def test_matches_what_the_browser_sees(self):
        """Includes the last question of each lecture, which the old script missed."""
        out = subprocess.run(["node", str(ROOT / "tests" / "bank.js")], capture_output=True, text=True, check=True)
        real = {json.dumps([x["block"], x["lecture"], x["q"]], ensure_ascii=False) for x in json.loads(out.stdout)}
        read = {json.dumps([e["block"], e["lecture"], e["q"]], ensure_ascii=False) for e in BANK}
        self.assertEqual(read - real, set())
        # Two equation questions are laid out over several lines and are edited by hand.
        missed = [json.loads(x) for x in real - read]
        self.assertEqual({m[0] for m in missed}, {"eq2"})
        self.assertEqual(len(missed), 2)

    def test_every_question_can_be_found(self):
        for e in BANK:
            self.assertEqual(qa.locate(BANK, e["q"][0])["line"], e["line"])


class Sorting(unittest.TestCase):
    def tier(self, old, new):
        before = ["Q", [old, "b", "c", "d", "e"], "A", "x"]
        return qa.classify(before, ["Q", [new, "b", "c", "d", "e"], "A", "x"])[0]

    def test_automatic(self):
        for old, new in [
            ("recieve signal", "receive signal"), ("Recieve signal", "Receive signal"),
            ("Insulin , glucagon", "Insulin, glucagon"), ("Renal  failure", "Renal failure"),
            ("It is absorbed", "It is absorbed."), ("patients blood", "patients' blood"),
        ]:
            self.assertEqual(self.tier(old, new), "auto", (old, new))

    def test_needs_approval(self):
        for old, new in [
            ("Hypokalaemia", "Hyperkalaemia"), ("Afferent arteriole", "Efferent arteriole"),
            ("Increased preload", "Decreased preload"), ("Ureter", "Urethra"), ("ileum", "ilium"),
            ("Onset <8 years", "Onset >8 years"), ("↑ renin", "↓ renin"), ("Na⁺ influx", "Na⁻ influx"),
            ("is not reabsorbed", "is now reabsorbed"), ("is not reabsorbed", "is reabsorbed"),
            ("Drop of 120 mmHg", "Drop of 20 mmHg"), ("pH 7.4", "pH 74"), ("1,500 mL", "1.500 mL"),
            ("1.5 mg", "15 mg"), ("ratio 1:10", "ratio 110"), ("10²", "102"), ("−90 mV", "90 mV"),
            ("Inflammation → Proliferation", "Proliferation → Inflammation"), ("CO", "Co"),
            ("β-blocker", "α-blocker"), ("(TnC) binds", "TnC binds"), ("recieve 5 mg", "receive 50 mg"),
            ("anti-inflammatory", "inflammatory"), ("α1", "α2"),
        ]:
            self.assertEqual(self.tier(old, new), "review", (old, new))

    def test_changing_the_answer_always_needs_approval(self):
        q = ["Q", list("abcde"), "A", "x"]
        self.assertEqual(qa.classify(q, ["Q", list("abcde"), "B", "x"])[0], "review")

    def test_reordering_options_needs_approval(self):
        q = ["Q", ["one", "two", "c", "d", "e"], "A", "x"]
        self.assertEqual(qa.classify(q, ["Q", ["two", "one", "c", "d", "e"], "A", "x"])[0], "review")

    def test_no_typo_entry_is_a_word_the_quiz_uses(self):
        used = {t.lower() for e in BANK for s in (e["q"][0], *e["q"][1], e["q"][3]) for t in qa._tokens(s)}
        self.assertEqual(used & set(qa.COMMON_TYPOS), set())
        self.assertFalse(set(qa.COMMON_TYPOS) & set(qa.COMMON_TYPOS.values()))


class Applying(unittest.TestCase):
    def run_one(self, f, tier="all", text=SAMPLE):
        new, results = qa.apply_fixes(text, [f], tier)
        return new, results[0]

    def test_answer_named_by_text(self):
        new, r = self.run_one(fix(correct_option="Insulin"))
        self.assertEqual((r["status"], r["tier"]), ("applied", "review"))
        self.assertEqual(qa.correct_text(qa.read_bank(new)[0]["q"]), "Insulin")
        self.assertEqual(sum(a != b for a, b in zip(SAMPLE.split("\n"), new.split("\n"))), 1)

    def test_auto_tier_leaves_review_fixes_alone(self):
        new, r = self.run_one(fix(correct_option="Insulin"), "auto")
        self.assertEqual((new, r["status"]), (SAMPLE, "skipped: other tier"))

    def test_last_question_keeps_its_closing_bracket(self):
        f = {"stem": "Second question?", "reason": "x", "correct_option": "Two"}
        new, r = self.run_one(f)
        self.assertEqual(r["status"], "applied")
        self.assertTrue(new.split("\n")[5].endswith('"Because one."]],'))

    def test_refusals(self):
        bad = [
            fix(new_correct_letter="A"), fix(correct_option="Cortisol"), fix(options={"Cortisol": "x"}),
            fix(options={"Insulin": "glucagon"}), fix(options={"Insulin": ""}),
            fix(options={"Insulin": "<img src=x onerror=alert(1)>"}), fix(new_stem="two\nlines"),
            fix(new_stem="Second question?"), fix(correct_option="Glucagon"),
            {"stem": STEM, "correct_option": "Insulin"}, {"stem": "Which hormone", "reason": "x"},
            fix(correct_option="Insulin", reason="someone@example.com said so"),
        ]
        for f in bad:
            new, r = self.run_one(f)
            self.assertTrue(r["status"].startswith("refused"), (f, r))
            self.assertEqual(new, SAMPLE)

    def test_one_change_per_question_per_run(self):
        new, r = qa.apply_fixes(SAMPLE, [fix(correct_option="Insulin"), fix(correct_option="Ghrelin")])
        self.assertTrue(r[1]["status"].startswith("refused"))

    def test_rewriting_any_real_line_unchanged_is_lossless(self):
        lines = TEXT.split("\n")
        for e in BANK:
            line = e["prefix"] + qa.dump_like(lines[e["line"]], e["q"]) + e["suffix"]
            self.assertEqual(qa.parse_line(line)[1], e["q"])


class Gate(unittest.TestCase):
    def auto(self, head, base=SAMPLE):
        changes, problems = qa.compare(base, head)
        return bool(changes) and not problems and all(c["tier"] == "auto" for c in changes)

    def test_typo_passes(self):
        self.assertTrue(self.auto(SAMPLE.replace("recieve", "receive")))

    def test_everything_else_is_held(self):
        for head in [
            SAMPLE,
            SAMPLE.replace('"B","Beta', '"A","Beta'),
            SAMPLE.replace("recieve", "receive").replace("OTHER = 1", "OTHER = 2"),
            SAMPLE.replace("const OTHER = 1;", "const OTHER = 1;\nalert(1);"),
            SAMPLE.replace('"Because one."]],', '"Because one."],'),
            SAMPLE.replace('insulin."],', 'insulin."],alert(1),'),
            SAMPLE.replace('      "Lecture": [', '      "Lecture two": ['),
        ]:
            self.assertFalse(self.auto(head))


class Batches(unittest.TestCase):
    def test_covers_the_whole_bank(self):
        start, seen = datetime.date(2027, 1, 1), set()
        for d in range(54):
            seen |= {e["line"] for e in qa.batch(BANK, 20, start + datetime.timedelta(d))}
        self.assertEqual(seen, {e["line"] for e in BANK})


if __name__ == "__main__":
    unittest.main()
