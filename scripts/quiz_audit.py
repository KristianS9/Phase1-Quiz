#!/usr/bin/env python3
"""
quiz_audit.py — finds, sorts and applies corrections to the question bank in script.js.

The rule this file enforces
---------------------------
AUTO    Goes live without a person. Only two kinds of change qualify:
          - spacing or sentence punctuation, with every word, number and symbol
            unchanged and in the same order
          - a known misspelling from COMMON_TYPOS swapped for its correction
REVIEW  Everything else, including any change to which answer is correct.
        Goes live only when Kristian merges the pull request.

The tier is worked out from the before and after text alone. Nothing a caller
says about its own fix is taken into account.

Options are always named by their text. The app shuffles the options on every
attempt, so a letter in a student's report does not match the letter in script.js.

Commands
  find TEXT                         show matching questions as stored
  suspects                          questions whose explanation fits another option better
  batch [--size N] [--date D]       today's slice of the bank to read through
  apply FIXES.json --tier auto|review|all [--write]
  gate BASE.js HEAD.js              exit 0 only if every difference is AUTO
  report BASE.js HEAD.js            before/after table in Markdown

FIXES.json is a list of objects:
  stem            full question text, or its first 60+ characters if that is unique
  correct_option  text of the option that should be marked correct (after edits)
  options         {"current option text": "replacement text"}
  new_stem, new_explanation
  reason          why, in one or two sentences. This repository is public:
                  never include a reporter's email address or name.
"""

import argparse
import datetime
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

SCRIPT_JS = Path(__file__).resolve().parent.parent / "script.js"
LETTERS = "ABCDE"
FIX_FIELDS = {"stem", "correct_option", "options", "new_stem", "new_explanation", "reason"}
MIN_PREFIX = 60

# Misspelling -> correction. Every key must be a non-word, never a real term, so
# that no entry can turn one valid word into another.
COMMON_TYPOS = {
    "abcess": "abscess", "accomodate": "accommodate", "accross": "across",
    "acheive": "achieve", "adminster": "administer", "agressive": "aggressive",
    "anaemai": "anaemia", "appearence": "appearance", "arrythmia": "arrhythmia",
    "assymetric": "asymmetric", "begining": "beginning", "beleive": "believe",
    "catagory": "category", "characterisitc": "characteristic",
    "consistant": "consistent", "definately": "definitely",
    "develope": "develop", "diagnosise": "diagnose", "diarrhoae": "diarrhoea",
    "differnt": "different", "embarass": "embarrass", "enviroment": "environment",
    "existance": "existence", "follwing": "following", "foriegn": "foreign",
    "fourty": "forty", "freqently": "frequently", "goverment": "government",
    "haemorrage": "haemorrhage", "immediatly": "immediately", "independant": "independent",
    "inflamation": "inflammation", "inflamatory": "inflammatory", "lenght": "length",
    "maintainance": "maintenance", "mechansim": "mechanism", "mechanim": "mechanism",
    "neccessary": "necessary", "necesary": "necessary", "noticable": "noticeable",
    "occassion": "occasion", "occured": "occurred", "occuring": "occurring",
    "occurence": "occurrence", "opthalmic": "ophthalmic", "organsim": "organism",
    "paitent": "patient", "pateint": "patient", "persistant": "persistent",
    "posession": "possession", "preceeding": "preceding", "prevelance": "prevalence",
    "priviledge": "privilege", "recieve": "receive", "recieved": "received",
    "recieving": "receiving", "recomend": "recommend", "refered": "referred",
    "relevent": "relevant", "responsability": "responsibility", "seperate": "separate",
    "seperately": "separately", "succesful": "successful", "sucess": "success",
    "suprising": "surprising", "symtom": "symptom", "symtoms": "symptoms",
    "teh": "the", "thier": "their", "transfered": "transferred",
    "treatement": "treatment", "untill": "until", "vaccuum": "vacuum",
    "wich": "which", "whcih": "which",
    "abcesses": "abscesses", "arrythmias": "arrhythmias", "enviroments": "environments",
    "haemorrages": "haemorrhages", "mechansims": "mechanisms", "mechanims": "mechanisms",
    "occurences": "occurrences", "organsims": "organisms", "paitents": "patients",
    "pateints": "patients", "recieves": "receives", "seperated": "separated",
    "seperates": "separates", "seperation": "separation", "treatements": "treatments",
}

