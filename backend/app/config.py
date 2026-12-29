from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Resume Agent API"
    database_url: str = "mysql+pymysql://root:password@127.0.0.1:3306/resume_agent?charset=utf8mb4"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    upload_dir: str = "uploads"
    max_upload_mb: int = 10
    secret_key: str = "change-this-development-secret-before-deploying"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
