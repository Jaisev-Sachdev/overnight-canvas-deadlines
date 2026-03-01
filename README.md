# Canvas Deadline Monitor 📚

Daily morning brief for NUS Canvas LMS — fetches upcoming assignments, filters submitted work, and sends a formatted Telegram message grouped by urgency.

## Features

- 🔴 **Overdue** — Past due, not submitted
- 🔴 **Due Today** — Within 24 hours
- 🟡 **Due Tomorrow** — 24–48 hours
- 🟢 **This Week** — 2–7 days
- 📅 **Coming Up** — Beyond 7 days
- ✅ Hides already-submitted assignments
- ⚠️ Error notifications sent to Telegram on failure

## Setup

### 1. Get Your Canvas API Token

1. Log into [NUS Canvas](https://canvas.nus.edu.sg)
2. Click your avatar → **Account** → **Settings**
3. Scroll to **Approved Integrations** → click **+ New Access Token**
4. Set purpose (e.g. "Deadline Monitor") and generate
5. Copy the token immediately — it won't be shown again

### 2. Configure Environment

```bash
cp .env.example .env
nano .env  # fill in your credentials
```

Required variables:
| Variable | Description |
|---|---|
| `CANVAS_API_URL` | `https://canvas.nus.edu.sg` |
| `CANVAS_API_KEY` | Your Canvas access token |
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | Your Telegram user/chat ID |
| `WARNING_DAYS` | Days ahead to scan (default: 7) |

To find your Telegram chat ID: message [@userinfobot](https://t.me/userinfobot) on Telegram.

### 3. Install Dependencies

```bash
./setup.sh
# or manually:
pip3 install -r requirements.txt
```

### 4. Test Run

```bash
python3 main.py
```

You should see assignment data in the terminal and receive a Telegram message.

## Cron Deployment (Daily at 7 AM SGT)

SGT is UTC+8, so 7 AM SGT = 23:00 UTC (previous day).

Add to crontab (`crontab -e`):

```cron
0 23 * * * cd /root/clawd/overnight-builds/active/canvas-deadlines && python3 main.py >> logs/cron.log 2>&1
```

## Sample Output

```
📚 Canvas Deadline Brief — Sunday, Mar 1

🔴 Due Today
• CS2103T: Team Project v1.3 — 23:59

🟡 Due Tomorrow
• MA2104: Problem Set 7 — Mon 02 Mar 14:00

🟢 This Week
• CS3230: Assignment 4 — Fri 06 Mar 23:59
```

## Logs

- `logs/cron.log` — Combined stdout/stderr from all runs (gitignored)

## Project Structure

```
canvas-deadlines/
├── main.py           # Main script
├── requirements.txt  # Python dependencies
├── .env              # Your credentials (gitignored)
├── .env.example      # Template for credentials
├── setup.sh          # Quick setup script
├── README.md         # This file
└── logs/             # Runtime logs (gitignored)
```
