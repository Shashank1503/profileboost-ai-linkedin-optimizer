from app.config import Settings, get_settings


def test_provider_from_env():
    settings = get_settings()
    assert settings.llm_provider == "fake"


def test_safe_llm_model_strips_account_id_from_bedrock_arn():
    # A Bedrock inference-profile ARN embeds the 12-digit AWS account id. The
    # unauthenticated /health endpoint reports safe_llm_model, which must not
    # leak it.
    arn = (
        "arn:aws:bedrock:us-east-1:123456789012:inference-profile/"
        "us.meta.llama3-1-70b-instruct-v1:0"
    )
    s = Settings(llm_provider="bedrock", bedrock_model_id=arn)
    assert "123456789012" not in s.safe_llm_model
    assert s.safe_llm_model == "us.meta.llama3-1-70b-instruct-v1:0"


def test_safe_llm_model_passes_through_plain_model_id():
    s = Settings(llm_provider="ollama", llm_model="llama3.1")
    assert s.safe_llm_model == "llama3.1"


def test_allowed_hosts_list_parses_comma_separated():
    s = Settings(allowed_hosts="localhost, 127.0.0.1 ,example.test")
    assert s.allowed_hosts_list == ["localhost", "127.0.0.1", "example.test"]


def test_app_data_dir_override(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "custom"))
    get_settings.cache_clear()
    settings = get_settings()
    assert str(settings.app_data_dir).endswith("custom")
    assert settings.db_path.name == "engine.db"
    assert settings.uploads_dir.name == "uploads"
    get_settings.cache_clear()
