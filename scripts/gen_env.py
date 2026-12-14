"""Create .env with a fresh Fernet key. Refuses to overwrite an existing .env."""
from pathlib import Path
from cryptography.fernet import Fernet

env = Path(__file__).resolve().parent.parent / ".env"
if env.exists():
    raise SystemExit(".env already exists - refusing to overwrite (rotating the key would orphan encrypted PII).")
text = (env.parent / ".env.example").read_text().replace("PII_ENCRYPTION_KEY=", f"PII_ENCRYPTION_KEY={Fernet.generate_key().decode()}", 1)
env.write_text(text)
env.chmod(0o600)
print("Wrote .env (mode 600). Back up PII_ENCRYPTION_KEY somewhere safe.")
