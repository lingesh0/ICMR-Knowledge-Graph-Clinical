"""Central configuration (12-factor: everything overridable via env / .env)."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="STWKG_", extra="ignore")

    # --- paths -------------------------------------------------------------
    data_dir: Path = ROOT / "data"
    raw_dir: Path = ROOT / "data" / "raw"              # downloaded PDFs
    processed_dir: Path = ROOT / "data" / "processed"  # parsed + extracted JSON
    cache_dir: Path = ROOT / "data" / "cache"          # LLM extraction cache
    catalog_file: Path = ROOT / "data" / "catalog" / "stw_catalog.json"
    local_graph_file: Path = ROOT / "data" / "processed" / "graph.json.gz"

    # --- source --------------------------------------------------------------
    listing_url: str = "https://www.icmr.gov.in/standard-treatment-workflows-stws"
    download_concurrency: int = 4
    http_timeout_s: float = 60.0

    # --- graph backend -------------------------------------------------------
    graph_backend: str = "local"  # "local" (networkx, zero-infra) | "neo4j"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password123"
    neo4j_database: str = "neo4j"

    # --- extraction ----------------------------------------------------------
    use_llm_extraction: bool = False  # rules always run; LLM adds recall when enabled
    ocr_min_chars: int = 40           # pages with fewer chars get OCR (if tesseract installed)

    # --- LLM (any OpenAI-compatible endpoint: Groq, OpenRouter, Ollama, OpenAI) ----------
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""
    llm_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = 0.0
    llm_timeout_s: float = 60.0

    # --- retrieval -----------------------------------------------------------
    embedding_model: str = ""  # e.g. "BAAI/bge-small-en-v1.5"; empty = sparse + graph only
    router_top_k: int = 3
    evidence_top_k: int = 14
    min_route_confidence: float = 0.12


settings = Settings()
