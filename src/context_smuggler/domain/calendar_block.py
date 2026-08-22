"""Pure helpers for the one managed Calendar description block."""

import re

START_MARKER = "<!-- CONTEXT_SMUGGLER_START -->"
END_MARKER = "<!-- CONTEXT_SMUGGLER_END -->"
BLOCK_PATTERN = re.compile(
    rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
    flags=re.DOTALL,
)


class MalformedManagedBlock(ValueError):
    """Raised when markers cannot be changed without risking user text."""


def extract_managed_block(description: str) -> str | None:
    starts = description.count(START_MARKER)
    ends = description.count(END_MARKER)
    if starts != ends or starts > 1:
        raise MalformedManagedBlock("Calendar description has malformed managed block markers")
    match = BLOCK_PATTERN.search(description)
    if starts == 1 and match is None:
        raise MalformedManagedBlock("Calendar description has reversed managed block markers")
    return match.group(0) if match else None


def strip_managed_block(description: str) -> str:
    block = extract_managed_block(description)
    if block is None:
        return description
    without = description.replace(block, "", 1)
    return without[:-2] if without.endswith("\n\n") else without


def replace_managed_block(description: str, new_block: str) -> str:
    existing = extract_managed_block(description)
    if existing is None:
        separator = "" if not description else "\n\n"
        return f"{description}{separator}{new_block}"
    return description.replace(existing, new_block, 1)
