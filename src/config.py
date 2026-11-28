from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    openrouter_api_key: str = Field(default="", repr=False)
    data_dir: Path = Path("data")
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    max_pdf_pages: int = Field(default=500, gt=0)
    max_text_chars: int = Field(default=2_000_000, gt=0)
    weak_threshold: float = Field(default=70, ge=0, le=100)
    uploads_dir: Path | None = None
    faiss_index_dir: Path | None = None
    db_path: Path | None = None

    def model_post_init(self, context):
        self.uploads_dir = self.uploads_dir or self.data_dir / "uploads"
        self.faiss_index_dir = self.faiss_index_dir or self.data_dir / "faiss_index"
        self.db_path = self.db_path or self.data_dir / "learning.db"
        for directory in (self.uploads_dir, self.faiss_index_dir, self.db_path.parent):
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
