# Product review

A change is complete when the user can achieve its stated outcome through the
application, using the capabilities of the connected equipment. Review examines
that outcome, its effects on other workflows, and recovery from foreseeable
failures. Unit tests and screenshots provide evidence for different parts of
this assessment; neither replaces the whole assessment.

## Product commitments

| Commitment                                    | Review evidence                                                                                                                                                                                                  |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Controls reflect actual device capabilities   | Compare the selected device's modes, bounds, steps, and unavailable capabilities with the rendered controls and accepted payload. `VideoDeviceSelect.vue` is the camera interaction reference.                   |
| Existing interaction decisions are understood | Find the comparable implemented task. Retain quick adjustment plus precise input when useful; offer discrete choices for discrete modes. Explain any meaningful difference.                                      |
| Setup exposes the complete dependency chain   | Start with prerequisites disabled. The user can see what is missing and reach the required controls without a sequence of failed saves.                                                                          |
| Success describes an achieved state           | Trace save through validation, persistence, application, and authoritative state publication. Check rollback and reconnect behavior.                                                                             |
| Partial updates preserve unrelated state      | Exercise the serialized HTTP response and WebSocket message, then observe client consumers. Check missing fields, nulls, empty arrays, and defaults.                                                             |
| Instructions help perform a task              | Identify the action, location, expected result, next step, and recovery. Let the program track progress and choose computable next steps. Avoid exposing backend lifecycle or schema types as routine user work. |
| Errors preserve progress                      | Locate the error by the action or field. Keep user edits, show all known prerequisites, and provide an actionable recovery.                                                                                      |
| Convenience survives real use                 | Inspect keyboard interaction, touch targets, narrow layouts, long names, dynamic numbers, and changes between devices.                                                                                           |

## Review commands

Start a task before changing files. Choose a unique session name; session bases
are immutable. Existing user edits are listed in the packet and must be preserved.

```sh
python3 scripts/review/product_review.py begin --session camera-work --base HEAD
python3 scripts/review/product_review.py packet --session camera-work
```

Review packets live under the worktree's Git metadata directory. They include
tracked modifications, staged changes, untracked nonignored files, and commits
since the selected base. The source fingerprint also accounts for deletions,
symlinks, executable bits, and index contents. Separate staged and unstaged
diffs expose partially staged implementations even when the final working tree
looks unchanged. Generated files excluded by Git are not reviewed;
material generated artifacts must be listed separately as evidence.

Use `.agents/skills/product-review/SKILL.md` for an independent reviewer. Record
its JSON verdict and verify the current tree:

```sh
python3 scripts/review/product_review.py record /tmp/review.json --session camera-work
python3 scripts/review/product_review.py check --session camera-work
```

Any source change invalidates an earlier passing report. `changes_required` and
`incomplete` both fail `check`. The tool checks evidence structure and scope;
it cannot prove that observations are truthful or that reviewers are independent.
The reviewing agent must identify itself and supply inspectable evidence.

Run the automation regression suite with `make review-tools-check`. The usual
`make check` also includes these tests. Functional acceptance tests belong with
the implementation and run in the existing frontend/backend CI suites.

## Automatic review

`.codex/hooks.json` registers SessionStart and Stop command hooks for local Codex
clients supporting project hooks. SessionStart preserves the task base across
compaction. Stop requests an independent review if the source changed without a
passing report. It can continue the turn once; a repeated stop surfaces the
unresolved review instead of recursively spawning reviews. An interrupted or
unavailable review is not a pass. Missing SessionStart scope is reported as an
unverified task rather than silently choosing a potentially wrong base.

New or changed local hooks must be trusted by the host before they execute.
Check the host's hook list and run a disposable session with a deliberate source
edit: the stop must request review and a later edit must invalidate its report.
Command protocol tests do not establish that a particular desktop or cloud host
loads project hooks. Cloud-orchestrated environments may require managed MCP
hooks instead. Use the explicit review commands and repository instructions when
the host does not load these hooks. See the [Codex hook documentation](https://learn.chatgpt.com/docs/hooks).

The hook is a completion check, not a Git server enforcement policy. It does not
install commit hooks, change branch protection, obtain API credentials, or invoke
an external model service. CI verifies deterministic regressions; an independent
semantic review requires an available reviewing agent.

## Reviewer evaluation

Evaluate on both defective and corrected implementations. Give the reviewer the
original feature request and raw code, without the expected finding. Use a fresh
context for each case. Keep expected findings out of the reviewer's prompt.

Historical acceptance cases include partial robot configuration updates,
camera-mode selection, guided calibration progression, and settings application
without restarting services. Retain the reviewer's findings, evidence, missed
issues, and false positives. Historical cases are a minimum calibration set;
include new scenarios to avoid a reviewer that only recognizes known examples.

Hardware claims require hardware evidence. Fixture-driven browser checks can
verify mode selection and recovery, and server tests can verify accepted payloads
and capture lifecycles. They cannot establish image quality, physical exposure,
servo movement, or electrical behavior.
