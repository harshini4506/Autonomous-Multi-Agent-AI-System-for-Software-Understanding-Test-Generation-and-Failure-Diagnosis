import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    APP_NAME: str = "Autonomous Multi-Agent AI Testing & Self-Healing Platform"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    API_PREFIX: str = "/api"

    # Storage paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    REPOS_DIR: Path = DATA_DIR / "repositories"
    WORKSPACES_DIR: Path = DATA_DIR / "workspaces"
    EVIDENCE_DIR: Path = DATA_DIR / "evidence"
    REPORTS_DIR: Path = DATA_DIR / "reports"

    # Database
    DATABASE_URL: str = f"sqlite+aiosqlite:///{DATA_DIR / 'platform.db'}"

    # LLM Settings
    LLM_PROVIDER: str = "mock"  # "mock", "openai", "anthropic", "ollama", "custom"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-20241022"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "codellama"
    CUSTOM_API_BASE: str = ""
    CUSTOM_API_KEY: str = ""
    CUSTOM_MODEL: str = ""

    # Execution & Sandboxing
    TEST_TIMEOUT_SECONDS: int = 60
    MAX_FILE_SIZE_BYTES: int = 10000 * 1024 * 1024  # 10000 MB max per file
    MAX_REPO_ZIP_BYTES: int = 10000 * 1024 * 1024  # 10000 MB max zip
    MAX_REPAIR_ITERATIONS: int = 3
    ISOLATION_MODE: str = "subprocess"  # "subprocess", "docker"

    # Benchmarking
    BENCHMARK_SEED: int = 42

    model_config = SettingsConfigDict(env_file=".env", extra="allow")

settings = Settings()

# Ensure directories exist
for folder in [settings.DATA_DIR, settings.REPOS_DIR, settings.WORKSPACES_DIR, settings.EVIDENCE_DIR, settings.REPORTS_DIR]:
    folder.mkdir(parents=True, exist_ok=True)