# The only characters whose addition or removal is treated as cosmetic.
SENTENCE_PUNCTUATION = set(".,;:?!'\"‘’“”")


class FixError(ValueError):
    """The fix cannot be applied as written."""


# ─── Reading the bank ─────────────────────────────────────────────────────────

def is_question(q):
    return (
        isinstance(q, list) and len(q) == 4
        and isinstance(q[0], str) and q[0].strip() != ""
        and isinstance(q[1], list) and len(q[1]) == 5
        and all(isinstance(o, str) for o in q[1])
        and isinstance(q[2], str) and len(q[2]) == 1 and q[2] in LETTERS
        and isinstance(q[3], str)
    )


def parse_line(line):
    """
    Return (prefix, question, suffix) or None. The last question of a lecture
    is followed by the bracket that closes the lecture, so the suffix is kept
    rather than assumed to be a comma.
    """
    start = len(line) - len(line.lstrip())
    if not line[start:].startswith('["'):
        return None
    try:
        q, end = json.JSONDecoder().raw_decode(line, start)
    except ValueError:
        return None
    if not is_question(q) or not re.fullmatch(r"\s*\]?\s*,?\s*", line[end:]):
        return None
    return line[:start], q, line[end:]


def read_bank(text):
    """[{line, block, lecture, q, prefix, suffix}] for every fixed-text question."""
    bank, block, lecture, inside = [], None, None, False
    for i, line in enumerate(text.split("\n")):
        if line.startswith("const BLOCKS"):
            inside = True
        elif inside and line.startswith("};"):
            break
        if not inside:
            continue
        m = re.match(r'  "([^"]+)":\s*\{', line)
        if m:
            block = m.group(1)
        m = re.match(r'      "([^"]+)":\s*\[', line)
        if m:
            lecture = m.group(1)
        parsed = parse_line(line)
        if parsed:
            bank.append({"line": i, "block": block, "lecture": lecture,
                         "prefix": parsed[0], "q": parsed[1], "suffix": parsed[2]})
    return bank


def correct_text(q):
    return q[1][LETTERS.index(q[2])]


def locate(bank, stem):
    stem = stem.strip()
    hits = [e for e in bank if e["q"][0].strip() == stem]
    if not hits and len(stem) >= MIN_PREFIX:
        hits = [e for e in bank if e["q"][0].startswith(stem)]
    if not hits:
        raise FixError("question not found")
    if len(hits) > 1:
        raise FixError(f"{len(hits)} questions match this stem")
    return hits[0]


# ─── Sorting changes ──────────────────────────────────────────────────────────

def _tokens(text):
    """Words, numbers and symbols in order. Sentence punctuation is left out."""
    raw = re.findall(r"\d+(?:[.,:]\d+)+|[^\W_]+|\S", text)
    return [t for t in raw if t not in SENTENCE_PUNCTUATION]


def _typo_fixed(old, new):
    fixed = COMMON_TYPOS.get(old.lower())
    if fixed is None:
        return False
    return new == (fixed.capitalize() if old[:1].isupper() else fixed)


def text_change(old, new):
    """Return (is_auto, description) for one piece of text."""
    a, b = _tokens(old), _tokens(new)
    if a == b:
        return True, "punctuation or spacing"
    if len(a) == len(b):
        changed = [(x, y) for x, y in zip(a, b) if x != y]
        if all(_typo_fixed(x, y) for x, y in changed):
            return True, "spelling"
    return False, "wording"


def classify(before, after):
    """Return ("auto" | "review", [what changed]) from the two versions alone."""
    if before[2] != after[2]:
        return "review", ["correct answer"]
    auto, what = True, []
    fields = [("question", before[0], after[0]), ("explanation", before[3], after[3])]
    fields += [("option", o, n) for o, n in zip(before[1], after[1])]
    for name, old, new in fields:
        if old == new:
            continue
        ok, kind = text_change(old, new)
        auto = auto and ok
        what.append(f"{name}: {kind}")
    return ("auto" if auto else "review"), what


# ─── Applying a fix ───────────────────────────────────────────────────────────

