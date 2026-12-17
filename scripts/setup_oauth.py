"""Configure one provider at a time without putting credentials into shell history."""
import argparse
from getpass import getpass
from pathlib import Path
import re
import sys
from dotenv import dotenv_values, set_key


def configure(path, provider):
    config = dotenv_values(path)
    origin = (config.get("ORIGIN") or "http://localhost:3000").rstrip("/")
    print(f"Register this callback URL: {origin}/api/v1/oauth/{provider}")
    client = input("Client ID: ").strip()
    secret = getpass("Client secret (hidden): ").strip()
    if not client or (not secret and provider != "openai"):
        raise SystemExit("Missing credentials. No changes written.")
    if not all(re.fullmatch(r"[A-Za-z0-9._~+/=-]*", v) for v in (client, secret)):
        raise SystemExit("Unexpected characters. Check the credentials. No changes written.")
    if not secret and input("Registered as a public OpenAI client? Type yes: ") != "yes":
        raise SystemExit("No changes written.")
    set_key(str(path), provider.upper()+"_ID", client, quote_mode="never")
    set_key(str(path), provider.upper()+"_SECRET", secret, quote_mode="never")
    print("Saved locally. Restart the API to activate this provider.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=["google","github","openai"])
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("Run this command in an interactive terminal.")
    configure(Path(__file__).resolve().parents[1]/".env", args.provider)
