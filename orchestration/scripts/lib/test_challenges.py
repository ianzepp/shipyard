import unittest

import challenges


class ChallengeParsingTest(unittest.TestCase):
    def test_json_and_plain_text_challenges_require_finding_and_evidence(self):
        parsed = challenges.parse_challenge('{"findings":[{"finding":"scope","evidence":"issue says no","basis":"out of scope"}]}')
        self.assertEqual(parsed, [{"finding": "scope", "evidence": "issue says no", "basis": "out of scope"}])
        self.assertIsNone(challenges.parse_challenge('{"findings":[{"finding":"scope"}]}'))
        self.assertIsNone(challenges.parse_challenge("just a complaint"))
        text = "Finding: scope\nEvidence: `orchestration/README.md:10`\n"
        self.assertEqual(challenges.parse_challenge(text)[0]["finding"], "scope")

    def test_comment_markers_are_parsed_and_findings_survive_escaping(self):
        body = ("<!-- agent-challenge pr:9 sha:" + "a" * 40 + " round:2 -->\n\n"
                + challenges.challenge_markdown([{"finding": "x <!-- y", "evidence": "z", "basis": "fact"}]))
        parsed = challenges.parse_challenge_comment(body)
        self.assertEqual(parsed["pr"], 9)
        self.assertEqual(parsed["round"], 2)
        self.assertEqual(len(parsed["findings"]), 1)
        self.assertNotIn("<!-- y", body)

    def test_rejects_missing_invalid_findings_and_ineligible_round(self):
        payload = challenges.challenge_markdown([{"finding": "scope", "evidence": "issue", "basis": "fact"}])
        for suffix in ("", " round:1", " round:0"):
            self.assertIsNone(challenges.parse_challenge_comment(f"<!-- agent-challenge pr:9 sha:abcdef0{suffix} -->\n{payload}"))
        for payload in ("", "<!-- agent-challenge-findings: e30= -->", "<!-- agent-challenge-findings: !!!! -->"):
            self.assertIsNone(challenges.parse_challenge_comment(f"<!-- agent-challenge pr:9 sha:abcdef0 round:2 -->\n{payload}"))

    def test_only_judge_verdict_headers_yield_a_sha(self):
        self.assertEqual(challenges.judge_verdict_sha("<!-- judge-verdict sha:" + "b" * 40 + " pr:9 -->"),
                         "b" * 40)
        self.assertIsNone(challenges.judge_verdict_sha("text\n<!-- judge-verdict sha:" + "b" * 40 + " -->"))

    def test_overrule_needs_every_challenge_and_no_unchallenged_blocker(self):
        full = ("<!-- judge-finding: 1 OVERRULE REVIEWER -->\n"
                "<!-- judge-finding: 2 OVERRULE REVIEWER -->\n"
                "<!-- judge-unchallenged: none -->\n<!-- judge-outcome: overrule -->")
        self.assertEqual(challenges.parse_open_challenge_outcome(full, 2), "overrule")
        mixed = full.replace("<!-- judge-finding: 2 OVERRULE REVIEWER -->",
                             "<!-- judge-finding: 2 UPHOLD REVIEWER -->")
        self.assertEqual(challenges.parse_open_challenge_outcome(mixed, 2), "needs-human")
        missing = full.replace("<!-- judge-finding: 2 OVERRULE REVIEWER -->\n", "")
        self.assertEqual(challenges.parse_open_challenge_outcome(missing, 2), "needs-human")
        blocker = full.replace("none -->", "test still missing -->")
        self.assertEqual(challenges.parse_open_challenge_outcome(blocker, 2), "needs-human")
        missing_clearance = full.replace("<!-- judge-unchallenged: none -->\n", "")
        self.assertEqual(challenges.parse_open_challenge_outcome(missing_clearance, 2), "needs-human")
        self.assertEqual(challenges.parse_open_challenge_outcome("no tag", 1), "needs-human")

    def test_uphold_requires_complete_consistent_rulings(self):
        mixed = ("<!-- judge-finding: 1 OVERRULE REVIEWER -->\n"
                 "<!-- judge-finding: 2 UPHOLD REVIEWER -->\n"
                 "<!-- judge-unchallenged: none -->\n<!-- judge-outcome: uphold -->")
        self.assertEqual(challenges.parse_open_challenge_outcome(mixed, 2), "uphold")
        all_overruled = mixed.replace("2 UPHOLD REVIEWER", "2 OVERRULE REVIEWER")
        self.assertEqual(challenges.parse_open_challenge_outcome(all_overruled, 2), "needs-human")
        remaining = all_overruled.replace("judge-unchallenged: none", "judge-unchallenged: missing test")
        self.assertEqual(challenges.parse_open_challenge_outcome(remaining, 2), "uphold")
        self.assertEqual(challenges.parse_open_challenge_outcome(mixed.replace("2 UPHOLD", "1 UPHOLD"), 2), "needs-human")
        self.assertEqual(challenges.parse_open_challenge_outcome(mixed + "\n<!-- judge-finding: 3 UPHOLD REVIEWER -->", 2), "needs-human")

if __name__ == "__main__":
    unittest.main()
