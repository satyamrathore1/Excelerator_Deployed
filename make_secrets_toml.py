"""
make_secrets_toml.py
--------------------
Turns your Google service-account key file into the "secrets" block that
hosted Excelerator needs, so you never have to hand-edit TOML around a private
key (the usual way these setups go wrong).

    python make_secrets_toml.py path\\to\\your-key.json
    python make_secrets_toml.py path\\to\\your-key.json --password "my own passphrase"

The block is printed to the screen (notes go to stderr, so redirecting with
`> secrets.toml` captures only the block). Paste it into:

  * Streamlit Community Cloud -> your app -> Settings -> Secrets, or
  * .streamlit/secrets.toml on your own machine/server.

If you don't pass --password, a strong random one is generated and shown ONCE.
Treat the output like the key file itself: don't email it, don't commit it.
Standard library only - no installs needed.
"""

import argparse
import json
import secrets
import sys


def toml_string(value: str) -> str:
    # A JSON string literal is also a valid TOML basic string (same escapes for
    # quotes, backslashes and newlines), so json.dumps gives correct quoting
    # for a multi-line private key.
    return json.dumps(value, ensure_ascii=False)


def build_block(key_info: dict, password: str) -> str:
    lines = [
        '# Paste this whole block into the app\'s Secrets. Do not share or commit it.',
        'EXCELERATOR_MODE = "hosted"',
        f"EXCELERATOR_PASSWORD = {toml_string(password)}",
        "",
        "[gcp_service_account]",
    ]
    for name, value in key_info.items():
        if isinstance(value, str):
            lines.append(f"{name} = {toml_string(value)}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Streamlit secrets block for hosted Excelerator.")
    parser.add_argument("key_file", help="path to the service-account key .json file")
    parser.add_argument("--password", help="sign-in password for the app (default: generate a random one)")
    args = parser.parse_args()

    try:
        with open(args.key_file, "r", encoding="utf-8") as f:
            key_info = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"Couldn't read {args.key_file}: {e}", file=sys.stderr)
        return 1

    missing = [k for k in ("client_email", "private_key", "token_uri") if not key_info.get(k)]
    if missing:
        print("That doesn't look like a complete service-account key file - missing: "
              + ", ".join(missing), file=sys.stderr)
        return 1

    generated = args.password is None
    password = args.password if args.password else secrets.token_urlsafe(18)
    if len(password) < 8:
        print("The password must be at least 8 characters.", file=sys.stderr)
        return 1

    print(build_block(key_info, password))

    if generated:
        print(f"Generated sign-in password (shown once, also in the block above):\n    {password}\n"
              "Share it with teammates through a secure channel, not email.", file=sys.stderr)
    print(f"Service account: {key_info['client_email']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