def build(entry, fix):
    """Return the corrected question, or raise FixError."""
    unknown = set(fix) - FIX_FIELDS
    if unknown:
        raise FixError(f"unknown field(s) {sorted(unknown)}; options must be named by text, not letter")
    if not fix.get("reason", "").strip():
        raise FixError("a reason is required")
    if re.search(r"[^\s@]+@[^\s@]+\.\w+", fix["reason"]):
        raise FixError("the reason contains an email address and this repository is public")

    stem, options, key, explanation = entry["q"]
    options = list(options)
    keyed = LETTERS.index(key)
    for old, new in (fix.get("options") or {}).items():
        if entry["q"][1].count(old) != 1:
            raise FixError(f"no single option reads {old!r}")
        options[entry["q"][1].index(old)] = new
    if "correct_option" in fix:
        if options.count(fix["correct_option"]) != 1:
            raise FixError(f"no single option reads {fix['correct_option']!r}")
        keyed = options.index(fix["correct_option"])
    after = [fix.get("new_stem", stem), options, LETTERS[keyed], fix.get("new_explanation", explanation)]
    check(entry["q"], after)
    if after == entry["q"]:
        raise FixError("the fix changes nothing")
    return after


def check(before, after):
    """Refuse a malformed question whichever tier it belongs to."""
    if not is_question(after) or not all(o.strip() for o in after[1]):
        raise FixError("a question needs text, five options, one correct letter and an explanation")
    if len({" ".join(o.lower().split()) for o in after[1]}) != 5:
        raise FixError("two options read the same")
    html = re.compile(r"<\s*/?\s*[a-zA-Z!]|&#|javascript:", re.I)
    for old, new in zip([before[0], *before[1], before[3]], [after[0], *after[1], after[3]]):
        if "\n" in new or "\r" in new:
            raise FixError("line breaks are not allowed inside a question")
        if html.search(new) and not html.search(old):
            raise FixError("HTML is not allowed inside a question")


def dump_like(line, q):
    """Serialise in the spacing the line already uses, to keep the diff small."""
    sep = (", ", ": ") if re.search(r'", \["', line) else (",", ":")
    return json.dumps(q, ensure_ascii=False, separators=sep)


def apply_fixes(text, fixes, tier="all"):
    """Return (new text, results). A question may be fixed once per run."""
    lines, bank, results, done = text.split("\n"), read_bank(text), [], set()
    for fix in fixes:
        result = {"stem": str(fix.get("stem", ""))[:90]}
        results.append(result)
        try:
            entry = locate(bank, fix.get("stem", ""))
            if entry["line"] in done:
                raise FixError("already changed in this run; combine the fixes into one")
            after = build(entry, fix)
            others = [e["q"][0].strip() for e in bank if e is not entry]
            if after[0].strip() in others:
                raise FixError("another question already has this stem")
            result["tier"], result["changes"] = classify(entry["q"], after)
            if tier != "all" and result["tier"] != tier:
                result["status"] = "skipped: other tier"
                continue
            i = entry["line"]
            lines[i] = entry["prefix"] + dump_like(lines[i], after) + entry["suffix"]
            done.add(i)
            result["status"] = "applied"
        except FixError as exc:
            result["status"] = f"refused: {exc}"
    return "\n".join(lines), results


# ─── Comparing two versions ───────────────────────────────────────────────────

def compare(base, head):
    """
    Return (changes, problems). Anything outside an existing question line is a
    problem, so code, settings and added or removed questions never pass as AUTO.
    """
    a, b = base.split("\n"), head.split("\n")
    if len(a) != len(b):
        return [], ["lines were added or removed"]
    bank = {e["line"]: e for e in read_bank(base)}
    changes, problems = [], []
    for i, (old, new) in enumerate(zip(a, b)):
        if old == new:
            continue
        entry, parsed = bank.get(i), parse_line(new)
        if not entry or not parsed or (parsed[0], parsed[2]) != (entry["prefix"], entry["suffix"]):
            problems.append(f"line {i + 1} is not a question, or its structure changed")
            continue
        try:
            check(entry["q"], parsed[1])
        except FixError as exc:
            problems.append(f"line {i + 1}: {exc}")
            continue
        tier, what = classify(entry["q"], parsed[1])
        changes.append({**entry, "after": parsed[1], "tier": tier, "changes": what})
    return changes, problems


