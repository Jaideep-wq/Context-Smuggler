# Synthetic workspace

This directory contains fictional provider-shaped data used for local development, automated tests, screenshots, and the public demo. It must never contain copied personal Calendar, Gmail, or Drive data.

`apollo_launch_review/manifest.json` is the canonical first scenario. It fixes the clock, identifies the meeting and source records, and records the expected evidence and Calendar-update invariants. Milestone 2 will add executable synthetic provider adapters around this manifest.
