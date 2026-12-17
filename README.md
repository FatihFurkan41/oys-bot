# OYS Tracker Bot

An automated Telegram notification bot that monitors Canvas LMS (`estuoys.eskisehir.edu.tr`) for new announcements, assignments, and updates, stores seen items in a local SQLite database (`oys_bot.db`), and sends instant Telegram notifications.

## Features

- Monitors Canvas LMS courses via `canvasapi`
- Tracks seen items in SQLite (`oys_bot.db`) to avoid duplicate alerts
- Sends instant HTML-formatted notifications to Telegram
- Supports scheduled execution via `cron` or GitHub Actions

## Tech Stack

- Python 3
- `canvasapi`, `requests`, `python-dotenv`
- SQLite
- Telegram Bot API

## Setup

1. Clone the repository and install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in your credentials:
   - `CANVAS_API_URL`: Canvas LMS base URL
   - `CANVAS_API_KEY`: Your Canvas API access token
   - `OYS_TELEGRAM_TOKEN`: Your Telegram Bot API token
   - `OYS_CHAT_ID`: Target Telegram chat ID
3. Run the bot:
   ```bash
   python oys_bot.py
   ```