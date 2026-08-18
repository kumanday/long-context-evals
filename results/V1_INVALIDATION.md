# V1 screening invalidation

The original 84-session screening summary and its `164/168` substantive-accuracy claim are withdrawn from the publication.

The audit found four evaluator defects:

1. Semantic questions at 5% and 95% depth had identical clue signatures but different expected answers. Both matching records were marked authoritative, and the question key did not appear in the archive.
2. Revision strict failures copied the literal `POLICY` placeholder shown by the prompt rather than failing the revision task.
3. Evidence strings containing correct record IDs plus record text, or omitting the redundant `RECORD ` prefix, were incorrectly scored as task failures.
4. Requested artifact sizes were compared as if they were actual active-context sizes, even though conversation and task overhead differed by task.

The corrected v2 harness rejects ambiguous artifacts, pairs scenarios and filler across lengths, separates substantive task accuracy from protocol compliance, calibrates each task to actual active-context targets, records Wilson intervals and sample counts, and preserves operational failures separately.

The prior raw artifacts remain local for auditability and the superseded numbers remain visible in Git history. They must not be used as model-quality evidence.
