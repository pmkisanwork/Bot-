# XICOR KEY SHOP Telegram Bot

## Files
- `bot.py`: Telegram shop bot.
- `requirements.txt`: Python dependencies.
- `.env.example`: environment-variable template (contains no bot token).
- `.gitignore`: prevents secrets and local database files from being committed.

## Before deploying
1. **Revoke the bot token that was previously pasted into the old Python file** using @BotFather (`/revoke`), then use the newly generated token.
2. Confirm the product prices. Dead Eye and King Mod currently use the same prices as Rage, copied from the supplied source.
3. Confirm the UPI ID and admin Telegram numeric ID.

## GitHub upload
Upload `bot.py`, `requirements.txt`, `.gitignore`, `.env.example`, and this README to a new GitHub repository.
Do not upload `.env`, your real bot token, or the `data/` database folder.

## Hosting environment variables
Set these in your hosting provider's Environment Variables / Secrets panel:
- `BOT_TOKEN`: your NEW token from @BotFather
- `ADMIN_ID`: your Telegram numeric admin ID
- `UPI_ID`: payment UPI ID
- `PAYEE_NAME`: UPI payee name
- `DB_PATH`: `data/shop.db` (change this to a path on a persistent disk if your host requires it)

## Run command
```bash
pip install -r requirements.txt
python bot.py
```

Run this as a persistent background worker/service, not as a static website.
The host must allow a continuously running Python process and provide persistent disk/storage for SQLite.
Free hosting plans may sleep, stop background workers, or erase local files. Check the provider's current plan limits before relying on it for live orders.

## Important notes
- This bot creates payment QR codes and forwards payment screenshots to the admin. It does **not** automatically verify UPI payments; the admin must verify payment independently before approving.
- Keep backups of the SQLite database. Do not run multiple bot instances against the same SQLite file.
