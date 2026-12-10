from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRUSTINGEST_",
        env_file=".env",
        extra="ignore",
    )

    user_agent: str = "TrustIngest/0.1.0 (+https://demo.trustingest.test; respectful content ingestion)"
    request_timeout: float = 15.0
    max_retries: int = 3
    retry_backoff_base: float = 1.0
    rate_limit_per_domain: float = 1.0  # seconds between requests per domain
    respect_robots: bool = True
    db_path: str = "trustingest.db"
    output_dir: str = "output"
    display_timezone: str = "America/New_York"


settings = Settings()
