import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cryptography.fernet import Fernet

from backend.config import Settings
from backend.main import create_app


with TemporaryDirectory(prefix="job-agent-openapi-") as directory:
    temp = Path(directory)
    settings = Settings(
        pii_encryption_key=Fernet.generate_key().decode(),
        db_path=temp / "schema.db",
        storage_dir=temp,
        allowed_origins=("http://localhost:5173",),
        enable_docs=True,
    )
    app = create_app(settings=settings)
    output = Path(__file__).resolve().parents[1] / "openapi.generated.json"
    output.write_text(json.dumps(app.openapi()), encoding="utf-8")
