"""Enregistre la clé Gemini dans le fichier .env, sans l'afficher.

    python scripts/set_key.py
"""
import re
from getpass import getpass
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"
NAME = "GEMINI_API_KEY"


def main() -> None:
    key = getpass("Collez votre clé Gemini puis appuyez sur Entrée (elle reste invisible) : ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{30,200}", key):
        raise SystemExit("Ce texte ne ressemble pas à une clé Gemini. Rien n'a été enregistré.")
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    lines = [line for line in lines if not line.startswith(f"{NAME}=")] + [f"{NAME}={key}"]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Clé enregistrée dans .env. Ce fichier n'est jamais envoyé sur GitHub.")


if __name__ == "__main__":
    main()
