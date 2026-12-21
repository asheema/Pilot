from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"

    slack_bot_token: str = ""
    slack_app_token: str = ""
    slack_signing_secret: str = ""

    database_path: str = "./storage/proposals.db"
    chroma_path: str = "./storage/chroma"
    proposal_seed_dir: str = "./data/proposals"
    output_dir: str = "./storage/generated"

    chunk_size: int = 900
    chunk_overlap: int = 140
    top_k: int = 6

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )

settings = Settings()
