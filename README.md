# MUSHKINVESTOR™ 2025 Telegram Trading Bot

Welcome to the official repository for the MUSHKINVESTOR™ 2025 Telegram trading bot. This document provides a comprehensive guide to understanding, deploying, and using the bot.

## Table of Contents
- [Introduction](#introduction)
- [Features](#features)
- [Architecture](#architecture)
- [Installation and Deployment](#installation-and-deployment)
- [Usage](#usage)
- [Admin Features](#admin-features)
- [Contributing](#contributing)

## Introduction

MUSHKINVESTOR™ 2025 is a sophisticated Telegram bot designed for cryptocurrency trading signals, user management, and automated trading. It offers a seamless experience for both users and administrators, with features like a referral system, VIP access, and integration with Binance for auto-trading.

## Features

- **Telegram Integration**: Full-featured bot accessible via Telegram.
- **User Management**: Handles user subscriptions, including a VIP program.
- **Payment Integration**: Uses PayPal for handling VIP subscriptions.
- **Referral System**: Rewards users for referring new members with VIP days.
- **Automated Trading**: Users can enable auto-trading with their Binance accounts.
- **Admin Dashboard**: A special dashboard for the administrator to monitor bot activity.
- **Dynamic Signal Generation**: Provides trading signals to users.
- **Persistent Storage**: Uses JSON files for data persistence.

## Architecture

The bot is built as a single Python script (`main.py`) that uses:
- **Flask**: For handling webhooks, specifically for PayPal integration.
- **asyncio/threading**: To run background tasks like the Telegram polling loop, auto-trading, and market scanning.
- **python-binance**: For interacting with the Binance API.

### Data Storage

The bot uses several JSON files to store its state:
- `premium.txt`: A list of premium user IDs.
- `keys.json`: Stores API keys for users who enable auto-trading.
- `auto.json`: Tracks which users have enabled auto-trading.
- `savings.json`: Manages user savings from profits.
- `positions.json`: Keeps track of open trading positions.
- `payments.json`: A log of all payments made.
- `cohort.json`: Stores user registration and activity data.
- `referrals.json`: Manages the referral system.
- `profits.json`: Tracks profits for each user.
- `scanner_pairs.json`: Stores cryptocurrency pairs identified by the scanner.

## Installation and Deployment

Follow these steps to deploy the bot:

### Prerequisites

- A server or a cloud environment (like Heroku, AWS, or a VPS).
- Python 3.
- A Telegram Bot Token.
- A PayPal developer account with API credentials.
- A Binance account with API keys (optional, for auto-trading and scanning).

### 1. Clone the Repository

```bash
git clone <https://github.com/mushki2/DiabloTrades.git>
cd <repository-directory>
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configuration

You need to set up the following environment variables. You can do this by creating a `.env` file or setting them directly in your deployment environment.

- `BOT_TOKEN`: Your Telegram Bot Token.
- `ADMIN_ID`: The Telegram user ID of the administrator.
- `PAYPAL_CLIENT_ID`: Your PayPal client ID.
- `PAYPAL_SECRET`: Your PayPal secret.
- `ADMIN_BINANCE_KEY`: Your Binance API key (for the admin).
- `ADMIN_BINANCE_SECRET`: Your Binance API secret (for the admin).

### 4. Running the Bot

```bash
python3 main.py
```

The bot will start, and you should see log messages in the console and in `bot.log`.

## Usage

Interact with the bot on Telegram with the following commands:

- `/start`: The welcome command.
- `/vip`: To get information about VIP plans and payment links.
- `/help`: To see a list of available commands.
- `/autotrade on|off`: To enable or disable automated trading.

### For Users

1.  **Start the Bot**: Find the bot on Telegram and send `/start`.
2.  **Become a VIP**: Use the `/vip` command to choose a subscription plan and pay via PayPal.
3.  **Enable Auto-Trading**: If you want the bot to trade for you, use `/autotrade on` and provide your Binance API keys when prompted.

## Admin Features

If you are the administrator (your `ADMIN_ID` is set in the environment variables), you have access to these additional commands:

- `/dashboard`: To see the admin dashboard with statistics.
- `/admin stats`: To get a quick summary of bot statistics.
- `/admin broadcast <message>`: To send a message to all VIP users.

## Contributing

Contributions are welcome! If you have ideas for new features or improvements, feel free to open an issue or submit a pull request.
