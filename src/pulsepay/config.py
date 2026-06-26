from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PULSEPAY_", env_file=".env")

    database_url: str = "postgresql+psycopg://pulsepay:pulsepay@localhost:5432/pulsepay"
    redis_url: str = "redis://localhost:6379/0"
    kafka_bootstrap_servers: str = "localhost:9092"

    fraud_service_url: str = "http://localhost:8002"
    idempotency_ttl_seconds: int = 86_400

    # pybreaker trips after this many consecutive failures, then refuses calls
    # for reset_timeout_seconds before letting one trial request through.
    circuit_breaker_fail_max: int = 5
    circuit_breaker_reset_timeout_seconds: int = 30


settings = Settings()
