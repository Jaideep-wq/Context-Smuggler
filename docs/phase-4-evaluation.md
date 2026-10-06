# Phase 4 retrieval and citation evaluation

**Evaluation date:** 2026-08-29  
**Dataset:** checked-in fictional `apollo_launch_review` workspace  
**Live Google validation:** Owner accepted the current live flow on 2026-10-06; limitations below remain explicit.

## Result

The code-level Phase 4 quality gate passes. The evaluation is executable in
`tests/evaluation/test_phase4_quality.py` and requires no live credentials.

| Check | Result |
|---|---:|
| Required evidence retrieved | 5 of 5 (100%) |
| Generated citations resolving to retrieved evidence | 6 of 6 (100%) |
| Validated factual claims containing evidence IDs | 100% |
| Normalized source coverage | Calendar, Gmail, Drive |
| Missing sources in the complete synthetic run | 0 |
| Candidate records | 7 |
| Retained records | 6 |
| Obsolete exact/superseded records removed | 1 |
| Unrelated adversarial records removed | Not part of the default source set |
| Prompt-like source records flagged | Covered by dedicated security tests |
| Maximum persisted excerpt | At most 1,200 characters |
| Maximum persisted title | At most 300 characters |

## Golden evidence expectations

The retained packet includes:

- the previous Calendar review;
- the Gmail phased-rollout decision;
- the Gmail support-budget question;
- the current Drive launch brief;
- the relevant Google Meet transcript stored in Drive.

The packet excludes the superseded Drive v2 brief. Exact duplicate excerpts across sources are
collapsed after scoring, so the more relevant and recent permitted record remains. Dedicated
security fixtures continue to verify that prompt-like source content is isolated, flagged, and
downranked without making Slack part of the default MVP source set.

## Security and privacy checks

- Provider content stays inside the untrusted-evidence prompt boundary.
- Instruction-like source text is flagged deterministically and penalized in ranking.
- Unrelated evidence must match an event term, attendee identity, or explicit direct-evidence
  relationship before it can enter the model packet.
- Model-provided evidence IDs must belong to the exact retrieval attempt.
- Citation URLs are resolved by the server and restricted to approved HTTPS provider hosts.
- Unsupported optional claims are removed; unsupported required claims fail validation.
- Raw provider event IDs and exception messages are excluded from audit records. Audit events use
  owner-bound opaque references, error class names, statuses, and counts only.
- Source bodies are not stored; normalized evidence records retain only bounded excerpts and
  required citation metadata.

## Automated coverage

Phase 4 is covered by:

- Gmail and Drive provider-contract tests, including query bounds, pagination, export, attachment,
  transcript, revision, and failure behavior;
- preserved deferred-phase Slack tests, which do not enable Slack in the MVP registry or UI;
- connector-registry isolation tests preventing multiple collaboration providers in the future;
- cross-source relevance, deduplication, recency, and adversarial-ranking tests;
- citation membership, allowed-link, claim-grounding, negation, and disclosure validation tests;
- partial-source, owner-isolation, browser-header, HTML-escaping, and privacy-safe audit tests;
- complete synthetic and live-adapter integration tests using only fictional provider responses.

## Completion and follow-ups (2026-10-06)

The owner accepted the current live testing flow and declared Phase 4 complete. This supersedes
the pending owner-acceptance gate; it does not claim a separately recorded live Apollo retrieval
benchmark or definitive Gemini success for every tested event.

- Latest full local gate: 181 tests passed, 87% total coverage, formatting/lint/type checks passed.
- Restored Application Default Credentials were detected; the live fictional Gemini smoke test
  completed with six validated citations. Its Calendar publication used synthetic adapters,
  not the real Google Calendar write path.
- Prepared briefings are reused on reopening and unchanged Calendar rediscovery; source searches
  run concurrently. No measured live latency distribution is available.
- One live event attempt logged `ShortSummaryValidationError` after Gemini output parsing and
  switched to a Calendar-grounded fallback. The specific validation rule was not recorded.
- The weekly review's matched requests returned successfully with no fallback warning. HTTP
  success alone is not definitive per-briefing model-success evidence.

Milestone 5 must move retrieval/generation off the page-response path, persist prepared results,
preserve validated private content when only the shared summary fails, and add privacy-safe
success/fallback, validation-rule, and stage-duration diagnostics. The bounded repair policy,
claim grounding, disclosure checks, and owner isolation remain mandatory. These follow-ups are
not implemented merely by accepting Phase 4.

Slack, linked/shared Notion retrieval, Microsoft Teams, and other collaboration sources are now a
separate optional post-MVP phase. The preserved Slack prototype is not shown in the MVP UI, is not
part of default retrieval or source coverage, and is not required to complete Milestone 4.
