from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """환경변수(또는 .env)에서 읽는 설정. 변수명은 대소문자 무시 (MONGO_URI -> mongo_uri)."""

    model_config = SettingsConfigDict(env_file=".env")

    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "catalog"


settings = Settings()
