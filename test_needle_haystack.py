import json
from pathlib import Path
import tempfile
import unittest

import needle_haystack as nh


class ChallengeSuiteTests(unittest.TestCase):
    def test_semantic_task_requires_answer_and_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = nh.generate_challenge_files(
                Path(directory) / "semantic.txt", "semantic", 2_000,
                [0.1, 0.9], 11, 4.0, "semantic archive",
            )
            self.assertEqual(manifest["format"], "long-context-challenge.v2")
            self.assertEqual(manifest["task_type"], "semantic")
            self.assertNotIn(manifest["expected"][0]["answer"], manifest["question"])
            response = json.dumps({"answers": [
                {
                    "key": item["key"],
                    "answer": item["answer"],
                    "evidence": item["evidence"],
                }
                for item in manifest["expected"]
            ]})
            score = nh.score_response(manifest, response)
            self.assertEqual((score["hits"], score["total"]), (2, 2))
            self.assertEqual(nh.score_response(manifest, "{}") ["hits"], 0)
            crossed = json.dumps({"answers": [
                {
                    "key": manifest["expected"][0]["key"],
                    "answer": manifest["expected"][1]["answer"],
                    "evidence": manifest["expected"][0]["evidence"],
                },
                {
                    "key": manifest["expected"][1]["key"],
                    "answer": manifest["expected"][0]["answer"],
                    "evidence": manifest["expected"][1]["evidence"],
                },
            ]})
            self.assertEqual(nh.score_response(manifest, crossed)["hits"], 0)

    def test_chain_task_requires_final_value_and_every_hop(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = nh.generate_challenge_files(
                Path(directory) / "chain.txt", "chain", 2_000,
                [0.05, 0.25, 0.5, 0.75, 0.95], 12, 4.0, "chain archive",
            )
            item = manifest["expected"][0]
            self.assertEqual(len(item["evidence"]), 5)
            response = json.dumps({"answers": [{
                "key": item["key"], "answer": item["answer"],
                "evidence": item["evidence"],
            }]})
            self.assertEqual(nh.score_response(manifest, response)["hits"], 1)
            response_without_hop = response.replace(item["evidence"][2], "MISSING")
            self.assertEqual(nh.score_response(manifest, response_without_hop)["hits"], 0)

    def test_revision_task_resolves_revocations_in_effective_order(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = nh.generate_challenge_files(
                Path(directory) / "revision.txt", "revision", 2_000,
                [0.05, 0.25, 0.5, 0.75, 0.95], 13, 4.0, "revision archive",
            )
            item = manifest["expected"][0]
            self.assertEqual(len(item["evidence"]), 5)
            response = json.dumps({"answers": [{
                "key": item["key"], "answer": item["answer"],
                "evidence": item["evidence"],
            }]})
            self.assertEqual(nh.score_response(manifest, response)["hits"], 1)
            wrong = response.replace(item["answer"], "STATUS-WRONG")
            self.assertEqual(nh.score_response(manifest, wrong)["hits"], 0)
            wrong_key = response.replace(item["key"], "POLICY")
            wrong_key_score = nh.score_response(manifest, wrong_key)
            self.assertEqual(wrong_key_score["hits"], 0)
            self.assertEqual(wrong_key_score["substantive_hits"], 1)

    def test_code_task_scores_workspace_with_hidden_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = nh.generate_challenge_files(
                Path(directory) / "code.txt", "code", 2_000,
                [0.05, 0.25, 0.5, 0.75, 0.95], 14, 4.0, "code archive",
            )
            workspace = Path(directory) / "workspace"
            nh.prepare_workspace(workspace, manifest)
            self.assertFalse(nh.score_code_workspace(workspace, manifest)["passed"])
            (workspace / "allocator.py").write_text(manifest["reference_solution"])
            self.assertTrue(nh.score_code_workspace(workspace, manifest)["passed"])


if __name__ == "__main__":
    unittest.main()
