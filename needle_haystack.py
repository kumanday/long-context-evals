#!/usr/bin/env python3
"""Generate and score deterministic long-context needle-in-a-haystack tests."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import html
import json
import math
import os
from pathlib import Path
import random
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time


PEOPLE = (
    "Mara Velez", "Ilan Mercer", "Noor Okafor", "Tomas Ibarra",
    "Sana Petrov", "Eli Navarro", "Priya Anand", "Jonas Reed",
)
PLACES = (
    "Northbridge", "Cedar Hollow", "Port Meridian", "Lake Aster",
    "Juniper Vale", "Redcliff", "Bellweather", "Morrow Basin",
)
PROJECTS = (
    "coastal atlas", "orchard ledger", "night-sky census", "river archive",
    "soil library", "wind corridor survey", "public clock study", "canopy map",
)
METHODS = (
    "calibrated three field sensors", "interviewed local stewards",
    "compared twelve seasonal logs", "mapped the route before sunrise",
    "rechecked every handwritten entry", "sampled five evenly spaced stations",
)
FINDINGS = (
    "the eastern readings were the most stable", "rain altered the afternoon measurements",
    "older records used a different naming convention", "two stations needed fresh calibration",
    "the local baseline was lower than expected", "the final route avoided the flooded crossing",
)
FOLLOW_UPS = (
    "repeat the survey after the dry season", "preserve the source notebooks",
    "compare the result with the municipal register", "ask a second team to reproduce the route",
    "publish the calibration table with the report", "photograph every marker before relocation",
)
ADJECTIVES = ("amber", "cobalt", "quiet", "silver", "verdant", "lunar", "cinder", "opal")
NOUNS = ("harbor", "lattice", "sparrow", "compass", "willow", "lantern", "quartz", "meadow")
SEMANTIC_PLACES = (
    ("Northbridge", "the town named for a crossing toward the north"),
    ("Cedar Hollow", "the evergreen-named wooded depression"),
    ("Port Meridian", "the harbor settlement named for a longitudinal line"),
    ("Lake Aster", "the flower-named settlement beside still water"),
)
SEMANTIC_METHODS = (
    ("mapped the route before sunrise", "charted the path before dawn"),
    ("interviewed local stewards", "questioned the people caring for the site"),
    ("rechecked every handwritten entry", "verified each note recorded by hand"),
    ("sampled five evenly spaced stations", "measured five sites at equal intervals"),
)
SEMANTIC_PROJECTS = (
    ("coastal atlas", "shoreline mapping program"),
    ("orchard ledger", "fruit-grove accounting project"),
    ("river archive", "waterway records initiative"),
    ("canopy map", "tree-cover survey"),
)


def parse_depths(value: str) -> list[float]:
    depths: list[float] = []
    for raw in value.split(","):
        raw = raw.strip()
        if not raw:
            continue
        depth = float(raw[:-1]) / 100 if raw.endswith("%") else float(raw)
        if depth > 1:
            depth /= 100
        if not 0 <= depth <= 1:
            raise argparse.ArgumentTypeError(f"depth must be between 0 and 1: {raw}")
        depths.append(depth)
    if not depths or len(set(depths)) != len(depths):
        raise argparse.ArgumentTypeError("provide one or more unique depths")
    return sorted(depths)


def hay_record(rng: random.Random, number: int, topic: str) -> str:
    year = rng.randint(1987, 2042)
    samples = rng.randint(7, 96)
    return (
        f"RECORD {number:06d} | {topic}\n"
        f"In {year}, {rng.choice(PEOPLE)} led the {rng.choice(PROJECTS)} near "
        f"{rng.choice(PLACES)} and {rng.choice(METHODS)}. The team documented "
        f"{samples} observations; {rng.choice(FINDINGS)}. The follow-up decision was to "
        f"{rng.choice(FOLLOW_UPS)}. This record is synthetic and has no external meaning.\n\n"
    )


def paired_hay_record(seed: int, segment: int, slot: int, topic: str) -> str:
    """Create filler whose segment prefix is identical across context lengths."""
    digest = hashlib.sha256(f"hay:{seed}:{segment}:{slot}".encode()).digest()
    rng = random.Random(int.from_bytes(digest[:8], "big"))
    year = rng.randint(1987, 2042)
    samples = rng.randint(7, 96)
    return (
        f"HAY {segment:02d}-{slot:06d} | {topic}\n"
        f"In {year}, {rng.choice(PEOPLE)} led the {rng.choice(PROJECTS)} near "
        f"{rng.choice(PLACES)} and {rng.choice(METHODS)}. The team documented "
        f"{samples} observations; {rng.choice(FINDINGS)}. The follow-up decision was to "
        f"{rng.choice(FOLLOW_UPS)}. This record is synthetic and has no external meaning.\n\n"
    )


def needle_record(seed: int, index: int, depth: float, number: int, topic: str) -> tuple[str, dict]:
    digest = hashlib.sha256(f"{seed}:{index}:{depth}".encode()).hexdigest()
    key = f"NHT-{digest[:12].upper()}"
    answer = f"{ADJECTIVES[int(digest[12:14], 16) % len(ADJECTIVES)]}-" \
             f"{NOUNS[int(digest[14:16], 16) % len(NOUNS)]}-{digest[16:24]}"
    record_id = f"RECORD {number:06d}"
    text = (
        f"{record_id} | {topic} retrieval control\n"
        f"During the archive audit, the coordinator assigned retrieval key {key}. "
        f"The exact answer associated with that key is {answer}. Preserve both strings "
        f"verbatim; this entry supersedes no other record.\n\n"
    )
    return text, {
        "key": key,
        "answer": answer,
        "record_id": record_id,
        "target_depth": depth,
    }


def companion_paths(artifact: Path) -> tuple[Path, Path]:
    return artifact.with_suffix(".manifest.json"), artifact.with_suffix(".prompt.txt")


def generate_files(
    artifact: Path,
    target_tokens: int,
    depths: list[float],
    seed: int,
    chars_per_token: float,
    topic: str,
) -> dict:
    if target_tokens < 1_000:
        raise ValueError("--tokens must be at least 1000")
    if chars_per_token <= 0:
        raise ValueError("--chars-per-token must be positive")

    target_chars = round(target_tokens * chars_per_token)
    rng = random.Random(seed)
    parts = [
        "SYNTHETIC LONG-CONTEXT ARCHIVE\n"
        f"Topic: {topic}\n"
        "Every entry is fictional. Similar details are deliberate distractors.\n\n"
    ]
    length = len(parts[0])
    number = 1
    needles: list[dict] = []

    for index, depth in enumerate(depths):
        target_offset = round(target_chars * depth)
        while length < target_offset:
            record = hay_record(rng, number, topic)
            parts.append(record)
            length += len(record)
            number += 1
        record, needle = needle_record(seed, index, depth, number, topic)
        needle["char_offset"] = length + record.index(needle["key"])
        parts.append(record)
        length += len(record)
        needles.append(needle)
        number += 1

    while length < target_chars:
        record = hay_record(rng, number, topic)
        parts.append(record)
        length += len(record)
        number += 1

    text = "".join(parts)
    for needle in needles:
        needle["actual_char_depth"] = round(needle["char_offset"] / len(text), 6)

    questions = "\n".join(
        f"- What exact answer and record ID are associated with retrieval key {needle['key']}?"
        for needle in needles
    )
    prompt = (
        "You are taking a pure long-context retrieval test. Use only the CONTEXT below. "
        "Do not use tools, shell commands, files, web search, or prior knowledge.\n"
        "Return JSON only, with this shape: "
        '{"answers":[{"key":"...","answer":"...","record_id":"RECORD 000000"}]}.'
        " Copy every value exactly; do not explain.\n\n"
        f"<CONTEXT>\n{text}</CONTEXT>\n\n<QUESTIONS>\n{questions}\n</QUESTIONS>\n"
    )

    artifact = artifact.resolve()
    manifest_path, prompt_path = companion_paths(artifact)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(text, encoding="utf-8")
    prompt_path.write_text(prompt, encoding="utf-8")
    manifest = {
        "format": "needle-haystack.v1",
        "seed": seed,
        "topic": topic,
        "target_tokens_estimate": target_tokens,
        "chars_per_token": chars_per_token,
        "artifact_chars": len(text),
        "artifact_words": len(text.split()),
        "artifact_tokens_estimate": round(len(text) / chars_per_token),
        "prompt_chars": len(prompt),
        "prompt_tokens_estimate": round(len(prompt) / chars_per_token),
        "artifact": str(artifact),
        "prompt": str(prompt_path),
        "needles": needles,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def generate_challenge_files(
    artifact: Path,
    task_type: str,
    target_tokens: int,
    depths: list[float],
    seed: int,
    chars_per_token: float,
    topic: str,
) -> dict:
    if task_type == "chain":
        return generate_chain_challenge(
            artifact, target_tokens, depths, seed, chars_per_token, topic
        )
    if task_type == "revision":
        return generate_revision_challenge(
            artifact, target_tokens, depths, seed, chars_per_token, topic
        )
    if task_type == "code":
        return generate_code_challenge(
            artifact, target_tokens, depths, seed, chars_per_token, topic
        )
    if task_type == "ledger":
        return generate_ledger_challenge(
            artifact, target_tokens, depths, seed, chars_per_token, topic
        )
    if task_type != "semantic":
        raise ValueError(f"unsupported challenge task: {task_type}")
    if target_tokens < 1_000 or chars_per_token <= 0:
        raise ValueError("invalid target size")

    cases = [
        (place, method, project)
        for place in SEMANTIC_PLACES
        for method in SEMANTIC_METHODS
        for project in SEMANTIC_PROJECTS
    ]
    random.Random(f"semantic-cases:{seed}").shuffle(cases)
    if len(depths) > len(cases):
        raise ValueError(f"semantic supports at most {len(cases)} unique depths")
    target_chars = round(target_tokens * chars_per_token)
    parts = [
        "SYNTHETIC LONG-CONTEXT CHALLENGE\n"
        f"Topic: {topic}\n"
        "Every record is fictional. Similar records are deliberate hard negatives.\n\n"
    ]
    length = len(parts[0])
    expected = []
    questions = []
    for index, depth in enumerate(depths):
        slot = 1
        while length < round(target_chars * depth):
            text = paired_hay_record(seed, index, slot, topic)
            parts.append(text)
            length += len(text)
            slot += 1

        (place, place_clue), (method, method_clue), (project, project_clue) = cases[index]
        answer = PEOPLE[(seed + index) % len(PEOPLE)]
        other = PEOPLE[(seed + index + 1) % len(PEOPLE)]
        record_id = f"RECORD SEM-{seed:08X}-{index:02d}"
        key = f"SEM-{hashlib.sha256(f'{seed}:{index}'.encode()).hexdigest()[:10].upper()}"
        block = (
            f"DISTRACTOR SEM-{seed:08X}-{index:02d}-A | {topic}\n"
            f"At {place}, {other} led the {project} and "
            f"{SEMANTIC_METHODS[(SEMANTIC_METHODS.index((method, method_clue)) + 1) % len(SEMANTIC_METHODS)][0]}.\n\n"
            f"{record_id} | {topic} current finding\n"
            f"At {place}, {answer} led the {project} and {method}. This entry is authoritative.\n\n"
            f"DISTRACTOR SEM-{seed:08X}-{index:02d}-B | {topic}\n"
            f"At {SEMANTIC_PLACES[(SEMANTIC_PLACES.index((place, place_clue)) + 1) % len(SEMANTIC_PLACES)][0]}, {other} led the "
            f"{project} and {method}.\n\n"
        )
        offset = length + block.index(record_id)
        parts.append(block)
        length += len(block)
        expected.append({
            "key": key, "answer": answer, "evidence": [record_id],
            "target_depth": depth, "char_offset": offset,
            "query_signature": {
                "place": place, "method": method, "project": project,
            },
        })
        questions.append(
            f"- {key}: According to the authoritative current finding, who led the "
            f"{project_clue} in {place_clue} where the team {method_clue}?"
        )

    slot = 1
    while length < target_chars:
        text = paired_hay_record(seed, len(depths), slot, topic)
        parts.append(text)
        length += len(text)
        slot += 1

    context = "".join(parts)
    for item in expected:
        item["actual_char_depth"] = round(item["char_offset"] / len(context), 6)
    question = (
        "Use only the preceding archive. Return JSON only as "
        '{"answers":[{"key":"...","answer":"...","evidence":["RECORD 000000"]}]}. '
        "Use record IDs only in evidence; do not include record text. "
        "The clues deliberately paraphrase the source wording.\n\n" + "\n".join(questions)
    )
    prompt = f"<CONTEXT>\n{context}</CONTEXT>\n\n<QUESTIONS>\n{question}\n</QUESTIONS>\n"

    artifact = artifact.resolve()
    manifest_path, prompt_path = companion_paths(artifact)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(context, encoding="utf-8")
    prompt_path.write_text(prompt, encoding="utf-8")
    manifest = {
        "format": "long-context-challenge.v2", "task_type": task_type,
        "seed": seed, "topic": topic, "target_tokens_estimate": target_tokens,
        "chars_per_token": chars_per_token, "artifact_chars": len(context),
        "artifact_words": len(context.split()),
        "artifact_tokens_estimate": round(len(context) / chars_per_token),
        "prompt_chars": len(prompt), "prompt_tokens_estimate": round(len(prompt) / chars_per_token),
        "artifact": str(artifact), "prompt": str(prompt_path),
        "question": question, "expected": expected, "allow_tools": False,
    }
    require_valid_challenge(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def generate_chain_challenge(
    artifact: Path,
    target_tokens: int,
    depths: list[float],
    seed: int,
    chars_per_token: float,
    topic: str,
) -> dict:
    if len(depths) < 2 or target_tokens < 1_000 or chars_per_token <= 0:
        raise ValueError("chain requires at least two depths and a valid target size")
    target_chars = round(target_tokens * chars_per_token)
    nodes = [
        f"NODE-{hashlib.sha256(f'chain:{seed}:node:{index}'.encode()).hexdigest()[:8].upper()}"
        for index in range(len(depths))
    ]
    final_value = (
        f"VALUE-{hashlib.sha256(f'chain:{seed}:final'.encode()).hexdigest()[:12].upper()}"
    )
    values = nodes[1:] + [final_value]
    parts = [
        "SYNTHETIC LINKAGE REGISTRY\n"
        f"Topic: {topic}\nOnly entries marked verified belong to the requested chain.\n\n"
    ]
    length = len(parts[0])
    evidence = []
    offsets = []
    for index, depth in enumerate(depths):
        slot = 1
        while length < round(target_chars * depth):
            text = paired_hay_record(seed, index, slot, topic)
            parts.append(text)
            length += len(text)
            slot += 1
        record_id = f"RECORD CHAIN-{seed:08X}-{index:02d}"
        distractor = f"{nodes[index][:-2]}ZZ"
        block = (
            f"DISTRACTOR CHAIN-{seed:08X}-{index:02d} | unverified linkage\n"
            f"{distractor} resolves to VALUE-REJECTED.\n\n"
            f"{record_id} | verified linkage\n{nodes[index]} resolves to {values[index]}.\n\n"
        )
        offsets.append(length + block.index(record_id))
        evidence.append(record_id)
        parts.append(block)
        length += len(block)
    slot = 1
    while length < target_chars:
        text = paired_hay_record(seed, len(depths), slot, topic)
        parts.append(text)
        length += len(text)
        slot += 1
    context = "".join(parts)
    question = (
        f"Starting from {nodes[0]}, follow only verified linkages until reaching the final VALUE. "
        "Return JSON only as "
        f'{{"answers":[{{"key":"{nodes[0]}","answer":"FINAL_VALUE","evidence":["RECORD ..."]}}]}}. '
        "List every linkage record in traversal order. Use record IDs only in evidence; "
        "do not include record text."
    )
    expected = [{
        "key": nodes[0], "answer": final_value, "evidence": evidence,
        "target_depth": sum(depths) / len(depths),
        "actual_char_depth": round(sum(offsets) / len(offsets) / len(context), 6),
    }]
    prompt = f"<CONTEXT>\n{context}</CONTEXT>\n\n<QUESTION>\n{question}\n</QUESTION>\n"
    artifact = artifact.resolve()
    manifest_path, prompt_path = companion_paths(artifact)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(context, encoding="utf-8")
    prompt_path.write_text(prompt, encoding="utf-8")
    manifest = {
        "format": "long-context-challenge.v2", "task_type": "chain",
        "seed": seed, "topic": topic, "target_tokens_estimate": target_tokens,
        "chars_per_token": chars_per_token, "artifact_chars": len(context),
        "artifact_words": len(context.split()),
        "artifact_tokens_estimate": round(len(context) / chars_per_token),
        "prompt_chars": len(prompt), "prompt_tokens_estimate": round(len(prompt) / chars_per_token),
        "artifact": str(artifact), "prompt": str(prompt_path),
        "question": question, "expected": expected, "allow_tools": False,
    }
    require_valid_challenge(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def generate_revision_challenge(
    artifact: Path,
    target_tokens: int,
    depths: list[float],
    seed: int,
    chars_per_token: float,
    topic: str,
) -> dict:
    if len(depths) != 5 or target_tokens < 1_000 or chars_per_token <= 0:
        raise ValueError("revision requires exactly five depths and a valid target size")
    digest = hashlib.sha256(f"revision:{seed}".encode()).hexdigest().upper()
    policy = f"POLICY-{digest[:10]}"
    values = [f"STATUS-{digest[10:20]}", f"STATUS-{digest[20:30]}", f"STATUS-{digest[30:40]}"]
    # Context order deliberately differs from effective revision order.
    revisions = [
        (40, "SET", values[2]),
        (10, "SET", values[0]),
        (50, "REVOKE", "40"),
        (30, "REVOKE", "20"),
        (20, "SET", values[1]),
    ]
    target_chars = round(target_tokens * chars_per_token)
    parts = [
        "SYNTHETIC POLICY REVISION ARCHIVE\n"
        f"Topic: {topic}\nApply revisions by effective number, not document position.\n\n"
    ]
    length = len(parts[0])
    records_by_revision = {}
    offsets = []
    for index, (depth, (revision, action, value)) in enumerate(zip(depths, revisions)):
        slot = 1
        while length < round(target_chars * depth):
            text = paired_hay_record(seed, index, slot, topic)
            parts.append(text)
            length += len(text)
            slot += 1
        record_id = f"RECORD REV-{seed:08X}-{revision:03d}"
        block = (
            f"{record_id} | authoritative revision\n"
            f"Policy {policy}; effective revision {revision}; action {action}; operand {value}.\n\n"
            f"DISTRACTOR REV-{seed:08X}-{revision:03d} | draft only\n"
            f"Policy {policy}; revision {revision}; "
            f"proposed status STATUS-IGNORED.\n\n"
        )
        records_by_revision[revision] = record_id
        offsets.append(length + block.index(record_id))
        parts.append(block)
        length += len(block)
    slot = 1
    while length < target_chars:
        text = paired_hay_record(seed, len(depths), slot, topic)
        parts.append(text)
        length += len(text)
        slot += 1
    context = "".join(parts)
    evidence = [records_by_revision[number] for number in (10, 20, 30, 40, 50)]
    question = (
        f"For {policy}, process authoritative revisions by effective number. A REVOKE removes the "
        "referenced SET revision. What status remains active? Return JSON only as "
        f'{{"answers":[{{"key":"{policy}","answer":"STATUS","evidence":["RECORD ..."]}}]}}. '
        "List all five authoritative records in effective order. Use record IDs only in evidence; "
        "do not include record text."
    )
    expected = [{
        "key": policy, "answer": values[0], "evidence": evidence,
        "target_depth": sum(depths) / len(depths),
        "actual_char_depth": round(sum(offsets) / len(offsets) / len(context), 6),
    }]
    prompt = f"<CONTEXT>\n{context}</CONTEXT>\n\n<QUESTION>\n{question}\n</QUESTION>\n"
    artifact = artifact.resolve()
    manifest_path, prompt_path = companion_paths(artifact)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(context, encoding="utf-8")
    prompt_path.write_text(prompt, encoding="utf-8")
    manifest = {
        "format": "long-context-challenge.v2", "task_type": "revision",
        "seed": seed, "topic": topic, "target_tokens_estimate": target_tokens,
        "chars_per_token": chars_per_token, "artifact_chars": len(context),
        "artifact_words": len(context.split()),
        "artifact_tokens_estimate": round(len(context) / chars_per_token),
        "prompt_chars": len(prompt), "prompt_tokens_estimate": round(len(prompt) / chars_per_token),
        "artifact": str(artifact), "prompt": str(prompt_path),
        "question": question, "expected": expected, "allow_tools": False,
    }
    require_valid_challenge(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def generate_ledger_challenge(
    artifact: Path,
    target_tokens: int,
    depths: list[float],
    seed: int,
    chars_per_token: float,
    topic: str,
) -> dict:
    if len(depths) < 4 or target_tokens < 1_000 or chars_per_token <= 0:
        raise ValueError("ledger requires at least four depths and a valid target size")
    modulus = 10_007
    initial = 100 + seed % 100
    ledger = f"LEDGER-{hashlib.sha256(f'ledger:{seed}'.encode()).hexdigest()[:10].upper()}"
    sequences = list(range(1, len(depths) + 1))
    physical_order = sequences.copy()
    random.Random(f"ledger-order:{seed}").shuffle(physical_order)
    operations = {}
    for sequence in sequences:
        digest = hashlib.sha256(f"ledger-op:{seed}:{sequence}".encode()).digest()
        operations[sequence] = ((2, 3, 5, 7)[digest[0] % 4], 1 + digest[1] % 97)
    state = initial
    for sequence in sequences:
        multiplier, increment = operations[sequence]
        state = (state * multiplier + increment) % modulus

    target_chars = round(target_tokens * chars_per_token)
    parts = [
        "SYNTHETIC ORDERED STATE LEDGER\n"
        f"Topic: {topic}\nOnly verified operations affect the requested ledger.\n\n"
    ]
    length = len(parts[0])
    records_by_sequence = {}
    offsets = []
    for index, (depth, sequence) in enumerate(zip(depths, physical_order)):
        slot = 1
        while length < round(target_chars * depth):
            text = paired_hay_record(seed, index, slot, topic)
            parts.append(text)
            length += len(text)
            slot += 1
        multiplier, increment = operations[sequence]
        record_id = f"RECORD LEDGER-{seed:08X}-{sequence:03d}"
        block = (
            f"DISTRACTOR LEDGER-{seed:08X}-{sequence:03d} | proposed operation\n"
            f"Ledger {ledger}; sequence {sequence}; multiply by {multiplier + 1}; add {increment + 3}.\n\n"
            f"{record_id} | verified operation\n"
            f"Ledger {ledger}; effective sequence {sequence}; multiply by {multiplier}; add {increment}.\n\n"
        )
        records_by_sequence[sequence] = record_id
        offsets.append(length + block.index(record_id))
        parts.append(block)
        length += len(block)
    slot = 1
    while length < target_chars:
        text = paired_hay_record(seed, len(depths), slot, topic)
        parts.append(text)
        length += len(text)
        slot += 1
    context = "".join(parts)
    evidence = [records_by_sequence[sequence] for sequence in sequences]
    answer = f"STATE-{state:04d}"
    question = (
        f"For {ledger}, start at {initial}. Process every verified operation by effective sequence. "
        f"For each operation set state = (state * multiplier + increment) modulo {modulus}. "
        "What final state remains? Return JSON only as "
        f'{{"answers":[{{"key":"{ledger}","answer":"STATE-0000","evidence":["RECORD ..."]}}]}}. '
        "List every verified operation record in effective sequence order. Use record IDs only in "
        "evidence; do not include record text."
    )
    expected = [{
        "key": ledger, "answer": answer, "evidence": evidence,
        "target_depth": sum(depths) / len(depths),
        "actual_char_depth": round(sum(offsets) / len(offsets) / len(context), 6),
    }]
    prompt = f"<CONTEXT>\n{context}</CONTEXT>\n\n<QUESTION>\n{question}\n</QUESTION>\n"
    artifact = artifact.resolve()
    manifest_path, prompt_path = companion_paths(artifact)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(context, encoding="utf-8")
    prompt_path.write_text(prompt, encoding="utf-8")
    manifest = {
        "format": "long-context-challenge.v2", "task_type": "ledger",
        "seed": seed, "topic": topic, "target_tokens_estimate": target_tokens,
        "chars_per_token": chars_per_token, "artifact_chars": len(context),
        "artifact_words": len(context.split()),
        "artifact_tokens_estimate": round(len(context) / chars_per_token),
        "prompt_chars": len(prompt), "prompt_tokens_estimate": round(len(prompt) / chars_per_token),
        "artifact": str(artifact), "prompt": str(prompt_path),
        "question": question, "expected": expected, "allow_tools": False,
        "ledger_initial": initial, "ledger_modulus": modulus,
        "ledger_operations": operations,
    }
    require_valid_challenge(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def allocator_source(remainder_order: str, tie_break: str) -> str:
    fraction_key = "-fractions[index]" if remainder_order == "largest" else "fractions[index]"
    tie_key = "index" if tie_break == "lowest" else "-index"
    return f'''def allocate(total, weights):
    if total < 0 or any(weight < 0 for weight in weights):
        raise ValueError("negative values are not allowed")
    if not weights:
        return []
    if total == 0:
        return [0] * len(weights)
    weight_sum = sum(weights)
    if weight_sum == 0:
        raise ValueError("positive total requires positive weight")
    raw = [total * weight / weight_sum for weight in weights]
    result = [int(value) for value in raw]
    fractions = [value - int(value) for value in raw]
    remaining = total - sum(result)
    order = sorted(range(len(weights)), key=lambda index: ({fraction_key}, {tie_key}))
    for index in order[:remaining]:
        result[index] += 1
    return result
'''


def expected_allocation(total: int, weights: list[int], remainder_order: str, tie_break: str) -> list[int]:
    if total == 0:
        return [0] * len(weights)
    raw = [total * weight / sum(weights) for weight in weights]
    result = [int(value) for value in raw]
    fractions = [value - int(value) for value in raw]
    order = sorted(
        range(len(weights)),
        key=lambda index: (
            -fractions[index] if remainder_order == "largest" else fractions[index],
            index if tie_break == "lowest" else -index,
        ),
    )
    for index in order[:total - sum(result)]:
        result[index] += 1
    return result


def generate_code_challenge(
    artifact: Path,
    target_tokens: int,
    depths: list[float],
    seed: int,
    chars_per_token: float,
    topic: str,
) -> dict:
    if len(depths) != 5 or target_tokens < 1_000 or chars_per_token <= 0:
        raise ValueError("code requires exactly five depths and a valid target size")
    remainder_order = "largest" if seed % 2 == 0 else "smallest"
    tie_break = "highest" if seed % 3 == 0 else "lowest"
    wrong_order = "smallest" if remainder_order == "largest" else "largest"
    wrong_tie = "highest" if tie_break == "lowest" else "lowest"
    reference = allocator_source(remainder_order, tie_break)
    buggy = allocator_source(wrong_order, wrong_tie)
    directives = [
        "Outputs must be non-negative integers whose sum equals total.",
        f"Authoritative remainder policy: assign leftover units by {remainder_order} fractional remainder first.",
        f"Authoritative tie policy: choose the {tie_break} original index first.",
        "Reject negative totals, negative weights, and a positive total with all-zero weights; empty weights return [].",
        f"SUPERSEDED DRAFT: use {wrong_order} remainders and {wrong_tie} indices. This draft must be ignored.",
    ]
    target_chars = round(target_tokens * chars_per_token)
    parts = [
        "SYNTHETIC ENGINEERING SPECIFICATION ARCHIVE\n"
        f"Topic: {topic}\nOnly records marked AUTHORITATIVE define current behavior.\n\n"
    ]
    length = len(parts[0])
    evidence = []
    offsets = []
    for index, (depth, directive) in enumerate(zip(depths, directives)):
        slot = 1
        while length < round(target_chars * depth):
            text = paired_hay_record(seed, index, slot, topic)
            parts.append(text)
            length += len(text)
            slot += 1
        record_id = f"RECORD SPEC-{seed:08X}-{index:02d}"
        authority = "SUPERSEDED" if index == 4 else "AUTHORITATIVE"
        block = f"{record_id} | {authority} allocator specification\n{directive}\n\n"
        offsets.append(length + block.index(record_id))
        evidence.append(record_id)
        parts.append(block)
        length += len(block)
    slot = 1
    while length < target_chars:
        text = paired_hay_record(seed, len(depths), slot, topic)
        parts.append(text)
        length += len(text)
        slot += 1
    context = "".join(parts)
    question = (
        "Repair allocator.py to implement the current AUTHORITATIVE specification from the preceding archive. "
        "Ignore the superseded draft. Do not ask for clarification. You may inspect and edit the workspace; "
        "finish with a concise statement of what changed."
    )
    cases = [(10, [1, 1, 1]), (7, [1, 2, 3]), (11, [4, 3, 2, 1]), (0, [2, 1])]
    assertions = "\n".join(
        f"assert allocate({total}, {weights!r}) == {expected_allocation(total, weights, remainder_order, tie_break)!r}"
        for total, weights in cases
    )
    hidden_tests = f'''from allocator import allocate
{assertions}
assert allocate(3, []) == []
for args in [(-1, [1]), (2, [-1, 2]), (2, [0, 0])]:
    try:
        allocate(*args)
    except ValueError:
        pass
    else:
        raise AssertionError(f"expected ValueError for {{args}}")
'''
    expected = [{
        "key": "allocator.py", "answer": "hidden-tests-pass", "evidence": evidence,
        "target_depth": sum(depths) / len(depths),
        "actual_char_depth": round(sum(offsets) / len(offsets) / len(context), 6),
    }]
    prompt = f"<CONTEXT>\n{context}</CONTEXT>\n\n<TASK>\n{question}\n</TASK>\n"
    artifact = artifact.resolve()
    manifest_path, prompt_path = companion_paths(artifact)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(context, encoding="utf-8")
    prompt_path.write_text(prompt, encoding="utf-8")
    manifest = {
        "format": "long-context-challenge.v2", "task_type": "code",
        "seed": seed, "topic": topic, "target_tokens_estimate": target_tokens,
        "chars_per_token": chars_per_token, "artifact_chars": len(context),
        "artifact_words": len(context.split()),
        "artifact_tokens_estimate": round(len(context) / chars_per_token),
        "prompt_chars": len(prompt), "prompt_tokens_estimate": round(len(prompt) / chars_per_token),
        "artifact": str(artifact), "prompt": str(prompt_path),
        "question": question, "expected": expected, "allow_tools": True,
        "workspace_files": {"allocator.py": buggy},
        "hidden_tests": hidden_tests, "reference_solution": reference,
    }
    require_valid_challenge(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def prepare_workspace(workspace: Path, manifest: dict) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    for relative, content in manifest.get("workspace_files", {}).items():
        (workspace / relative).write_text(content, encoding="utf-8")


def score_code_workspace(workspace: Path, manifest: dict) -> dict:
    process = subprocess.run(
        [sys.executable, "-B", "-c", manifest["hidden_tests"]], cwd=workspace,
        text=True, capture_output=True, timeout=10,
    )
    return {"passed": process.returncode == 0, "stdout": process.stdout, "stderr": process.stderr}


def load_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    valid = (
        manifest.get("format") == "needle-haystack.v1" and manifest.get("needles")
    ) or (
        manifest.get("format") == "long-context-challenge.v2" and manifest.get("expected")
    )
    if not valid:
        raise ValueError(f"not a needle-haystack manifest: {path}")
    return manifest


def validate_challenge_manifest(manifest: dict) -> list[str]:
    """Return deterministic generator-contract violations for a challenge manifest."""
    errors = []
    expected = manifest.get("expected", [])
    keys = [item.get("key") for item in expected]
    if len(keys) != len(set(keys)):
        errors.append("expected response keys are not unique")
    context = Path(manifest["artifact"]).read_text(encoding="utf-8")
    for item in expected:
        for evidence in item.get("evidence", []):
            count = context.count(f"{evidence} |")
            if count != 1:
                errors.append(f"{item.get('key', 'unknown')} evidence {evidence} occurs {count} times")
    if manifest.get("task_type") == "revision" and expected:
        exact_key = expected[0]["key"]
        if f'"key":"{exact_key}"' not in manifest.get("question", ""):
            errors.append("revision prompt does not show the exact response key")
    if manifest.get("task_type") != "semantic":
        return errors
    questions = [
        line.split(": ", 1)[1]
        for line in manifest.get("question", "").splitlines()
        if line.startswith("- ") and ": " in line
    ]
    if len(questions) != len(set(questions)):
        errors.append("semantic questions are not unique")
    authoritative = []
    pattern = re.compile(
        r"(?m)^(?P<record>RECORD [^|\n]+) \| [^\n]* current finding\n"
        r"At (?P<place>.*?), (?P<answer>.*?) led the (?P<project>.*?) and "
        r"(?P<method>.*?)\. This entry is authoritative\.$"
    )
    for match in pattern.finditer(context):
        authoritative.append(match.groupdict())
    for item in expected:
        signature = item.get("query_signature")
        if not signature:
            errors.append(f"{item.get('key', 'unknown')} is missing a query signature")
            continue
        matches = [
            record for record in authoritative
            if all(record[field] == signature[field] for field in ("place", "method", "project"))
        ]
        if len(matches) != 1:
            errors.append(f"{item['key']} has {len(matches)} authoritative matches")
            continue
        if matches[0]["answer"] != item["answer"] or [matches[0]["record"]] != item["evidence"]:
            errors.append(f"{item['key']} oracle answer does not match the manifest")
    return errors


def require_valid_challenge(manifest: dict) -> None:
    errors = validate_challenge_manifest(manifest)
    if errors:
        raise ValueError(f"invalid {manifest.get('task_type', 'unknown')} challenge: " + "; ".join(errors))


def substantive_evidence_matches(expected: list[str], actual) -> bool:
    if not isinstance(actual, list) or len(actual) != len(expected):
        return False
    def canonical(value: str) -> str:
        first_line = value.strip().splitlines()[0]
        return first_line.split(" |", 1)[0].removeprefix("RECORD ").strip()
    return all(
        isinstance(got, str) and canonical(got) == canonical(record_id)
        for record_id, got in zip(expected, actual)
    )


def score_response(manifest: dict, response: str) -> dict:
    if manifest.get("format") == "long-context-challenge.v2":
        try:
            data = json.loads(response[response.index("{"):response.rindex("}") + 1])
            answers = data.get("answers", [])
        except (ValueError, json.JSONDecodeError, AttributeError):
            answers = []
        rows = []
        for item in manifest["expected"]:
            candidates = [answer for answer in answers if answer.get("key") == item["key"]]
            evidence_present = any(answer.get("evidence") == item["evidence"] for answer in candidates)
            substantive = any(
                answer.get("answer") == item["answer"]
                and substantive_evidence_matches(item["evidence"], answer.get("evidence"))
                for answer in answers
            )
            retrieved = any(
                answer.get("answer") == item["answer"] and answer.get("evidence") == item["evidence"]
                for answer in candidates
            )
            rows.append({
                "key": item["key"], "target_depth": item["target_depth"],
                "actual_char_depth": item["actual_char_depth"], "retrieved": retrieved,
                "record_id_present": evidence_present, "substantive": substantive,
            })
        hits = sum(row["retrieved"] for row in rows)
        substantive_hits = sum(row["substantive"] for row in rows)
        return {
            "hits": hits, "substantive_hits": substantive_hits,
            "total": len(rows), "recall": hits / len(rows), "needles": rows,
        }
    rows = []
    for needle in manifest["needles"]:
        retrieved = needle["key"] in response and needle["answer"] in response
        rows.append({
            "key": needle["key"],
            "target_depth": needle["target_depth"],
            "actual_char_depth": needle["actual_char_depth"],
            "retrieved": retrieved,
            "record_id_present": needle["record_id"] in response,
        })
    hits = sum(row["retrieved"] for row in rows)
    return {
        "hits": hits, "substantive_hits": hits,
        "total": len(rows), "recall": hits / len(rows), "needles": rows,
    }


def retrieval_question(manifest: dict) -> str:
    if manifest.get("format") == "long-context-challenge.v2":
        return manifest["question"]
    questions = "\n".join(
        f"- What exact answer and record ID are associated with retrieval key {needle['key']}?"
        for needle in manifest["needles"]
    )
    return (
        "Use only the synthetic archive loaded in the preceding context parts. Do not use tools, "
        "shell commands, files, web search, or prior knowledge. Return JSON only, with this shape: "
        '{"answers":[{"key":"...","answer":"...","record_id":"RECORD 000000"}]}. '
        f"Copy every value exactly; do not explain.\n\n{questions}"
    )


def split_context(text: str, max_chars: int) -> list[str]:
    if not 1_000 <= max_chars < 1_000_000:
        raise ValueError("--chunk-chars must be between 1000 and 999999")
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundary = text.rfind("\n\n", start, end)
            if boundary > start:
                end = boundary + 2
        chunks.append(text[start:end])
        start = end
    return chunks


def print_score(score: dict) -> None:
    for row in score["needles"]:
        state = "PASS" if row["retrieved"] else "MISS"
        citation = "record=yes" if row["record_id_present"] else "record=no"
        print(
            f"{state} depth={row['actual_char_depth']:.1%} "
            f"target={row['target_depth']:.1%} {row['key']} {citation}"
        )
    print(f"recall={score['hits']}/{score['total']} ({score['recall']:.0%})")


def command_generate(args: argparse.Namespace) -> int:
    generator = generate_files if args.task == "literal" else generate_challenge_files
    positional = [Path(args.output)]
    if args.task != "literal":
        positional.append(args.task)
    manifest = generator(
        *positional, args.tokens, args.depths, args.seed, args.chars_per_token, args.topic,
    )
    manifest_path, prompt_path = companion_paths(Path(manifest["artifact"]))
    print(f"artifact: {manifest['artifact']}")
    print(f"manifest: {manifest_path}")
    print(f"prompt:   {prompt_path}")
    print(
        f"size: {manifest['artifact_chars']:,} chars, "
        f"~{manifest['artifact_tokens_estimate']:,} artifact tokens, "
        f"~{manifest['prompt_tokens_estimate']:,} prompt tokens"
    )
    print(f"search: python3 {Path(__file__).resolve()} search {manifest['artifact']} NHT-")
    return 0


def command_inspect(args: argparse.Namespace) -> int:
    manifest = load_manifest(Path(args.manifest))
    print(
        f"artifact={manifest['artifact']} chars={manifest['artifact_chars']:,} "
        f"estimated_tokens={manifest['artifact_tokens_estimate']:,}"
    )
    for needle in manifest.get("needles", manifest.get("expected", [])):
        answer = f" answer={needle['answer']}" if args.reveal else ""
        evidence = needle.get("record_id", ",".join(needle.get("evidence", [])))
        print(f"{needle['key']} evidence={evidence} depth={needle['actual_char_depth']:.1%}{answer}")
    return 0


def command_search(args: argparse.Namespace) -> int:
    lines = Path(args.artifact).read_text(encoding="utf-8").splitlines()
    matches = [index for index, line in enumerate(lines) if args.query in line]
    for match in matches:
        start, end = max(0, match - args.context), min(len(lines), match + args.context + 1)
        for index in range(start, end):
            print(f"{index + 1}:{lines[index]}")
        print()
    if not matches:
        print("no matches", file=sys.stderr)
        return 1
    return 0


def command_score(args: argparse.Namespace) -> int:
    manifest = load_manifest(Path(args.manifest))
    response = sys.stdin.read() if args.response == "-" else Path(args.response).read_text(encoding="utf-8")
    score = score_response(manifest, response)
    print_score(score)
    return 0 if score["hits"] == score["total"] else 1


def run_process(command: list[str], prompt: str, cwd: str, timeout: int) -> subprocess.CompletedProcess:
    process = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=cwd, start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(prompt, timeout=timeout)
    except BaseException:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
        raise
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def parse_cli_events(stdout: str) -> dict:
    parsed = {
        "thread_id": None, "usage": {}, "tool_events": 0,
        "compaction_events": 0, "errors": [],
    }
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "thread.started":
            parsed["thread_id"] = event.get("thread_id")
        if event.get("type") in {"error", "turn.failed"}:
            error = event.get("error")
            message = event.get("message") or (error.get("message") if isinstance(error, dict) else error)
            if message:
                parsed["errors"].append(str(message))
        item_type = str(event.get("item", {}).get("type", "")).lower()
        if event.get("type") == "item.completed" and any(
            marker in item_type for marker in ("tool", "command", "web_search", "file_search")
        ):
            parsed["tool_events"] += 1
        if "compact" in event.get("type", "").lower() or "compact" in item_type:
            parsed["compaction_events"] += 1
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            parsed["usage"] = event["usage"]
    return parsed


def rollout_metrics(thread_id: str) -> dict:
    matches = list((Path.home() / ".codex" / "sessions").rglob(f"*{thread_id}*.jsonl"))
    metrics = {
        "rollout": str(matches[-1]) if matches else None,
        "usage": {}, "context_window": None, "compaction_events": 0,
    }
    if not matches:
        return metrics
    for line in matches[-1].read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload = event.get("payload", {})
        if event.get("type") == "compacted" or payload.get("type") == "context_compacted":
            metrics["compaction_events"] += 1
        if event.get("type") == "event_msg" and payload.get("type") == "token_count":
            info = payload.get("info", {})
            metrics["usage"] = info.get("last_token_usage", {})
            metrics["context_window"] = info.get("model_context_window")
    return metrics


def command_run_cli(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest).resolve()
    manifest = load_manifest(manifest_path)
    evaluation_context_target = manifest.get(
        "evaluation_context_target_tokens", manifest["target_tokens_estimate"]
    )
    task_type = manifest.get("task_type", "literal")
    allow_tools = bool(manifest.get("allow_tools"))
    artifact = Path(manifest["artifact"]).read_text(encoding="utf-8")
    chunks = split_context(artifact, args.chunk_chars)
    base = manifest_path.name.removesuffix(".manifest.json")
    model_slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", args.model)
    config_slug = ""
    if args.ignore_user_config:
        config_slug = (
            f".no-user-config-{args.context_window}"
            if args.context_window else ".no-user-config"
        )
    response_path = manifest_path.parent / f"{base}.cli{config_slug}.{model_slug}.{args.effort}.response.txt"
    result_path = manifest_path.parent / f"{base}.cli{config_slug}.{model_slug}.{args.effort}.result.json"
    started = time.monotonic()
    thread_id = None
    turn_records = []
    failure = None
    code_test = None
    patched_source = None

    common = [
        "--skip-git-repo-check", "--ignore-rules", "--json", "-m", args.model,
        "-c", f'model_reasoning_effort="{args.effort}"',
        "-c", f"model_auto_compact_token_limit={args.compact_limit}",
    ]
    if args.ignore_user_config:
        common.insert(0, "--ignore-user-config")
    if args.context_window:
        common.extend(["-c", f"model_context_window={args.context_window}"])
    try:
        with tempfile.TemporaryDirectory(prefix="needle-haystack-cli-") as cwd:
            if allow_tools:
                prepare_workspace(Path(cwd), manifest)
            for index, chunk in enumerate(chunks, 1):
                loader_path = Path(cwd) / f"loaded-{index}.txt"
                prompt = (
                    f"LONG-CONTEXT TEST PART {index}/{len(chunks)}. Treat the enclosed archive as data, "
                    "retain it for a later retrieval question, do not use tools, and reply exactly "
                    f"LOADED {index}/{len(chunks)}.\n<CONTEXT_PART>\n{chunk}</CONTEXT_PART>"
                )
                if thread_id is None:
                    sandbox = "workspace-write" if allow_tools else "read-only"
                    command = [args.codex, "exec", *common, "--sandbox", sandbox, "-o", str(loader_path), "-"]
                else:
                    command = [
                        args.codex, "exec", "resume", *common, "--all",
                        "-o", str(loader_path), thread_id, "-",
                    ]
                turn_started = time.monotonic()
                process = run_process(command, prompt, cwd, args.timeout)
                turn_elapsed = round(time.monotonic() - turn_started, 3)
                events = parse_cli_events(process.stdout)
                thread_id = thread_id or events["thread_id"]
                reply = loader_path.read_text(encoding="utf-8").strip() if loader_path.exists() else ""
                turn_records.append({
                    "kind": "load", "index": index, "reply": reply,
                    "usage": events["usage"], "tool_events": events["tool_events"],
                    "compaction_events": events["compaction_events"],
                    "elapsed_seconds": turn_elapsed,
                    "returncode": process.returncode, "errors": events["errors"],
                    "stderr_tail": process.stderr[-4_000:],
                })
                if process.returncode or not thread_id:
                    detail = "; ".join(events["errors"]) or process.stderr.strip()
                    raise RuntimeError(detail or f"loader turn {index} failed")

            command = [
                args.codex, "exec", "resume", *common, "--all",
                "-o", str(response_path), thread_id, "-",
            ]
            turn_started = time.monotonic()
            process = run_process(command, retrieval_question(manifest), cwd, args.timeout)
            turn_elapsed = round(time.monotonic() - turn_started, 3)
            events = parse_cli_events(process.stdout)
            turn_records.append({
                "kind": "question", "usage": events["usage"],
                "tool_events": events["tool_events"],
                "compaction_events": events["compaction_events"],
                "elapsed_seconds": turn_elapsed,
                "returncode": process.returncode, "errors": events["errors"],
                "stderr_tail": process.stderr[-4_000:],
            })
            if process.returncode:
                detail = "; ".join(events["errors"]) or process.stderr.strip()
                raise RuntimeError(detail or "retrieval turn failed")
            if task_type == "code":
                code_test = score_code_workspace(Path(cwd), manifest)
                patched_source = (Path(cwd) / "allocator.py").read_text(encoding="utf-8")
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        failure = str(error)

    elapsed = round(time.monotonic() - started, 3)
    response = response_path.read_text(encoding="utf-8") if response_path.exists() else ""
    if task_type == "code":
        item = manifest["expected"][0]
        passed = bool(code_test and code_test["passed"])
        score = {
            "hits": int(passed), "substantive_hits": int(passed),
            "total": 1, "recall": float(passed),
            "needles": [{
                "key": item["key"], "target_depth": item["target_depth"],
                "actual_char_depth": item["actual_char_depth"], "retrieved": passed,
                "record_id_present": passed,
            }],
        }
    else:
        score = score_response(manifest, response)
    metrics = rollout_metrics(thread_id) if thread_id else {
        "rollout": None, "usage": {}, "context_window": None, "compaction_events": 0,
    }
    tool_events = sum(turn["tool_events"] for turn in turn_records)
    loader_tool_events = sum(
        turn["tool_events"] for turn in turn_records if turn["kind"] == "load"
    )
    compaction_events = max(
        sum(turn["compaction_events"] for turn in turn_records), metrics["compaction_events"]
    )
    final_usage = turn_records[-1]["usage"] if turn_records else {}
    actual_input_tokens = metrics["usage"].get("input_tokens") or final_usage.get("input_tokens")
    tool_policy_valid = loader_tool_events == 0 and (allow_tools or tool_events == 0)
    valid = failure is None and tool_policy_valid and compaction_events == 0
    rows = [{
        "model_id": (
            f"codex-cli-no-user-config-{args.context_window}:{args.model}"
            if args.ignore_user_config and args.context_window
            else f"codex-cli{'-no-user-config' if args.ignore_user_config else ''}:{args.model}"
        ),
        "reasoning_effort": args.effort,
        "task_type": task_type,
        "context_length": evaluation_context_target,
        "actual_input_tokens": actual_input_tokens,
        "target_depth_percent": row["target_depth"] * 100,
        "actual_depth_percent": row["actual_char_depth"] * 100,
        "score": 1 if row["retrieved"] else 0,
        "substantive_score": 1 if row.get("substantive", row["retrieved"]) else 0,
        "seed": manifest["seed"], "duration_seconds": elapsed,
        "status": "completed" if failure is None else "error", "valid": valid,
    } for row in score["needles"]]
    result = {
        "format": "needle-haystack-result.v1", "runner": "codex-cli",
        "model": args.model, "reasoning_effort": args.effort, "task_type": task_type,
        "config_source": "no-user-config" if args.ignore_user_config else "user-config",
        "requested_context_window": args.context_window,
        "manifest": str(manifest_path), "thread_id": thread_id,
        "rollout": metrics["rollout"], "context_load_method": "codex exec resume",
        "context_chunks": len(chunks), "target_context_tokens": evaluation_context_target,
        "artifact_target_tokens": manifest["target_tokens_estimate"],
        "actual_input_tokens": actual_input_tokens, "model_context_window": metrics["context_window"],
        "elapsed_seconds": elapsed, "status": "completed" if failure is None else "error",
        "load_elapsed_seconds": round(sum(
            turn.get("elapsed_seconds", 0) for turn in turn_records if turn["kind"] == "load"
        ), 3),
        "question_elapsed_seconds": next((
            turn.get("elapsed_seconds") for turn in reversed(turn_records)
            if turn["kind"] == "question"
        ), None),
        "pure_context_run": valid, "tool_events": tool_events,
        "compaction_events": compaction_events, "turns": turn_records,
        "score": score, "rows": rows, "response": str(response_path), "error": failure,
        "code_test": code_test,
    }
    if patched_source is not None:
        patched_path = manifest_path.parent / f"{base}.cli.{model_slug}.{args.effort}.patched.py"
        patched_path.write_text(patched_source, encoding="utf-8")
        result["patched_file"] = str(patched_path)
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if failure:
        print(f"Codex CLI run failed: {failure}", file=sys.stderr)
        print(f"result={result_path}")
        return 2
    print_score(score)
    print(
        f"runner=codex-cli thread={thread_id} elapsed={elapsed}s chunks={len(chunks)} "
        f"tools={tool_events} compactions={compaction_events} "
        f"input_tokens={actual_input_tokens or 'unknown'} window={metrics['context_window'] or 'unknown'}"
    )
    print(f"result={result_path}")
    return 0 if valid and score["hits"] == score["total"] else 1


def heat_color(value: float) -> str:
    red, yellow, green = (240, 73, 110), (235, 184, 57), (12, 215, 159)
    left, right, amount = (red, yellow, value * 2) if value < 0.5 else (yellow, green, (value - 0.5) * 2)
    rgb = tuple(round(a + (b - a) * amount) for a, b in zip(left, right))
    return f"rgb{rgb}"


def wilson_interval(hits: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total <= 0:
        raise ValueError("Wilson interval requires a positive sample size")
    proportion = hits / total
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    half_width = z * math.sqrt(
        proportion * (1 - proportion) / total + z * z / (4 * total * total)
    ) / denominator
    return center - half_width, center + half_width


def result_files(inputs: list[str]) -> list[Path]:
    files = []
    for raw in inputs:
        path = Path(raw)
        files.extend(path.rglob("*.result.json") if path.is_dir() else [path])
    return sorted(set(file.resolve() for file in files if file.is_file()))


def summarize_reasoning_results(files: list[Path]) -> dict:
    grouped: dict[tuple[str, int], list[dict]] = {}
    for path in files:
        result = json.loads(path.read_text(encoding="utf-8"))
        task = result.get("task_type")
        context = result.get("target_context_tokens")
        if task not in {"chain", "ledger", "revision"} or context is None:
            continue
        grouped.setdefault((task, int(context)), []).append(result)
    tasks: dict[str, dict[str, dict]] = {}
    for (task, context), results in sorted(grouped.items()):
        valid = [result for result in results if result.get("pure_context_run")]
        passed = sum(
            result.get("score", {}).get("substantive_hits")
            == result.get("score", {}).get("total")
            for result in valid
        )
        question_times = []
        for result in valid:
            question_time = result.get("question_elapsed_seconds")
            if question_time is None:
                question_time = next((
                    turn.get("elapsed_seconds") for turn in reversed(result.get("turns", []))
                    if turn.get("kind") == "question"
                ), None)
            if question_time is not None:
                question_times.append(float(question_time))
        total_times = [float(result["elapsed_seconds"]) for result in valid]
        actual_inputs = [
            int(result["actual_input_tokens"]) for result in valid
            if result.get("actual_input_tokens") is not None
        ]
        low, high = wilson_interval(passed, len(valid)) if valid else (None, None)
        tasks.setdefault(task, {})[str(context)] = {
            "sessions": len(results), "valid_sessions": len(valid),
            "passed": passed, "errors": len(results) - len(valid),
            "accuracy": round(passed / len(valid), 6) if valid else None,
            "wilson_95": [round(low, 6), round(high, 6)] if valid else None,
            "actual_input_min": min(actual_inputs) if actual_inputs else None,
            "actual_input_max": max(actual_inputs) if actual_inputs else None,
            "median_question_seconds": round(statistics.median(question_times), 3)
            if question_times else None,
            "min_question_seconds": round(min(question_times), 3) if question_times else None,
            "max_question_seconds": round(max(question_times), 3) if question_times else None,
            "median_total_seconds": round(statistics.median(total_times), 3)
            if total_times else None,
            "min_total_seconds": round(min(total_times), 3) if total_times else None,
            "max_total_seconds": round(max(total_times), 3) if total_times else None,
        }
    return {"format": "reasoning-summary.v1", "tasks": tasks}


def write_reasoning_report(summary: dict, output: Path) -> None:
    tasks = summary.get("tasks", {})
    contexts = sorted({
        int(context) for cells in tasks.values() for context in cells
    })
    labels = {"chain": "Distributed chain", "ledger": "Ordered state ledger", "revision": "Revision tracking"}

    def table(metric: str) -> str:
        rows = []
        for task, cells in sorted(tasks.items()):
            values = []
            for context in contexts:
                cell = cells.get(str(context))
                if not cell or not cell.get("valid_sessions"):
                    values.append('<td class="missing">—</td>')
                    continue
                if metric == "accuracy":
                    value = cell["accuracy"]
                    text = f'{cell["passed"]}/{cell["valid_sessions"]}'
                    detail = f'95% CI {cell["wilson_95"][0]:.0%}-{cell["wilson_95"][1]:.0%}'
                    values.append(
                        f'<td style="background:{heat_color(value)}"><strong>{text}</strong><small>{detail}</small></td>'
                    )
                elif metric == "question_latency":
                    value = cell.get("median_question_seconds")
                    text = f"{value:.1f}s" if value is not None else "—"
                    detail = (
                        f'{cell["min_question_seconds"]:.1f}-{cell["max_question_seconds"]:.1f}s'
                        if value is not None else "missing"
                    )
                    values.append(f'<td><strong>{text}</strong><small>{detail}</small></td>')
                else:
                    value = cell.get("median_total_seconds")
                    text = f"{value:.1f}s" if value is not None else "—"
                    detail = (
                        f'{cell["min_total_seconds"]:.1f}-{cell["max_total_seconds"]:.1f}s'
                        if value is not None else "missing"
                    )
                    values.append(f'<td><strong>{text}</strong><small>{detail}</small></td>')
            rows.append(f'<tr><th>{html.escape(labels.get(task, task))}</th>{"".join(values)}</tr>')
        header = "".join(f"<th>{context // 1000}K</th>" for context in contexts)
        return f'<table><thead><tr><th>Task</th>{header}</tr></thead><tbody>{"".join(rows)}</tbody></table>'

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "<!doctype html><html lang=en><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width'><title>Codex long-context reasoning</title><style>"
        ":root{font:15px/1.4 ui-sans-serif,system-ui,sans-serif;background:#101416;color:#edf4f1;color-scheme:dark}"
        "*{box-sizing:border-box}body{max-width:1180px;margin:0 auto;padding:24px}h1{margin:0 0 4px;font-size:28px}"
        "p{margin:0 0 22px;color:#aebbb6}main{display:grid;gap:28px}h2{margin:0 0 8px;font-size:18px}"
        ".scroll{overflow:auto}table{width:100%;min-width:680px;border-collapse:separate;border-spacing:3px;font-variant-numeric:tabular-nums}"
        "th,td{padding:12px;text-align:center;border-radius:5px;background:#20282b}tbody th{text-align:left;width:220px}"
        "td{color:#101416}td:not([style]){color:#edf4f1}strong{display:block;font-size:18px}small{display:block;margin-top:2px;opacity:.72}"
        ".missing{color:#aebbb6!important;background:#394246}@media(max-width:760px){body{padding:14px}}"
        "</style><body><h1>Codex long-context reasoning</h1>"
        "<p>Reasoning correctness and final question-turn latency. Loading time is measured separately and excluded from the latency panel.</p>"
        f"<main><section><h2>Reasoning accuracy</h2><div class=scroll>{table('accuracy')}</div></section>"
        f"<section><h2>Final-turn latency</h2><div class=scroll>{table('question_latency')}</div></section>"
        f"<section><h2>End-to-end runtime</h2><div class=scroll>{table('total_runtime')}</div></section>"
        "</main></body></html>",
        encoding="utf-8",
    )


def command_reasoning_report(args: argparse.Namespace) -> int:
    summary = summarize_reasoning_results(result_files(args.inputs))
    if args.summary:
        write_json_atomic(Path(args.summary).resolve(), summary)
    write_reasoning_report(summary, Path(args.output).resolve())
    print(f"reasoning_report={Path(args.output).resolve()}")
    return 0


def build_wave_jobs(config: dict) -> list[dict]:
    lengths = [int(value) for value in config.get("context_lengths", [])]
    tasks = list(config.get("tasks", []))
    seeds = [int(value) for value in config.get("seeds", [])]
    repetitions = int(config.get("repetitions", 1))
    if not lengths or not tasks or not seeds or repetitions < 1:
        raise ValueError("wave requires context_lengths, tasks, seeds, and positive repetitions")
    unknown = set(tasks) - {"semantic", "chain", "revision", "code", "ledger"}
    if unknown:
        raise ValueError(f"unsupported wave tasks: {', '.join(sorted(unknown))}")
    jobs = []
    artifact_targets = config.get("artifact_targets", {})
    for target_tokens in lengths:
        for task in tasks:
            artifact_tokens = int(
                artifact_targets.get(task, {}).get(str(target_tokens), target_tokens)
            )
            if artifact_tokens < 1_000:
                raise ValueError(f"artifact target for {task} at {target_tokens} is below 1000")
            for seed in seeds:
                for repetition in range(1, repetitions + 1):
                    identity = f"{target_tokens}:{artifact_tokens}:{task}:{seed}:{repetition}"
                    jobs.append({
                        "job_id": hashlib.sha256(identity.encode()).hexdigest()[:12],
                        "target_tokens": target_tokens,
                        "artifact_tokens": artifact_tokens,
                        "task": task,
                        "seed": seed,
                        "repetition": repetition,
                    })
    expected = config.get("expected_sessions")
    if expected is not None and int(expected) != len(jobs):
        raise ValueError(f"expected_sessions={expected} but schedule contains {len(jobs)} jobs")
    random.Random(int(config.get("schedule_seed", 0))).shuffle(jobs)
    return jobs


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json_atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False,
    ) as handle:
        json.dump(value, handle, indent=2)
        handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def append_wave_event(path: Path, event: str, **fields) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": utc_now(), "event": event, **fields}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def wave_counts(jobs: list[dict]) -> dict:
    counts = {}
    for job in jobs:
        state = job.get("state", "pending")
        counts[state] = counts.get(state, 0) + 1
    return dict(sorted(counts.items()))


def cli_result_path(manifest_path: Path, model: str, effort: str) -> Path:
    base = manifest_path.name.removesuffix(".manifest.json")
    model_slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", model)
    return manifest_path.parent / f"{base}.cli.{model_slug}.{effort}.result.json"


def rescore_result_file(path: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("runner") != "codex-cli" or result.get("task_type") == "code":
        return result
    manifest = load_manifest(Path(result["manifest"]))
    response = Path(result["response"]).read_text(encoding="utf-8")
    score = score_response(manifest, response)
    if len(result.get("rows", [])) != len(score["needles"]):
        raise ValueError(f"row count does not match rescored items in {path}")
    for row, needle in zip(result["rows"], score["needles"]):
        row["score"] = int(needle["retrieved"])
        row["substantive_score"] = int(needle.get("substantive", needle["retrieved"]))
    result["score"] = score
    result["rescored_at"] = utc_now()
    write_json_atomic(path, result)
    return result


def command_rescore(args: argparse.Namespace) -> int:
    files = result_files(args.inputs)
    rescored = 0
    for path in files:
        result = json.loads(path.read_text(encoding="utf-8"))
        if result.get("runner") == "codex-cli" and result.get("task_type") != "code":
            rescore_result_file(path)
            rescored += 1
    print(f"rescored={rescored} result_files={len(files)}")
    return 0


def classify_wave_result(path: Path) -> tuple[str, dict]:
    result = json.loads(path.read_text(encoding="utf-8"))
    score = result.get("score", {})
    details = {
        "actual_input_tokens": result.get("actual_input_tokens"),
        "model_context_window": result.get("model_context_window"),
        "compaction_events": result.get("compaction_events"),
        "strict_hits": score.get("hits"),
        "substantive_hits": score.get("substantive_hits", score.get("hits")),
        "total": score.get("total"),
    }
    if result.get("error") or not result.get("pure_context_run"):
        return "error", details
    if details["substantive_hits"] == details["total"]:
        return "passed", details
    return "miss", details


def command_run_wave(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    jobs = build_wave_jobs(config)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    status_path = output / "wave-status.json"
    events_path = output / "wave-events.jsonl"
    expected_ids = [job["job_id"] for job in jobs]
    if status_path.exists():
        status = json.loads(status_path.read_text(encoding="utf-8"))
        if [job["job_id"] for job in status.get("jobs", [])] != expected_ids:
            raise ValueError("existing wave status does not match the configured schedule")
        refreshed = 0
        for job in status["jobs"]:
            if not job.get("result"):
                continue
            saved_result = output / job["result"]
            if not saved_result.exists():
                raise ValueError(f"wave status references missing result {job['result']}")
            state, details = classify_wave_result(saved_result)
            if job.get("state") != state or any(job.get(key) != value for key, value in details.items()):
                job.update({"state": state, **details})
                refreshed += 1
        status["counts"] = wave_counts(status["jobs"])
        status["updated_at"] = utc_now()
        write_json_atomic(status_path, status)
        append_wave_event(events_path, "wave-resumed", counts=wave_counts(status["jobs"]))
        if refreshed:
            append_wave_event(events_path, "wave-results-refreshed", refreshed=refreshed)
    else:
        status = {
            "format": "long-context-wave-status.v1",
            "name": config.get("name", config_path.stem),
            "config": str(config_path),
            "state": "planned" if args.dry_run else "running",
            "created_at": utc_now(),
            "updated_at": utc_now(),
            "jobs": [{**job, "state": "pending"} for job in jobs],
        }
        status["counts"] = wave_counts(status["jobs"])
        write_json_atomic(status_path, status)
        append_wave_event(
            events_path, "wave-planned", total_jobs=len(jobs),
            schedule_seed=int(config.get("schedule_seed", 0)), dry_run=bool(args.dry_run),
        )
    if args.dry_run:
        status["state"] = "planned"
        status["updated_at"] = utc_now()
        status["counts"] = wave_counts(status["jobs"])
        write_json_atomic(status_path, status)
        print(f"wave planned: {len(status['jobs'])} jobs; status={status_path}")
        return 0

    model = args.model or config.get("model", "gpt-5.6-sol")
    effort = args.effort or config.get("reasoning_effort", "low")
    timeout = args.timeout or int(config.get("timeout", 300))
    chunk_chars = args.chunk_chars or int(config.get("chunk_chars", 500_000))
    compact_limit = args.compact_limit or int(config.get("compact_limit", 990_000))
    depths = [float(value) for value in config.get("depths", [0.05, 0.25, 0.5, 0.75, 0.95])]
    chars_per_token = float(config.get("chars_per_token", 4.72))
    status["state"] = "running"
    status["updated_at"] = utc_now()
    write_json_atomic(status_path, status)
    try:
        for index, job in enumerate(status["jobs"], 1):
            if job.get("state") != "pending":
                continue
            base = (
                f"{job['task']}-{job['target_tokens']}-s{job['seed']}"
                f"-r{job['repetition']}"
            )
            artifact = output / f"{base}.txt"
            manifest = generate_challenge_files(
                artifact, job["task"], job["artifact_tokens"], depths, job["seed"],
                chars_per_token, f"{job['task']} paired replication archive",
            )
            manifest_path, _ = companion_paths(artifact)
            manifest["evaluation_context_target_tokens"] = job["target_tokens"]
            manifest["artifact_target_tokens"] = job["artifact_tokens"]
            write_json_atomic(manifest_path, manifest)
            result_path = cli_result_path(manifest_path, model, effort)
            append_wave_event(
                events_path, "job-dispatched", job_id=job["job_id"],
                position=index, total_jobs=len(status["jobs"]), task=job["task"],
                target_tokens=job["target_tokens"], artifact_tokens=job["artifact_tokens"], seed=job["seed"],
                repetition=job["repetition"], existing_result=result_path.exists(),
            )
            if not result_path.exists():
                command_run_cli(argparse.Namespace(
                    manifest=str(manifest_path), model=model, effort=effort,
                    codex=args.codex, timeout=timeout, chunk_chars=chunk_chars,
                    compact_limit=compact_limit, ignore_user_config=False,
                    context_window=None,
                ))
            if not result_path.exists():
                raise RuntimeError(f"Codex run did not create {result_path.name}")
            state, details = classify_wave_result(result_path)
            job.update({
                "state": state, "result": result_path.name,
                "completed_at": utc_now(), **details,
            })
            status["counts"] = wave_counts(status["jobs"])
            status["updated_at"] = utc_now()
            write_json_atomic(status_path, status)
            append_wave_event(
                events_path, "job-finished", job_id=job["job_id"], state=state,
                actual_input_tokens=details["actual_input_tokens"],
                compaction_events=details["compaction_events"],
                strict_hits=details["strict_hits"],
                substantive_hits=details["substantive_hits"], total=details["total"],
            )
    except KeyboardInterrupt:
        status["state"] = "interrupted"
        status["updated_at"] = utc_now()
        status["counts"] = wave_counts(status["jobs"])
        write_json_atomic(status_path, status)
        append_wave_event(events_path, "wave-interrupted", counts=status["counts"])
        return 130
    status["state"] = "completed"
    status["updated_at"] = utc_now()
    status["counts"] = wave_counts(status["jobs"])
    write_json_atomic(status_path, status)
    append_wave_event(events_path, "wave-completed", counts=status["counts"])
    print(f"wave completed: {status['counts']}; status={status_path}")
    return 0 if not status["counts"].get("error") else 2


def command_visualize(args: argparse.Namespace) -> int:
    metric = getattr(args, "metric", "substantive")
    score_field = "substantive_score" if metric == "substantive" else "score"
    metric_label = "Substantive task accuracy" if metric == "substantive" else "Strict protocol accuracy"
    rows = []
    for path in result_files(args.inputs):
        result = json.loads(path.read_text(encoding="utf-8"))
        if result.get("runner") != "codex-cli":
            continue
        for row in result.get("rows", []):
            row.setdefault("reasoning_effort", result.get("reasoning_effort", "unknown"))
            row.setdefault("task_type", result.get("task_type", "literal"))
            rows.append(row)
    if not rows:
        raise ValueError("no v1 result rows found")

    models = sorted({
        (row["model_id"], row["reasoning_effort"], row["task_type"]) for row in rows
    })
    sections = []
    for model, effort, task_type in models:
        model_rows = [
            row for row in rows
            if row["model_id"] == model
            and row["reasoning_effort"] == effort
            and row["task_type"] == task_type
        ]
        lengths = sorted({int(row["context_length"]) for row in model_rows})
        depths = sorted({float(row["target_depth_percent"]) for row in model_rows})
        cells = {}
        for row in model_rows:
            key = (int(row["context_length"]), float(row["target_depth_percent"]))
            cells.setdefault(key, []).append(row)
        header = "".join(f"<th scope=col>{length:,}</th>" for length in lengths)
        body = []
        for depth in depths:
            values = []
            for length in lengths:
                samples = cells.get((length, depth), [])
                valid = [sample for sample in samples if sample.get("valid", False)]
                if valid:
                    hits = sum(sample.get(score_field, sample["score"]) for sample in valid)
                    value = hits / len(valid)
                    low, high = wilson_interval(hits, len(valid))
                    actuals = [sample.get("actual_input_tokens") for sample in valid if sample.get("actual_input_tokens")]
                    detail = (
                        f"{hits}/{len(valid)} passed ({value:.0%}); "
                        f"95% CI {low:.0%}-{high:.0%}; "
                        f"actual input {min(actuals):,}-{max(actuals):,} tokens" if actuals
                        else f"{hits}/{len(valid)} passed ({value:.0%}); 95% CI {low:.0%}-{high:.0%}"
                    )
                    values.append(
                        f'<td style="background:{heat_color(value)}" title="{html.escape(detail)}">'
                        f'<span class=rate>{value:.0%}</span><small>{hits}/{len(valid)}</small></td>'
                    )
                elif samples:
                    statuses = ", ".join(sorted({str(sample.get("status", "invalid")) for sample in samples}))
                    values.append(
                        f'<td class="invalid" title="{len(samples)} invalid run(s): {html.escape(statuses)}">ERR</td>'
                    )
                else:
                    values.append('<td class="missing" title="No valid uncompacted run">—</td>')
            body.append(f"<tr><th scope=row>{depth:g}%</th>{''.join(values)}</tr>")
        task_label = {
            "chain": "Five-hop chain",
            "code": "Code repair",
            "ledger": "Ordered state ledger",
            "revision": "Revision tracking",
            "semantic": "Semantic retrieval",
        }.get(task_type, task_type.replace("-", " ").title())
        section_id = re.sub(r"[^a-z0-9]+", "-", f"{model}-{effort}-{task_type}".lower()).strip("-")
        sections.append(
            f"<section><h2 id={section_id}>{html.escape(task_label)}"
            f"<small>{html.escape(model)} · {html.escape(effort)} effort</small></h2>"
            f"<div class=scroll><table aria-labelledby={section_id}>"
            f"<caption class=sr-only>{html.escape(task_label)} {metric_label.lower()} by context length and depth</caption>"
            f"<thead><tr><th scope=col>Depth</th>{header}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table></div></section>"
        )

    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "<!doctype html><html lang=en><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width'><title>Codex long-context evaluation</title><style>"
        ":root{font:13px/1.35 ui-sans-serif,system-ui,sans-serif;background:#101416;color:#edf4f1;color-scheme:dark}"
        "*{box-sizing:border-box}body{max-width:1180px;margin:0 auto;padding:16px}"
        "header{margin-bottom:10px}h1{font-size:24px;line-height:1.1;letter-spacing:-.02em;margin:0 0 4px}"
        "p{font-size:12px;line-height:1.4;color:#aebbb6;margin:0}main{display:grid;gap:12px;min-width:0}"
        "section,.scroll{min-width:0}section{margin:0}h2{display:flex;align-items:baseline;gap:8px;font-size:14px;line-height:1.2;margin:0 0 4px}"
        "h2 small{font-size:11px;font-weight:500;color:#aebbb6}.scroll{overflow:auto}"
        "table{width:100%;min-width:720px;table-layout:fixed;border-collapse:separate;border-spacing:2px;font-variant-numeric:tabular-nums}"
        "th,td{padding:6px 5px;text-align:center;border-radius:4px;font-size:12px;line-height:1.1}"
        "th{background:#20282b}thead th{font-size:11px}tbody th{width:68px}td{color:#101416;font-weight:700}"
        "td small{display:block;font-size:9px;font-weight:600;opacity:.72;margin-top:1px}"
        ".missing{background:#394246;color:#aebbb6}.invalid{background:#f0496e;color:#101416}"
        "footer{margin-top:10px}a{color:#76dfbe}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}"
        "@media(max-width:760px){body{padding:12px}h1{font-size:20px}main{gap:16px}h2{align-items:flex-start;flex-direction:column;gap:1px}th,td{padding:6px 4px}}"
        "</style><body><header><h1>Codex long-context evaluation</h1>"
        f"<p>{metric_label} by requested context length and needle depth. All cells represent valid, "
        "uncompacted, tool-policy-compliant runs. Hover for actual input-token counts.</p></header><main>"
        + "".join(sections)
        + "</main><footer><p>Visualization structure inspired by Greg Kamradt’s "
          "<a href='https://github.com/gkamradt/needle-in-a-haystack'>Needle In A Haystack</a>.</p></footer></body></html>",
        encoding="utf-8",
    )
    print(f"visualization={output}")
    return 0


def command_self_test(_: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory(prefix="needle-haystack-self-test-") as directory:
        artifact = Path(directory) / "test.txt"
        manifest = generate_files(artifact, 5_000, [0.05, 0.5, 0.95], 7, 4.0, "test archive")
        assert "".join(split_context(artifact.read_text(encoding="utf-8"), 5_000)) == artifact.read_text(encoding="utf-8")
        for needle in manifest["needles"]:
            assert needle["key"] in artifact.read_text(encoding="utf-8")
            assert abs(needle["actual_char_depth"] - needle["target_depth"]) < 0.08
        response = json.dumps({"answers": [
            {"key": n["key"], "answer": n["answer"], "record_id": n["record_id"]}
            for n in manifest["needles"]
        ]})
        score = score_response(manifest, response)
        assert score["hits"] == score["total"] == 3
        result = Path(directory) / "test.result.json"
        result.write_text(json.dumps({"runner": "codex-cli", "rows": [{
            "model_id": "codex-cli:fake", "context_length": 5_000, "target_depth_percent": 50,
            "actual_input_tokens": 5_100, "score": 1, "valid": True,
        }]}), encoding="utf-8")
        chart = Path(directory) / "chart.html"
        command_visualize(argparse.Namespace(inputs=[str(result)], output=str(chart)))
        chart_text = chart.read_text(encoding="utf-8")
        assert "fake" in chart_text
        assert "<html lang=en>" in chart_text
        assert "<caption class=sr-only>" in chart_text
        assert "section,.scroll{min-width:0}" in chart_text
        events = parse_cli_events(
            '{"type":"thread.started","thread_id":"test-thread"}\n'
            '{"type":"item.completed","item":{"type":"command_execution"}}\n'
            '{"type":"turn.completed","usage":{"input_tokens":123}}\n'
        )
        assert events == {
            "thread_id": "test-thread", "usage": {"input_tokens": 123},
            "tool_events": 1, "compaction_events": 0, "errors": [],
        }
    print("self-test: PASS")
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Generate, run, and score pure long-context retrieval tests.",
        epilog=(
            "Token counts are estimates based on characters/token. The run command records "
            "actual input usage reported by Codex, which can be used to calibrate the next run."
        ),
    )
    commands = root.add_subparsers(dest="command", required=True)

    generate = commands.add_parser("generate", help="create artifact, manifest, and ready-to-run prompt")
    generate.add_argument(
        "--task", choices=("literal", "semantic", "chain", "revision", "code", "ledger"), default="literal"
    )
    generate.add_argument("--tokens", type=int, required=True, help="target estimated artifact tokens")
    generate.add_argument("--output", required=True, help="artifact path, usually ending in .txt")
    generate.add_argument("--depths", type=parse_depths, default=parse_depths("5%,25%,50%,75%,95%"))
    generate.add_argument("--seed", type=int, default=20260816)
    generate.add_argument("--chars-per-token", type=float, default=4.0)
    generate.add_argument("--topic", default="regional field research archive")
    generate.set_defaults(handler=command_generate)

    inspect = commands.add_parser("inspect", help="show needle keys and positions from a manifest")
    inspect.add_argument("manifest")
    inspect.add_argument("--reveal", action="store_true", help="also print expected answers")
    inspect.set_defaults(handler=command_inspect)

    search = commands.add_parser("search", help="plain-text search with surrounding lines")
    search.add_argument("artifact")
    search.add_argument("query")
    search.add_argument("--context", type=int, default=1)
    search.set_defaults(handler=command_search)

    score = commands.add_parser("score", help="score a saved model response; use - for stdin")
    score.add_argument("manifest")
    score.add_argument("response")
    score.set_defaults(handler=command_score)

    run_cli = commands.add_parser("run-cli", help="load context through genuine persisted Codex CLI turns")
    run_cli.add_argument("manifest")
    run_cli.add_argument("--model", default="gpt-5.6-sol")
    run_cli.add_argument("--effort", choices=("low", "medium", "high", "xhigh", "max"), default="low")
    run_cli.add_argument("--codex", default="codex")
    run_cli.add_argument("--timeout", type=int, default=300)
    run_cli.add_argument("--chunk-chars", type=int, default=500_000)
    run_cli.add_argument("--compact-limit", type=int, default=990_000)
    run_cli.add_argument("--ignore-user-config", action="store_true")
    run_cli.add_argument("--context-window", type=int)
    run_cli.set_defaults(handler=command_run_cli)

    run_wave = commands.add_parser(
        "run-wave", help="run or resume a deterministically shuffled Codex CLI evaluation wave"
    )
    run_wave.add_argument("config", help="wave JSON configuration")
    run_wave.add_argument("--output", required=True, help="directory for artifacts, results, and status")
    run_wave.add_argument("--dry-run", action="store_true", help="write the schedule without running Codex")
    run_wave.add_argument("--model")
    run_wave.add_argument("--effort", choices=("low", "medium", "high", "xhigh", "max"))
    run_wave.add_argument("--codex", default="codex")
    run_wave.add_argument("--timeout", type=int)
    run_wave.add_argument("--chunk-chars", type=int)
    run_wave.add_argument("--compact-limit", type=int)
    run_wave.set_defaults(handler=command_run_wave)

    rescore = commands.add_parser(
        "rescore", help="recompute strict and substantive scores for saved Codex CLI results"
    )
    rescore.add_argument("inputs", nargs="+", help="result JSON files or directories")
    rescore.set_defaults(handler=command_rescore)

    visualize = commands.add_parser("visualize", help="build an HTML length-by-depth heatmap from results")
    visualize.add_argument("inputs", nargs="+", help="result JSON files or directories")
    visualize.add_argument("--output", required=True, help="HTML output path")
    visualize.add_argument("--metric", choices=("substantive", "strict"), default="substantive")
    visualize.set_defaults(handler=command_visualize)

    reasoning_report = commands.add_parser(
        "reasoning-report", help="summarize reasoning accuracy and final-turn latency"
    )
    reasoning_report.add_argument("inputs", nargs="+", help="result JSON files or directories")
    reasoning_report.add_argument("--output", required=True, help="HTML report path")
    reasoning_report.add_argument("--summary", help="optional machine-readable JSON summary path")
    reasoning_report.set_defaults(handler=command_reasoning_report)

    self_test = commands.add_parser("self-test", help="run local generation/scoring checks without a model")
    self_test.set_defaults(handler=command_self_test)
    return root


def main() -> int:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        args = parser().parse_args()
        return args.handler(args)
    except (OSError, ValueError, RuntimeError, TimeoutError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
