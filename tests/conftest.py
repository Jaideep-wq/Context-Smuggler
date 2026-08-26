"""Global pytest isolation from developer-specific local configuration."""

from context_smuggler.config import Settings

# Tests must use safe defaults and explicit values even when a developer has a live .env.
Settings.model_config["env_file"] = None
