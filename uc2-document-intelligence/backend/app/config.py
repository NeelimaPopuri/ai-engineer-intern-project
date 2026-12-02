from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    database_url: str = "sqlite:///./uc2.db"
    app_api_key: str = "choose-a-local-dev-key"
    # "rules" = free: pdfplumber text + Tesseract OCR + rules; "claude" = Claude vision
    extractor: str = "rules"
    tesseract_cmd: str = ""  # full path to tesseract.exe on Windows; empty = use PATH
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-5"
    # Extracted values with confidence below this go to the review queue
    review_threshold: float = 0.8


settings = Settings()
