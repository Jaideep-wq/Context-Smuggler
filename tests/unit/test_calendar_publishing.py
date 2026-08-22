from context_smuggler.domain.calendar_block import (
    END_MARKER,
    START_MARKER,
    MalformedManagedBlock,
    extract_managed_block,
    replace_managed_block,
    strip_managed_block,
)


def test_managed_block_preserves_user_text_and_replaces_in_place() -> None:
    original = "Owner agenda\n- budget\n- readiness"
    first = replace_managed_block(original, f"{START_MARKER}\nversion one\n{END_MARKER}")
    second = replace_managed_block(first, f"{START_MARKER}\nversion two\n{END_MARKER}")

    assert strip_managed_block(second) == original
    assert second.count(START_MARKER) == 1
    assert "version one" not in second
    assert "version two" in second


def test_malformed_or_duplicate_markers_are_refused() -> None:
    malformed = f"user text\n{START_MARKER}\nmissing end"

    try:
        extract_managed_block(malformed)
    except MalformedManagedBlock:
        pass
    else:
        raise AssertionError("Malformed managed markers were accepted")


def test_reversed_markers_are_refused() -> None:
    reversed_markers = f"user text\n{END_MARKER}\nwrong order\n{START_MARKER}"

    try:
        extract_managed_block(reversed_markers)
    except MalformedManagedBlock:
        pass
    else:
        raise AssertionError("Reversed managed markers were accepted")
