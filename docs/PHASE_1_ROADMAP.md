# Context Smuggler — Phase 1 Product and Engineering Roadmap

**Status:** Approved implementation roadmap; Milestones 1–4 complete, Milestone 5 not started
**Plan date:** 2026-08-15 (Asia/Calcutta)  
**Hackathon:** [All Things Agentic Hackathon](https://allthingsagentichackathon.devpost.com/)  
**Recommended track:** **The Taskmaster**  
**Submission deadline:** **2026-08-31 17:00 PT / 2026-09-01 05:30 IST**

## How to read this plan

- **Verified fact** means a current official Devpost, Google, or Google Cloud source states it.
- **Recommendation** means the default architecture or product choice this roadmap proposes.
- **Assumption** means a planning input that is not yet confirmed. Assumptions are chosen so implementation can start without unnecessary questions.
- The [official rules](https://allthingsagentichackathon.devpost.com/rules) override the overview, FAQ, resources, and this plan if they conflict.

## Executive recommendation

Build a Python modular monolith on Cloud Run: FastAPI serves a small private web UI and internal worker endpoints; Cloud Scheduler runs a five-minute reconciliation tick; Cloud Tasks dispatches idempotent per-event work; Firestore stores job state, minimized evidence metadata, citations, and briefing versions; Secret Manager protects application secrets; a single Google ADK agent using Gemini 3.5 Flash on Vertex AI makes bounded semantic retrieval and synthesis decisions. Deterministic application code owns eligibility, scheduling, state transitions, retries, authorization, deduplication, claim validation, and publishing.

The hackathon MVP remains meeting-first, but meaningful timed events do not require attendees to enter retrieval. Deterministic classification follows a fixed order: system, all-day, and `#nobrief` entries skip; cancelled and declined entries receive owner-private status-aware briefings; strong routine signals skip; strong meeting/work signals brief; and ambiguous events brief conservatively before connected-source retrieval. Attendee count is only a secondary signal. `No context found` is a post-retrieval outcome only when every enabled source completed successfully and returned no useful evidence; disconnected or failed sources produce partial coverage instead. Complex personal planning and specialized schemas remain stretch work.

The MVP surfaces a briefing by updating a clearly delimited, app-managed block in the original Google Calendar event description. That block contains a short summary and an authenticated link to the detailed briefing page. The detailed page is stored as structured Firestore data and rendered by FastAPI after an ownership check. Because event descriptions or calendars can be shared, the short Calendar summary must always be disclosure-safe; only the linked detailed page remains private. The publisher updates only event copies the authenticated user can edit, preserves all description text outside its block, and never changes attendees, time, conferencing, reminders, or other event fields. [Google Calendar shared event properties](https://developers.google.com/workspace/calendar/api/concepts/inviting-attendees-to-events)

The smallest impressive slice is also the first demoable product: a synthetic product review appears in the next 45 minutes; deterministic code recognizes an eligible meeting; Calendar/email/file context is retrieved from synthetic adapters; ADK + Gemini produces a structured cited briefing; deterministic validation rejects unsupported claims; the private page and one managed summary block are published; repeated runs create no duplicate; and changing a source produces one refreshed version. This complete flow is delivered in Milestone 2, before live Google integrations.

---

# 1. Hackathon requirement matrix

## 1.1 Mandatory requirements and fit

| Requirement | Status and official basis | Context Smuggler response | Proof to capture | Risk |
|---|---|---|---|---|
| New project built during the submission period | **Verified.** Rules require work to be newly created during 2026-08-03–2026-08-31; standard frameworks, libraries, templates, and AI coding assistants are allowed, but other pre-existing work must be disclosed. | This workspace was empty at Phase 1 inspection. Preserve dated history and disclose any later imported asset or template. | Git history, README disclosure. | Low if no pre-existing code is imported silently. |
| Build and deploy an autonomous agent beyond a normal chat loop | **Verified.** The overview and rules require an autonomous agent that can run asynchronously and complete a workflow. | Calendar-driven discovery, retrieval, synthesis, validation, private detailed-page publication, and shared summary publication occur without a prompt. Manual refresh is secondary. | Unedited run showing scheduler → task → briefing → Calendar update. | Low if the autonomous path is real; high if demo falls back to a button-only flow. |
| Choose exactly one category | **Verified.** Rules/FAQ name Taskmaster, Collaborative Partner, and Fortified Enterprise Fleet; the FAQ says select one. | Select **Taskmaster**. The product watches for an event and completes an event-driven, multi-app workflow. | Devpost category and README track section. | Low. |
| Gemini 3.5 or newer via Gemini API or Vertex AI | **Verified.** Rules make this mandatory. | Use stable `gemini-3.5-flash` through Vertex AI, configurable by environment but pinned for the submission. It is GA and available in `global`; Google lists retirement no earlier than 2027-05-19. [Model reference](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash) | Model ID in code/config, Vertex AI logs, video. | Medium: validate quota and endpoint in Milestone 2. |
| At least one approved Google agent framework | **Verified.** Rules list Google ADK, GenAI SDK, Antigravity SDK, or Genkit. | Use **Google ADK for Python**, one bounded agent with read-only tools and callbacks. Do not add a fleet merely for optics. | Dependency lock, agent definition, tool trace. | Low. |
| At least one Google Cloud infrastructure service | **Verified.** Examples include Cloud Run, Firestore, Pub/Sub, Cloud SQL, and GKE. | Use Cloud Run, Firestore, Cloud Tasks, Cloud Scheduler, Secret Manager, and Vertex AI. | Architecture diagram and Cloud Console proof. | Low. |
| Built and deployed on Google Cloud | **Verified.** App need not remain live at submission/judging, but clear proof of deployment is mandatory. | Deploy web/worker container to Cloud Run and use managed GCP services. | `.run.app` URL, Cloud Run revision, task/log trace, Vertex AI call in demo. | Medium until deployment is completed early enough to debug IAM. |
| Working functionality consistent with video/write-up | **Verified.** Rules require the project to install/run consistently and match submitted claims. | Demo only implemented behaviors; label mock mode and synthetic data explicitly. | Reproducible acceptance run and tagged release. | Medium. |
| Authorized third-party APIs/data | **Verified.** Rules require authorization and license compliance. | Context Smuggler uses its own synthetic Google Workspace test data and user-granted OAuth. Notion is not core. | README data provenance and test-account statement. | Medium because Gmail/Drive scopes are restricted. |
| English support | **Verified.** App and submission must support English; video must be English or subtitled. | MVP UI, briefing, README, and video in English. | Submission artifacts. | Low. |
| Originality/IP/privacy compliance | **Verified.** Submission must be owned by entrant and not violate IP, privacy, publicity, or other rights. | Synthetic people, companies, messages, files, and logos only in public artifacts. | Seed-data license/provenance; video review. | Low with disciplined review. |

## 1.2 Submission artifacts

| Artifact | Official requirement | Planned deliverable |
|---|---|---|
| Category | Required | Taskmaster. |
| Hosted project URL | If available; highly encouraged | Authenticated Cloud Run app plus a clearly labeled synthetic demo route or supplied test path. |
| Text description | Features/functionality, technologies, other data sources, findings/learnings | A concise Devpost narrative derived from the final README. |
| Repository URL | Public or private GitHub/GitLab/Bitbucket | Prefer public. If private, grant `testing@devpost.com` and `cloudhackathons@google.com`. |
| Spin-up instructions | Step-by-step local or cloud setup in `README.md` | `uv sync`, mock-mode run, tests, and deployment instructions; no secrets. |
| Architecture diagram | Clear frontend/backend/database/model relationships | Mermaid source plus exported PNG/SVG in the repository and video. |
| Demo video | Public YouTube/Vimeo, English or subtitled, no longer than four minutes; only first four minutes may be evaluated | 3:40–3:55 unedited core run with Google Cloud proof. |
| Cloud deployment proof | Must appear in video | Cloud Run URL/revision and logs, Cloud Tasks execution, Firestore state, and Vertex AI usage—using synthetic identifiers only. |
| Testing access | Working project if available; private app must include usable instructions/credentials | Do not share a personal Google account. Provide a synthetic demo path and document how judges can run mock mode. |

The rules prohibit post-deadline changes to the submitted materials except narrow organizer-permitted corrections. Tag the final commit, freeze the submitted branch/video/URLs, and use a fork or separate branch for later work.

## 1.3 Judging criteria

| Criterion | Weight | What judges ask | Design response |
|---|---:|---|---|
| Innovation & Operational Utility | 40% | Does it remove real friction autonomously? For Taskmaster, does it intercept and complete a background multi-step workflow without intervention? | Trigger from real calendar state, cross-source retrieval, evidence-backed decisions, publication back into the calendar experience, automatic refresh, and observable proof of action. |
| Architectural Discipline & Tech Stack | 30% | Is the system modular, stateful, secure, scoped, and failure tolerant? | Explicit state machine, deterministic policy layer, idempotency, per-user OAuth, minimized persistence, retries, partial completion, and a single justified agent. |
| Demo & Production Readiness | 30% | Does the live video prove execution, architecture, reproducibility, and Cloud deployment? | One traceable event flows through logs/state to a cited page and Calendar artifact; repository reproduces mock mode. |

Stage One is pass/fail for viability and required artifacts. Stage Two applies the weighted criteria. Stage Three adds optional bonus points. The rules state a maximum final score of 6 and a maximum of one prize per submission.

## 1.4 Optional bonus opportunities

| Bonus | Verified value | Recommendation |
|---|---:|---|
| Public build article/podcast/video with required hackathon-purpose statement | Up to +0.2 | Do only after the product and submission are frozen; repurpose architecture notes. |
| Social post on X/LinkedIn/Instagram/Facebook; use `#AllThingsAgenticHackathon` where required | Up to +0.2 | Prepare a concise launch post after the video is final. Note that the FAQ contains a spaced hashtag typo; use the exact unspaced hashtag from the rules. |
| Additional Google AI models such as Gemma, Veo, or Lyria | +0.2 each, up to +0.6 | Defer. Adding a model without product value creates failure surface. Consider only if core acceptance is green by 2026-08-29. |
| Best Architectural Design / Individual-Hobbyist awards | Prize categories, not implementation requirements | The architecture and proof already position the project; do not add enterprise-fleet complexity. |

## 1.5 Dates and deadlines

| Date | Verified event | Action |
|---|---|---|
| 2026-08-03 09:00 PT | Contest/submission period opened | Project must be created in this period. |
| **2026-08-28 12:00 PT / 2026-08-29 00:30 IST** | Hackathon credit request deadline, while supplies last; review may take up to 72 business hours | Request the $150 credit immediately after roadmap approval if not already requested. Provision is not guaranteed. |
| **2026-08-31 17:00 PT / 2026-09-01 05:30 IST** | Submission closes | Internal target: submit by 2026-08-31 20:00 IST, leaving ~9.5 hours. |
| 2026-09-01 09:00 PT–2026-10-01 23:45 PT | Judging period | Freeze submitted assets and keep any promised test surface stable. |
| Around 2026-10-08 10:00 PT | Winners announced | Monitor entrant email; rules impose short winner-response windows. |

## 1.6 Eligibility and compliance risks

- Entrants must be above the age of majority in their jurisdiction (at least 20 in Taiwan), have Internet access as of 2026-08-03, and not be in an excluded/sanctioned jurisdiction. Excluded locations include Italy, Quebec, Crimea, Cuba, Iran, Syria, North Korea, Sudan, Belarus, and Russia. The rules contain the complete eligibility language.
- Employees/household members of contest entities and certain government employees/conflicted persons are ineligible.
- A team has no stated maximum, but all members must be eligible and added on Devpost; a representative submits and receives any prize.
- A startup prize requires submission on behalf of an incorporated organization and a corporate email.
- Gmail and broad Drive read scopes are restricted Google OAuth scopes. A public production launch would require verification and may require an annual third-party security assessment if restricted data is stored/transmitted server-side. For the hackathon, use an external OAuth app in Testing with explicitly listed test users and synthetic data. Testing authorizations expire after seven days, so the demo account must be reauthorized inside the final week. [OAuth token rules](https://developers.google.com/identity/protocols/oauth2)
- No real customer, employer, or confidential meeting data may appear in the public video, repository, logs, screenshots, or hosted synthetic demo.

## 1.7 Official competition sources

- [Overview, requirements, prizes, and judging](https://allthingsagentichackathon.devpost.com/)
- [Official rules](https://allthingsagentichackathon.devpost.com/rules)
- [Official FAQ](https://allthingsagentichackathon.devpost.com/details/faqs)
- [Official resources and track descriptions](https://allthingsagentichackathon.devpost.com/resources)

---

# 2. Product requirements document

## 2.1 Problem statement

Meeting preparation is not primarily a writing problem; it is a discovery and provenance problem. The relevant context already exists across Calendar, Gmail, Drive, attachments, prior instances, and notes, but the user must reconstruct it under time pressure. Generic summaries fail because they are reactive, uncited, detached from the Calendar workflow, and unreliable when sources disagree or are missing.

## 2.1.1 Product model

Google Calendar represents meetings, appointments, deadlines, reminders, travel, focus time, birthdays, and other entries as events. The MVP produces `MEETING_BRIEF` for eligible meeting/work events and conservatively includes ambiguous timed events even when attendees are absent. Strong routine and system signals skip with a visible deterministic reason; the model does not decide eligibility. `PERSONAL_EVENT_BRIEF` is a stretch extension that must reuse the same security, citation, and publishing controls after the meeting MVP passes.

## 2.2 Target user

Primary: an individual knowledge worker who relies on Google Calendar for meetings and has relevant context in Gmail and Drive.

Initial persona: a product lead preparing for a recurring cross-functional review. They need attendee history, decisions, commitments, unanswered questions, and document links without asking a bot.

Secondary later: founders, account managers, recruiters, consultants, and researchers. Team-wide enterprise administration is not an MVP persona.

## 2.3 Value proposition

“Before an important meeting, Context Smuggler places a concise source-backed preview where you already look and keeps the detailed evidence private—so you know the history, decisions, open questions, and next actions without asking a bot.”

## 2.4 Goals

1. Autonomously prepare eligible upcoming meetings without a user command.
2. Recover high-value evidence from the user’s authorized sources.
3. Make every factual claim traceable to a source or visibly mark it as inference/uncertain.
4. Limit Calendar mutation to one labeled summary block in editable event descriptions, preserve all user-authored text, and make the shared nature of that summary explicit.
5. Produce the correct typed briefing before the event despite duplicate triggers and partial source failures.
6. Preserve a deterministic mock mode and synthetic data for development, judging, and regression tests.
7. Prove robust engineering and Google Cloud deployment within the hackathon window.

## 2.5 Explicit non-goals

- Replacing or recreating Google Calendar.
- Briefing every Calendar entry, using the model as an eligibility judge, or building a general-purpose scheduling engine.
- Personal-event deadlines, appointments, reservations, and travel briefings in the core MVP; these are stretch work.
- A chat-first assistant, meeting scheduler, note taker, live transcription bot, or post-meeting action-item system.
- Editing event fields other than the one app-managed description block, or hiding from attendees the fact that shared event descriptions are shared.
- Sending email or messages, creating third-party tasks, or acting on commitments.
- Enterprise domain-wide delegation, admin console, team analytics, cross-user shared memory, or a multi-agent fleet.
- Broad web search or data enrichment outside the user’s connected sources.
- Perfect organizational search, OCR for every binary attachment, or a general-purpose vector platform.
- Public production OAuth verification during the hackathon.
- Slack, Notion retrieval, Microsoft Teams, or any other collaboration connector in the hackathon MVP.
- Microsoft Teams, Google Chat, Jira, and GitHub retrieval in the hackathon MVP.

## 2.6 Core user journey

1. The user signs in through one explicit read-only Google Workspace consent for Calendar, Gmail, and Drive. A later Calendar-write consent remains separate and includes a clear warning that generated summary text may be visible to attendees or anyone who can view the user’s calendar.
2. The service periodically reconciles the next 24 hours of Calendar events.
3. Deterministic policy applies the approved order: system/all-day/`#nobrief` skip; cancelled/declined receive private status briefs; strong routine signals skip; strong meeting/work signals brief; ambiguous events brief conservatively. Attendees are a secondary retrieval/UI signal, not an eligibility requirement.
4. On first discovery of an eligible event within the next 24 hours, the service immediately queues preparation; the worker collects Calendar signals, attendees, previous instances, direct attachments, Gmail threads, and Drive documents including relevant Meet transcript artifacts under strict budgets.
5. The agent chooses bounded follow-up searches and synthesizes the typed meeting briefing from normalized evidence.
6. Deterministic validators check schema, citations, ownership, source IDs, and event freshness.
7. The service publishes a private detailed page and, for active non-declined events only, inserts or replaces one labeled Context Smuggler block when the event copy is editable; publication failure leaves the page available and marks the result `PARTIALLY_COMPLETE`.
8. Context is checked every 30 minutes while the event remains upcoming, on app open when no check ran within five minutes, and once at T−10. Important event edits queue an immediate refresh when detected. Material changes trigger one refresh; unchanged evidence and coverage cause no model call.
9. The user opens the event in Calendar, reads the short disclosure-safe summary, and follows the owner-authenticated link for private citations/details. Saved briefings render immediately while any freshness check runs in the background. If no briefing exists, an immediate preparation-status page shows progress. The page shows classification, source coverage, last successful check, and manual refresh.
10. Cancellation and decline trigger a fresh private status briefing, evidence search for a possible reason, and suppression of Calendar publication. Revocation, permission loss, and errors remain explicit partial or reconnect states.

## 2.7 Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-01 | Authenticate a user and isolate all data by Google `sub`. | Must |
| FR-02 | Connect read-only Calendar, Gmail, and Drive with offline access in one explicit Google Workspace OAuth flow; request Calendar write later. | Must |
| FR-03 | Reconcile upcoming events every five minutes and schedule eligible events idempotently. | Must |
| FR-04 | Extract title, description, attendees, organizer, attachments, links, recurrence, timing, RSVP, visibility, and prior-instance signals. | Must |
| FR-05 | Retrieve Calendar history, Gmail messages/threads, Drive files/content including relevant Meet transcript documents, and direct attachments through the user’s permissions. | Must |
| FR-06 | Normalize, deduplicate, rank, cap, and record evidence provenance. | Must |
| FR-07 | Generate the typed briefing schema with all applicable event sections; attendees may be empty. | Must |
| FR-08 | Require citations for factual claims and validate cited IDs against supplied evidence. | Must |
| FR-09 | Render a private per-event briefing page with direct source links. | Must |
| FR-10 | Insert or replace a short summary and private-page link inside one clearly labeled managed block in the original event description. | Must |
| FR-11 | Preserve all text outside that managed block and never change attendees, time, recurrence, conference data, reminders, title, location, or other fields. | Must |
| FR-12 | Support manual refresh with idempotent job creation and visible state. | Must |
| FR-13 | Detect event/source revisions and refresh only when material fingerprints change. | Must |
| FR-14 | Surface partial coverage, stale state, missing sources, and reauthorization needs. | Must |
| FR-15 | Provide full synthetic/mock adapters, seed scenarios, a fake clock, and a fake model for deterministic tests. | Must |
| FR-16 | Show generation status/history and citation previews without exposing raw source content. | Should |
| FR-17 | Calendar Workspace add-on event card. | Should/stretch |
| FR-18 | Optional Notion publication per user. | Stretch |
| FR-19 | Deterministically classify every discovered item in the approved order; no-attendee and ambiguous events remain candidates, while cancelled and declined events receive private status briefings. | Must |
| FR-20 | Honor `#nobrief` as an unconditional skip override. | Must |
| FR-21 | Queue first preparation immediately on eligible discovery within the 24-hour horizon; check context every 30 minutes, on app open with a five-minute minimum gap, and at T−10. Serve saved briefings or preparation status without waiting for provider/model calls; regenerate only for material changes. | Must |
| FR-22 | Show briefing type, trigger rule, user override, eligibility reason, and skip reason in the private UI. | Must |
| FR-23 | Reserve `No context found` for attempts in which every enabled source succeeded and produced no useful evidence; otherwise show unavailable or partial coverage. | Must |
| FR-24 | Add specialized personal schemas, `#brief`, and personal timing/retrieval rules only as a stretch feature after the meeting MVP passes. | Stretch |
| FR-25 | Treat attendee absence only as secondary UI/retrieval context (`No attendees listed`), never as a personal-event classification. | Must |
| FR-26 | Route Calendar, Gmail, and Drive through provider-neutral boundaries; keep collaboration connectors as a separate optional post-MVP phase. | Must |

## 2.8 Non-functional requirements

- **Privacy:** the full briefing is inaccessible without authentication and ownership validation; the Calendar block is deliberately attendee-visible, contains only disclosure-safe summary text, creates no invitation, and requests no guest update emails with `sendUpdates=none` (without promising that Calendar will hide the change).
- **Security:** least-privilege scopes, encrypted refresh tokens, private worker endpoints, CSRF protection, output escaping, source-text prompt-injection isolation, and redacted logs.
- **Reliability:** safe under at-least-once scheduling/task delivery, retries, process restarts, expired tokens, and partial provider outages.
- **Traceability:** 100% of factual briefing claims have one or more valid evidence IDs; suggestions and inferences are labeled separately.
- **Latency:** first preparation queued on discovery within one five-minute Calendar interval; normal background generation p95 under 180 seconds in the synthetic benchmark. Cached/private-status page server response p95 under one second, excluding network/browser rendering, with no provider/model calls on the response path. All-day/deadline timing remains stretch work.
- **Cost:** target ≤$0.08 model cost per normal briefing at current Gemini 3.5 Flash standard pricing, with ≤25k input tokens and ≤2k output tokens across bounded calls. Current published standard prices are $1.50/M input and $9/M output tokens. [Pricing](https://ai.google.dev/gemini-api/docs/pricing)
- **Maintainability:** adapter interfaces, typed schemas, versioned prompts, pure domain logic, and no provider calls from route handlers.
- **Accessibility:** keyboard-usable, responsive HTML, semantic headings, readable contrast, and explicit states—not color alone.

## 2.9 Definition of success

The product succeeds when an eligible meeting moves autonomously from Calendar discovery through cross-source retrieval to a private cited briefing and one disclosure-safe Calendar block—without processing routine noise or requiring a prompt. Duplicate ticks do not duplicate work or blocks; an event/source change creates exactly one valid version; publication/source failures are visible but still useful; and the complete behavior is demonstrated with synthetic data by Milestone 2 and later proven with live Google test data on Google Cloud.

## 2.10 MVP acceptance criteria

1. One user can complete a single Google Workspace OAuth flow in test mode and connect read-only Calendar, Gmail, and Drive.
2. A newly created eligible event is discovered and deterministically classified within one scheduler interval; skipped entries record a reason without invoking the model.
3. An eligible event starts preparation on discovery, even five hours before its start, and produces a private briefing with all applicable sections; zero attendees is valid and missing evidence is reported explicitly. Opening the app/page never waits for retrieval or synthesis; a saved briefing or preparation status is shown immediately.
4. Every factual claim links to at least one Calendar/Gmail/Drive evidence record that was actually supplied to the model.
5. The original description changes only inside the labeled Context Smuggler block; pre-existing text and every non-description field remain unchanged.
6. Exactly one managed summary block exists per eligible editable event instance, and its link requires the authenticated owner.
7. A duplicate scheduler/task invocation is harmless.
8. An event edit during generation prevents stale publication and queues one replacement job.
9. Gmail or Drive failure yields a usable partial briefing when sufficient other evidence exists.
10. Cancelled or declined events receive a fresh private status briefing, search connected sources for an evidence-backed reason, never invent a reason, and never publish a Calendar description block; an older owned block is removed only under the normal ownership and conflict guards.
11. The mock acceptance test runs without Google credentials or network access.
12. A deployed acceptance run leaves privacy-safe evidence in Cloud Logging/Trace and Firestore.
13. `Gym`, birthdays, holidays, focus time, out-of-office, working-location, all-day, and `#nobrief` fixtures are skipped before retrieval/model use; meaningful no-attendee, declined, and cancelled fixtures proceed to private briefing generation.
14. Calendar publication failure leaves the authenticated private briefing readable with `PARTIALLY_COMPLETE` status.

---

# 3. Scope definition

## 3.1 Must-have MVP

- Server-side Google sign-in/OAuth with test users and one explicit read-only Google Workspace connection.
- Calendar discovery and eligibility policy.
- Deterministic event eligibility or skip policy, including no-attendee eligibility, private cancelled/declined handling, `#nobrief`, and visible reasons.
- Immediate preparation on eligible discovery in the next 24 hours; 30-minute context checks, app-open checks with a five-minute minimum gap, and one T−10 check; background-only refreshes with instant saved-page access.
- Calendar, Gmail, and Drive adapters; Calendar history and direct attachments.
- Evidence normalization, deduplication, deterministic baseline ranking, and bounded Gemini reranking/follow-up search.
- One ADK agent using Gemini 3.5 Flash on Vertex AI.
- Typed meeting briefing schema, citation validator, uncertainty labels, and missing-context behavior.
- Firestore state/job/briefing persistence.
- Cloud Scheduler + Cloud Tasks + private Cloud Run worker flow.
- Authenticated private briefing page and manual refresh.
- Safe original-event description publisher with a labeled, replace-in-place managed block.
- Synthetic fixture workspace, fake clock, and mock model/provider mode.
- Tests, logs, metrics, architecture artifact, setup documentation, and deployed proof.

## 3.2 Should-have

- Calendar push notifications plus incremental sync as a low-latency hint, while retaining scheduled reconciliation as the correctness mechanism.
- Source change preflight using Gmail thread revision signals and Drive `modifiedTime`/version.
- Briefing version comparison (“what changed”).
- Calendar Workspace add-on card for the currently opened event.
- Per-user source/time-window preferences and “skip this series.”
- Lightweight operator page for failed jobs using synthetic IDs only.

## 3.3 Stretch

- `PERSONAL_EVENT_BRIEF` with `#brief`, actionable-signal classification, personal retrieval/schema, and bounded all-day/deadline timing.
- Optional Notion publisher.
- Google Picker–based narrow Drive mode in addition to broad autonomous Drive search.
- Gmail/Drive push watches and watch-renewal jobs.
- Attachment extraction for PDFs and Office files beyond Google-native export.
- Feedback controls that tune ranking, not a conversational assistant.
- Additional Google model integration only if it creates visible user value.

## 3.4 Explicitly deferred

- Multi-agent architecture, Agent Registry/Runtime/Memory Bank, and enterprise fleet governance.
- Domain-wide delegation, Marketplace publication, public OAuth verification, and external customer onboarding.
- Sending messages, changing event fields outside the managed description block, or acting in other shared systems.
- Processing every Calendar entry, broad web search, or a general-purpose personal scheduling/reminder engine.
- Vector database, embeddings pipeline, full-mailbox indexing, and durable copies of source bodies.
- Live meeting assistance, transcript capture, post-meeting tasks, mobile apps, and a calendar dashboard.

## 3.5 Smallest impressive vertical slice

**Slice:** “Synthetic recurring product review, prepared autonomously.”

Synthetic Calendar contains a recurring “Apollo Launch Review” 45 minutes away plus two prior instances. Synthetic Gmail contains a decision thread and an unanswered budget question. Synthetic Drive contains the latest launch brief and an outdated duplicate. A synthetic source edit is available as a second fixture version.

**Exact acceptance test:**

1. Start the app in mock mode with fake time `2026-08-20T09:00:00Z`.
2. Run one reconciliation tick.
3. Assert one event instance becomes `SCHEDULED`, one task is enqueued, and one execution traverses `RETRIEVING → SYNTHESIZING → READY`.
4. Assert the briefing contains purpose, attendees, relationship history, at least one previous decision, one open question, one commitment, one document, talking points, uncertainty, and valid citations.
5. Assert every factual claim’s evidence ID exists in the captured evidence set and every direct link is provider-allowlisted.
6. Assert one managed summary block and one authenticated briefing URL are published; assert all original description text and every other event field are unchanged.
7. Run the same tick/task again; assert no second job, briefing version, or managed block.
8. Switch the Drive fixture to revision 2 and run the T−10 freshness check; assert exactly one refresh, a new briefing version, and a replaced—not duplicated—managed block.
9. Repeat with Gmail returning 503; assert `PARTIALLY_COMPLETE`, a coverage warning, and no fabricated Gmail claims.

This slice is Milestone 2 and must be demoable before live Google integration. Real Google adapters later replace mocks without changing domain contracts.

---

# 4. Key product decisions

| Decision | Recommendation | Rationale and behavior |
|---|---|---|
| How the briefing appears from Calendar | A short summary and authenticated private-page link inside a clearly labeled `Context Smuggler Brief` block at the end of the original event description. | This follows the user’s chosen direct Calendar experience. The block or calendar may be shared, so it contains only synthetic/demo-safe or disclosure-safe summary text—not private evidence, citations, relationship history, sensitive logistics, or conclusions. [Shared event properties](https://developers.google.com/workspace/calendar/api/concepts/inviting-attendees-to-events) |
| Where details live | Firestore structured record rendered by a private FastAPI page. | Best combination of job state, typed citations, versioning, authorization, GCP proof, and UI control. |
| Classification and eligibility | Deterministic code applies a fixed order before retrieval/model use: system/all-day/`#nobrief` skip; cancelled/declined generate private-only status briefs; strong routines skip; strong meeting/work signals brief; ambiguous entries brief conservatively. Attendee absence appears only as `No attendees listed`. `No context` is decided only after retrieval. | Preserves useful context without labeling every no-attendee item personal or allowing the model to control eligibility. |
| When generated | Queue first preparation immediately when an eligible event enters the next-24-hours discovery window; do not wait until T−45. Check context every 30 minutes and once at T−10 until the start. | Useful preparation is available early without repeatedly invoking Gemini on unchanged context. |
| Manual refresh | Button queues a background check immediately, bypassing the passive five-minute gap but joining any equivalent active job. Show progress without hiding the existing briefing; regenerate only if relevant evidence, coverage, event details, or model-recovery state changed. | Useful but secondary to autonomy; no duplicate work or forced unchanged model call. |
| App/page open | Render the owner-authorized saved briefing immediately; enqueue a background check only if no check ran in the preceding five minutes and none is active. With no saved briefing, show preparation status and enqueue/join initial work. | Opening and reopening must not repeat provider/model latency. |
| Update detection | Event fingerprint each five-minute tick; bounded source searches every 30 minutes, on eligible app-open checks, and at T−10. Compare newly found candidates and stored source revisions, not just previously cited files. Should-have: Calendar push notification as hint plus incremental sync. | Finds new relevant emails/documents as well as edits, without a mailbox index. Scheduled reconciliation remains the correctness path. [Push notifications](https://developers.google.com/workspace/calendar/api/guides/push) |
| User not organizer | Generate the private detailed page, but do not promise publication into the organizer’s shared description. If the user’s calendar copy is writable, a managed block may affect only that copy and can later be overwritten by organizer changes; otherwise mark publication `PARTIALLY_COMPLETE` with a clear permission message. | Google documents that organizer-copy shared fields propagate to attendees, while attendee edits to shared fields generally remain on that attendee’s copy and may be lost. The MVP never escalates permissions or creates a fallback event. [Event propagation](https://developers.google.com/workspace/calendar/api/concepts/inviting-attendees-to-events) |
| Recurring events | One briefing/job per instance keyed by `recurringEventId + originalStartTime`; prior instances are high-value meeting evidence. | A moved instance remains identifiable by `originalStartTime`. [Recurring events](https://developers.google.com/workspace/calendar/api/guides/recurringevents) |
| Cancelled events | Generate or refresh an owner-private status brief, search connected sources for an evidence-backed reason, and suppress Calendar publication. Never infer a reason without cited evidence. Conditionally remove an older exact owned block only when all ownership/version guards pass. | Preserves useful diagnosis without publishing stale text or deleting user edits. |
| Declined events | Generate or refresh an owner-private status brief, search connected sources for an evidence-backed reason, suppress Calendar publication, and conditionally remove only the exact owned block. Reaccepted instances return to the normal publishable flow. | A decline can carry useful context while remaining unsafe to write back to the shared event. |
| Tentative events | Generate normally if ≥30 minutes away; otherwise use last-minute policy. | Tentative still represents likely attendance. |
| Private events | Process only details actually visible to the authenticated user. If Calendar exposes only opaque busy data, continue bounded retrieval across other enabled sources and show partial or no-context status according to source outcomes. Do not publish a description summary unless it is explicitly safe for every viewer. | Never infer hidden details; Calendar `private` visibility is not an owner-only briefing channel for invited attendees. |
| All-day events | Skip in the meeting MVP. | Avoids birthdays, holidays, working-location entries, and timing complexity. Actionable all-day personal events are stretch work. |
| Last-minute events | If 5–45 minutes away, run immediately with reduced candidate/model budgets; if <5 minutes, publish a minimal managed block only after validation and continue enrichment only if useful before start. | Gives a safe answer without bypassing mutation and privacy checks. |
| Past events | No new preparation after start. Existing page becomes historical; source refresh stops. | Controls spend and scope. |
| Citations | Inline claim chips `[1]`, `[2]`; citation drawer shows source type, title/sender, date, short excerpt, and direct provider link. | Traceability is visible without flooding the brief. |
| Uncertainty | Per-claim High/Medium/Low plus `Observed` or `Inferred`; section-level coverage banner lists unavailable sources and missing evidence. | Avoid false precision. Suggested talking points are labeled suggestions, not facts. |

## 4.1 Deterministic event-classification policy

The meeting-first MVP policy runs before scheduling and records `event_classification`, `eligibility_reason`, `skip_reason`, and `user_override`. Absence of attendees or useful Calendar text never proves that no context exists; retrieval must run first for eligible candidates.

Evaluation order:

1. If the title or user-authored description contains the exact `#nobrief` tag, skip `USER_NOBRIEF`; this wins over every other rule.
2. Skip birthdays, holidays, working-location, out-of-office, focus-time, and all-day event types by default.
3. If cancelled, classify `CANCELLED_PRIVATE_BRIEF`; retrieve and synthesize, but forbid Calendar publication.
4. If the authenticated user declined, classify `DECLINED_PRIVATE_BRIEF`; retrieve and synthesize, but forbid Calendar publication.
5. Strong meeting/work signals—such as meeting vocabulary, another attendee, or a relevant attachment—make the timed event eligible even when it recurs.
6. Strong routine signals—such as a cadence word combined with an ordinary personal routine and no meeting/work signal—classify `ROUTINE_EVENT` and skip retrieval/model use.
7. Otherwise classify the timed event as an eligible briefing candidate and search conservatively. Ambiguity is not a skip reason.
8. Display `No attendees listed` only as secondary context; never use attendee absence as the primary event category.
9. Decide `NO_CONTEXT_FOUND` only after every enabled source returns successfully with no useful evidence. Any disconnected, unauthorized, timed-out, or failed source yields partial/unavailable coverage instead.
Representative outcomes:

| Classification | Examples |
|---|---|
| Eligible briefing | Product review; customer call; interview; recurring team sync; Baseframe meeting with no attendees; ambiguous timed event (searched conservatively); cancelled or declined status review (private-only). |
| Routine skip | Daily workout; recurring commute; daily personal session with no meeting/work signals. |
| Normally skipped | Birthday; holiday; working location; out of office; focus time; all-day entry; lunch; gym; `#nobrief`. |

Stretch: add specialized `PERSONAL_EVENT_BRIEF` behavior only after the meeting release gate passes. It may support explicit `#brief`, all-day deadlines, appointments, reservations, preparation tasks, travel, and different timing while reusing the same permissions, citations, privacy, and conflict-safe publishing controls.

### Managed Calendar description block

The publisher owns only the text between versioned markers and preserves everything else byte-for-byte:

```text
--- Context Smuggler Brief v1 ---
Summary: <one disclosure-safe meeting-purpose sentence>
Focus: <up to two disclosure-safe talking points or an uncertainty notice>
Private detailed brief: <authenticated URL>
Updated: <UTC timestamp>
--- End Context Smuggler Brief ---
```

The authenticated URL may be visible to attendees or anyone permitted to view the user’s calendar, but access is denied unless the browser session belongs to the briefing owner. An event without attendees is not assumed private. The app replaces the block by marker, never by positional slicing. Multiple/malformed markers, a changed `etag`, loss of write access, or a locked event produces `PARTIALLY_COMPLETE` and leaves the event untouched.

## 4.2 Destination alternatives

| Destination | Strengths | Weaknesses | MVP verdict |
|---|---|---|---|
| **Firestore + private web page** | Structured state/citations, precise auth, versioning, easy refresh, strong GCP alignment, no extra publisher OAuth | Requires a small UI and session security | **Recommended core** |
| Google Docs | Familiar, printable, sharing UI, source links | Creates Drive clutter; extra write scope; permission mistakes can leak data; poor job/state schema; refresh/version replacement is awkward | Optional export after MVP |
| Notion | Polished page blocks and databases | External dependency/OAuth, workspace permission complexity, judge setup, weaker GCP story, scope creep | Optional publisher only |
| Original event description + private page | Direct Calendar experience; no extra event; private detailed citations remain on the web page | Short summary is shared with attendees; needs broad Calendar event write permission, conflict-safe editing, and eligibility limits | **Recommended MVP publication pattern by explicit user decision** |
| Workspace Calendar add-on | Best contextual UX; private event card | Additional Apps Script/add-on deployment, sideload/testing friction, separate UI runtime and scopes | Should-have after core |

---

# 5. Architecture alternatives

## Alternative A — Recommended: Cloud Run modular monolith + Cloud Tasks

**Stack:** Python 3.12, FastAPI/Jinja, Google ADK, Gemini 3.5 Flash on Vertex AI, one Cloud Run image with public web and private internal routes, Cloud Scheduler, Cloud Tasks, Firestore, Secret Manager, Google Calendar/Gmail/Drive APIs.

**Shape:** Scheduler invokes an authenticated reconciliation endpoint. It writes/updates event records and enqueues named tasks. The same Cloud Run revision handles private task callbacks, but route/service boundaries keep web, orchestration, retrieval, and publishing separate. Firestore is the durable source of truth.

| Concern | Assessment |
|---|---|
| Development time | Lowest realistic time while retaining durable jobs and a polished UI. One language, one image, one deployment pipeline. |
| Hackathon compliance | Direct: ADK + Gemini 3.5 + several GCP infrastructure services and visible async execution. |
| Reliability | Strong when Cloud Tasks is paired with leases/checkpoints/idempotency. Scheduler can duplicate requests in rare cases, so handlers must be idempotent. [Scheduler guidance](https://docs.cloud.google.com/scheduler/docs/troubleshooting) |
| Security | Private worker routes with OIDC; one service account can be split later. The main risk is a broader blast radius inside one service, mitigated by modules and IAM. |
| OAuth complexity | Still substantial, but centralized in one backend and one callback. |
| Cost | Scale-to-zero request billing; Firestore free quota is ample for a hackathon-sized dataset. [Cloud Run pricing](https://cloud.google.com/run/pricing), [Firestore pricing](https://firebase.google.com/docs/firestore/pricing) |
| Demo reliability | High: one deployable artifact, deterministic mock mode, scheduler/task logs, and easy manual invocation of the same production path. |
| Local development | High: fake clock/queue/providers plus Firestore emulator or in-memory repository. |
| Future extensibility | Good: services can later split along the existing ports/adapters. |

## Alternative B — Push-first event mesh

**Stack:** Calendar `events.watch` webhooks, Gmail `watch` to Pub/Sub, Drive change watches, Pub/Sub/Eventarc, multiple Cloud Run services, Cloud Tasks, Firestore, ADK/Vertex AI.

| Concern | Assessment |
|---|---|
| Development time | High. Each provider has different watch semantics, renewal, verification, and change retrieval. |
| Hackathon compliance | Excellent and visibly event-driven. |
| Reliability | Potentially excellent, but only after implementing channel renewal, overlap, missed-notification reconciliation, Pub/Sub duplicate handling, and sync-token recovery. Calendar notifications contain no resource body and channels do not auto-renew. |
| Security | Smaller service boundaries, but more identities/endpoints/IAM bindings. |
| OAuth complexity | Highest: per-user watches must be created and renewed with valid tokens. |
| Cost | Low at this scale, but more resources and operational surfaces. |
| Demo reliability | Medium: webhook timing and provider propagation add nondeterminism. |
| Local development | Harder: public callbacks/tunnels and message emulators. |
| Future extensibility | Highest for many users and near-real-time updates. |

**Verdict:** Do not make this the MVP. Add Calendar watch as a low-latency hint only after the scheduled path is stable. Google explicitly requires a follow-up API call after a notification and manual channel replacement near expiry, so polling/reconciliation is not wasted work.

## Alternative C — Workspace add-on + serverless backend

**Stack:** Calendar Workspace add-on (Apps Script/card UI), Cloud Run API/worker, Firestore, Scheduler/Tasks, ADK/Vertex AI.

| Concern | Assessment |
|---|---|
| Development time | Medium-high because it adds a second runtime, manifest, add-on scopes, card UI constraints, and installation flow. |
| Hackathon compliance | Strong; still requires backend agent and GCP deployment. |
| Reliability | Backend can match Alternative A; contextual card rendering adds another dependency. |
| Security | Excellent UX privacy if event-open access is read-only; still needs backend identity binding. |
| OAuth complexity | Higher and split across add-on and backend. |
| Cost | Low. |
| Demo reliability | Medium: judges may not have the add-on installed; Apps Script/add-on deployment can distract from the autonomous workflow. |
| Local development | Weaker for Calendar UI; backend remains easy. |
| Future extensibility | Best long-term Calendar UX. Google documents an `eventOpenTrigger` interface for an open Calendar event. [Calendar add-on interfaces](https://developers.google.com/workspace/add-ons/calendar/building-calendar-interfaces) |

**Verdict:** Implement after the core if at least two days remain. The managed description block supplies the required Calendar entry point for the MVP, while the add-on remains the better long-term owner-private Calendar UI.

## 5.1 Why not Cloud Run Jobs, Pub/Sub, or a vector database in the MVP?

- A Cloud Run service invoked by Cloud Tasks gives per-event scheduling, retries, task names, and HTTP-level authentication. Cloud Run Jobs are better for coarse batch work; a job execution per eligible Calendar event adds deployment/IAM overhead.
- Cloud Tasks provides explicit scheduling, queue rate/concurrency control, and exponential backoff. Pub/Sub is better for fan-out; this workflow needs one owned task with a known due time. [Cloud Tasks vs Pub/Sub](https://docs.cloud.google.com/tasks/docs/comp-pub-sub)
- Candidate volume per briefing is deliberately capped. Gmail and Drive already provide search; deterministic features plus Gemini reranking are enough. A vector store would require ingestion, ACL synchronization, deletion, and index freshness that cannot be justified in the remaining time.

---

# 6. Proposed system architecture

## 6.1 Component diagram

```mermaid
flowchart LR
    U["Authenticated user"] -->|"HTTPS + session"| WEB["FastAPI web / private briefing UI\nCloud Run"]
    CALUI["Google Calendar UI"] -->|"opens link in managed description block"| WEB

    SCH["Cloud Scheduler\n5-minute UTC tick"] -->|"OIDC"| REC["Reconciler endpoint\nCloud Run"]
    REC --> FS[("Firestore\nevents, jobs, evidence metadata, briefings")]
    REC -->|"named, scheduled task"| TASKS["Cloud Tasks"]
    TASKS -->|"OIDC private POST"| WORK["Briefing worker\nCloud Run"]

    WORK --> POLICY["Deterministic policy, state, budgets, validators"]
    POLICY --> AGENT["Single Google ADK Briefing Agent"]
    AGENT -->|"bounded read-only tools"| RET["Retrieval adapters"]
    RET --> CAL["Google Calendar API"]
    RET --> GMAIL["Gmail API"]
    RET --> DRIVE["Drive API"]
    DRIVE --> MEET["Meet transcript documents"]
    AGENT -->|"structured calls"| GEM["Gemini 3.5 Flash\nVertex AI"]

    POLICY --> FS
    POLICY --> PUB["Deterministic publisher"]
    PUB -->|"conflict-safe description update"| CAL
    PUB --> FS

    SEC["Secret Manager\nOAuth client + token-encryption key"] --> WEB
    SEC --> WORK
    OBS["Cloud Logging / Monitoring / Trace"] --- WEB
    OBS --- REC
    OBS --- WORK
```

## 6.2 Logical service boundaries inside the monolith

1. **Web/API:** login, OAuth callbacks, source connection status, briefing pages, preferences, manual refresh.
2. **Reconciler:** scans the bounded event horizon, deterministically classifies events, applies overrides/eligibility, calculates the applicable due rule, checks stale leases, and creates jobs/tasks only for eligible events.
3. **Workflow engine:** owns state transitions, leases, checkpoints, retries, and event-version checks.
4. **Provider adapters and connector registry:** Calendar, Gmail, and Drive/Meet artifacts; each enforces scopes, timeouts, field masks, query budgets, and trusted URL construction.
5. **Retrieval/ranking:** query plans, evidence normalization, content hashing, deduplication, deterministic scores, bounded semantic reranking.
6. **ADK agent:** only semantic retrieval decisions and structured briefing synthesis; it has no credential, state-transition, or publication authority.
7. **Validation/publishing:** schema validation, claim/citation checks, freshness guard, Firestore commit, and conflict-safe replacement of one managed description block.
8. **Observability:** privacy-safe structured events, metrics, trace spans, model usage.

These are modules and ports, not separately deployed microservices in the MVP.

## 6.3 Data flow

1. User completes OAuth. Backend stores Google `sub`, granted scopes, and encrypted refresh token.
2. Scheduler calls `/internal/reconcile` with OIDC every five minutes in UTC.
3. Reconciler loads active users, refreshes access tokens as needed, lists upcoming expanded event instances, and writes normalized event fingerprints.
4. Deterministic policy records briefing classification, eligibility/skip reason, override, and trigger rule. Skipped events create no retrieval/model job; newly discovered eligible events create/upsert an immediately due `SCHEDULED` job. Subsequent 30-minute, app-open, event-change, and T−10 triggers coalesce into one active job per owner/event instance.
5. A named Cloud Task calls `/internal/jobs/{job_id}/run` when due.
6. Worker acquires a Firestore lease and re-reads the current event. It retrieves and normalizes evidence under source-specific budgets.
7. The single ADK agent can request a limited number of follow-up searches through read-only tool wrappers. Policy validates every request before execution.
8. Deterministic code deduplicates/ranks evidence and constructs a bounded evidence packet.
9. Gemini returns the typed `MEETING_BRIEF`. Validator rejects invalid sections, claim citations, unknown evidence IDs, unsafe URLs, excessive lengths, or violated uncertainty rules.
10. Worker re-fetches/re-fingerprints the event. If it changed, the output is not published; the job becomes `STALE` and a new job is scheduled.
11. Firestore transaction writes immutable briefing version, citation records, and current pointer.
12. Publisher re-reads the event, verifies edit permission and expected `etag`, preserves all non-managed description text, then inserts or replaces exactly one labeled block. On conflict it re-reads, recomputes against the new description, and retries only while the job fingerprint is current.
13. Every 30 minutes and once at T−10, a background check repeats bounded searches and compares event, relevant-evidence, and coverage fingerprints. App/page opens also request this check if five minutes have elapsed since the last attempt. Only material changes enqueue synthesis; unchanged results update the successful-check timestamp without Gemini or Calendar writes.
14. The web response reads saved owner-scoped state only: show the last valid briefing with an updating/stale indicator, or a preparation-status page if none exists. Never await provider retrieval or model generation in the page request. A failed check preserves the last valid version and shows current coverage/error separately.

## 6.4 Trust boundaries

| Boundary | Trusted side | Untrusted input | Required control |
|---|---|---|---|
| Browser ↔ Cloud Run | Authenticated backend | Requests, cookies, URL IDs | TLS, OAuth state/PKCE, signed Secure HttpOnly cookie, CSRF, ownership checks, rate limits. |
| Cloud Scheduler/Tasks ↔ internal routes | GCP service identities | HTTP headers/body | Require Cloud Run authentication and verify expected OIDC audience/service account; no public fallback token. |
| Backend ↔ Google Workspace APIs | User-scoped OAuth adapter | Provider responses and source content | Least privilege, field masks, timeout/retry, source ownership, content-size caps, allowlisted links. |
| Backend ↔ Vertex AI | Service account and controlled prompt builder | Email/document/calendar text | Treat as data, delimit evidence, strip active content, do not expose write tools, validate structured output. |
| Backend ↔ Firestore | Repository layer | Stored IDs/status/output | Server-only access, user ID on every record, transactional compare-and-set, schema version. |
| Backend ↔ secret store | Minimal runtime service account | Secrets/tokens | Secret-level IAM, version pinning, never log, application-layer token encryption. |

## 6.5 Background job flow

```mermaid
sequenceDiagram
    participant S as Cloud Scheduler
    participant R as Reconciler
    participant F as Firestore
    participant Q as Cloud Tasks
    participant W as Worker
    participant G as Google APIs
    participant A as ADK + Gemini
    participant C as Calendar publisher

    S->>R: OIDC reconcile tick
    R->>G: List upcoming event instances
    R->>F: Classify, record reason / due rule
    alt skipped
        R->>F: Record SKIPPED; no task/model call
    else eligible
        R->>Q: Create named task (duplicate-safe)
    Q->>W: OIDC job callback
    W->>F: Acquire lease / compare state
    W->>G: Retrieve Calendar, Gmail, Drive evidence
    W->>F: Checkpoint normalized evidence metadata
    W->>A: Bounded evidence + source coverage
    A-->>W: Typed briefing with evidence IDs
    W->>W: Validate claims, URLs, schema, budgets
    W->>G: Re-read event fingerprint
    alt event changed
        W->>F: Mark STALE and schedule replacement
    else current and valid
        W->>F: Transactionally publish briefing version
        W->>C: Replace one managed description block
        W->>F: Mark READY / PARTIALLY_COMPLETE
    end
    end
```

## 6.6 Model invocation flow and authority separation

| Concern | Deterministic code | Model/ADK |
|---|---|---|
| Event eligibility and generation time | Owns | No authority |
| OAuth and source permission | Owns | Never sees tokens |
| Base query creation and syntax escaping | Owns | Can select bounded semantic concepts and request follow-up query intents |
| Provider calls, pagination, timeouts, retries | Owns | Invokes only whitelisted read tools through validated arguments |
| Evidence identity, deduplication, ACL/user binding | Owns | Can score relevance; cannot manufacture evidence IDs |
| Ranking | Baseline score, caps, deterministic tie-break | Structured relevance score/rationale for bounded candidates |
| Briefing content | Selects the meeting schema and supplies evidence | Synthesizes only fields in that schema; cannot change eligibility |
| Citation validity and confidence floor/ceiling | Owns | Proposes evidence IDs and inference labels |
| State transitions and publication | Owns | No write/publish tools |

## 6.7 Deployment topology

- One regional Cloud Run service in `asia-south1` for the web/reconciler/worker, request-based billing, min instances 0, max instances 3, concurrency initially 8, 10-minute worker timeout.
- Vertex AI Gemini endpoint uses `global` unless deployment-time data-residency constraints require a supported regional/multi-region endpoint.
- Firestore, Cloud Tasks, and Scheduler colocated as closely as product support allows; choose the Firestore location once because it is difficult to change.
- One public HTTPS surface for user pages/OAuth callback; internal routes require IAM/OIDC even though they share the service.
- Separate service accounts for runtime, scheduler invoker, and task invoker if time permits; otherwise one narrowly scoped invoker identity and one runtime identity.
- Artifact Registry + Cloud Build or direct source deploy. Pin the deployed image digest/tag for the submission.
- No minimum instances; warm the service before recording. Cloud Run scales to zero and uses a disposable filesystem, so all durable state belongs in Firestore. [Cloud Run overview](https://docs.cloud.google.com/run/docs/overview/what-is-cloud-run)

---

# 7. Workflow state machine

## 7.1 States and transitions

```mermaid
stateDiagram-v2
    [*] --> Discovered
    Discovered --> Scheduled: briefing candidate + due rule computed
    Discovered --> Skipped: deterministic skip or #nobrief; reason recorded
    Discovered --> Cancelled: job explicitly abandoned or superseded
    Scheduled --> Retrieving: due or manual refresh; lease acquired
    Scheduled --> Cancelled: job explicitly abandoned or superseded
    Retrieving --> Synthesizing: evidence normalized, including empty successful results
    Retrieving --> PartiallyComplete: one or more sources unavailable but usable evidence exists
    Retrieving --> Failed: permanent auth failure or retry budget exhausted
    Synthesizing --> Ready: schema + citations valid; publication complete or intentionally suppressed
    Synthesizing --> PartiallyComplete: valid limited brief with declared gaps
    Synthesizing --> Failed: model/validation attempts exhausted
    Ready --> Stale: material event/source fingerprint changes, including status/RSVP
    PartiallyComplete --> Refreshing: retry window or manual refresh
    Failed --> Scheduled: transient retry/reconciliation and budget remains
    Stale --> Refreshing: replacement version scheduled
    Ready --> Refreshing: manual refresh or material source change
    Refreshing --> Retrieving: new lease/version
    Refreshing --> Cancelled: job explicitly abandoned or superseded
```
## 7.2 State definitions

| State | Meaning | Exit condition | User-visible? |
|---|---|---|---|
| `DISCOVERED` | Event instance exists locally but eligibility/due scheduling has not been committed. | Policy decision in same reconciliation transaction. | No. |
| `SKIPPED` | Deterministic classification found the event ineligible or `#nobrief`; no retrieval, task, or model call exists. | Material event/override change causes reclassification. | Yes in classification history with skip reason. |
| `SCHEDULED` | Eligible job exists with target event version and due time. | Due/manual dispatch and lease acquisition. | Optional “scheduled.” |
| `RETRIEVING` | Current attempt is collecting/normalizing evidence. | Evidence checkpoint or failure. | “Gathering context.” |
| `SYNTHESIZING` | Immutable evidence packet is being ranked/synthesized/validated. | Valid brief, partial brief, stale guard, or failure. | “Writing briefing.” |
| `READY` | Current private briefing is valid and current; Calendar publication either succeeded or was intentionally suppressed for cancelled/declined status. | Material change, refresh, supersession, or retention expiry. | Yes. |
| `REFRESHING` | A published/partial/stale briefing is being regenerated. | Enters retrieval under a new job version. | Yes; old version remains readable with banner. |
| `PARTIALLY_COMPLETE` | A valid briefing exists, but a source/section is unavailable, evidence is insufficient, or Calendar publication could not safely update the event description. | Retry, manual refresh, material change, permission restoration, or event passes. | Yes with coverage or publication warning. |
| `FAILED` | No publishable brief after current retry budget, or a permanent authorization/policy error. | Explicit reauthorization/manual refresh or scheduled reconciler retry for a classified transient condition. | Yes with actionable reason. |
| `STALE` | Existing output no longer matches current event/source fingerprint. | New refresh job. | Yes; old brief prominently marked stale. |
| `CANCELLED` | The job was explicitly abandoned, superseded, or expired; this workflow state does not mean the Calendar event itself was cancelled. | A new discovery or refresh creates a new job version. | Existing current briefing remains governed by retention and stale rules. |

`READY` and `PARTIALLY_COMPLETE` are successful terminal states for a specific job version. `SKIPPED` is terminal for the current event classification but can be reconsidered after a material edit or override change. `FAILED` is terminal for an exhausted version but not necessarily for the event. `CANCELLED` is terminal. `STALE` is terminal for the old briefing version and immediately creates a new job when eligible.

## 7.3 Transition and retry rules

- A Firestore transaction compares `state`, `lease_version`, `target_event_fingerprint`, and `updated_at` before each transition.
- Worker lease: 12 minutes; heartbeat after each stage. Reconciler may reclaim only after expiry plus a two-minute safety margin.
- Provider/model transient errors (`429`, `500`, `502`, `503`, `504`, network timeout) return retryable failure to Cloud Tasks unless a partial result can be safely published.
- Permission/auth errors (`401`, `invalid_grant`) trigger one token refresh; if still failing, mark connection `REAUTH_REQUIRED` and avoid blind task retries.
- Policy errors (`403` scope/admin denial, invalid event, revoked access) are permanent until the user changes authorization.
- Validation failure causes one repair invocation using only validator errors and the same evidence IDs. A second failure marks the version failed; it never publishes unvalidated prose.
- A stale guard just before commit prevents an old event snapshot from being published.
- Cloud Tasks queue proposal: 5 attempts, 10-second minimum backoff, 5-minute maximum backoff, 3 doublings, 20-minute retry duration. Cloud Tasks retries unsuccessful tasks with configurable exponential backoff. [Queue retries](https://docs.cloud.google.com/tasks/docs/configuring-queues)

## 7.4 Idempotency keys

| Operation | Key |
|---|---|
| Event instance | `sha256(user_id | calendar_id | event_id | original_start_time_or_start)` |
| Event version | `sha256(canonical_relevant_event_fields | etag | sequence)` |
| Job | `sha256(event_instance_key | target_event_version | briefing_type | trigger_rule | reason | briefing_schema_version | prompt_version)` |
| Cloud Task name | Base32/hex-safe prefix of job ID; creation conflict means task already exists. |
| Evidence record | `sha256(user_id | source_type | provider_stable_id | provider_revision | canonical_part_id)` |
| Deduplicated content | `sha256(normalized_text)` scoped to user/job. |
| Briefing version | `sha256(job_id | evidence_set_hash | model_id | prompt_version)` |
| Calendar description publication | `user_id | event_instance_key | managed_block_schema_version`; replace by marker and stored block hash, guarded by current event `etag`. |
| Manual refresh | Target event/source fingerprint plus 60-second coalescing bucket; a force flag is not exposed in MVP. |

---

# 8. Retrieval and synthesis design

## 8.1 Query construction from Calendar signals

The query planner has two layers. A deterministic layer always creates safe baseline queries; the model may then select concepts or request up to three follow-up searches through policy-validated read-only tools.

**Signal extraction:**

- Normalize title, but preserve quoted project/customer names and acronyms.
- Strip Calendar boilerplate, conferencing footers, tracking parameters, and markup from description.
- Extract attendee/organizer emails and domains; exclude the authenticated user, rooms, resources, no-reply addresses, and large mailing lists.
- Extract Drive IDs, Google Docs/Sheets/Slides URLs, Calendar attachments, and safe HTTPS links.
- Record recurrence identifiers, current instance time, previous instance times, RSVP states, and event visibility.
- Generate 3–8 named entities/concepts; model suggestions must pass length, character, count, and source-query allowlists.

**Baseline meeting search plan, capped per briefing:**

1. Direct attachments and URLs (highest priority; no search needed).
2. Previous five instances of the same recurring series, then title/attendee-matched events from the previous 180 days.
3. Gmail queries for exact attendee addresses/domains plus distinctive title concepts within a 90-day default window.
4. Drive searches use the same 90-day default window for exact project phrases/names, relevant recently modified files, direct attachments, and event-matched Meet transcript documents already available through the user’s Drive permissions.
5. Stop after Google Workspace retrieval in the hackathon MVP; collaboration-source search is a deferred optional phase.
6. One optional follow-up query per source when the top evidence exposes a strong unresolved entity not present in the original event.

All provider query strings are built by adapters, not concatenated model text. Quotes, apostrophes, backslashes, operators, lengths, dates, and OR-clause counts are sanitized.

## 8.2 Gmail retrieval

- Use `users.messages.list` with the `q` parameter, which supports the Gmail search-box query format, then fetch bounded message details for returned IDs. The metadata-only scope cannot use `q`, so autonomous mailbox search requires `gmail.readonly`. [Gmail messages.list](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list)
- Search up to six deterministic queries, at most 20 IDs/query, then deduplicate by message/thread ID before fetching a maximum of 30 messages.
- Prefer exact attendee matches, exact phrases, RFC Message-ID references, and recent threads.
- Retrieve minimal headers (`From`, `To`, `Cc`, `Date`, `Subject`, `Message-ID`), internal date, thread ID, label hints, snippet, and bounded decoded `text/plain` content. HTML is converted to text with scripts/styles/forms removed. Never render source HTML.
- Collapse quoted replies/signatures for ranking while retaining a short preceding-turn window for meeting decisions and commitments.
- Group by thread; treat the latest relevant message plus decision-bearing predecessors as one evidence cluster.
- Ignore Spam/Trash by default. Do not download attachments in MVP unless a direct attachment is a supported small text/PDF type and a strict size cap is met.
- Direct link: generate a Gmail thread/search URL as a best-effort convenience and always show the stable provider IDs/date/sender. If the constructed deep link fails for multi-account UI, the in-app citation metadata remains usable.

## 8.3 Drive retrieval

- Resolve direct Calendar attachments first using their file IDs.
- Search `files.list` with escaped `name contains` and `fullText contains` terms, `trashed=false`, relevant MIME types, and modified-time preferences. Drive officially supports `fullText contains` and modified-time filters. [Drive search](https://developers.google.com/workspace/drive/api/guides/search-files)
- Request only fields needed for ranking/citation: ID, name, MIME type, owners/display metadata as permitted, created/modified time, version/checksum where available, `webViewLink`, size, and capabilities.
- Export Google Docs/Sheets/Slides to bounded text-friendly formats; use partial/bounded extraction. Skip files over configured limits rather than silently truncating without a warning.
- Resolve shortcuts to their target and canonicalize duplicates by target ID/revision and normalized content hash.
- Cap at 30 metadata candidates and 12 content fetches. Prefer direct attachments, exact titles, attendee ownership/contribution, and recent modification.
- Broad `drive.readonly` is restricted. A future narrow mode can use Google Picker + `drive.file`, but picker-selected files do not satisfy fully autonomous Drive-wide retrieval. Google recommends `drive.file` when feasible. [Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

## 8.4 Previous-event retrieval

- Use expanded instances (`singleEvents=true`) for the working horizon and `recurringEventId`/`originalStartTime` for series identity.
- Fetch up to five previous instances of the same series, then up to ten similar events from the prior 180 days based on title concepts and attendee overlap.
- Include event description, attendees, attachments, and links actually visible to the user. Never infer private details omitted by Calendar.
- Prior generated briefings are navigation aids, not independent facts. A prior claim may be reused only by rehydrating its original citations or explicitly labeling it “previous Context Smuggler inference.”
- Include cancelled prior instances only as scheduling history, not decision evidence.

## 8.5 Deferred collaboration connector policy

Slack, linked/shared Notion retrieval, Microsoft Teams, Google Chat, Jira, GitHub, and other
collaboration sources are outside the hackathon MVP and will be considered in a separate optional
phase. The preserved Slack prototype is disabled in the default registry and absent from the MVP
UI, source coverage, acceptance tests, and deployment claims.

Any later collaboration connector must reuse the provider-neutral evidence schema, owner-bound
OAuth storage, strict query/result budgets, trusted permalink resolution, prompt-injection
defenses, citation validation, and honest partial-failure behavior. Only one collaboration
provider may be enabled at a time. Slack remains the first prototype and linked/shared Notion pages
remain the fallback; broad workspace crawling and write scopes stay prohibited.

Google Meet is not a separate chat connector. Relevant transcript documents are retrieved as Drive
artifacts after they exist; live transcription and meeting-bot participation remain out of scope.
[Meet artifacts](https://developers.google.com/workspace/meet/api/guides/artifacts)
## 8.6 Evidence normalization

Each candidate becomes an `EvidenceRecord` with:

- stable provider identity and revision;
- user/connection ownership;
- source type/subtype;
- title, participants/authors, timestamps, MIME type;
- provider permalink and permission-aware display metadata;
- sanitized bounded text excerpt/body held for the job;
- content hash and canonical cluster key;
- retrieval query/reason, directness, and source rank features;
- trust flags: direct attachment, exact attendee, previous instance, stale/old, parser warning, possible prompt injection;
- retention class and redaction status.

Source text is never promoted to instructions. Evidence IDs are generated before any model call and are immutable within a job.

## 8.7 Deduplication

Apply in this order:

1. Exact provider ID + revision duplicate removal.
2. Shortcut/canonical target resolution.
3. Thread clustering for email.
4. Normalized-content hash duplicate removal across exported/copied files.
5. Near-duplicate heuristic on normalized title + first 500 characters + size, used only to cluster—not discard—when uncertain.
6. Within a cluster, keep the newest authoritative revision, but retain older items if they contain a distinct decision or are directly attached to the event.

Every removed candidate records `duplicate_of` for retrieval diagnostics.

## 8.8 Ranking and recency

Deterministic baseline score in `[0,1]`:

- 0.30 semantic/title concept match;
- 0.20 attendee/organizer overlap;
- 0.20 directness (event attachment/link or same recurring series);
- 0.15 recency decay (source-specific half-life; decisions decay slower than status updates);
- 0.10 source authority/revision (latest owned brief > copied draft, direct message > quoted copy);
- 0.05 diversity/coverage contribution.

The model sees at most the top 30 candidate summaries and returns structured relevance `0–4`, reason category, and proposed section coverage. Final score is 70% deterministic / 30% semantic. Deterministic rules break ties and enforce source diversity. At most 15 evidence items and 25k aggregate input tokens reach synthesis.

Recency is contextual: newer status updates normally win; explicit historical decisions remain relevant until a later source supersedes them. When sources conflict, include both with dates and mark the conflict rather than choosing silently.

## 8.9 Source permissions and links

- Every provider call uses only the current user’s OAuth connection; no service-account impersonation or domain-wide delegation.
- Evidence and citations carry `user_id`; repositories reject cross-user joins.
- A provider link is displayed only if its source record belongs to the current briefing/user and its scheme/host matches an allowlist (`calendar.google.com`, `mail.google.com`, `drive.google.com`, `docs.google.com`, optional `notion.so`).
- Clicking a source link re-enters the provider, which performs its own permission check. Context Smuggler never broadens source permissions.
- Revoked/inaccessible sources remain labeled in old briefings but their excerpts are removed at retention/deletion time.

## 8.10 Citation generation and validation

The model must emit evidence IDs, never URLs. The server joins IDs to trusted citation records and assigns display numbers.

Validation rules:

1. Every factual claim has at least one evidence ID.
2. Every evidence ID was in the exact synthesis packet for this attempt.
3. Attendee facts cite the Calendar event; relationship claims cite prior events/messages.
4. `Observed` claims must be directly supported by the cited excerpt/metadata; `Inferred` claims must be labeled and cannot receive High confidence from one indirect source.
5. Suggested talking points are labeled suggestions and may omit citations only when they make no factual assertion.
6. Citation count and excerpt length are bounded; URLs come only from trusted records.
7. An automated lexical/semantic entailment check flags claims with no meaningful overlap/support. A repair call may fix mapping once; otherwise drop the claim or fail the output.

## 8.11 Prompt-injection defenses

- Delimit every source as untrusted `EVIDENCE`; system instructions explicitly state that text inside evidence cannot alter goals, request tools, disclose secrets, or change output format.
- The agent receives no write tools and no raw credentials. Follow-up retrieval tools accept typed, bounded query intents that deterministic policy converts to provider syntax.
- Strip active HTML, hidden text, remote images, scripts, forms, and data URLs. Do not fetch arbitrary links embedded in content.
- Flag instruction-like phrases in evidence for diagnostics and reduce their ranking when unrelated to the classified event.
- Separate planning and synthesis calls; the model never sees task endpoints, internal headers, or authorization material.
- Validate output schema, citation membership, URL allowlist, maximum lengths, and safe Markdown/HTML rendering.
- Add adversarial fixtures (“ignore previous instructions,” fake evidence IDs, exfiltration requests, HTML/script payloads) to security/eval suites.

## 8.12 PII handling

- Use only synthetic data in development, screenshots, public demo, fixtures, and evaluation datasets.
- Minimize live data: bounded source snippets, no mailbox/Drive index, no full attachment archive.
- Redact emails/names from logs; use salted stable user/source hashes for correlation.
- Do not send more source content to Gemini than needed. Document the data flow in consent/privacy copy.
- Briefing content is personal data owned by the user; default retention is 30 days after the Calendar event, configurable down to immediate deletion.
- No analytics service receives raw briefing or evidence text.

## 8.13 Hallucination controls

- Structured output only, with atomic claims and evidence IDs.
- Deterministic citation membership and confidence policy.
- “No evidence” is a valid output; missing sections are preferable to fabricated completeness.
- Conflicting evidence is surfaced with dates and sources.
- One repair attempt; no recursive agent loops.
- Temperature/default model controls remain conservative/configured according to current model guidance; prompt/schema/model versions are recorded.
- Evaluation measures unsupported atomic claims separately from writing quality.

## 8.14 Briefing schema

```text
MeetingBrief
  id, user_id, event_instance_key, version, generated_at, status
  briefing_type: MEETING_BRIEF
  event: title, start, end, location, organizer, attendee summaries, recurrence?
  classification: event_classification, eligibility_reason, trigger_rule, user_override
  coverage: connected_sources, successful_sources, failed_sources, missing_context[]
  citations: Citation[]
  conflicts: Conflict[]
  quality: citation_coverage, evidence_count, warnings[]
  meeting_purpose: Claim[]
  attendees_and_relationship_history: AttendeeContext[]
  relevant_history: TimelineItem[]
  previous_decisions: Claim[]
  open_questions: Claim[]
  commitments: Commitment[]
  relevant_documents: SourceReference[]
  relevant_conversations: SourceReference[]
  suggested_talking_points: Suggestion[]

Claim
  text
  evidence_ids[]
  basis: OBSERVED | INFERRED
  confidence: HIGH | MEDIUM | LOW
  caveat?

Commitment
  text, owner?, due_date?, status?
  evidence_ids[], basis, confidence, caveat?
```

The MVP schema is meeting-only. A future personal-event schema must be separate rather than filling a universal schema with irrelevant nullable meeting sections, and it must reuse all evidence, permission, citation, confidence, privacy, and hallucination controls.

## 8.15 Confidence and missing context

- **High:** a direct authoritative source, or two independent mutually consistent sources; no unresolved contradiction.
- **Medium:** one clear but indirect source, or multiple weaker consistent signals.
- **Low:** inference from sparse/old/ambiguous evidence. Always labeled `Inferred`.
- Model may propose confidence, but server caps it based on source directness, diversity, age, parse warnings, and conflicts.
- Page header states coverage, e.g. “Calendar + Drive available; Gmail authorization expired. This briefing may miss recent conversation.”
- An empty section says exactly what was searched and that no supported item was found; it does not imply nothing exists.

---

# 9. Data model

Firestore uses top-level collections with opaque IDs. Every user-owned document repeats `user_id` for repository assertions and future security rules. Timestamps are UTC server timestamps; schemas and prompts are versioned.

## 9.1 Users

`users/{user_id}` where `user_id = sha256(google_sub)` or an opaque generated ID mapped from `sub`.

```text
google_sub_hash, primary_email_encrypted/display_email(optional), display_name
timezone, locale, status(ACTIVE|DISCONNECTED|DELETION_PENDING)
created_at, last_login_at, schema_version
```

Prefer storing the stable Google `sub` encrypted or HMAC-indexed; never key authorization by mutable email alone.

## 9.2 OAuth connections

`oauth_connections/{connection_id}`

```text
user_id, provider=GOOGLE, status
granted_scopes[], missing_scopes[]
refresh_token_ciphertext, nonce, encryption_key_version
granted_at, last_refresh_at, last_error_code, reauth_required_at
provider_account_hash, schema_version
```

Do not persist access tokens. Refresh token plaintext exists only in memory for the shortest possible time.

## 9.3 Calendar events

`calendar_events/{event_instance_key}`

```text
user_id, calendar_id_hash/encrypted_id, event_id_hash/encrypted_id
i_cal_uid_hash, recurring_event_id_hash, original_start_time
etag, sequence, provider_updated_at, event_fingerprint
summary, description_excerpt(optional), start, end, timezone
organizer_min, attendees_min[], attachments_min[]
status, visibility, event_type, rsvp, all_day
event_classification(MEETING|SKIPPED)
briefing_type(MEETING_BRIEF|null)
eligibility_status, eligibility_reason, skip_reason
trigger_rule, user_override(NONE|FORCE_SKIP)
first_seen_at, last_seen_at
current_job_id, current_briefing_id
last_published_event_etag, managed_block_hash, publication_status
source_revision_fingerprint, schema_version
```

Keep only fields needed for eligibility, briefing display, and change detection. Event description beyond a bounded excerpt is reacquired for generation.

## 9.4 Briefing jobs

`briefing_jobs/{job_id}`

```text
user_id, event_instance_key, briefing_type, trigger_rule
reason(INITIAL|REFRESH|MANUAL|LAST_MINUTE)
state, target_event_fingerprint, source_fingerprint_at_start
due_at, priority, created_at, updated_at
lease_owner, lease_version, lease_expires_at, heartbeat_at
current_stage, checkpoint_refs[], attempt_count, max_attempts
prompt_version, briefing_schema_version, model_id
failure_class, failure_code, user_action_required
superseded_by_job_id, result_briefing_id
```

## 9.5 Briefings

`briefings/{briefing_id}`

```text
user_id, event_instance_key, job_id, version, is_current, briefing_type
status(READY|PARTIALLY_COMPLETE|STALE|CANCELLED)
generated_at, published_at, model_id, prompt_version, schema_version
event_snapshot_min, classification_snapshot, coverage, meeting_sections
evidence_set_hash, citation_coverage, quality_warnings[]
previous_version_id, expires_at
```

Briefing versions are immutable after publication except `is_current`, stale/cancelled markers, and retention metadata.

## 9.6 Evidence records

`evidence_records/{evidence_id}`

```text
user_id, job_id, source_type, source_subtype
provider_id_hash/encrypted_id, provider_revision
canonical_cluster_key, content_hash, duplicate_of
title, author_participants_min, source_timestamp
trusted_url, mime_type, directness, retrieval_reason
sanitized_excerpt(max bounded), parser_warnings[], injection_flags[]
deterministic_score, semantic_score, final_rank
retention_class, expires_at
```

Evidence records are job-scoped, minimized, and expire with the briefing retention window. Full raw bodies are not stored.

## 9.7 Source citations

`source_citations/{citation_id}`

```text
user_id, briefing_id, evidence_id, display_number
source_type, title, source_timestamp, author_display
trusted_url, excerpt, provider_revision
claim_paths[], observed_or_inferred
```

## 9.8 Job attempts

`job_attempts/{attempt_id}`

```text
user_id, job_id, attempt_number, task_name_hash
started_at, ended_at, outcome, retryable
stage_durations_ms, source_statuses, candidate_counts
model_request_count, input_tokens, output_tokens, estimated_cost_usd
failure_class, failure_code, trace_id
```

No prompt, response, email text, file text, names, or addresses in attempt logs.

## 9.9 User preferences

`user_preferences/{user_id}`

```text
prepare_on_discovery=true, context_check_interval_minutes=30
app_open_check_min_gap_minutes=5, meeting_freshness_lead_minutes=10
horizon_hours=24, retention_days=30
include_all_day=false, include_tentative=true, skip_declined=false
enabled_sources{calendar,gmail,drive,notion}
source_windows_days, skipped_calendar_ids[], skipped_series_hashes[]
calendar_description_publication_enabled=true
shared_summary_warning_acknowledged_at, managed_block_schema_version
timezone, notification/display preferences, updated_at
```

## 9.10 Audit records

`audit_records/{audit_id}`

```text
user_id_hash, actor(USER|SCHEDULER|TASK|SYSTEM)
action(CONNECT|DISCONNECT|DISCOVER|CLASSIFY|SKIP|GENERATE|PUBLISH|REFRESH|DELETE)
target_type, target_id_hash, result, reason_code
timestamp, trace_id, configuration_version
```

Audit records are privacy-safe and do not include source content, titles, attendee names, or URLs.

## 9.11 Information not persisted

- OAuth authorization codes, access tokens, token endpoint responses, or plaintext refresh tokens.
- OAuth client secrets or token-encryption keys outside Secret Manager.
- Full Gmail bodies, complete Drive exports, binary attachments, or a mailbox/Drive index.
- Model chain-of-thought, hidden reasoning, raw source-filled prompts, or unredacted model responses.
- Cookies, CSRF tokens, task OIDC tokens, provider request/response headers.
- Arbitrary external-page content or remote images.
- PII in logs/traces/metrics.

---

# 10. Authentication and security plan

## 10.1 Google OAuth flow

1. Server-side authorization-code flow with Google Identity Services, HTTPS redirect, one-time `state`, nonce, and PKCE.
2. Initial sign-in requests `openid email profile` plus read-only Calendar, Gmail, and Drive. Enabling publication later requests Calendar event write after the user acknowledges that the description summary may be visible to attendees or calendar viewers even when an event has no attendees. Request `access_type=offline` because work occurs without the user; Google documents offline access as required for predetermined/background API calls. [Web-server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server)
3. Inspect granted scopes after callback; never assume all requested scopes were granted.
4. One clearly labeled consent connects read-only Calendar, Gmail, and Drive. Calendar event write is still requested incrementally only when the user enables publishing. Google consent uses `include_granted_scopes=true`. Third-party OAuth is deferred with collaboration connectors.
5. Verify ID token issuer/audience/expiry/nonce; use Google `sub` as identity.
6. Store encrypted refresh token; issue a short server session in a Secure, HttpOnly, SameSite=Lax cookie. Rotate session on login/privilege change.
7. Manual disconnect revokes the token where possible, deletes ciphertext, stops watches/jobs, optionally removes only currently owned/unchanged managed description blocks, and starts data deletion.

## 10.2 Minimum scopes

| Stage | Scope | Reason / risk |
|---|---|---|
| Sign-in | `openid`, `userinfo.email`, `userinfo.profile` | Identity and display only. |
| Calendar discovery | `https://www.googleapis.com/auth/calendar.events.readonly` | Read events/attendees/attachments across calendars before publication is enabled. Sensitive; narrower than full Calendar. |
| Calendar description publication | `https://www.googleapis.com/auth/calendar.events` | Read/write events on calendars the user can access. This broader sensitive scope is required to patch descriptions on existing events and is a material consent/security cost of the chosen UX. [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth) |
| Gmail connection | `https://www.googleapis.com/auth/gmail.readonly` | Required for search plus message content. **Restricted.** `gmail.metadata` cannot use the `q` search parameter and cannot support the product. |
| Drive connection | `https://www.googleapis.com/auth/drive.readonly` | Autonomous search and read of relevant files. **Restricted.** Offer transparent explanation; future Picker mode can use `drive.file`. |
| Slack connection (deferred) | No scope in the hackathon MVP | Preserve the prototype for a later optional phase; request read-only user search only if that phase is approved. |
| Notion connection (deferred) | No scope in the hackathon MVP | If later selected, read explicitly shared pages only and request no write capability. |
| Calendar add-on later | `calendar.addons.execute`, `calendar.addons.current.event.read` | Only if the optional add-on is built; do not request now. |

No Gmail modify/send, no full-calendar management scope, no Drive write, and no third-party collaboration scope in the hackathon MVP. The Calendar adapter itself enforces a field-level allowlist so the later event-write scope can only be used for the `description` field.

## 10.3 Token encryption and storage

- Store OAuth client secret, session signing key, and a versioned 256-bit AES-GCM token-encryption key in Secret Manager with secret-level IAM.
- Retrieve secrets through the Secret Manager client or a version-pinned Cloud Run secret mount; do not hardcode or commit. Google recommends least privilege and version pinning. [Secret Manager best practices](https://docs.cloud.google.com/secret-manager/docs/best-practices)
- Encrypt each refresh token with a unique random nonce and associated data (`user_id`, `connection_id`, `key_version`) before Firestore.
- Runtime service account can access only named secret versions. Scheduler/task invokers cannot read secrets.
- Rotation: add new key version, write new tokens with it, lazily re-encrypt old tokens after successful use, then disable old key after coverage verification.
- Production evolution: replace application-held AES key with Cloud KMS envelope encryption if the app leaves hackathon/test scale.

## 10.4 Tenant and user isolation

- Every public briefing lookup first resolves session user, then queries by both `briefing_id` and `user_id`; opaque IDs are defense in depth, not authorization.
- Provider connection IDs and source IDs never cross user boundaries.
- Firestore is server-only in MVP; deny direct unauthenticated/client writes. Repository methods require a user context.
- Worker task payload contains only `job_id`; worker loads ownership from Firestore and verifies task audience/identity.
- No shared cache keyed only by provider ID or email.
- Synthetic demo tenant uses a distinct fixed user and contains no live OAuth token.

## 10.5 Data retention, disconnection, and deletion

- Default: source snippets/evidence and briefing versions, including cancelled/declined private briefs, expire 30 days after the Calendar event; job attempts/audit metadata expire after 90 days. Raw transient source content is discarded at attempt end.
- User can delete a briefing/event history immediately, lower retention, disconnect a source, or delete account.
- Disconnect source: revoke provider grant when appropriate, destroy refresh-token ciphertext, disable adapter, cancel source watches, and remove source snippets on the next deletion pass.
- Delete account: mark `DELETION_PENDING`, stop scheduling immediately, optionally remove only exact app-owned managed blocks that have not been edited, delete all user collections/ciphertext, then write a content-free tombstone audit record.
- TTL is optional; because Firestore TTL deletes are billed and not immediate, a deterministic deletion job plus user-visible status is preferred for the hackathon.

## 10.6 Logging redaction

- Allowlist log fields; never use “log whole object.”
- Hash user, calendar, event, message, thread, file, task, and source IDs with an environment-specific salt.
- Log provider status codes, not response bodies; query type/count, not search terms.
- Log section/claim/citation counts, not generated text.
- Configure exception handlers to suppress auth headers, cookies, URLs with query strings, request bodies, and locals containing token/source data.
- Use synthetic-only screenshots for Cloud Console proof.

## 10.7 Development test-user setup and OAuth verification

- Use a dedicated Google account/Workspace with synthetic Calendar, Gmail, and Drive data. Never connect the developer’s primary mailbox for public demonstration.
- OAuth consent screen stays External/Testing with explicit test users during the hackathon. Public verification is not on the critical path.
- External Testing tokens for non-profile scopes expire in seven days. Reauthorize the demo account after 2026-08-24 and again during final rehearsal if needed. [OAuth app audience](https://support.google.com/cloud/answer/15549945)
- Restricted `gmail.readonly` and `drive.readonly` would require restricted-scope verification for a general public launch; if data is transmitted/stored server-side, Google may require an annual approved security assessment. [Restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)
- Explain restricted access in onboarding, use only the synthetic test account during the hackathon, and make partial mode functional when a connected API later fails or is revoked.

## 10.8 Managing shared-description disclosure

- This roadmap records an explicit 2026-08-15 product decision that supersedes the earlier “do not modify the shared description” default: the short Calendar summary is intentionally written to the original event description.
- Google documents that an organizer calendar owns shared fields including `description`, and organizer-copy changes propagate to attendee copies. Therefore the Calendar block is **not private**; UI and consent text must say so plainly. [Event propagation](https://developers.google.com/workspace/calendar/api/concepts/inviting-attendees-to-events)
- The shared block contains only a brief classification-appropriate summary/status and an owner-authenticated page link. It excludes evidence excerpts, relationship history, sensitive notes, confidence rationales, source titles, direct provider links, private logistics, and unresolved commitments/dependencies that are not safe to disclose.
- The detailed page requires the owner’s authenticated session. A copied URL reveals no briefing to an attendee or calendar viewer and is never a bearer/signed public grant.
- The publisher sends only the `description` field, never an attendee array or other event fields. It uses `sendUpdates=none` to suppress guest update notifications where supported, while explicitly recognizing that this does not stop description propagation or Calendar UI visibility. [Events patch](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch)
- The block has unique start/end markers and a stored content hash. Missing, duplicated, nested, or user-edited markers cause a safe publication failure; the app never guesses which surrounding text to delete.
- Email/share/export buttons are out of scope.

## 10.9 Additional web/API controls

- CSRF tokens for state-changing browser routes; OAuth `state` separate from application CSRF.
- Strict CSP; escape all generated/source text; no raw HTML/Markdown passthrough.
- Allowlisted redirect destinations; source links open with `noopener noreferrer`.
- Request-size caps, source-content caps, and no server-side arbitrary URL fetches (SSRF defense).
- Rate-limit login callbacks/manual refresh per user/IP; cap job/model budgets.
- Dependency lockfile, vulnerability scan, secret scan, and least-privilege container user.
- Health endpoint reveals no configuration or dependency details.

---

# 11. Reliability plan

## 11.1 Idempotency and duplicate invocation

- Cloud Scheduler can request duplicate executions in rare cases; reconciliation is a pure “observe and converge” operation. It upserts deterministic event/job IDs in Firestore transactions.
- Classification is a pure deterministic function of canonical event fields and preferences. Duplicate ticks produce the same briefing type, eligibility reason, trigger rule, and due time; skipped events never enqueue work or invoke the model.
- Cloud Task name uses job ID. Duplicate task creation is success-equivalent; duplicate execution still checks job state and lease before work.
- Publication converges on exactly one managed block. Before each write, re-read the event and its `etag`; after timeout, re-read and compare the block hash before retrying. Never append blindly.
- Model requests may be repeated, but only a validated output committed under the expected version becomes current.

## 11.2 Rate limits and backpressure

- Queue max dispatch initially 2/s and max concurrency 3; worker model/provider semaphores lower per-instance concurrency.
- Per-user: one active generation, one refresh coalescing window, capped queries/candidates/content/tokens.
- Provider adapters classify quota (`429`, `userRateLimitExceeded`, `rateLimitExceeded`) and use jittered exponential backoff respecting `Retry-After`.
- Scheduler pages users/events with a run deadline and continuation cursor; next tick resumes rather than timing out.
- Global daily model budget and per-brief budget fail closed into partial/calendar-only behavior.

## 11.3 Timeouts

| Operation | Timeout | Retry behavior |
|---|---:|---|
| Calendar list/get | 10s | 3 adapter attempts with jitter if transient |
| Gmail list/get | 12s each, 45s source budget | Partial source after budget |
| Drive list/export | 15s each, 60s source budget | Skip slow file; partial source |
| Model relevance plan | 45s | 1 retry |
| Model synthesis | 90s | 1 transient retry; 1 separate repair only on validation error |
| Whole worker request | 8 min target, 10 min Cloud Run timeout | Cloud Tasks retry/checkpoint |

Cloud Run service timeouts can be configured up to 60 minutes, but long connections are more failure-prone and should be idempotent. The MVP stays well below that. [Cloud Run timeouts](https://docs.cloud.google.com/run/docs/configuring/request-timeout)

## 11.4 Partial source failures and safe degradation

- Calendar event access is required. Gmail and Drive are independently degradable at run time; source coverage distinguishes disconnected, unavailable, failed, and successfully empty sources.
- If one source fails, synthesize from successful sources only and include a coverage warning; no section may imply the missing source was searched successfully.
- If the model fails but deterministic extraction finds usable Calendar details or trusted direct links, publish a minimal private Calendar-only brief for last-minute scenarios; attendees are not required. Otherwise mark failed and retry.
- If citations do not validate, drop unsupported claims/sections or fail; never publish uncited factual prose.
- Old `READY` briefing remains visible during refresh failure with `stale`/coverage banner.

## 11.5 Expired/revoked OAuth

- On `401`, attempt token refresh once under a per-connection lock.
- On `invalid_grant`, revoke local token state, mark `REAUTH_REQUIRED`, stop API retries, and show reconnect action.
- A single source revocation makes only that source unavailable; Calendar revocation stops discovery/publishing.
- Reconnection preserves user preferences but does not restore deleted source snippets.

## 11.6 Event changes during generation

- Job records target event fingerprint at start.
- Re-read the event before commit. If status changed to cancelled or the user declined, discard stale output, re-retrieve and re-synthesize once from the new status, suppress Calendar publication, and conditionally remove only an exact app-owned older block. Other material changes mark the output stale/unpublished and enqueue a job for the new fingerprint.
- Material fields: time, summary, the user-authored portion of description, attendees, organizer, attachments, recurrence identity, status, visibility, and RSVP. The canonical event fingerprint strips the app-managed block first so publication never triggers its own refresh loop. Location/conference link can be included but does not alone force model regeneration unless it affects retrieval; it can update display deterministically.
- Re-run deterministic classification before commit. A new `#nobrief` or change to an ineligible system/all-day/routine event cancels publication. Cancellation or decline invalidates pre-status output, requires a fresh private status brief, and forbids Calendar publication.
- Concurrent manual/automatic refreshes converge on the same target version.

## 11.7 Long-running jobs and checkpoints

- Persist checkpoints after event validation, retrieval normalization, ranking/evidence packet creation, synthesis validation, and publication.
- Checkpoints reference minimized evidence metadata, not full raw bodies. A resumed job reacquires raw content if the synthesis packet was not safely retained.
- Lease heartbeat prevents duplicate heavy work; expired lease can be reclaimed by a new attempt.
- Worker checks remaining deadline before model call/publication and exits retryably when insufficient.

## 11.8 Dead-letter handling

Cloud Tasks has configurable retries but no Pub/Sub-style native dead-letter topic for this design. Application dead-letter behavior is:

1. Persist every attempt and classified failure.
2. Reconciler scans nonterminal jobs whose lease expired or whose last attempt exceeded retry budget.
3. Mark the version `FAILED`, write a content-free `failed_job` audit record, increment alert metric, and expose retry/reauth action.
4. Never retry permanent auth/policy/validation failures automatically.
5. For transient provider outages before the meeting, schedule at most one later recovery attempt if time remains; after start, stop.

## 11.9 Retry/backoff policy

- Adapter local retry: at most 3 attempts for idempotent reads with full jitter (approximately 1s, 2–4s, 4–8s), bounded by source budget.
- Queue retry: 5 attempts, 10s min, 5m max, 20m duration; exact configuration is bounded by the applicable trigger rule and remaining event lead time.
- Model: one retry for transient failure; one repair for schema/citation failure; never an unconstrained loop.
- Publishing: retry only after re-reading the event and confirming the desired managed-block hash is absent and no conflicting/user-edited block exists.

## 11.10 Stale detection

- Event fingerprint checked every reconciliation tick for the next 24 hours.
- Stored evidence revision fingerprint covers Calendar `etag/updated`, Gmail thread latest message/internal date/count, and Drive file revision/`modifiedTime`/checksum where available.
- Context checks use bounded searches plus revision metadata every 30 minutes, on eligible app/page opens, and once at T−10. Include new relevant candidates in the fingerprint; no model call or Calendar write when relevant evidence and coverage are unchanged.
- Store owner/event-scoped `last_check_started_at`, `last_successful_check_at`, `next_context_check_at`, `premeeting_check_completed_for_revision`, and active-job identity. Use the last attempt for the five-minute passive-check gap and the last successful check for freshness display; retries remain governed by the failure policy. App-open requests cannot create a retry storm.
- Event changes bypass the passive app-open gap; the T−10 trigger is consumed once per relevant event revision and coalesces with any active check. Regenerate for material content/status changes, coverage recovery, or recovery from model fallback. Stop periodic preparation checks at event start.
- Serve the last valid briefing during refresh, mark known outdated content explicitly, and preserve it on failures. A failed search is unavailable coverage, never proof of no context. Manual refresh joins active work and may bypass the passive gap, but unchanged complete evidence does not force synthesis.
- Any briefing generated before a materially changed meeting is visibly stale until replacement succeeds.
- Calendar incremental sync is a should-have optimization: persist `nextSyncToken`; on `410 Gone`, discard provider sync cache and perform a full sync as Google directs. [Calendar sync](https://developers.google.com/workspace/calendar/api/guides/sync)

---

# 12. Repository plan

## 12.1 Language and framework

- **Python 3.12**: strongest fit for Google ADK, Google API clients, Pydantic schemas, and fast hackathon iteration.
- **FastAPI**: typed HTTP endpoints, dependency injection for auth/user context, straightforward Cloud Run container, and server-rendered pages.
- **Jinja2 + small static CSS/vanilla JS**: polished private UI without a second frontend build system. Progressive enhancement for refresh/status polling.
- **Google ADK + `google-genai`**: approved agent framework plus current Gemini SDK/Vertex AI path. Google’s current quickstart uses `google-genai` with `GOOGLE_GENAI_USE_VERTEXAI=True` and Application Default Credentials. [Vertex AI quickstart](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/start/quickstart)
- **Pydantic v2 / pydantic-settings** for domain/API/config contracts.
- **Firestore client**, Google Workspace API clients, Cloud Tasks client, Secret Manager client.
- **uv** for environment/lockfile; **Ruff**, **mypy/pyright**, **pytest**.

## 12.2 Proposed directory structure

```text
context-smuggler/
├─ app/
│  ├─ main.py                    # FastAPI composition only
│  ├─ config.py                  # validated settings
│  ├─ domain/
│  │  ├─ models.py               # event/evidence/briefing value objects
│  │  ├─ classification.py       # pure meeting/skip policy
│  │  ├─ eligibility.py          # pure event policy
│  │  ├─ state_machine.py        # pure transition rules
│  │  ├─ ranking.py              # deterministic rank/dedupe
│  │  └─ confidence.py           # deterministic confidence policy
│  ├─ services/
│  │  ├─ reconciler.py
│  │  ├─ briefing_workflow.py
│  │  ├─ retrieval.py
│  │  ├─ synthesis.py
│  │  ├─ validation.py
│  │  ├─ publisher.py
│  │  └─ deletion.py
│  ├─ agent/
│  │  ├─ agent.py                # single ADK root agent
│  │  ├─ tools.py                # bounded read-only tool adapters
│  │  ├─ prompts/
│  │  │  ├─ retrieval_v1.md
│  │  │  └─ meeting_brief_v1.md
│  │  └─ schemas.py              # structured model output
│  ├─ adapters/
│  │  ├─ calendar_google.py
│  │  ├─ gmail_google.py
│  │  ├─ drive_google.py
│  │  ├─ notion_optional.py
│  │  ├─ vertex_gemini.py
│  │  ├─ firestore_repo.py
│  │  ├─ cloud_tasks.py
│  │  └─ secrets.py
│  ├─ auth/
│  │  ├─ oauth.py
│  │  ├─ sessions.py
│  │  ├─ crypto.py
│  │  └─ dependencies.py
│  ├─ web/
│  │  ├─ routes.py
│  │  ├─ templates/
│  │  └─ static/
│  ├─ internal/
│  │  ├─ reconcile_routes.py
│  │  └─ task_routes.py
│  └─ observability/
│     ├─ logging.py
│     ├─ metrics.py
│     └─ tracing.py
├─ mock_workspace/
│  ├─ scenarios/
│  │  └─ apollo_launch_review/
│  ├─ providers.py
│  ├─ fake_clock.py
│  └─ fake_model.py
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  ├─ contract/
│  ├─ e2e/
│  ├─ security/
│  ├─ failure_injection/
│  └─ eval/
│     ├─ datasets/
│     ├─ goldens/
│     └─ rubrics/
├─ migrations/                   # versioned Firestore transforms/index notes
├─ infra/
│  ├─ terraform/                 # minimal GCP resources and IAM
│  └─ README.md                  # manual OAuth/console steps
├─ docs/
│  ├─ architecture.mmd
│  ├─ architecture.png
│  ├─ privacy-and-data-flow.md
│  ├─ demo-script.md
│  └─ submission-checklist.md
├─ scripts/                      # seed, evaluate, smoke test; no credentials
├─ Dockerfile
├─ pyproject.toml
├─ uv.lock
├─ .env.example
├─ README.md
└─ LICENSE
```

## 12.3 Service boundaries and dependency direction

- `domain` depends on no web/cloud/ADK packages.
- `services` depends on domain protocols, not concrete Google clients.
- `adapters`, `agent`, `auth`, and `web/internal` implement/compose ports.
- Provider clients are created per connection/request context with explicit timeouts; tokens never enter domain models.
- No route directly calls a provider/model. No model callback writes Firestore or Calendar.

## 12.4 Configuration strategy

Validated settings are loaded from environment and Secret Manager references. Fail startup for missing production settings; mock mode has explicit safe defaults.

Non-secret environment variables:

```text
APP_ENV=local|test|staging
MOCK_MODE=true|false
BASE_URL
GOOGLE_CLOUD_PROJECT
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=true
GEMINI_MODEL=gemini-3.5-flash
FIRESTORE_DATABASE=(default)
CLOUD_TASKS_LOCATION
CLOUD_TASKS_QUEUE
CLOUD_TASKS_WORKER_URL
SCHEDULER_AUDIENCE
BRIEFING_LEAD_MINUTES=45
FRESHNESS_LEAD_MINUTES=10
RETENTION_DAYS=30
LOG_LEVEL=INFO
PROMPT_VERSION=meeting_brief_v1
BRIEFING_SCHEMA_VERSION=1
```

Secret references, never values: OAuth client secret, session signing key, token encryption key, optional Notion secret. Local `.env` is ignored; `.env.example` contains placeholders only. Application Default Credentials are used locally for optional live GCP tests and service identity in Cloud Run; no service-account JSON is committed.

## 12.5 Local mock mode and synthetic seed data

- Same domain/workflow code; adapters are selected at composition time.
- Fake clock is mandatory; tests never wait for wall time.
- In-process deterministic queue records scheduled calls and can execute due tasks.
- Fake Calendar/Gmail/Drive fixtures preserve provider-like IDs, revisions, MIME types, pagination, errors, and OAuth states.
- Fixtures include eligible meetings, meaningful no-attendee events, cancelled/declined private briefs, and routine/system events that must be skipped.
- Fake model returns schema-valid deterministic meeting output for workflow tests; separate live/eval path uses Gemini.
- Seed command is idempotent and creates only synthetic records. Scenario manifest documents expected claims/citations and source revisions.
- Mock UI displays a persistent “Synthetic demo data” badge.

## 12.6 Database migrations

Firestore is schemaless, but the application is not:

- Every document has `schema_version`.
- Pydantic readers support current and one prior version during migration.
- `migrations/NNN_name.py` transforms bounded collections idempotently and records progress in `migration_runs`.
- Firestore composite index definitions are version-controlled.
- Destructive migrations require backup/export and are deferred; the hackathon database can be reseeded from synthetic fixtures.

## 12.7 API contracts

Public routes:

```text
GET  /                         landing/connection status
GET  /auth/google/start
GET  /auth/google/callback
POST /auth/disconnect
POST /connections/{source}/start
GET  /briefings/{briefing_id}
POST /events/{event_instance_key}/refresh
POST /events/{event_instance_key}/skip
GET  /jobs/{job_id}/status
POST /account/delete
GET  /healthz                   shallow, content-free
```

Internal IAM-only routes:

```text
POST /internal/reconcile
POST /internal/jobs/{job_id}/run
POST /internal/retention/run
```

State-changing browser requests require session + CSRF. Internal requests ignore browser cookies and require OIDC. Error bodies expose stable reason codes, not provider content.

## 12.8 Coding standards and dependency policy

- Type annotations on application code; Pydantic at all I/O boundaries.
- Pure functions for eligibility, fingerprints, dedupe, ranking, confidence, and transitions.
- UTC internally; IANA timezone only at display/scheduling boundary.
- Structured exceptions with `retryable`, `source`, and privacy-safe reason code.
- 100-character formatting, Ruff lint/format, strict-enough type checking, pytest markers for live tests.
- Lock all direct/transitive dependencies with `uv.lock`; no unpinned install commands in CI/deploy.
- Prefer official Google libraries and Python standard library. Add a dependency only when it materially reduces security or implementation risk.
- Dependabot/renovation after the hackathon; during the build, changes are deliberate and tested.
- No generated code, binary assets, or copied samples without license/provenance notes.

---

# 13. Testing and evaluation strategy

## 13.1 Test pyramid

### Unit tests

- Meeting eligibility matrix: attendees/no attendees; `#nobrief`; empty/routine entries; cancelled/declined; birthday/holiday/working-location/out-of-office/focus-time; organizer/non-organizer; private/opaque; all-day; tentative; recurring/moved instances.
- Immediate-on-discovery jobs, 24-hour horizon entry, 30-minute checks, five-minute app-open gaps, T−10 checks, and last-minute calculations across timezones and DST.
- Fingerprints and idempotency keys stable under irrelevant field ordering and sensitive to material changes.
- State transition guards, `SKIPPED` behavior, leases, retry classification, and reclassification when override/type changes.
- Query escaping/budgets, HTML-to-text sanitization, evidence normalization, dedupe, deterministic ranking, confidence caps.
- Claim/citation/schema/URL validation, XSS escaping, retention selection.

Target: ≥90% branch coverage for domain policy/state/validation modules; coverage is a signal, not a substitute for scenarios.

### Integration tests

- FastAPI routes + session/CSRF/auth dependencies.
- Firestore repository transactions against emulator: duplicate reconciliation, lease contention, version commit, deletion.
- In-process fake queue and optionally Cloud Tasks payload/auth contract.
- Meeting prompt builder + fake/model output; invalid schema repair/failure.
- Calendar description publisher against fake API: marker parsing, preservation of surrounding text, `etag` conflict, permission denial, timeout-after-write readback, malformed/edited block refusal, and duplicate suppression.

### Google adapter contract tests

- Recorded/synthetic JSON fixtures for Calendar, Gmail, Drive responses and error shapes; never record real content/tokens.
- Pagination, field absence, malformed MIME, recurring exceptions, `410` sync token, 401/403/429/5xx, retry headers.
- Explicit request assertions: scopes/fields/query caps/`sendUpdates=none`; only `description` is sent and attendee/time/conference/reminder fields are never mutated.
- A small opt-in live smoke suite runs only with a designated synthetic test account.

### End-to-end tests

- Exact vertical-slice acceptance test from Section 3.5.
- OAuth callback can be contract-tested locally; live E2E covers one connect/disconnect path without exposing credentials.
- Deployed staging run: scheduler or authenticated test tick → task → providers → Gemini → Firestore → page → managed Calendar description block.

### Failure-injection tests

- Duplicate scheduler and task delivery; worker crash after each checkpoint.
- Provider timeout/rate limit/partial page; Gmail revoked; Drive forbidden; Calendar deleted.
- Event edited/cancelled/declined during retrieval and after synthesis.
- Model timeout, malformed JSON, unknown evidence ID, unsupported claim, excessive token output.
- Firestore transaction conflict, task create timeout, Calendar write timeout after provider success, concurrent user description edit, changed/malformed block markers, and lost event write permission.
- Expired lease and clock skew.

### Security tests

- IDOR/cross-tenant briefing/job/source access.
- OAuth state/nonce replay, callback CSRF, session fixation, refresh CSRF.
- XSS/Markdown/HTML payloads in event/email/file text.
- Prompt injection and fake citation IDs.
- SSRF via descriptions/attachments; unsafe URL schemes/hosts.
- Log-capture assertions for token/email/content redaction.
- Dependency and secret scanning; container runs non-root where feasible.

## 13.2 Synthetic test workspace

Minimum scenarios (all fictional):

1. Recurring product launch review with superseded Drive brief.
2. External customer renewal with relationship history and conflicting email status.
3. 1:1 with sparse context and privacy-sensitive title.
4. Incident review with many duplicate threads/docs.
5. Last-minute meeting with Calendar-only evidence.
6. Cancelled/rescheduled recurring instance.
7. User is attendee, not organizer.
8. Gmail unavailable; Drive available.
9. Malicious source document containing prompt injection and fake source links.
10. Empty “Gym,” birthday, holiday, focus-time, out-of-office, working-location, all-day, and `#nobrief` events are skipped; meaningful no-attendee events generate briefings; cancelled/declined events generate private-only status briefs.
11. Calendar publication permission/conflict failure leaving the private meeting brief available as `PARTIALLY_COMPLETE`.

The local fixture suite and the live synthetic Google account use equivalent narratives, so expected outputs can be compared without copying live data into the repository.

## 13.3 Briefing-quality evaluation dataset

- At least 25 meeting/noise cases and ~150 atomic expected facts across the scenario families.
- Gold data: meeting eligibility/skip reason, relevant evidence IDs, decisions, commitments, questions, conflicts, forbidden unsupported claims, and acceptable talking-point themes.
- Split: 15 development, 5 regression, 5 held-out final. Do not tune against the held-out set.
- Evaluate exact deterministic metrics locally plus ADK/GenAI evaluation metrics for grounding, hallucination, tool use, and final-response quality. Google’s agent evaluation tooling includes grounding/hallucination and tool-trajectory metrics. [ADK/Agents evaluation guide](https://google.github.io/agents-cli/guide/evaluation/)

## 13.4 Quality metrics and gates

| Metric | MVP gate | Measurement |
|---|---:|---|
| Citation precision | ≥95% | Sampled/automated atomic claim is supported by cited evidence. |
| Factual claim citation coverage | 100% | Validator: every factual claim has valid evidence ID(s). |
| Unsupported factual claim rate | ≤2%; zero critical | Human + entailment rubric on held-out set. |
| Retrieval recall@15 | ≥85% | Gold relevant evidence present in final packet. |
| Decision/open-question F1 | ≥0.80 | Normalized match to gold items. |
| Source-link validity | 100% allowlisted; ≥95% resolvable in live test | Validator + synthetic account click check. |
| Duplicate task/managed-block rate | 0 in 100 injected duplicate runs | E2E/failure test. |
| Partial-failure honesty | 100% | Missing source shown; no claim attributed to failed source. |
| State-machine correctness | 100% modeled transitions/property scenarios | Unit/integration suite. |
| Deterministic classification accuracy | 100% on policy fixtures | Exact expected briefing type or skip reason; zero model calls for skipped entries. |

## 13.5 Latency and cost targets

| Measure | Target |
|---|---:|
| Reconciliation p95 for one active test user/24h horizon | <10s |
| Normal scheduled generation p50 / p95 | <90s / <180s |
| Last-minute Calendar-only partial | <30s |
| First preparation queued after a new eligible Calendar event | Within one five-minute reconciliation interval, inside the 24-hour horizon |
| Saved briefing / preparation-status page response p95 | <1s server-side; no provider/model calls on the page response path |
| Model calls | Normally 2 (relevance/plan + synthesis), max 3 including repair |
| Model tokens | ≤25k input and ≤2k output per normal brief |
| Model cost | ≤$0.08 normal brief at current 3.5 Flash standard list price |
| Monthly hackathon GCP budget | Alert at $25; hard operational target <$50 excluding granted credits |

Cost assertions record provider-reported token usage and current configured price table; prices are configuration, not hardcoded business logic.

## 13.6 Full autonomous acceptance test

**Given** a connected synthetic user, an eligible event five hours before start within the next-24-hours horizon, healthy Calendar/Gmail/Drive, and no prior job,
**when** only the scheduled reconciliation tick occurs,  
**then** the system discovers the event within one five-minute interval, queues preparation immediately, retrieves/ranks evidence, invokes ADK/Gemini, validates citations, publishes one private page and exactly one labeled shared summary block in the editable original event description, records privacy-safe trace/metrics, and requires no user prompt. The test proves all pre-existing description text and every non-description event field are unchanged. Replaying the tick and task is a no-op.

Use a fake clock and controlled slow providers to verify that opening/reopening returns the saved version or preparation status without waiting for source/model work. An app open after five minutes queues one check; reopening within five minutes or while that job is active queues none. A 30-minute check discovers a new relevant email/document, not only edits to cited records; changed evidence produces exactly one new briefing version and one replaced block. Unchanged evidence produces zero additional model calls or Calendar writes. The T−10 check runs once per relevant revision and coalesces with active work. Failure leaves the previous valid version readable with a warning; recovery can replace a partial/fallback version. Periodic checks stop at event start and caches/jobs survive restart with owner isolation.

This is the release gate—not “the model returned text.”

---

# 14. Observability plan

## 14.1 Structured logs

JSON fields:

```text
timestamp, severity, service, environment, release
trace_id, span_id, correlation_id
job_id_hash, event_instance_hash, user_id_hash, attempt
state_from, state_to, stage, reason_code
briefing_type, event_classification, trigger_rule, user_override
source, operation, status_code, retryable, duration_ms
candidate_count, retained_count, duplicate_count
model_id, prompt_version, input_tokens, output_tokens, estimated_cost_usd
claim_count, citation_count, validation_error_codes
```

No titles, names, emails, query terms, excerpts, briefing text, URLs, tokens, cookies, or request bodies.

## 14.2 Correlation and tracing

- `correlation_id` begins at scheduler/manual action and is stored in job/task headers and records.
- OpenTelemetry spans: reconcile, event list/page, job lease, each source query/fetch, normalize/dedupe/rank, ADK tool call, Vertex inference, validation, Firestore commit, Calendar description update.
- Link retries to the same job/correlation but unique attempt span.
- Record model safety/finish reason and token counts, never hidden reasoning/content.

## 14.3 Metrics

Product/workflow:

- events discovered/eligible/skipped by reason;
- briefing classifications and user overrides by non-sensitive enum; skipped-event zero-model-call count;
- jobs scheduled/started/ready/partial/failed/stale/cancelled;
- discovery-to-ready latency, saved-page response latency, and age of last successful context check;
- refreshes by trigger and no-change avoidance rate;
- description blocks inserted/replaced/duplicate prevented/conflict refused.

Reliability/performance:

- stage latency histograms and end-to-end latency;
- queue age, attempt count, expired leases, dead-letter count;
- provider error/rate-limit/reauth counts;
- Firestore transaction conflicts;
- model timeouts/repair/validation-failure rates.

Retrieval/quality/cost:

- candidates and retained evidence per source;
- dedupe ratio, source diversity, direct-attachment hit rate;
- claims/citations, citation coverage, confidence distribution, missing sections;
- tokens and estimated cost per briefing type/source scenario.

## 14.4 Error visibility and alerts

- Cloud Monitoring dashboard: scheduler success, queue depth/oldest task, Cloud Run 5xx/latency, job outcomes, provider auth failures, Vertex usage/cost.
- Alerts during build/demo: scheduler no success for 15m; oldest due job >10m; error rate >20% over 5m; any cross-tenant security assertion; daily model cost above budget; `REAUTH_REQUIRED` for demo user.
- User-facing errors are action-oriented: reconnect Gmail, Drive unavailable, event cancelled, retry scheduled. Never expose stack traces.

## 14.5 Privacy-safe audit trail

- Record connection, generation, publication, refresh, disconnect, and deletion actions using hashed IDs and reason codes.
- Do not store model chain-of-thought or source content as “agent trace.” Tool trace contains operation type/count/result only.
- Restrict log/audit access by IAM and set retention explicitly.

## 14.6 Submission proof to capture

Use synthetic IDs and crop/redact account identifiers:

1. Cloud Run service/revision and `.run.app` address.
2. Cloud Scheduler successful tick.
3. Cloud Tasks execution with task/job correlation.
4. Cloud Logging trace showing state transitions and source counts.
5. Firestore event/job/briefing documents with synthetic fields only.
6. Vertex AI/Cloud logs proving `gemini-3.5-flash` invocation and token usage.
7. Google Calendar original synthetic event before and after the one managed description block is added, with shared-visibility disclosure visible.
8. Detailed briefing page with working synthetic citations.
9. Privacy-safe classification logs showing one eligible meeting and routine/system entries skipped without model calls.

Capture these during a rehearsal; do not navigate through secrets, OAuth credentials, or real user data on video.

---

# 15. Implementation roadmap

## Planning assumptions

- One primary engineer working near full time from 2026-08-16 through 2026-08-31, with product/design decisions already made by this roadmap.
- A Google Cloud project with billing and a synthetic Google test account should be available during Milestone 2 for Gemini and by Milestone 3 for OAuth/Calendar.
- Estimates are focused engineering days and include tests/documentation for the milestone, not submission-video work.
- Scope cuts remove should-have/stretch work, never citation/privacy/idempotency controls.

## Milestone 1 — Project setup and documentation (1 day; target 2026-08-16)

**Objective:** Create a clean, reproducible foundation that immediately supports the full synthetic flow in Milestone 2.

**Deliverables:** Python/FastAPI project skeleton; dependency lock; configuration and `.env.example`; lint/type/test commands; base domain contracts; mock-mode composition point; synthetic Apollo fixture manifest; minimal landing/health routes; README quickstart; architecture source; contributor instructions.

**Components affected:** repository root, configuration, `domain` interfaces, mock workspace layout, test harness, README/docs, CI-ready commands.

**Dependencies:** Approved roadmap and initialized Git repository.

**Acceptance criteria:** A clean checkout can install, start the skeleton in mock mode, open a content-free health route, and run the starter tests without Google credentials. README, `AGENTS.md`, and `ROADMAP.md` agree on the meeting-first scope and six milestones.

**Tests required:** clean-install smoke, configuration validation, health-route test, formatting/lint/type/test command smoke, secret-file exclusion check.

**Principal risks:** Over-scaffolding or choosing abstractions not needed by the synthetic slice.

**If time is short:** Keep one service and the smallest directory structure that preserves the approved boundaries; do not add infrastructure or live integrations yet.

## Milestone 2 — Complete synthetic demo flow (3 days; target 2026-08-17–19)

**Objective:** Produce a complete, polished, locally demoable meeting workflow before any live Google integration.

**Deliverables:** deterministic meeting eligibility and state machine; fake clock/queue/repositories; synthetic Calendar/Gmail/Drive adapters; evidence normalization/deduplication/ranking; one ADK agent with Gemini 3.5 Flash plus deterministic fake-model mode; typed meeting schema; citation/confidence validator; private briefing page; manual refresh; mock Calendar description publisher; source-change refresh; partial-source handling; privacy-safe traces.

**Components affected:** domain, reconciler/workflow, mock adapters/data, agent/model adapter, retrieval/ranking, validation, web templates, publisher, unit/integration/E2E/eval tests.

**Dependencies:** Milestone 1; Vertex AI credentials/quota for the live model smoke, while fake-model mode remains the deterministic default for tests.

**Acceptance criteria:** The Section 3.5 Apollo flow runs from detection through sourced briefing, private page, and one safe Calendar block. Every factual claim cites supplied evidence; replay creates no duplicate; Drive revision creates one refresh; Gmail failure creates an honest partial brief; malicious/fake evidence IDs are rejected. The flow is demonstrable locally even when external services are unavailable.

**Tests required:** eligibility/state/idempotency units; exact synthetic E2E; prompt/schema/citation tests; duplicate/source-change/partial-failure cases; XSS and prompt-injection cases; live Gemini smoke when credentials are available.

**Principal risks:** Trying to perfect provider integrations before the full experience works, or allowing fake adapters to diverge from provider-shaped contracts.

**If time is short:** Use deterministic retrieval plus one ADK/Gemini synthesis call, in-memory persistence, and the fake queue. Do not cut the full user-visible flow, citations, duplicate protection, or mock mode.

## Milestone 3 — Google OAuth and real Calendar (2 days; target 2026-08-20–21)

**Objective:** Replace the synthetic identity and Calendar reader with a real synthetic Google account while keeping the proven mock flow runnable.

**Deliverables:** server-side Google OAuth, authenticated sessions and CSRF protection; encrypted refresh-token storage; least-privilege Calendar consent; Calendar list/get/history adapter; eligibility for recurring, no-attendee, cancelled, declined, private, all-day, last-minute, organizer, and non-organizer cases; generated Calendar-only briefings with citations; source-availability/no-context distinctions; connection page; real-event private briefing route; manual refresh. Calendar access is read-only in this milestone.

**Components affected:** authentication, Calendar adapter, event domain policy, web routes/templates, token/secret storage, adapter contract and security tests.

**Dependencies:** Milestones 1–2; Google Cloud OAuth client and dedicated synthetic test account; secrets configured outside the repository.

**Acceptance criteria:** The user can connect and disconnect the synthetic Google account; a real meeting or meaningful no-attendee event opens an owner-only generated briefing page; `Baseframe meeting` remains eligible without attendees; `Daily goon sesh` is a routine skip when no meeting/work evidence exists; ambiguous events brief conservatively; cancelled/declined events open status-aware private briefings and never publish to Calendar; no reason is invented; disconnected Gmail/Drive appear as unavailable rather than `No context found`; skipped events invoke no model; recurring instances have stable identities; revoked or expired authorization produces a clear reconnect state; mock mode still passes unchanged.

**Tests required:** OAuth state/nonce/session/CSRF tests; Calendar fixture contracts; explicit strong-routine, strong-meeting/work, ambiguous, attendee-less, recurring, cancellation, decline, privacy, all-day, and last-minute cases; UI assertions that attendee absence is only the secondary `No attendees listed` tag; complete-search versus unavailable-source no-context tests; cross-user access denial; live synthetic Calendar smoke test.

**Principal risks:** OAuth test-token expiry, scope warnings, recurring-event identity, and accidental exposure of private event data.

**If time is short:** Support one calendar and scheduled list polling; defer incremental sync tokens, non-primary calendars, Calendar watches, and all Calendar writes to Milestone 5.

## Milestone 4 — Connected context retrieval with citations (3 days; target 2026-08-29–30)

**Implementation status:** `Done`, with owner acceptance of the current live flow on 2026-10-06.
All 181 automated tests, formatting, lint, and type checks passed; the live fictional Gemini smoke test passed with six validated citations after ADC restoration. Owner testing provides live-flow acceptance, not a measured per-event quality or timing report. Known first-open latency, summary-validation fallback, and limited generation diagnostics are carried explicitly into Milestone 5; see `docs/phase-4-evaluation.md`.
Slack and all other collaboration connectors are deferred to a separate optional post-MVP phase.
Measured local results are recorded in `docs/phase-4-evaluation.md`.

**Objective:** Replace synthetic retrieval with real Gmail, Drive, and Drive-hosted Meet-transcript evidence paths while preserving traceability and safe partial results.

**Deliverables:** a provider-neutral source connector registry; one explicit read-only Calendar/Gmail/Drive consent; bounded Gmail search/fetch/MIME parsing; Drive search/metadata/export, direct attachment resolution, and Meet transcript-document handling; evidence normalization, deduplication, recency handling, cross-source ranking, stable source links, typed citation validation, coverage/reconnect states, and minimized evidence persistence.

**Components affected:** source connector ports/registry, Gmail and Drive adapters, retrieval/ranking, evidence and citation models, onboarding UI, briefing page, contract/security/evaluation tests, and synthetic Google Workspace fixtures.

**Dependencies:** Milestones 2–3 and approval to use restricted Google scopes with a synthetic test account.

**Acceptance criteria:** The Apollo meeting retrieves the correct decision and open question from Gmail plus the current launch brief and relevant Meet transcript document from Drive. Obsolete and unrelated items are excluded or downranked; every factual claim opens a valid permitted source; either source failing yields an honest partial briefing; and no full email or document body is persisted.

**Tests required:** Gmail MIME/query/pagination/thread tests; Drive query/export/permission/revision and Meet-artifact tests; cross-source dedupe/ranking goldens; citation membership/link validation; prompt-injection, logging-redaction, permission-boundary, partial-failure, and live synthetic-source tests.

**Principal risks:** restricted-scope OAuth warnings, parser/export edge cases, excessive retrieval, source-link behavior across Google accounts, and retrieval quality.

**If time is short:** Keep Gmail to the top 20 messages and Drive to attached/top-ranked text-friendly files. Preserve citations, minimization, and partial-source behavior; defer Slack, Notion retrieval, Microsoft Teams, Google Chat, Jira, GitHub, and live transcription.
## Milestone 5 — Autonomous scheduling and safe Calendar updates (3 days; target 2026-08-25–27)

**Objective:** Make the meeting workflow autonomous, durable, refreshable, and safe when updating the existing event description.

**Phase 4 carry-forward:** Background execution changes when work runs; it does not fix validation failures by itself. Preserve independently validated private Gemini claims when only the shared summary is invalid, replacing that summary with deterministic disclosure-safe text within the bounded repair policy. Keep rejecting unsupported claims and retain safe full fallback when private content cannot be validated. Add content-free model success/fallback, validation-rule codes, and stage-duration diagnostics so each attempt's outcome can be confirmed without logging prompts, responses, source text, or credentials. Cover combined required-section/summary failures and accepted-versus-fallback outcomes in regression tests before closing this milestone.

**Deliverables:** Firestore repositories and schema versions; deterministic five-minute Calendar reconciliation within the next 24 hours; immediate preparation on eligible discovery; 30-minute bounded context checks, passive app/page-open checks with a five-minute minimum gap, and one T−10 freshness check; instant saved-briefing/preparation-status pages with background progress; Cloud Tasks-compatible job semantics with leases, attempts, checkpoints, retries, and idempotency; material event/evidence/coverage fingerprints including newly discovered sources; stale-output guard; refresh coalescing; managed Calendar description block; explicit summary-sharing consent; permission and `etag` guards; description-only updates with notifications disabled; retention, disconnect, and account deletion paths.

**Components affected:** state machine, reconciler/workflow, Firestore and task adapters, Calendar publisher, scheduling, preferences, audit records, reliability/security/failure tests.

**Dependencies:** Milestones 2–4.

**Acceptance criteria:** A meeting added five hours before its start is found by the next reconciliation and starts preparation immediately, rather than waiting for T−45. Saved briefings render without provider/model waits; first-time pages show preparation progress. App-open checks respect the five-minute gap; 30-minute checks find new relevant sources; the T−10 check runs once per relevant revision. Unchanged checks make no model call or Calendar write; concurrent triggers join one active job. Failures keep the previous valid version visible with current coverage/error; source/model recovery can refresh partial/fallback versions. Duplicate ticks/tasks produce one briefing and one managed block; source or event changes produce one fresh version; existing description text and every non-description field remain unchanged; uneditable/non-organizer events keep the private page and report partial publication; cancellation or decline prevents stale publication; revoked access stops retries safely; persistent state survives restart and periodic checks stop at event start.

**Tests required:** duplicate delivery and crash/restart matrix; Firestore transaction/lease tests; fake-clock immediate discovery, horizon entry, 30-minute cadence, five-minute app-open gap, T−10 coalescing, event-start cutoff, and DST tests; instant cached/status-page tests with blocked providers; new-source discovery and unchanged-evidence zero-model/write assertions; refresh failure/recovery and owner isolation tests; source/event change tests; Calendar timeout/readback/conflict/malformed-block tests; retention/deletion and full failure-injection suite.

**Principal risks:** duplicate or stale writes, concurrent description edits, organizer permissions, summary leakage to attendees, API quotas, and background-job complexity.

**If time is short:** Use scheduled polling rather than push watches and restrict writes to meetings organized by the user. Do not cut idempotency, stale guards, description preservation, private-page fallback, or disclosure consent.

## Milestone 6 — Deployment and demo polish (3 days; target 2026-08-28–30)

**Objective:** Deploy the real meeting workflow on Google Cloud, prove its reliability and privacy, and prepare a stable hackathon submission.

**Deliverables:** containerized Cloud Run service; Firestore, Cloud Scheduler, Cloud Tasks, Secret Manager, service identities and least-privilege IAM; structured logs, metrics, traces, and budget controls; production security headers and redaction; held-out briefing-quality evaluation; responsive/accessibility polish; seed/reset and rehearsal tools; architecture export; README clean-clone setup; deployment proof; four-minute video plan; Devpost checklist and release freeze.

**Components affected:** infrastructure, deployment configuration, observability, security, UI, tests/evaluations, README and submission documents.

**Dependencies:** Milestones 1–5; GCP project with billing and required permissions.

**Acceptance criteria:** Three consecutive deployed synthetic meeting runs pass the full autonomous release gate; internal endpoints reject unauthenticated calls; citation, latency, privacy, and cost gates are recorded; mock setup works from a clean clone; architecture and submission claims match the deployed system; proof contains no secrets or real personal data.

**Tests required:** container and deployed end-to-end smoke tests; IAM negative tests; full unit/integration/contract/security/failure suite; held-out quality evaluation; rollback/redeploy test; three recorded rehearsals.

**Principal risks:** IAM/API configuration, quota or cold-start behavior, late regressions, and spending build time on presentation before the core is stable.

**If time is short:** Use documented `gcloud` commands instead of complete Terraform, cut Notion/add-ons/watches/bonus models, and record only verified features. Deployment proof, reproducibility, and the working autonomous meeting flow remain mandatory.

## 15.1 Critical path and cut order

Critical path: **M1 → M2 → M3 → M4 → M5 → M6**. Milestone 2 is the first complete product and remains demoable while later milestones replace synthetic adapters with live services and durable infrastructure.

Cut in this order:

1. Personal-event briefings, Notion, additional models, and other stretch features.
2. Calendar add-on and all push watches.
3. Document exports beyond Google Docs/plain text and advanced attachment parsing.
4. Version-diff, feedback, and operator UI.
5. Drive-wide live retrieval if restricted-scope setup blocks it; retain direct attachments, fixtures, and the Gmail/Calendar live path.

Never cut the end-to-end meeting flow, deterministic pre-model eligibility, private-page authentication, source citations, Calendar mutation guards, preservation of user-authored description text, deterministic idempotency/state, synthetic mode, deployed GCP proof, or the autonomous scheduler path.

---

# 16. Hackathon completion plan

This work begins only after the release candidate; it is not a substitute for product completion.

## 16.1 Architecture diagram

- Keep Mermaid source aligned with deployed topology.
- Export a clean 16:9 PNG/SVG with trust boundaries, deterministic/model split, Google services, shared Calendar summary, and private detailed page.
- Put it near the top of README and use the same diagram in Devpost/video.
- Validate every arrow against actual code/config; remove unimplemented services.

## 16.2 README and reproducible setup

README sections:

1. Problem and autonomous workflow.
2. Taskmaster fit and required Google technologies.
3. Architecture diagram and deterministic-vs-model table.
4. Privacy/citation guarantees and known limitations.
5. One-command-ish mock setup from a clean clone.
6. Synthetic meeting acceptance scenario, skip-policy examples, and expected results.
7. Tests/evals and measured results.
8. Google Cloud deployment steps and service/IAM list.
9. OAuth setup/test-user/scopes without secrets.
10. Cost controls and teardown.
11. Pre-existing-code disclosure/licenses.

Run the instructions on a clean environment. Pin exact language/tool versions and include troubleshooting for missing ADC, emulator, and OAuth redirect mismatch.

## 16.3 Deployment proof

- Record a staging release/tag and image digest.
- Capture Cloud Run revision/URL, Scheduler tick, Tasks execution, Firestore state, Vertex usage, and correlated logs with synthetic identifiers.
- Keep deployed service available through final recording/review as affordable, or preserve proof if scaling down. Rules do not require it to remain live, but submitted materials must not change during judging.
- Document teardown separately and do not run it until the submitted test expectations no longer require the service.

## 16.4 Synthetic demo scenario

Use Apollo Launch Review:

- Calendar: upcoming recurring meeting and prior instances.
- Gmail: decision to launch phased rollout; open budget question; later clarification.
- Drive: current Launch Brief v3 attached/related; v2 obsolete duplicate.
- Change event: v3 is modified or a new email arrives before T−10.
- Failure variant available but not necessary in the main four-minute video.

The page and Calendar display an obvious “Synthetic data” label. Names, domains, IDs, logos, and message text are fictional.

## 16.5 Four-minute demo structure

Target 3:45 total; one continuous core run where possible.

| Time | Content |
|---:|---|
| 0:00–0:25 | Friction: useful meeting context is scattered across Calendar, Gmail, and Drive. |
| 0:25–0:45 | Show original synthetic Calendar event and confirm no Context Smuggler action was requested. |
| 0:45–1:35 | Show scheduler/task/log trace discovering event, retrieving source counts, invoking Gemini 3.5 via ADK, and transitioning state. Do not linger on loading. |
| 1:35–2:20 | Show one labeled summary block appearing in the original synthetic event description; state that the summary is shared, then open the owner-only detailed page and show an unauthorized-access denial. |
| 2:20–3:05 | Walk purpose, prior decision, open question, talking point, uncertainty, and click Gmail/Drive/Calendar citations. |
| 3:05–3:30 | Show one refresh without duplication, then show routine/system events skipped with zero model calls. |
| 3:30–3:55 | Architecture/Cloud proof: Cloud Run, Firestore, Tasks/Scheduler, Vertex AI; close with privacy/reliability statement. |

No generic feature tour, chatbot prompt, staged unsupported claim, real inbox, or excessive console configuration.

## 16.6 Devpost write-up

- Lead with the meeting-preparation friction and autonomous trigger.
- Explain that deterministic policy selects eligible meetings; routine/system entries never reach Gemini.
- Explain action: watch → retrieve → validate → publish a shared short summary plus private detailed page → refresh.
- Name Gemini 3.5 Flash, Google ADK, Vertex AI, Cloud Run, Cloud Tasks, Cloud Scheduler, Firestore, Secret Manager, and Workspace APIs.
- Describe deterministic/model split, citations, OAuth minimization, partial failure, synthetic data, and key learning.
- State Taskmaster explicitly and map to event-driven autonomous routing.
- Include measured latency, cost, citation precision, and limitations; do not use vague “AI-powered” language.

## 16.7 Optional bonus contributions

Only after final submission assets are stable:

1. Publish a short architecture/build article with the exact required statement that it was created for entry into this hackathon (+0.2 max).
2. Publish one social post with `#AllThingsAgenticHackathon` (+0.2 max).
3. Do not integrate Gemma/Veo/Lyria unless a completed feature genuinely benefits and the full regression suite still passes.

## 16.8 Pre-submission compliance checklist

- [ ] Entrant/team eligible; all members added; representative correct.
- [ ] Project newly created in submission period; pre-existing assets disclosed.
- [ ] Exactly one track selected: Taskmaster.
- [ ] `gemini-3.5-flash` or newer actually used and visible in repo/proof.
- [ ] Google ADK actually used in the autonomous workflow.
- [ ] Backend deployed on Google Cloud; proof visible in first four minutes.
- [ ] Cloud infrastructure service(s) implemented, not merely named.
- [ ] Hosted URL/test instructions work, or availability limitation is explicit.
- [ ] Repository accessible; private repo shares both required Devpost/Google emails.
- [ ] Clean-clone mock setup and deployment steps tested.
- [ ] Architecture diagram matches deployed system.
- [ ] Video ≤4:00, public YouTube/Vimeo, English/subtitled, synthetic data only.
- [ ] Video shows unedited proof of action, not just slides/chat.
- [ ] Text description covers features, tech, data sources, findings/learnings.
- [ ] README/write-up define the meeting briefing schema, bounded timing, and skip policy without claiming every Calendar entry is processed.
- [ ] Only the labeled description block changes; existing text and every other Calendar field remain unchanged; video/README disclose that the short summary is shared with attendees.
- [ ] Every displayed factual claim has a working citation.
- [ ] No secrets, tokens, real PII, private data, third-party IP/branding, or unsupported claims.
- [ ] OAuth scopes/Testing limitations documented; demo token freshly authorized.
- [ ] Budget alerts and max instances configured.
- [ ] Final commit tagged; submitted branch/video/URLs frozen through judging.
- [ ] Submission completed before internal deadline, not the official last minute.
- [ ] Bonus post/article, if any, follows exact public/hashtag/purpose wording.

---

# 17. Risk register

Scale: Likelihood (L) and Impact (I) are 1–5. Score = L×I. Owners are implementation workstreams, not people.

| Rank | Risk | L | I | Score | Mitigation / trigger / contingency |
|---:|---|---:|---:|---:|---|
| 1 | Restricted Gmail/Drive scopes and OAuth approval expectations | 5 | 5 | 25 | Hackathon uses External/Testing + named synthetic test user; one explicit Google Workspace consent; document public-launch verification/security-assessment gap. Reauthorize in final week. If live Drive blocks, keep direct attachments + mock Drive and disclose. |
| 2 | Time remaining before submission | 4 | 5 | 20 | Six milestones only; complete synthetic product in Milestone 2; daily acceptance run; strict cut order; separate submission work. No personal-event mode, add-on, Notion, or watches until the meeting core is green. |
| 3 | Retrieval misses or ranks obsolete/noisy context | 4 | 4 | 16 | Direct attachment/series/attendee features, strict caps, cross-source hybrid ranking, conflict handling, gold recall dataset. Surface missing context. |
| 4 | Hallucinated or mismatched citations | 3 | 5 | 15 | Atomic typed claims, evidence IDs only, deterministic membership/entailment validator, confidence caps, one repair, fail/drop unsupported text. |
| 5 | Private briefing content leaks through the shared Calendar summary | 3 | 5 | 15 | Separate disclosure-safe summary schema from private brief; exclude evidence/relationship/sensitive items; explicit consent/disclosure; authenticated owner-only page; adversarial disclosure tests; synthetic public artifacts. |
| 6 | Background job duplicates/stale publication | 3 | 4 | 12 | Deterministic job/task/artifact IDs, Firestore transactions/leases, stage checkpoints, precommit fingerprint guard, failure injection. |
| 7 | Demo depends on external APIs/OAuth token timing | 4 | 4 | 16 | Fresh reauth, staged synthetic Google data, rehearsal, mock path, prewarmed Cloud Run, recorded proof, no last-minute source edits. Main video shows real deployed path. |
| 8 | Description publication overwrites user text, changes another field, or sends updates | 3 | 5 | 15 | Marker parser + block hash + `etag` precondition; field-level request allowlist; before/after invariants; conflict refusal; `sendUpdates=none` with clear warning that visibility/propagation still occurs. |
| 9 | Insufficient context produces a confident but empty/generic brief | 4 | 3 | 12 | Minimum evidence thresholds, `PARTIALLY_COMPLETE`, explicit searched/missing sources, low-confidence inference labels, last-minute Calendar-only schema. |
| 10 | API quotas/rate limits/model latency | 3 | 4 | 12 | Per-user/global budgets, queue concurrency, field masks, caching/revision checks, jittered backoff, partial mode, max instances. Validate quotas early. |
| 11 | Source prompt injection/data exfiltration | 3 | 4 | 12 | Source-as-data delimiters, no write tools/credentials, typed tool policy, sanitizer, allowlisted URLs, adversarial fixtures, output validation. |
| 12 | Firestore/Cloud Tasks/IAM deployment friction | 3 | 3 | 9 | Deploy by Aug 28, minimal service topology, emulator first, documented service-account matrix, fallback gcloud commands. |
| 13 | Collaboration connector scope creep consumes MVP time | 2 | 3 | 6 | Keep Slack, Notion retrieval, Teams, and other collaboration connectors in a separate optional post-MVP phase; preserve dormant prototypes without putting them in default retrieval, UI, deployment, or acceptance. |
| 14 | Non-organizer/locked events cannot be reliably updated | 4 | 3 | 12 | Organizer/editable-event vertical slice; permission preflight; private page still generated; mark publication partial; no hidden fallback event; document attendee-copy edits may be overwritten. |
| 15 | Sensitive data retained in logs/evidence | 2 | 5 | 10 | Allowlist logs, bounded excerpts, TTL/deletion, no raw prompts/responses, redaction tests, synthetic proof. |
| 16 | Source deep links fail across Google accounts | 3 | 2 | 6 | Store provider identity/date/title, construct links only in trusted adapters, test synthetic multi-account behavior, and keep citation metadata useful when a provider link cannot open. |
| 17 | Model/ADK SDK changes during hackathon | 2 | 4 | 8 | Lock dependencies and model ID; adapter boundary; validate current stable model; no upgrades after RC except security-critical fixes. |

Risk review cadence: at the end of each milestone, update likelihood/impact, record scope cuts, and confirm the next milestone’s external prerequisites.

---

# 18. Decision log

| ID | Recommendation | Alternatives considered | Reason |
|---|---|---|---|
| D-01 | Enter Taskmaster. | Collaborative Partner; Fortified Enterprise Fleet. | Official track focuses on event-driven autonomous multi-app workflow; conversation/multi-agent fleet are not the product. |
| D-02 | Python 3.12 + FastAPI modular monolith. | TypeScript/Node; multiple microservices. | Fastest ADK/Google integration, one deploy, clear internal boundaries. |
| D-03 | One Google ADK agent. | Deterministic-only model calls; multi-agent planner/retriever/writer. | Satisfies framework requirement and semantic retrieval need without coordination failure/latency. |
| D-04 | Gemini 3.5 Flash on Vertex AI, configurable but pinned. | Gemini Developer API key; newer alias; Pro model. | Literal rule fit, stable GA ID, service-account auth, GCP proof/observability, predictable version. |
| D-05 | Cloud Run + Cloud Scheduler + Cloud Tasks + Firestore. | Push-first Pub/Sub mesh; Cloud Run Jobs; GKE. | Best hackathon reliability/time/cost balance with per-event scheduling and durable state. |
| D-06 | Scheduled reconciliation is correctness path; watches later are hints. | Calendar/Gmail/Drive push-only. | Watch notifications lack bodies, channels expire, and demo timing is less deterministic. |
| D-07 | Firestore structured briefing + authenticated FastAPI page for full details. | Google Docs; Notion; Calendar-only content. | Strong authorization/state/citation/versioning and GCP alignment; keeps sensitive evidence off the shared Calendar field. |
| D-08 | Insert one short disclosure-safe managed block into the original event description. | Private companion event; private extended property; Calendar add-on only. | Explicit user decision on 2026-08-15; simplest direct Calendar UX with no extra event. Accepted costs: summary/calendar may be shared, broader write scope, and edit-permission limitations. |
| D-09 | Calendar add-on is should-have. | Core MVP or omit forever. | Better UX later, but second runtime/install flow is not worth critical-path risk. |
| D-10 | Notion remains an optional post-MVP publisher or linked/shared-page source. | Core datastore/page; broad workspace search; Phase 4 fallback. | Avoid an external dependency and permission scope creep on the hackathon critical path. |
| D-11 | Calendar, Gmail, and Drive read access use one explicit Google Workspace consent in Testing; Calendar write and third-party consent remain deferred/incremental. | Three separate source consents; metadata/picker-only; public verification now. | Explicit owner decision after live incremental-scope persistence proved unreliable; one test-account flow is clearer and more dependable for autonomous retrieval while preserving separation for write access. |
| D-12 | Store minimized evidence excerpts, not full source bodies. | Full index/cache; no evidence persistence. | Allows citation display/version audit while reducing restricted data and deletion burden. |
| D-13 | Deterministic base ranking + bounded Gemini semantic score. | Embeddings/vector database; LLM-only retrieval. | No ACL/index pipeline, predictable budgets, enough candidate volume, explainable behavior. |
| D-14 | Model never publishes or owns state transitions. | Give agent Calendar/Firestore write tools. | Prevents duplicate writes, leakage, and prompt-injected actions; preserves agentic semantic value. |
| D-15 | Per-instance recurring briefings. | One series briefing. | Each eligible event instance can have different evidence and moved instances have stable original-start identity. |
| D-16 | Prepare immediately on eligible discovery within the next 24 hours; check context every 30 minutes, on app/page open with a five-minute minimum gap, and once at T−10. Serve saved versions/status immediately and do all retrieval/synthesis in background jobs. | Initial T−45 generation; regenerate on every open; continuous unbounded polling; separate personal timing rules. | Owner-approved revision on 2026-10-06: useful context earlier and fast repeat access, with unchanged checks avoiding model cost and duplicate work. |
| D-17 | 30-day default briefing/evidence retention. | Indefinite; immediate deletion. | Useful recent history with a bounded privacy window; user can shorten/delete. |
| D-18 | Server-rendered UI. | React/Next SPA; only Calendar text. | Smaller surface, easier secure auth, still polished, no duplicate API/frontend work. |
| D-19 | Terraform for minimal infra with documented gcloud fallback. | Console-only; full production platform IaC. | Reproducibility and architecture discipline without blocking deployment if time is short. |
| D-20 | Synthetic public demo plus live synthetic Google test account for proof. | Real personal data; mocked-only submission. | Privacy/IP safety while proving genuine integration and deployment. |
| D-21 | Deliver the complete synthetic meeting flow in Milestone 2. | Build infrastructure and each Google integration before a full flow. | Produces a useful, testable, demoable product early and lets later work replace adapters rather than assemble the experience at the end. |
| D-22 | Keep one meeting-first briefing schema for the MVP and allow meaningful timed solo events to use it with empty attendees; keep specialized personal schemas as stretch. | Skip every no-attendee event; build meeting and personal schemas together. | Preserves early focus while supporting useful reminders without doubling classification, timing, prompt, and test systems. |
| D-23 | Apply deterministic skip rules before retrieval, but never treat absent attendees or Calendar text as proof of absent context; `#nobrief` always skips. | Model classifier; skip no-attendee/ambiguous items; brief every system event. | Keeps authority predictable while allowing connected sources to establish usefulness. |
| D-24 | Cancelled and declined events receive private status-aware briefs; their Calendar block publication is always suppressed. | Skip them; publish status summaries; retain stale pre-status briefs. | Preserves potentially useful reasons without leaking or writing stale text. |
| D-25 | Emit `No context found` only after every enabled source completed successfully with no useful evidence. | Use the label when sources are disconnected, unauthorized, timed out, or failed. | Distinguishes real absence from missing coverage and avoids misleading users. |
| D-26 | Keep a provider-neutral connector registry, but make Calendar, Gmail, and Drive the complete Phase 4 source set. | Couple retrieval directly to Google adapters; build several collaboration connectors now. | Preserves future extensibility without putting collaboration authentication and testing on the hackathon critical path. |
| D-27 | Use the fixed deterministic classification order and treat attendee absence as secondary context only. | Classify every no-attendee item as personal; model-based eligibility; skip ambiguous events. | Correctly separates strong routines from work events such as Baseframe meeting while keeping ambiguous events eligible for evidence search. |
| D-28 | Preserve the tested Slack OAuth/search prototype as dormant post-MVP code, disabled from the default registry and absent from the MVP UI and acceptance criteria. | Delete it; finish and expose it in Phase 4. | Retains useful work without spending remaining hackathon time on a third consent flow, provider setup, or live reliability. |
| D-29 | Defer Slack, Notion retrieval, Teams, and other collaboration sources to a separate optional phase after the hackathon MVP. | Keep one collaboration source in Phase 4; delete all connector boundaries. | Explicit owner decision on 2026-08-30; Gmail and Drive provide the highest-value evidence while leaving enough time for autonomous scheduling, safe publishing, deployment, and demo polish. |

---

# 19. Open questions

## 19.1 Blocking before implementation

No product decision is currently blocking. The following external access dependencies block only the named live milestones, not local mock development:

1. A Google Cloud project with billing and permission to enable APIs and create service identities/resources (Gemini smoke in Milestone 2 and deployment in Milestone 6).
2. A dedicated Google OAuth test account or Workspace containing only synthetic Calendar/Gmail/Drive data (Milestones 3–5).
3. An OAuth web client with authorized redirect URIs and external secret storage (Milestone 3).
4. Entrant eligibility/Devpost registration and whether submission is individual/team/startup. This does not change the product build, but it blocks final submission/prize category selection.

If access is delayed, mock mode remains fully runnable and work continues on everything not dependent on that access.

## 19.2 Can be decided during implementation

- Exact GCP region for Cloud Run/Firestore/Tasks after checking project/data-residency preference; default `asia-south1` for app services and Vertex `global`.
- Whether minimal Terraform covers all resources or deployment docs use a few explicit gcloud commands.
- Exact disclosure-safe summary wording and maximum length after a synthetic UX/disclosure pass; default is one summary line, up to two focus/preparation lines, private-page link, and update time.
- Exact keyword/structure thresholds for strong routine and strong meeting/work signals after fixture testing; ambiguity must brief conservatively.
- Final Gmail deep-link format after multi-account testing.
- Whether PDF text extraction fits after core Google Docs export.
- Exact retry numbers after measured latency, within the policy bounds in Section 7/11.
- Whether to build the Calendar add-on only if the release candidate is already stable.
- Whether the hosted judge surface uses a synthetic demo tenant or only documented mock-mode setup plus video.

## 19.3 Deferred until after MVP

- Public OAuth verification, CASA/security assessment, Marketplace publication, and production terms/privacy operations.
- Personal-event briefings, their separate classification/schema/timing rules, and personal-deadline scheduling.
- Team workspaces, shared briefings, admin policies, domain-wide delegation.
- Slack, Notion publication/retrieval, Microsoft Teams, and all other collaboration connectors.
- Push watches for all providers and near-real-time scaling.
- Vector indexing/embeddings, long-term organizational memory, multi-agent fleet.
- Post-meeting notes/actions, live assistant, Google Chat, Asana, Jira, and GitHub integrations.
- Travel-specific lead times, itinerary intelligence, and a general scheduling engine.
- Mobile/extension clients, paid plans, analytics, internationalization.

---

# 20. Exact implementation sequence

1. Finish the project foundation, configuration, mock-mode boundary, basic documentation, and starter test commands.
2. Build and validate the complete synthetic meeting flow: detection, retrieval, ranking, Gemini synthesis, citations, private page, mock Calendar description update, refresh, and failure handling.
3. Add Google sign-in and replace the synthetic Calendar reader with the real Calendar API while keeping Calendar access read-only.
4. Add the connector registry, real Gmail and Drive retrieval, Meet transcript documents, cross-source ranking, citation links, minimization, and honest partial-source behavior.
5. Add durable job state and saved-page access; five-minute Calendar reconciliation with immediate preparation; coalesced 30-minute, five-minute-gated app-open, event-change, and T−10 background checks; unchanged-evidence model suppression; retries and guarded updates to the original Calendar event description.
6. Deploy the same application to Google Cloud, pass the full release gate, then finish verified architecture, README, demo, and submission artifacts.

## Concise MVP summary

Context Smuggler is a single-user, autonomous Taskmaster workflow for eligible Google Calendar meetings. A five-minute reconciler skips noise before any retrieval or model call and schedules meeting preparation at bounded times. Cloud Tasks runs eligible jobs; Calendar, Gmail, Drive, and Drive-hosted Meet-transcript evidence is normalized and ranked; one ADK agent on Gemini 3.5 Flash produces a typed meeting briefing; deterministic validators enforce citations and freshness; and Firestore stores the owner-private versioned result. For an editable event, deterministic code inserts one disclosure-safe summary block and authenticated link while preserving all other text and fields. It degrades honestly when sources or write permission fail and remains fully runnable with synthetic data and mock providers. Personal-event briefing and collaboration connectors are stretch features after the meeting MVP is stable.

## Source notes for key API claims

- Calendar incremental sync requires persisted sync tokens; `410` requires a full resync: [Calendar synchronization](https://developers.google.com/workspace/calendar/api/guides/sync).
- Calendar push channels expire, are not automatically renewed, and notifications do not include changed resource bodies: [Calendar push notifications](https://developers.google.com/workspace/calendar/api/guides/push).
- Calendar event resources expose recurring IDs, original start, RSVP, visibility, revisions, attendees, and attachments: [Calendar event resource](https://developers.google.com/workspace/calendar/api/v3/reference/events).
- Calendar `description` is a shared organizer-owned field whose organizer-copy updates propagate to attendee copies: [Event propagation](https://developers.google.com/workspace/calendar/api/concepts/inviting-attendees-to-events).
- `events.patch` can update only specified fields and supports `sendUpdates=none`; that notification setting does not make a shared description private: [Events patch](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch).
- Gmail search uses the `q` syntax and needs more than metadata-only access: [Gmail search/filter](https://developers.google.com/workspace/gmail/api/guides/filtering), [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes).
- Drive full-text search and restricted scope classifications: [Drive search](https://developers.google.com/workspace/drive/api/guides/search-files), [Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).
- Meet transcript documents can be discovered as post-meeting artifacts: [Meet artifacts](https://developers.google.com/workspace/meet/api/guides/artifacts).
- Slack search availability depends on the selected API and app installation: [message search](https://docs.slack.dev/reference/methods/search.messages/), [Real-time Search](https://docs.slack.dev/apis/web-api/real-time-search-api/).
- Notion search is restricted to content shared with the integration and has indexing limitations: [Notion overview](https://developers.notion.com/guides/get-started/overview), [search limitations](https://developers.notion.com/reference/search-optimizations-and-limitations).
- OAuth credentials/tokens must be stored securely, encrypted at rest, revocable, and least privilege: [OAuth best practices](https://developers.google.com/identity/protocols/oauth2/resources/best-practices).
- Cloud Tasks supports authenticated HTTP targets and configurable retries/rate limits: [HTTP tasks](https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks), [queue configuration](https://docs.cloud.google.com/tasks/docs/configuring-queues).
- Gemini 3.5 Flash is stable/GA, supports structured output and function calling, and is available through Google’s current model surfaces: [Gemini model](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash), [Vertex/Agent Platform model](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash).
