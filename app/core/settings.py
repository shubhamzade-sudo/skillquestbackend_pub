from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # === Application settings ===
    app_name: str = "QuestBackend"
    host: str = "127.0.0.1"
    port: int = 8000
    reload: bool = True

    # === Database settings ===
    database_url: str  # Example: postgresql+psycopg2://user:password@localhost/dbname

    # === Snowflake settings ===
    snowflake_account: str
    snowflake_user: str
    snowflake_password: str
    snowflake_role: str
    snowflake_warehouse: str
    snowflake_database: str
    snowflake_schema: str
    snowflake_stage: str
    snowflake_semantic_file: str
    snowflake_default_semantic_model_path: Optional[str] = None
    snowflake_private_key_path: Optional[str] = None

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"

    @property
    def semantic_model_path(self) -> str:
        """Returns fully-qualified Snowflake semantic model path."""
        # ✅ Correct Snowflake format
        return f"@{self.snowflake_database}.{self.snowflake_schema}.{self.snowflake_stage}/{self.snowflake_semantic_file}"


# ✅ Global instance
settings = Settings()
