# DigiPay · school wallet pilot

Django 5.2 LTS, PostgreSQL 17, Gunicorn and WhiteNoise. A school issues printable QR cards, parents control spending and shops record PIN-confirmed purchases. The school receives transfers and pays shops externally. **Use fictional identities and simulated transfers only during evaluation.**

## Start with Docker Desktop

Run in this directory with Python 3 and Docker Compose v2+:

```sh
python bootstrap.py
docker compose up -d --build --wait
docker compose exec web python manage.py demo
```

Or use `make demo` (GNU Make, `PYTHON=python3` if required). `make up` omits demo data. `bootstrap.py` generates an ignored `.env` once. Use a clean checkout without the legacy `.env`. Keep the generated passwords safe; changing `.env` alone does not rotate a password in an existing Postgres volume.

Open <http://127.0.0.1:8098>. Demo password: `Maple-Pilot-42` for all three local logins. Production disables demo creation except in the isolated temporary preview. Never reuse the local database publicly.

1. `parent@demo.invalid` — copy the code under the QR, inspect the wallet and daily limit. The starting balance is ₹435. A saved SVG can be printed for a USB QR reader configured as a keyboard without a return suffix.
2. `shop@demo.invalid` — paste the code, enter items, ₹40 and school PIN `654321`. A successful purchase brings the wallet to ₹395 and the shop balance to ₹105. Never enter a banking PIN.
3. `manager@demo.invalid` — review the fictional pending ₹100 top-up, inspect purchases and export CSV. Record payouts only after a simulated transfer. Each UPI reference is 12 digits; submitted references are reserved even after a decline.

Or create a school at `/signup/`, configure an example UPI ID, enrol a child and create a shop. Each account currently needs its own unique email. Deliver temporary credentials privately. Parents activate cards by setting a PIN and daily limit. Five wrong attempts freeze a card. Reporting a lost card rotates its QR code.

## Daily tasks

Use the dashboard sidebar to jump between sections. On smaller screens, **Menu** contains the same links and demo role buttons. Review the amount and recipient before confirming a transaction. Incorrect PINs clear the PIN field and leave the purchase details in place. From transaction history you can print an individual receipt or export the filtered list.

On the public Render preview or local development instance, use **School admin**, **Parent**, **Shopkeeper** or **Superadmin** on the home or login page. Each visitor gets an editable premium sandbox. Switch roles without logging out. Signing out starts a new sandbox; old test data may remain on disk until the instance resets. Use only fictional details. No demo role grants Django staff rights. One-click access is disabled on the durable production service.

### Try the whole workflow

1. Choose **Shopkeeper**, select Aarav, choose **Snack ₹20**, enter `654321` and confirm. The receipt and shop balance update. The seeded canteen already has ₹140 in sales.
2. Switch to **School admin** and approve the pending ₹100 top-up. Open **Parent**: Aarav's wallet should now show ₹515. Generate a fictional reference to request another top-up. A newly enrolled child requires activation in the parent dashboard.
3. In **School admin**, find the purchase under transaction history and issue a refund before settling. Open the canteen under Shop balances to record a simulated payout. New families and outlets have **Open parent** and **Open shop** buttons in this demo. They do not need separate credentials.
4. Switch to **Superadmin** to create another school, activate its premium plan, extend access, suspend or resume operations and inspect the change log. **Open school** takes you into that school's administration. The top-level role buttons return to the first family and shop of the current school. Open the original school from Superadmin to return to Maple Grove.

For a **real platform owner**, run `python manage.py createsuperuser` from a trusted console connected to the intended database (`make admin` for local Docker). Use a private account, sign in through `/admin/`, then open `/schools/`. The real school console requires both staff and superuser permissions and excludes sandbox schools. There is no default privileged password. Restrict access to staff tools before launch.

