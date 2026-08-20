import argparse
import json
from pathlib import Path
import tempfile
import unittest

import needle_haystack as nh


class ChallengeSuiteTests(unittest.TestCase):
    def test_semantic_questions_have_one_unique_signature_per_depth(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = nh.generate_challenge_files(
                Path(directory) / "semantic.txt", "semantic", 5_000,
                [0.05, 0.25, 0.5, 0.75, 0.95], 11, 4.0, "semantic archive",
            )
            questions = [
                line.split(": ", 1)[1]
                for line in manifest["question"].splitlines()
                if line.startswith("- ")
            ]
            self.assertEqual(len(questions), len(set(questions)))
            self.assertTrue(all("authoritative current finding" in question for question in questions))
            self.assertIn("record IDs only", manifest["question"])
            self.assertEqual(nh.validate_challenge_manifest(manifest), [])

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
            short_ids = json.dumps({"answers": [
                {
                    "key": item["key"],
                    "answer": item["answer"],
                    "evidence": [record.removeprefix("RECORD ") for record in item["evidence"]],
                }
                for item in manifest["expected"]
            ]})
            short_id_score = nh.score_response(manifest, short_ids)
            self.assertEqual(short_id_score["hits"], 0)
            self.assertEqual(short_id_score["substantive_hits"], 2)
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

    def test_semantic_targets_are_paired_across_context_lengths(self):
        with tempfile.TemporaryDirectory() as directory:
            manifests = [
                nh.generate_challenge_files(
                    Path(directory) / f"semantic-{tokens}.txt", "semantic", tokens,
                    [0.05, 0.25, 0.5, 0.75, 0.95], 17, 4.0, "semantic archive",
                )
                for tokens in (2_000, 3_000)
            ]
            paired_fields = [
                (item["key"], item["answer"], item["evidence"], item["query_signature"])
                for item in manifests[0]["expected"]
            ]
            self.assertEqual(paired_fields, [
                (item["key"], item["answer"], item["evidence"], item["query_signature"])
                for item in manifests[1]["expected"]
            ])
            filler_by_segment = []
            for manifest in manifests:
                segments = {}
                for block in Path(manifest["artifact"]).read_text().split("\n\n"):
                    if not block.startswith("HAY "):
                        continue
                    segment = int(block.split()[1].split("-")[0])
                    segments.setdefault(segment, []).append(block)
                filler_by_segment.append(segments)
            self.assertTrue(set(range(5)).issubset(filler_by_segment[0]))
            self.assertTrue(set(filler_by_segment[0]).issubset(range(6)))
            for segment, shorter in filler_by_segment[0].items():
                self.assertEqual(shorter, filler_by_segment[1][segment][:len(shorter)])

    def test_reasoning_targets_are_paired_across_context_lengths(self):
        with tempfile.TemporaryDirectory() as directory:
            for task in ("chain", "revision", "code"):
                manifests = [
                    nh.generate_challenge_files(
                        Path(directory) / f"{task}-{tokens}.txt", task, tokens,
                        [0.05, 0.25, 0.5, 0.75, 0.95], 19, 4.0, f"{task} archive",
                    )
                    for tokens in (2_000, 3_000)
                ]
                paired_fields = lambda manifest: [
                    (item["key"], item["answer"], item["evidence"])
                    for item in manifest["expected"]
                ]
                self.assertEqual(paired_fields(manifests[0]), paired_fields(manifests[1]), task)
                filler_by_segment = []
                for manifest in manifests:
                    segments = {}
                    for block in Path(manifest["artifact"]).read_text().split("\n\n"):
                        if not block.startswith("HAY "):
                            continue
                        segment = int(block.split()[1].split("-")[0])
                        segments.setdefault(segment, []).append(block)
                    filler_by_segment.append(segments)
                self.assertTrue(set(range(5)).issubset(filler_by_segment[0]), task)
                for segment, shorter in filler_by_segment[0].items():
                    self.assertEqual(shorter, filler_by_segment[1][segment][:len(shorter)], task)

    def test_chain_task_requires_final_value_and_every_hop(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = nh.generate_challenge_files(
                Path(directory) / "chain.txt", "chain", 2_000,
                [0.05, 0.25, 0.5, 0.75, 0.95], 12, 4.0, "chain archive",
            )
            item = manifest["expected"][0]
            self.assertEqual(len(item["evidence"]), 5)
            self.assertIn(f'"key":"{item["key"]}"', manifest["question"])
            self.assertIn("record IDs only", manifest["question"])
            response = json.dumps({"answers": [{
                "key": item["key"], "answer": item["answer"],
                "evidence": item["evidence"],
            }]})
            self.assertEqual(nh.score_response(manifest, response)["hits"], 1)
            response_without_hop = response.replace(item["evidence"][2], "MISSING")
            self.assertEqual(nh.score_response(manifest, response_without_hop)["hits"], 0)
            verbose_evidence = json.dumps({"answers": [{
                "key": item["key"], "answer": item["answer"],
                "evidence": [f"{record_id} | verified linkage\nrecord text" for record_id in item["evidence"]],
            }]})
            verbose_score = nh.score_response(manifest, verbose_evidence)
            self.assertEqual(verbose_score["hits"], 0)
            self.assertEqual(verbose_score["substantive_hits"], 1)

            response_path = Path(directory) / "response.json"
            response_path.write_text(verbose_evidence)
            result_path = Path(directory) / "chain.result.json"
            result_path.write_text(json.dumps({
                "runner": "codex-cli", "task_type": "chain",
                "manifest": manifest["artifact"].replace(".txt", ".manifest.json"),
                "response": str(response_path), "score": {"hits": 0, "substantive_hits": 0, "total": 1},
                "rows": [{"score": 0, "substantive_score": 0}],
            }))
            rescored = nh.rescore_result_file(result_path)
            self.assertEqual(rescored["score"]["substantive_hits"], 1)
            self.assertEqual(rescored["rows"][0]["substantive_score"], 1)

    def test_chain_supports_twenty_unique_hops(self):
        with tempfile.TemporaryDirectory() as directory:
            depths = [(index + 0.5) / 20 for index in range(20)]
            manifest = nh.generate_challenge_files(
                Path(directory) / "chain-20.txt", "chain", 5_000,
                depths, 22, 4.0, "chain archive",
            )
            item = manifest["expected"][0]
            self.assertEqual(len(item["evidence"]), 20)
            self.assertRegex(item["answer"], r"^VALUE-[0-9A-F]{12}$")
            starts = [
                line.split(" resolves to ", 1)[0]
                for line in Path(manifest["artifact"]).read_text().splitlines()
                if line.startswith("NODE-") and " resolves to " in line
            ]
            self.assertEqual(len(starts), len(set(starts)))

    def test_revision_task_resolves_revocations_in_effective_order(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = nh.generate_challenge_files(
                Path(directory) / "revision.txt", "revision", 2_000,
                [0.05, 0.25, 0.5, 0.75, 0.95], 13, 4.0, "revision archive",
            )
            item = manifest["expected"][0]
            self.assertEqual(len(item["evidence"]), 5)
            self.assertIn("record IDs only", manifest["question"])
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

            broken = dict(manifest)
            broken["question"] = manifest["question"].replace(item["key"], "POLICY")
            self.assertTrue(any(
                "exact response key" in error
                for error in nh.validate_challenge_manifest(broken)
            ))

    def test_ledger_task_applies_every_distributed_operation_in_effective_order(self):
        with tempfile.TemporaryDirectory() as directory:
            depths = [0.05, 0.18, 0.31, 0.44, 0.57, 0.70, 0.83, 0.95]
            manifest = nh.generate_challenge_files(
                Path(directory) / "ledger.txt", "ledger", 4_000,
                depths, 21, 4.0, "ledger archive",
            )
            item = manifest["expected"][0]
            self.assertEqual(manifest["task_type"], "ledger")
            self.assertEqual(len(item["evidence"]), len(depths))
            self.assertIn("effective sequence", manifest["question"])
            response = json.dumps({"answers": [{
                "key": item["key"], "answer": item["answer"],
                "evidence": item["evidence"],
            }]})
            self.assertEqual(nh.score_response(manifest, response)["substantive_hits"], 1)
            missing_record = json.dumps({"answers": [{
                "key": item["key"], "answer": item["answer"],
                "evidence": item["evidence"][:-1],
            }]})
            self.assertEqual(nh.score_response(manifest, missing_record)["substantive_hits"], 0)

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

    def test_visualization_separates_task_accuracy_from_protocol_accuracy(self):
        with tempfile.TemporaryDirectory() as directory:
            result = Path(directory) / "revision.result.json"
            result.write_text(json.dumps({
                "runner": "codex-cli",
                "reasoning_effort": "low",
                "task_type": "revision",
                "rows": [
                    {
                        "model_id": "codex-cli:fake", "context_length": 2_000,
                        "target_depth_percent": 50, "actual_input_tokens": 2_100,
                        "score": strict, "substantive_score": 1, "valid": True,
                    }
                    for strict in (1, 0, 0)
                ],
            }))
            substantive = Path(directory) / "substantive.html"
            nh.command_visualize(argparse.Namespace(
                inputs=[str(result)], output=str(substantive), metric="substantive",
            ))
            substantive_html = substantive.read_text()
            self.assertIn("Substantive task accuracy", substantive_html)
            self.assertIn("3/3", substantive_html)
            self.assertIn("95% CI", substantive_html)

            strict = Path(directory) / "strict.html"
            nh.command_visualize(argparse.Namespace(
                inputs=[str(result)], output=str(strict), metric="strict",
            ))
            self.assertIn("1/3", strict.read_text())

    def test_reasoning_summary_separates_question_latency_from_total_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = []
            for index, (passed, total_seconds, question_seconds) in enumerate((
                (True, 40.0, 8.0),
                (False, 50.0, 12.0),
                (True, 60.0, 10.0),
            )):
                path = Path(directory) / f"ledger-{index}.result.json"
                path.write_text(json.dumps({
                    "task_type": "ledger", "target_context_tokens": 200_000,
                    "actual_input_tokens": 201_000 + index,
                    "pure_context_run": True, "elapsed_seconds": total_seconds,
                    "score": {"substantive_hits": int(passed), "total": 1},
                    "turns": [
                        {"kind": "load", "elapsed_seconds": total_seconds - question_seconds},
                        {"kind": "question", "elapsed_seconds": question_seconds},
                    ],
                }))
                paths.append(path)
            summary = nh.summarize_reasoning_results(paths)
            cell = summary["tasks"]["ledger"]["200000"]
            self.assertEqual((cell["passed"], cell["valid_sessions"]), (2, 3))
            self.assertEqual(cell["median_question_seconds"], 10.0)
            self.assertEqual(cell["median_total_seconds"], 50.0)
            report = Path(directory) / "reasoning.html"
            nh.write_reasoning_report(summary, report)
            html = report.read_text()
            self.assertIn("Reasoning accuracy", html)
            self.assertIn("Final-turn latency", html)
            self.assertIn("End-to-end runtime", html)
            self.assertIn("2/3", html)
            self.assertIn("10.0s", html)
            self.assertIn("50.0s", html)

    def test_wave_schedule_is_complete_deterministic_and_randomized(self):
        config = {
            "context_lengths": [2_000, 3_000],
            "tasks": ["semantic", "chain"],
            "seeds": [1, 2, 3],
            "repetitions": 2,
            "schedule_seed": 99,
        }
        first = nh.build_wave_jobs(config)
        second = nh.build_wave_jobs(config)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 24)
        self.assertEqual(len({
            (job["target_tokens"], job["task"], job["seed"], job["repetition"])
            for job in first
        }), 24)
        self.assertNotEqual(first, sorted(first, key=lambda job: (
            job["target_tokens"], job["task"], job["seed"], job["repetition"],
        )))

        calibrated = nh.build_wave_jobs({
            "context_lengths": [200_000], "tasks": ["semantic", "code"],
            "seeds": [1], "repetitions": 1, "schedule_seed": 1,
            "artifact_targets": {
                "semantic": {"200000": 174_000},
                "code": {"200000": 166_000},
            },
        })
        self.assertEqual({
            (job["task"], job["artifact_tokens"]) for job in calibrated
        }, {("semantic", 174_000), ("code", 166_000)})

    def test_cli_event_errors_are_preserved(self):
        events = nh.parse_cli_events(
            '{"type":"thread.started","thread_id":"test-thread"}\n'
            '{"type":"turn.failed","error":{"message":"server busy"}}\n'
            '{"type":"error","message":"connection closed"}\n'
        )
        self.assertEqual(events["errors"], ["server busy", "connection closed"])

    def test_wave_dry_run_persists_a_resumable_status(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "wave.json"
            output = Path(directory) / "runs"
            config_path.write_text(json.dumps({
                "name": "test-wave",
                "context_lengths": [2_000],
                "tasks": ["semantic", "revision"],
                "seeds": [1, 2],
                "depths": [0.05, 0.25, 0.5, 0.75, 0.95],
                "repetitions": 1,
                "schedule_seed": 7,
            }))
            exit_code = nh.command_run_wave(argparse.Namespace(
                config=str(config_path), output=str(output), dry_run=True,
                model=None, effort=None, codex="codex", timeout=None,
                chunk_chars=None, compact_limit=None,
            ))
            self.assertEqual(exit_code, 0)
            status = json.loads((output / "wave-status.json").read_text())
            self.assertEqual(status["state"], "planned")
            self.assertEqual(status["counts"], {"pending": 4})
            self.assertEqual(len(status["jobs"]), 4)
            self.assertTrue((output / "wave-events.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
