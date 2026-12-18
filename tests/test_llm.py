import pytest

from regassist.llm import MOCK_REPLIES, MockModel, OpenAICompatibleModel, load_settings, make_model, resolve_api_key
from regassist.model_alone import ArticleClaims
from regassist.reader import MessageFields

SETTINGS = {
    "use": "local",
    "local": {"base_url": "http://localhost:11434/v1", "model": "qwen3.5:2b", "temperature": 0},
    "hosted": {"base_url": "https://api.example.com/v1", "model": "some-model", "api_key_env": "TEST_HOSTED_KEY"},
}


def test_without_a_settings_file_the_mock_runs(tmp_path):
    assert load_settings(tmp_path / "missing.toml") == {"use": "mock"}
    assert isinstance(make_model({"use": "mock"}), MockModel)


def test_the_settings_choose_the_model_and_the_code_stays_the_same(tmp_path):
    local = make_model(SETTINGS, env_file=tmp_path / ".env")
    assert isinstance(local, OpenAICompatibleModel) and local.name == "qwen3.5:2b"
    assert isinstance(make_model(SETTINGS, use="mock"), MockModel)


def test_the_key_comes_from_the_environment_or_env_never_from_the_settings(tmp_path, monkeypatch):
    monkeypatch.delenv("TEST_HOSTED_KEY", raising=False)
    env_file = tmp_path / ".env"
    with pytest.raises(ValueError, match="TEST_HOSTED_KEY"):
        resolve_api_key(SETTINGS["hosted"], env_file)
    env_file.write_text("# a comment\nTEST_HOSTED_KEY='from-dotenv'\n")
    assert resolve_api_key(SETTINGS["hosted"], env_file) == "from-dotenv"
    monkeypatch.setenv("TEST_HOSTED_KEY", "from-environment")
    assert resolve_api_key(SETTINGS["hosted"], env_file) == "from-environment"
    assert make_model(SETTINGS, use="hosted", env_file=env_file).name == "some-model"


def test_a_profile_the_settings_dont_define_is_an_error():
    with pytest.raises(ValueError, match="no \\[cloud\\] table"):
        make_model({"use": "cloud"})


def test_the_example_settings_parse_and_choose_the_mock():
    from regassist.llm import REPOSITORY_ROOT
    settings = load_settings(REPOSITORY_ROOT / "settings.example.toml")
    assert settings["use"] == "mock"
    assert "api_key" not in settings["hosted"], "a settings file names the key's variable, never the key"


def test_the_mock_answers_are_valid_against_their_schemas():
    MessageFields.model_validate(MOCK_REPLIES["MessageFields"])
    ArticleClaims.model_validate(MOCK_REPLIES["ArticleClaims"])
    reply = MockModel().complete([], schema=MessageFields.model_json_schema())
    assert MessageFields.model_validate_json(reply.content).category == "sittings"
