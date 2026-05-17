from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    openai_api_key: str
    github_webhook_secret: str
    github_token: str=""
    model_name: str = "gpt-4o-mini"
    chroma_db_path: str = "./data/chroma"

    class Config:
        env_file = ".env"


settings = Settings()