- **Families:** the spending meter shows gross purchases against the daily limit in India time. Spendable funds are capped by the smaller of wallet balance and unused allowance. Active wallets below ₹100 show a top-up shortcut. Copy a card code, save its QR or print the card without the account history. Keep QR copies private. Clipboard access needs localhost or HTTPS.
- **Shops:** scan the QR, enter items, choose a preset or type the exact amount, then ask the student to enter the school PIN. Presets only fill the form. Find a receipt by number and give that number to the office for corrections.
- **School admins:** locate a purchase under Transaction history, open Refund purchase, enter a reason and confirm. This posts one full compensating entry, debits the shop's available funds and credits the student. It cannot be repeated or exceed unsettled funds. It does not reset the daily limit or move money through a bank. Both parties can see the reason. Avoid private information.
- **Everyone:** filter history by receipt, transaction type or today, page through results and export just those results. Payment references are masked in history and CSV; authorised reviewers still see the complete pending reference.

## Encryption and upgrading

For a first install, `bootstrap.py` generates a separate 64-byte random `FIELD_KEY` in the ignored `.env`. On upgrades from schema 0002 it adds the missing key. **Back up the key separately in a secrets manager. Never regenerate it for an encrypted database.** A new key cannot recover data. Restore the corresponding key with every database restore. Compose checks a school record before starting workers. Production requires the key as 128 hexadecimal characters via the environment.

Before upgrading the Django pilot, stop writes, take a protected backup, run `python bootstrap.py`, back up the key and run `docker compose up -d --build --wait`. Migration 0003 rewrites existing values and is intentionally one-way. Rollback requires the matching pre-upgrade backup and code. Secure old backups, logs and database snapshots separately. For native Python installs use `pip install -r requirements.txt -r encryption.txt`.

The `cryptography` AES-SIV implementation protects school UPI IDs, deposit references and ledger notes (including payout references) at rest. Values are authenticated with table and column context. Encryption is deterministic to preserve exact lookups and duplicate prevention; equal values in a column remain distinguishable as repeats. Passwords and PINs remain hashed. This is field-level protection: account identities, card identifiers, amounts, timestamps and relationships remain visible in the database. Authorised application views can decrypt fields. Use TLS, encrypted storage and restricted database access as well.

## Operating the pilot

To run the browser checks on a local Docker instance with Chrome and `uv` installed, run `uv run --no-project --with playwright==1.66.1 python checks/browser.py`. The script exercises the four roles at 390, 768 and 1440 pixels using fresh fictional workspaces. It only targets `127.0.0.1:8098`. These checks also run in GitHub Actions.

The Render Blueprint on `render-pilot` runs a free Docker preview in Singapore. `TEMPORARY_PREVIEW=1` uses ephemeral SQLite with one sync worker. Accounts and records can disappear after inactivity, restarts or redeployment. Use fictional records only. For durable storage see [the PostgreSQL guide](RENDER.md). Render generates `SIGNING_SEED` and `FIELD_SEED` instead of using local secrets. Preserve both seeds with secure backups; restoring encrypted records requires the same `FIELD_SEED`. Render supplies `RENDER_EXTERNAL_HOSTNAME` and `PORT`. Startup applies migrations and checks the encryption key. Deploy code changes manually from Render.

| Make | Compose equivalent |
| --- | --- |
| `make test` | after startup, `docker compose exec web python manage.py test` |
| `make check` | `docker compose exec web python manage.py makemigrations --check --dry-run` |
| `make admin` | `docker compose exec web python manage.py createsuperuser` |
| `make logs` | `docker compose logs -f web` |
| `make down` | `docker compose down` (retains the database volume) |

The school subscription is separate from wallet funds. Managers request invoices on their dashboard. At `/admin/`, platform staff filter schools by invoice request, confirm the contact out of band, invoice manually and verify payment. Update `through` to the last paid date in IST, mark `paid` and clear the request. The date controls access. After expiry, records, invoice requests, card freezing, pending reviews and settlements remain available. No email, automatic renewal or payment processing is configured.

Amounts are integer paise. Wallet balance = approved credits + refunds − purchases; amount owed to a shop = purchases − refunds − payouts. An atomic purchase locks the shop then student in PostgreSQL, checks the daily cap and balance, and writes a single ledger entry shared by both parties. A checkout UUID prevents replays of the same submission. There is no edit/delete UI for financial entries. SQLite is a development fallback without row locking; the concurrency test requires PostgreSQL.

## Before a live launch

Read [PILOT.md](PILOT.md) for the business assumptions and release checklist. The old Flask database and screenshots are intentionally excluded. There is **no automatic legacy import**. This branch starts with an empty schema. Previous commits can still contain sensitive information.
