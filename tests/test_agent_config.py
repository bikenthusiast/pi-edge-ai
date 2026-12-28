"""Tests for the provider settings. No SDK, no network."""

from __future__ import annotations

import pytest

from edge.agent.config import ConfigError, load_settings

KEY = "secret-key"
AZURE = f"""\
EDGE_AGENT_PROVIDER=azure
AZURE_FOUNDRY_BASE_URL=https://example.services.ai.azure.com/openai/v1
AZURE_FOUNDRY_DEPLOYMENT=Mistral-Large-3
AZURE_FOUNDRY_API_KEY={KEY}
"""
BEDROCK = """\
# comments and blank lines are fine

BEDROCK_BASE_URL=https://bedrock-mantle.us-east-1.api.aws/v1/
BEDROCK_MODEL=mistral.mistral-large-3-675b-instruct
BEDROCK_API_KEY=abc=def==
"""


@pytest.fixture
def config_dir(tmp_path):
    for name, text in (("azure", AZURE), ("bedrock", BEDROCK)):
        path = tmp_path / f"{name}.env"
        path.write_text(text)
        path.chmod(0o600)
    return tmp_path


def test_azure_is_the_default(config_dir):
    settings = load_settings(env={}, config_dir=config_dir)
    assert settings.provider == "azure"
    assert settings.model == "Mistral-Large-3"
    assert settings.api_key == KEY


def test_environment_selects_the_provider(config_dir):
    settings = load_settings(env={"EDGE_AGENT_PROVIDER": "bedrock"},
                             config_dir=config_dir)
    assert settings.provider == "bedrock"
    assert settings.base_url == "https://bedrock-mantle.us-east-1.api.aws/v1"
    assert settings.api_key == "abc=def=="


def test_argument_beats_environment(config_dir):
    settings = load_settings("azure", env={"EDGE_AGENT_PROVIDER": "bedrock"},
                             config_dir=config_dir)
    assert settings.provider == "azure"


def test_environment_value_beats_file(config_dir):
    settings = load_settings(env={"AZURE_FOUNDRY_DEPLOYMENT": "other"},
                             config_dir=config_dir)
    assert settings.model == "other"


def test_works_without_a_file(tmp_path):
    env = dict(line.split("=", 1) for line in AZURE.splitlines())
    assert load_settings(env=env, config_dir=tmp_path).api_key == KEY


def test_key_is_not_in_the_repr(config_dir):
    assert KEY not in repr(load_settings(env={}, config_dir=config_dir))


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644])
def test_rejects_readable_key_file(config_dir, mode):
    (config_dir / "azure.env").chmod(mode)
    with pytest.raises(ConfigError, match="chmod 600"):
        load_settings(env={}, config_dir=config_dir)


def test_names_missing_variables(tmp_path):
    with pytest.raises(ConfigError, match="AZURE_FOUNDRY_API_KEY"):
        load_settings(env={}, config_dir=tmp_path)


def test_rejects_unknown_provider(config_dir):
    with pytest.raises(ConfigError, match="azure, bedrock"):
        load_settings("gcp", env={}, config_dir=config_dir)


def test_rejects_file_of_another_provider(config_dir):
    (config_dir / "bedrock.env").write_text(AZURE)
    with pytest.raises(ConfigError, match="meant for 'azure'"):
        load_settings("bedrock", env={}, config_dir=config_dir)


def test_rejects_plain_http(config_dir):
    with pytest.raises(ConfigError, match="https"):
        load_settings(env={"AZURE_FOUNDRY_BASE_URL": "http://example.com/v1"},
                      config_dir=config_dir)


def test_broken_line_does_not_leak_its_content(config_dir):
    (config_dir / "azure.env").write_text(KEY)
    with pytest.raises(ConfigError) as error:
        load_settings(env={}, config_dir=config_dir)
    assert KEY not in str(error.value)
    assert "azure.env:1" in str(error.value)
