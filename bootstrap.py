from pathlib import Path
from secrets import token_urlsafe

env = Path(__file__).with_name(".env")
if not env.exists():
    with env.open("x") as out:
        for key in ("SECRET_KEY", "PGPASSWORD"):
            print(f"{key}={token_urlsafe(48)}", file=out)
if not any(line.startswith("FIELD_KEY=") for line in env.read_text().splitlines()):
    from secrets import token_hex

    with env.open("a") as out:
        print(f"\nFIELD_KEY={token_hex(64)}", file=out)
