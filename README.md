# OYS Tracker Bot

An automated Telegram notification bot for tracking updates on OYS, scheduled via GitHub Actions.

## Features

- Monitors updates using configured API credentials
- Sends instant HTML-formatted notifications to Telegram
- Runs automatically on a schedule via GitHub Actions

## Tech Stack

- Python
- Telegram Bot API
- GitHub Actions

## Setup

1. Clone the repository and install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Set the required environment variables (or GitHub Secrets):
   - `TG_TOKEN`: Your Telegram Bot API token
   - `CHAT_ID`: Target Telegram chat ID
   - `API_KEY`: Required API key
3. Run the script:
   ```bash
   python OYSBot.py
   ```