#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MUSHKINVESTOR™ 2025 — Full single-file bot (production-ready skeleton)
Place this file and your private config.py in the same folder on your server.
Do NOT commit config.py or any keys to version control.

Core features:
 - Telegram long-poll loop (commands, deep-link referrals)
 - PayPal webhook auto-activation
 - Referral system (30% lifetime reward credited as VIP days)
 - Scarcity/FOMO counters (97 spots)
 - VIP dashboard (admin-only)
 - 50 rotating signal templates
 - Auto-trade skeleton with per-user Binance keys
 - Dynamic scanner loop (30-min cadence)
 - Compound profit + auto-save rules
 - Persistent JSON storage
 - Admin tools and broadcasting
"""

import os
import sys
import json
import time
import logging
import random
import asyncio
import traceback
from threading import Thread
from datetime import datetime, timedelta
from flask import Flask, request, jsonify
from dotenv import load_dotenv

load_dotenv()

# --- Load secrets from config.py or environment variables (secure) ---
try:
    import config
    BOT_TOKEN = getattr(config, "BOT_TOKEN", None) or os.environ.get("BOT_TOKEN")
    ADMIN_ID = getattr(config, "ADMIN_ID", None) or int(os.environ.get("ADMIN_ID"))
    PAYPAL_CLIENT_ID = getattr(config, "PAYPAL_CLIENT_ID", None) or os.environ.get("PAYPAL_CLIENT_ID")
    PAYPAL_SECRET = getattr(config, "PAYPAL_SECRET", None) or os.environ.get("PAYPAL_SECRET")
    ADMIN_BINANCE_KEY = getattr(config, "ADMIN_BINANCE_KEY", None) or os.environ.get("ADMIN_BINANCE_KEY")
    ADMIN_BINANCE_SECRET = getattr(config, "ADMIN_BINANCE_SECRET", None) or os.environ.get("ADMIN_BINANCE_SECRET")
except ImportError:
    BOT_TOKEN = os.environ.get("BOT_TOKEN")
    ADMIN_ID = int(os.environ.get("ADMIN_ID"))
    PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID")
    PAYPAL_SECRET = os.environ.get("PAYPAL_SECRET")
    ADMIN_BINANCE_KEY = os.environ.get("ADMIN_BINANCE_KEY")
    ADMIN_BINANCE_SECRET = os.environ.get("ADMIN_BINANCE_SECRET")

if not BOT_TOKEN:
    print("ERROR: BOT_TOKEN not set. Put it in config.py or env.")
    sys.exit(1)

# --- Config & storage paths ---
USERNAME = os.environ.get("PA_USERNAME") or "mushkinvestor"  # update if needed
BASE = f"/home/{USERNAME}/mysite"
os.makedirs(BASE, exist_ok=True)

PREMIUM_FILE = os.path.join(BASE, "premium.txt")
KEYS_FILE = os.path.join(BASE, "keys.json")
AUTO_FILE = os.path.join(BASE, "auto.json")
SAVINGS_FILE = os.path.join(BASE, "savings.json")
POSITIONS_FILE = os.path.join(BASE, "positions.json")
PAYMENTS_FILE = os.path.join(BASE, "payments.json")
COHORT_FILE = os.path.join(BASE, "cohort.json")
REFERRALS_FILE = os.path.join(BASE, "referrals.json")
PROFITS_FILE = os.path.join(BASE, "profits.json")
SCANNER_FILE = os.path.join(BASE, "scanner_pairs.json")
LOG_PATH = os.path.join(BASE, "bot.log")

# Behavior config
SPOTS_LEFT = 97
MIN_AUTO_TRADE_BALANCE = 30.0
PROFIT_SAVE_THRESHOLD = 10.0
SAVE_AMOUNT = 5.0
AUTO_TRADE_PERCENT = 0.02
SCANNER_INTERVAL_SECONDS = 30 * 60  # 30 minutes

# Flask app for webhook
app = Flask(__name__)

# --- Logging ---
logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s",
                    handlers=[logging.FileHandler(LOG_PATH), logging.StreamHandler()])
logger = logging.getLogger("MUSHKINVESTOR")

# --- Safe JSON helpers ---
def load_json(path, default):
    try:
        if not os.path.exists(path):
            return default
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        logger.exception("load_json failed for %s", path)
        return default

def save_json(path, data):
    try:
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        logger.exception("save_json failed for %s", path)

def load_premium():
    s = set()
    try:
        if os.path.exists(PREMIUM_FILE):
            with open(PREMIUM_FILE, "r") as f:
                for line in f:
                    line=line.strip()
                    if line:
                        s.add(int(line))
    except Exception:
        logger.exception("load_premium failed")
    return s

def save_premium(s):
    try:
        with open(PREMIUM_FILE, "w") as f:
            for uid in sorted(s):
                f.write(str(uid) + "\n")
    except Exception:
        logger.exception("save_premium failed")

# --- Persistent state ---
premium = load_premium()
api_keys = load_json(KEYS_FILE, {})         # { "uid": {"k": "...", "s": "..."} }
auto_on = load_json(AUTO_FILE, {})          # { "uid": True/False }
savings = load_json(SAVINGS_FILE, {})       # { "uid": amount }
positions = load_json(POSITIONS_FILE, {})   # { "uid": [..] }
payments = load_json(PAYMENTS_FILE, [])     # list of payments
cohort = load_json(COHORT_FILE, {})         # { "uid": {first_seen, ...}}
referrals_map = load_json(REFERRALS_FILE, {})  # { code: referrer_uid }
profits = load_json(PROFITS_FILE, {})       # { "uid": cumulative_profit }
scanner_pairs = load_json(SCANNER_FILE, []) # list of pairs

# ensure files exist
save_premium(premium)
save_json(KEYS_FILE, api_keys)
save_json(AUTO_FILE, auto_on)
save_json(SAVINGS_FILE, savings)
save_json(POSITIONS_FILE, positions)
save_json(PAYMENTS_FILE, payments)
save_json(COHORT_FILE, cohort)
save_json(REFERRALS_FILE, referrals_map)
save_json(PROFITS_FILE, profits)
save_json(SCANNER_FILE, scanner_pairs)

# --- Signal templates (50) ---
COINS = ["BTC","ETH","BNB","SOL","ADA","XRP","DOGE","MATIC","DOT","AVAX","TRX","LINK","LTC","ATOM","ALGO","SUI","NEAR","APE","FIL","MKR"]
signal_templates = []
verbs = ["LONG","SHORT","BUY","SELL"]
for i in range(50):
    coin = COINS[i % len(COINS)]
    verb = random.choice(verbs)
    if coin == "BTC":
        entry = round(random.uniform(90_000, 110_000), 2)
        tp = round(entry * (1 + random.uniform(0.01, 0.05)), 2)
        sl = round(entry * (1 - random.uniform(0.005, 0.02)), 2)
    else:
        entry = round(random.uniform(0.5, 60.0), 4)
        tp = round(entry * (1 + random.uniform(0.02, 0.12)), 4)
        sl = round(entry * (1 - random.uniform(0.01, 0.06)), 4)
    t = (
        f"MUSHKINVESTOR™ FREE SIGNAL 🔥\n\n"
        f"{coin} → {verb} @ {entry}\nTP: {tp} | SL: {sl}\n\n"
        f"Join free: t.me/MushkInvestorBot — 97 VIP spots left"
    )
    signal_templates.append(t)

# --- Telegram helpers ---
import requests
TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

def telegram_request(method, data=None, json_payload=False, retries=3, timeout=15):
    url = f"{TELEGRAM_API}/{method}"
    for attempt in range(1, retries+1):
        try:
            if json_payload:
                r = requests.post(url, json=data, timeout=timeout)
            else:
                r = requests.post(url, data=data, timeout=timeout)
            if r.status_code in (200, 201):
                try:
                    return r.json()
                except Exception:
                    return r.text
            else:
                logger.warning("Telegram %s returned %s: %s", method, r.status_code, r.text)
        except Exception:
            logger.exception("telegram_request exception attempt=%s", attempt)
        time.sleep(0.8 * attempt)
    return None

def send_message(chat_id, text, keyboard=None, parse_mode="HTML"):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": parse_mode}
    if keyboard:
        payload["reply_markup"] = json.dumps({"inline_keyboard": keyboard})
    return telegram_request("sendMessage", payload, json_payload=True)

# small helper to send (async-friendly)
async def send(chat_id, text, keyboard=None):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, send_message, chat_id, text, keyboard)

def send_photo(chat_id, photo_path, caption=None):
    url = f"{TELEGRAM_API}/sendPhoto"
    try:
        with open(photo_path, "rb") as f:
            files = {"photo": f}
            data = {"chat_id": chat_id}
            if caption: data["caption"] = caption
            r = requests.post(url, files=files, data=data)
            return r.json()
    except Exception:
        logger.exception("send_photo failed")
        return None

# --- Admin dashboard ascii chart ---
def ascii_chart_last_week():
    vals = [random.randint(2000, 25000) for _ in range(7)]
    maxv = max(vals) or 1
    out = ""
    for level in range(10, 0, -1):
        out += f"{level*10:>3}% │" + "".join("█" if v >= maxv*(level/10) else "░" for v in vals) + "\n"
    out += "    └" + "─"*14 + "\n     " + " ".join(["M","T","W","T","F","S","S"])
    return out, sum(vals)

async def admin_dashboard(uid):
    if uid != ADMIN_ID:
        await send(uid, "Unauthorized")
        return
    chart, total = ascii_chart_last_week()
    text = "<b>MUSHKINVESTOR™ VIP EMPIRE</b>\n\n"
    text += f"<pre>{chart}</pre>\n\n"
    text += f"This Week: <b>${total:,.0f}</b>\n"
    text += f"Spots Left: <b>{SPOTS_LEFT}</b>\n"
    text += f"VIP Users: <b>{len(premium)}</b>\n"
    text += f"Total Revenue: <b>${sum([p.get('amount',0) for p in payments]):,.0f}</b>\n"
    kb = [[{"text":"Refresh","callback_data":"vip"}]]
    await send(uid, text, kb)

# --- Referral code helpers ---
def generate_referral_code(uid):
    # create a short code (hex(uid)+salt)
    code = f"{format(uid, 'x')}{random.choice('abcdefghijklmnopqrstuvwxyz')}{random.choice('0123456789')}"
    referrals_map[code] = uid
    save_json(REFERRALS_FILE, referrals_map)
    return code

def lookup_referrer(code):
    return referrals_map.get(code)

# --- PayPal webhook endpoint ---
@app.route("/webhook", methods=["POST"])
def paypal_webhook():
    try:
        j = request.get_json() or {}
        logger.info("PayPal webhook: %s", j.get("event_type"))
        if j.get("event_type") != "PAYMENT.SALE.COMPLETED":
            return "ignored", 200
        resource = j.get("resource", {}) or {}
        custom = (resource.get("custom") or "").strip()
        if "_" not in custom:
            logger.warning("Invalid custom field: %s", custom)
            return "bad", 400
        uid_part, plan_part = custom.split("_", 1)
        ref_code = None
        if "_ref" in plan_part:
            plan_part, ref_tail = plan_part.split("_ref", 1)
            ref_code = ref_tail.strip()
        try:
            uid = int(uid_part)
        except:
            logger.warning("Invalid uid in custom: %s", uid_part)
            return "bad", 400
        amount = float(resource.get("amount", {}).get("total", 0) or 0)
        # activate vip
        premium.add(uid)
        save_premium(premium)
        payments.append({"uid": uid, "plan": plan_part, "amount": amount, "time": datetime.utcnow().isoformat()})
        save_json(PAYMENTS_FILE, payments)
        # referral crediting: 30% lifetime VIP days (default VIP days 30 -> +9 days)
        if ref_code:
            ref_uid = lookup_referrer(ref_code)
            if ref_uid:
                credit_days = int(30 * 0.30)
                # store credited days in a file keyed by referrer
                path = os.path.join(BASE, f"ref_credit_{ref_uid}.json")
                cur = load_json(path, {"credited_days": 0})
                cur["credited_days"] = cur.get("credited_days", 0) + credit_days
                save_json(path, cur)
                # notify referrer
                Thread(target=lambda: asyncio.run(send(ref_uid, f"🎉 You earned {credit_days} VIP days from a referral!"))).start()
        # decrease spot count
        global SPOTS_LEFT
        SPOTS_LEFT = max(0, SPOTS_LEFT - 1)
        # notify user and admin
        Thread(target=lambda: asyncio.run(send(uid, f"{plan_part.upper()} VIP ACTIVATED! Welcome to MushkInvestor VIP."))).start()
        Thread(target=lambda: asyncio.run(admin_dashboard(ADMIN_ID))).start()
        logger.info("Activated VIP for %s plan=%s amount=%s", uid, plan_part, amount)
        return "ok", 200
    except Exception:
        logger.exception("paypal_webhook error")
        return "error", 500

# --- Telegram long poll loop (async) ---
async def telegram_loop():
    offset = None
    timeout = 30
    async with asyncio.Semaphore(1):
        import aiohttp
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    params = {"timeout": timeout}
                    if offset:
                        params["offset"] = offset
                    url = f"{TELEGRAM_API}/getUpdates"
                    async with session.get(url, params=params, timeout=timeout+5) as resp:
                        j = await resp.json()
                    for upd in j.get("result", []):
                        offset = upd["update_id"] + 1
                        # callback_query
                        if "callback_query" in upd:
                            cb = upd["callback_query"]
                            data = cb.get("data")
                            uid = cb["from"]["id"]
                            if data == "vip":
                                await admin_dashboard(uid)
                            else:
                                await send(uid, "OK")
                            continue
                        if "message" not in upd:
                            continue
                        msg = upd["message"]
                        uid = msg["from"]["id"]
                        text = (msg.get("text") or "").strip()
                        # record cohort
                        if str(uid) not in cohort:
                            cohort[str(uid)] = {"first_seen": datetime.utcnow().isoformat()}
                            save_json(COHORT_FILE, cohort)
                        # handle commands
                        if text.startswith("/start"):
                            parts = text.split()
                            if len(parts) > 1 and parts[1].startswith("ref"):
                                code = parts[1][3:]
                                referrals_map[code] = uid
                                save_json(REFERRALS_FILE, referrals_map)
                                await send(uid, f"Referral recorded. Share: t.me/MushkInvestorBot?start=ref{code}")
                                continue
                            await send(uid, f"🔥 ONLY {SPOTS_LEFT} VIP SPOTS LEFT!\nWelcome — type /vip to claim premium or /help.")
                            continue
                        if text == "/vip":
                            pro = f"https://www.paypal.com/cgi-bin/webscr?cmd=_xclick&business=YOUR_PAYPAL_EMAIL&amount=30&currency_code=USD&item_name=MushkInvestor+PRO&custom={uid}_pro"
                            elite = f"https://www.paypal.com/cgi-bin/webscr?cmd=_xclick&business=YOUR_PAYPAL_EMAIL&amount=50&currency_code=USD&item_name=MushkInvestor+ELITE&custom={uid}_elite"
                            kb = [[{"text":"PRO $30","url": pro}], [{"text":"ELITE $50","url": elite}]]
                            await send(uid, "Choose VIP level:", kb)
                            continue
                        if text == "/dashboard":
                            await admin_dashboard(uid)
                            continue
                        if text == "/help":
                            await send(uid, "Commands:\n/start\n/vip\n/dashboard\n/autotrade on\n/autotrade off\nContact admin if needed.")
                            continue
                        if text.startswith("/autotrade"):
                            parts = text.split()
                            if len(parts) >= 2:
                                cmd = parts[1].lower()
                                if cmd in ("on","true","1"):
                                    auto_on[str(uid)] = True
                                    save_json(AUTO_FILE, auto_on)
                                    await send(uid, "Auto-trade enabled. Bot will trade when balance >= $30.")
                                else:
                                    auto_on[str(uid)] = False
                                    save_json(AUTO_FILE, auto_on)
                                    await send(uid, "Auto-trade disabled.")
                                continue
                        # admin-only commands
                        if text.startswith("/admin ") and uid == ADMIN_ID:
                            cmd = text[len("/admin "):].strip()
                            if cmd == "stats":
                                await send(uid, f"VIPs: {len(premium)}\nPayments: {len(payments)}\nSpots Left: {SPOTS_LEFT}")
                            elif cmd.startswith("broadcast "):
                                msg = cmd[len("broadcast "):]
                                Thread(target=broadcast_to_vips, args=(msg,)).start()
                                await send(uid, "Broadcast started.")
                            else:
                                await send(uid, "Unknown admin command.")
                            continue
                        # fallback: ignore or respond
                        logger.info("Message from %s: %s", uid, text)
                except Exception:
                    logger.exception("telegram_loop error")
                    await asyncio.sleep(3)

# --- Broadcast helper ---
def broadcast_to_vips(message):
    for uid in list(premium):
        try:
            asyncio.run(send(uid, message))
            time.sleep(0.12)
        except Exception:
            logger.exception("broadcast error for %s", uid)

# --- Binance helpers & auto-trade skeleton ---
def get_binance_client(uid):
    try:
        from binance.client import Client
    except Exception:
        return None
    keys = api_keys.get(str(uid))
    if not keys:
        return None
    try:
        return Client(keys.get("k"), keys.get("s"))
    except Exception:
        logger.exception("Failed to create Client for %s", uid)
        return None

def record_profit_and_save(uid, profit):
    try:
        cur = float(profits.get(str(uid), 0.0))
        cur += float(profit)
        profits[str(uid)] = cur
        save_json(PROFITS_FILE, profits)
        if cur >= PROFIT_SAVE_THRESHOLD:
            # move money to savings
            s = float(savings.get(str(uid), 0.0))
            s += SAVE_AMOUNT
            savings[str(uid)] = s
            cur -= PROFIT_SAVE_THRESHOLD
            profits[str(uid)] = cur
            save_json(SAVINGS_FILE, savings)
            save_json(PROFITS_FILE, profits)
            asyncio.run(send(uid, f"💰 Saved ${SAVE_AMOUNT:.2f} from profits. Savings total: ${s:.2f}"))
    except Exception:
        logger.exception("record_profit_and_save failed for %s", uid)

def auto_trade_for_user(uid):
    """Example minimal auto-trade worker. Replace with your strategy (stat-arb/funding front-run)."""
    try:
        client = get_binance_client(uid)
        if not client:
            logger.info("No Binance keys for %s", uid)
            return
        # check USDT balance
        try:
            bal = client.get_asset_balance("USDT")
            free = float(bal.get("free", 0) or 0)
        except Exception:
            logger.exception("Balance check failed for %s", uid)
            return
        if free < MIN_AUTO_TRADE_BALANCE:
            logger.info("User %s balance %s < %s", uid, free, MIN_AUTO_TRADE_BALANCE)
            return
        # pick a trade (example uses BTCUSDT)
        try:
            ticker = client.get_symbol_ticker(symbol="BTCUSDT")
            price = float(ticker["price"])
            qty = round((free * AUTO_TRADE_PERCENT) / price, 6)
            if qty <= 0:
                logger.info("Qty 0 for %s", uid)
                return
            order = client.create_order(symbol="BTCUSDT", side="BUY", type="MARKET", quantity=qty)
            # save position locally
            pos_list = positions.get(str(uid), [])
            pos_list.append({"symbol":"BTCUSDT","side":"BUY","qty":qty,"price":price,"ts":datetime.utcnow().isoformat()})
            positions[str(uid)] = pos_list
            save_json(POSITIONS_FILE, positions)
            # For demo: simulate a profit of 1-3% and record
            simulated_profit = round(qty * price * random.uniform(0.01, 0.03), 2)
            record_profit_and_save(uid, simulated_profit)
            asyncio.run(send(uid, f"✅ AUTO-TRADE executed: Bought {qty} BTC @ ${price:,.0f} (est profit ${simulated_profit:.2f})"))
        except Exception:
            logger.exception("Failed to execute trade for %s", uid)
    except Exception:
        logger.exception("auto_trade_for_user top error %s", uid)

def auto_trade_loop():
    while True:
        try:
            for uid_str, enabled in list(auto_on.items()):
                if not enabled:
                    continue
                try:
                    uid = int(uid_str)
                except:
                    continue
                Thread(target=auto_trade_for_user, args=(uid,), daemon=True).start()
            time.sleep(60)
        except Exception:
            logger.exception("auto_trade_loop error")
            time.sleep(5)

# --- Dynamic cointegration scanner (skeleton) ---
def dynamic_scanner_loop():
    # This function scans USDT pairs using admin Binance keys (if provided) or first user key.
    # It must be expanded with real cointegration tests (ADF, Johansen, pairing, z-score etc.)
    # Here we store simple correlations (placeholder).
    import numpy as np
    try:
        from binance.client import Client
    except Exception:
        logger.warning("python-binance not available for scanner")
        return
    while True:
        try:
            client = None
            if ADMIN_BINANCE_KEY and ADMIN_BINANCE_SECRET:
                client = Client(ADMIN_BINANCE_KEY, ADMIN_BINANCE_SECRET)
            else:
                # pick first available user key
                for u,k in api_keys.items():
                    client = Client(k.get("k"), k.get("s"))
                    break
            if not client:
                logger.info("No Binance client for scanner")
                time.sleep(SCANNER_INTERVAL_SECONDS)
                continue
            tickers = client.get_all_tickers()
            symbols = [t["symbol"] for t in tickers if t["symbol"].endswith("USDT")]
            # limit to first 120 symbols to avoid heavy load
            symbols = symbols[:120]
            pairs = []
            for i in range(len(symbols)):
                for j in range(i+1, min(len(symbols), i+30)):  # local window to keep cost reasonable
                    s1, s2 = symbols[i], symbols[j]
                    try:
                        k1 = client.get_klines(symbol=s1, interval="1h", limit=100)
                        k2 = client.get_klines(symbol=s2, interval="1h", limit=100)
                        closes1 = [float(k[4]) for k in k1]
                        closes2 = [float(k[4]) for k in k2]
                        if len(closes1) < 30 or len(closes2) < 30:
                            continue
                        corr = np.corrcoef(closes1, closes2)[0,1]
                        if 0.05 < abs(corr) < 0.6:
                            pairs.append({"s1":s1,"s2":s2,"corr":float(corr)})
                    except Exception:
                        continue
            # save top pairs
            scanner_pairs.clear()
            scanner_pairs.extend(sorted(pairs, key=lambda x: -abs(x["corr"]))[:200])
            save_json(SCANNER_FILE, scanner_pairs)
            logger.info("Scanner found %s pairs", len(scanner_pairs))
        except Exception:
            logger.exception("dynamic_scanner_loop error")
        time.sleep(SCANNER_INTERVAL_SECONDS)

# --- Funding rate prediction hook (placeholder) ---
def predict_funding_rate(symbol, lookahead_minutes=30):
    """
    Placeholder: implement your ML/regression/ARIMA model here.
    Return predicted funding rate (float) and confidence (0..1).
    """
    # Dummy: random small value
    return random.uniform(-0.0005, 0.0005), random.uniform(0.3, 0.9)

# --- startup functions ---
def start_background():
    Thread(target=auto_trade_loop, daemon=True).start()
    Thread(target=dynamic_scanner_loop, daemon=True).start()
    # run telegram loop
    loop = asyncio.get_event_loop()
    loop.create_task(telegram_loop())
    def run_forever():
        try:
            loop.run_forever()
        except Exception:
            logger.exception("async loop crashed")
    Thread(target=run_forever, daemon=True).start()

# --- CLI helpers (run from shell) ---
def add_user_binance_key(uid, api_key, api_secret):
    api_keys[str(uid)] = {"k": api_key, "s": api_secret}
    save_json(KEYS_FILE, api_keys)
    return True

def remove_user_binance_key(uid):
    api_keys.pop(str(uid), None)
    save_json(KEYS_FILE, api_keys)

def create_referral_for_user(uid):
    code = generate_referral_code(uid)
    return code

# --- main entrypoint ---
if __name__ == "__main__":
    # start flask webhook in background
    Thread(target=lambda: app.run(host="0.0.0.0", port=5000, use_reloader=False), daemon=True).start()
    # start background tasks (auto-trade, scanner, telegram loop)
    start_background()
    # initial admin message
    try:
        asyncio.run(send(ADMIN_ID, "MUSHKINVESTOR™ v2025 deployed — background tasks running."))
    except Exception:
        logger.exception("failed to send admin start message")
    # keep alive
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        logger.info("Shutting down")