def markdown(changes, problems):
    def cell(s):
        return s.replace("|", "\\|").replace("<", "&lt;")
    out = []
    for c in changes:
        q, n = c["q"], c["after"]
        out += [f"### {cell(q[0])}", f"{c['lecture']} · {'automatic' if c['tier'] == 'auto' else 'needs approval'}", "",
                "| | Before | After |", "|---|---|---|"]
        rows = [("Question", q[0], n[0])] if q[0] != n[0] else []
        if correct_text(q) != correct_text(n):
            rows.append(("Marked correct", correct_text(q), correct_text(n)))
        rows += [("Option", o, m) for o, m in zip(q[1], n[1]) if o != m]
        if q[3] != n[3]:
            rows.append(("Explanation", q[3], n[3]))
        out += [f"| {k} | {cell(x)} | {cell(y)} |" for k, x, y in rows]
        if q[3] == n[3] and q[3]:
            out += ["", f"> Explanation already in the quiz: {cell(q[3])}"]
        out.append("")
    return "\n".join(out + [f"- Problem: {p}" for p in problems])


# ─── Looking for errors nobody has reported ───────────────────────────────────

def suspects(bank, margin=0.12):
    """
    Questions where another option shares clearly more of its distinctive words
    with the explanation than the marked answer does. A prompt to read the
    question, not proof of an error, and it misses some.
    """
    def words(s):
        return {w for w in re.findall(r"[^\W_]+", s.lower()) if len(w) > 1}
    seen = Counter(w for e in bank for w in words(" ".join([e["q"][3], *e["q"][1]])))
    found = []
    for e in bank:
        _, options, key, explanation = e["q"]
        if len(explanation) < MIN_PREFIX:
            continue
        said, sets = words(explanation), [words(o) for o in options]
        shared = set.intersection(*sets)
        scores = []
        for s in sets:
            weight = {w: math.log(len(bank) / seen[w]) for w in s - shared}
            total = sum(weight.values())
            scores.append(sum(v for w, v in weight.items() if w in said) / total if total else 0)
        gap = max(scores) - scores[LETTERS.index(key)]
        if gap > margin:
            found.append((gap, e))
    return [e for _, e in sorted(found, key=lambda x: -x[0])]


def batch(bank, size, day):
    """A slice that moves on each day and covers the whole bank before repeating."""
    slices = math.ceil(len(bank) / size)
    k = day.toordinal() % slices
    return bank[k * size:(k + 1) * size]


def show(entries):
    for e in entries:
        q = e["q"]
        print(f"\n[{e['block']} / {e['lecture']}] line {e['line'] + 1}\n{q[0]}")
        for letter, option in zip(LETTERS, q[1]):
            print(f"  {'*' if letter == q[2] else ' '} {option}")
        print(f"  Explanation: {q[3] or '(none)'}")
    print(f"\n{len(entries)} question(s). * marks the stored correct answer.")


# ─── Command line ─────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("find")
    c.add_argument("text")
    sub.add_parser("suspects")
    c = sub.add_parser("batch")
    c.add_argument("--size", type=int, default=20)
    c.add_argument("--date", type=datetime.date.fromisoformat, default=datetime.date.today())
    c = sub.add_parser("apply")
    c.add_argument("fixes", type=Path)
    c.add_argument("--tier", choices=["auto", "review", "all"], required=True)
    c.add_argument("--write", action="store_true")
    for name in ("gate", "report"):
        c = sub.add_parser(name)
        c.add_argument("base", type=Path)
        c.add_argument("head", type=Path)
    args = p.parse_args()

    if args.cmd in ("gate", "report"):
        changes, problems = compare(args.base.read_text("utf-8"), args.head.read_text("utf-8"))
        print(markdown(changes, problems))
        if args.cmd == "gate":
            auto = bool(changes) and not problems and all(c["tier"] == "auto" for c in changes)
            print("RESULT: automatic" if auto else "RESULT: needs approval")
            return 0 if auto else 1
        return 0

    text = SCRIPT_JS.read_text("utf-8")
    bank = read_bank(text)
    if args.cmd == "find":
        show([e for e in bank if args.text.lower() in e["q"][0].lower()])
    elif args.cmd == "suspects":
        show(suspects(bank))
    elif args.cmd == "batch":
        show(batch(bank, args.size, args.date))
    elif args.cmd == "apply":
        new, results = apply_fixes(text, json.loads(args.fixes.read_text("utf-8")), args.tier)
        if args.write:
            SCRIPT_JS.write_text(new, "utf-8")
        print(json.dumps({"written": args.write, "results": results}, indent=2, ensure_ascii=False))
        return 1 if any(r["status"].startswith("refused") for r in results) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
