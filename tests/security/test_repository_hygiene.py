from pathlib import Path

REQUIRED_IGNORES = {
    ".env",
    "client_secret*.json",
    "credentials*.json",
    "service-account*.json",
    "token*.json",
}


def test_sensitive_local_files_are_ignored() -> None:
    repository_root = Path(__file__).resolve().parents[2]
    ignored_patterns = {
        line.strip()
        for line in (repository_root / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }

    assert REQUIRED_IGNORES <= ignored_patterns


def test_environment_example_contains_placeholders_not_secrets() -> None:
    repository_root = Path(__file__).resolve().parents[2]
    example = (repository_root / ".env.example").read_text(encoding="utf-8")

    assert "MOCK_MODE=true" in example
    assert "GOOGLE_CLOUD_PROJECT=\n" in example
    assert "GOOGLE_OAUTH_CLIENT_SECRET=\n" in example
    assert "SLACK_CLIENT_ID=\n" in example
    assert "SLACK_CLIENT_SECRET=\n" in example
    assert "SESSION_SECRET=\n" in example
    assert "TOKEN_ENCRYPTION_KEY=\n" in example
    assert "private_key" not in example.lower()
