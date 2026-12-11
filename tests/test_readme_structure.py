"""Machine guards for the README contracts that --lint cannot see.

The marker stream, its parity and the assets closure are audited by
scripts/build_profile_svgs.py --lint on every PR. Three load-bearing surfaces
are locked here:

1. Figure Bento grid — both READMEs carry the 4 core figures in 2x2 grid order
   with no collapsed <details> walls or broken #user-content- anchor links.
2. Bilingual line-mirror — the two READMEs must carry their markers and their
   structural skeleton (headings/rules/tables/blocks) at identical line numbers,
   and stay the same length. Prose may differ; the shape may not.
3. Monotonicity state source — DATA:cur_year/DATA:cur_total must survive in
   both files: the monthly refresh reads them back from disk as its only
   state (see main() in the generator).
"""
import re
import unittest

from tests._bps import NS, ROOT

EN, ZH = "README.md", "docs/i18n/zh-CN/README.md"

MARKER = re.compile(r"<!-- (/?)(DATA|FIG):([a-z0-9_]+) -->")
FIG_OPEN = re.compile(r"<!-- FIG:([a-z0-9_]+) -->")
SKELETON = re.compile(r"^---$|^### |^\|---|\<p align|\</p\>|\<div ")


def _lines(rel):
    return (ROOT / rel).read_text(encoding="utf-8").splitlines()


class TestFigureLayoutContract(unittest.TestCase):
    def test_figures_match_spec_without_details_wall(self):
        expected = list(NS["FIG_SPEC"])
        for rel in (EN, ZH):
            text = (ROOT / rel).read_text(encoding="utf-8")
            figs = FIG_OPEN.findall(text)
            self.assertEqual(figs, expected, f"{rel}: FIG order != FIG_SPEC")
            self.assertNotIn("<details", text, f"{rel}: unexpected <details>")
            self.assertNotIn("#user-content-", text, f"{rel}: stale anchor link")


class TestBilingualLineMirror(unittest.TestCase):
    def test_markers_sit_on_identical_line_numbers(self):
        for pat in (MARKER, SKELETON):
            en = [i + 1 for i, l in enumerate(_lines(EN)) if pat.search(l)]
            zh = [i + 1 for i, l in enumerate(_lines(ZH)) if pat.search(l)]
            self.assertEqual(en, zh, f"line drift under {pat.pattern}")

    def test_same_length(self):
        self.assertEqual(len(_lines(EN)), len(_lines(ZH)))


class TestMonotonicityStateSource(unittest.TestCase):
    def test_cur_year_and_total_survive_in_both_files(self):
        for rel in (EN, ZH):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertRegex(text, r"<!-- DATA:cur_year -->\d{4}<!-- /DATA:cur_year -->")
            self.assertRegex(text, r"<!-- DATA:cur_total -->[\d,]+<!-- /DATA:cur_total -->")


if __name__ == "__main__":
    unittest.main()
