"""Explicit synthetic-only smoke test for ADK with Gemini on Vertex AI."""

from __future__ import annotations

import argparse
import asyncio

from context_smuggler.agent.readiness import check_gemini_readiness
from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.services.runtime import DemoRuntime


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check or exercise the Gemini path using only checked-in synthetic data."
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help="Make one Vertex AI model call through the complete synthetic workflow.",
    )
    return parser


async def _run_smoke(settings: Settings) -> None:
    synthetic_settings = settings.model_copy(update={"mock_mode": True})
    runtime = DemoRuntime(synthetic_settings, build_providers(synthetic_settings))
    briefing = await runtime.run_autonomous_cycle()
    if briefing is None:
        raise RuntimeError("Synthetic workflow did not produce a briefing")
    print("Gemini synthetic smoke test passed.")
    print(f"Briefing version: {briefing.version}")
    print(f"Validated citations: {len(briefing.citations)}")
    print(f"Publication status: {briefing.publication_status.value}")


def main() -> int:
    args = _parser().parse_args()
    settings = Settings()
    readiness = check_gemini_readiness(settings)
    print(f"Model mode: {readiness.model_mode}")
    print(f"Model: {readiness.model}")
    print(f"Location: {readiness.location}")
    print(f"Google Cloud project configured: {readiness.project_configured}")
    print(f"Application Default Credentials available: {readiness.adc_available}")
    if readiness.issues:
        for issue in readiness.issues:
            print(f"Not ready: {issue}")
        return 1
    if not args.run:
        print("Gemini configuration is ready. Add --run to perform one synthetic model call.")
        return 0
    asyncio.run(_run_smoke(settings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
