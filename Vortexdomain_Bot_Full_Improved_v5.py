#!/usr/bin/env python3
"""
Vortexdomain Trading Signal Bot - Fixed & Hardened Version
Educational signals only. No guarantee of profitability.
"""

import os
import re
import signal
import threading
import time
import logging
import random
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime, timedelta
from io import BytesIO

import requests
import pytz
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import telebot
from telebot import types
from telebot.apihelper import ApiTelegramException
from gtts import gTTS

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("vortexdomain")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
EAT = pytz.timezone("Africa/Nairobi")
TOKEN = os.getenv("TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL_ID = int(os.getenv("CHANNEL_ID", "-1003756434716"))
BRAND_NAME = "Vortexdomain"
MPESA_NUMBER = "0143773606"
MPESA_NAME = "Dennis.M"
USDT_TRC20 = "TKmrfGK34VTopXQP8wRPWoW8a4G2PeaffL"
MY_TRC20 = USDT_TRC20
USDT_CONTRACT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
CHANNEL_LINK = "https://t.me/+2cgadtF2f1g4YzFk"
BOT_LINK = "https://t.me/DENVERLYK_BOT"

ALL_PAIRS = [
    "BTC/USD", "ETH/USD", "BNB/USD", "SOL/USD", "XRP/USD", "ADA/USD",
    "DOGE/USD", "AVAX/USD", "LTC/USD", "LINK/USD",
    "XAU/USD", "XAG/USD",
    "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "NZD/USD", "USD/CAD",
    "USD/CHF", "EUR/JPY", "GBP/JPY", "EUR/GBP", "GBP/AUD", "EUR/AUD",
    "AUD/JPY", "GBP/CAD", "EUR/CAD",
    "US30/USD", "NAS100/USD", "SPX500/USD",
]

BINANCE_MAP = {
    "BTC/USD": "BTCUSDT", "ETH/USD": "ETHUSDT", "BNB/USD": "BNBUSDT",
    "SOL/USD": "SOLUSDT", "XRP/USD": "XRPUSDT", "ADA/USD": "ADAUSDT",
    "DOGE/USD": "DOGEUSDT", "AVAX/USD": "AVAXUSDT", "LTC/USD": "LTCUSDT",
    "LINK/USD": "LINKUSDT",
}

BINANCE_TF = {
    "1min": "1m", "1m": "1m", "5min": "5m", "5m": "5m",
    "15min": "15m", "15m": "15m", "1h": "1h", "4h": "4h",
}

TWELVEDATA_TF = {
    "1m": "1min", "1min": "1min",
    "5m": "5min", "5min": "5min",
    "15m": "15min", "15min": "15min",
    "1h": "1h", "1hour": "1h",
    "4h": "4h", "4hour": "4h",
}

TF_LABELS = {
    "1m": "⚡ SCALP 1 MIN",
    "5m": "🔥 INTRADAY 5 MIN",
    "15m": "📈 SWING 15 MIN",
    "1h": "💎 POSITION 1 HOUR",
    "4h": "🏛️ POSITION 4 HOUR",
}

MIN_ADX_STRICT = 20
MIN_ATR_P = 0.10
MAX_SPREAD_P = 0.40

# ---------------------------------------------------------------------------
# Global state & locks
# ---------------------------------------------------------------------------
bot = telebot.TeleBot(TOKEN, threaded=True, num_threads=12, skip_pending=False)

key_index = 0
USER_TF = {}
USER_MODE = {}
USER_AWAITING_BALANCE = {}
USER_PAIR = {}
USER_STATE_TICKET = {}
USER_CALC_STATE = {}
ADMIN_STATE = {}
LOSS_COOLDOWN_PAIRS = {}
NEWS_PAIRS_BLOCK = {}
PAIR_PERFORMANCE = {}
PENDING_WIN_PROOFS = {}
KLINES_CACHE = {}
FOMO_INDEX = 0

USER_LOCK = threading.Lock()
CACHE_LOCK = threading.Lock()
MARKET_STATE_LOCK = threading.Lock()
USER_LAST_SIGNAL_TS = {}

# ---------------------------------------------------------------------------
# Voice note templates
# ---------------------------------------------------------------------------
BUY_VNS = [
    "Alright team, high probability BUY forming, {pair_label} {pair}, {tf_spoken}, BUY now,,, bearish exhausting, bouncing from EMA twenty one, RSI {rsi}, ADX {adx} strong, confidence {conf} of six, entry {entry}, stop {sl}, take profit {tp}, lets secure win",
    "Team listen, {pair} perfect BUY setup, {tf_spoken}, price above EMA 200 bullish, EMA 21 above 50, RSI {rsi} healthy, ADX {adx} confirms strength, confidence {conf} of six, entry {entry}, sl {sl}, tp {tp}, take it now",
    "Boom, {pair} BUY alert, {tf_spoken}, bullish engulfing at support, EMA 9 above 21, RSI {rsi} not overbought, ADX {adx} strong trend, confidence {conf}, entry {entry}, stop {sl}, tp {tp}, send it",
    "Attention pride, {pair_label} {pair} BUY, {tf_spoken}, support holding, bounced from EMA 21, volume up, RSI {rsi}, ADX {adx} buyers control, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Yo team, {pair} BUY opportunity, {tf_spoken}, double bottom formed, MACD bullish, RSI {rsi}, ADX {adx}, textbook bullish retest, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair_label} {pair} BUY now, {tf_spoken}, trend up, price above EMA 200, pullback finished at EMA 21, RSI {rsi}, ADX {adx}, confidence {conf}, entry {entry}, sl {sl}, tp {tp}, secure bag",
    "Beast mode BUY, {pair}, {tf_spoken}, bears trapped, price above EMA 21, RSI {rsi} rising, ADX {adx} momentum strong, conf {conf}, entry {entry}, stop {sl}, tp {tp}, lets go",
    "Team {pair} BUY, {tf_spoken}, London bullish, price respecting EMA 21 support, RSI {rsi}, ADX {adx} solid, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Lions, {pair} BUY setup, {tf_spoken}, bullish divergence RSI, price above MA 50, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} BUY forming, {tf_spoken}, golden cross EMA 9 over 21, RSI {rsi} 50 plus, ADX {adx} strong, confidence {conf}, entry {entry}, stop {sl}, tp {tp}",
    "Ok team {pair} BUY, {tf_spoken}, New York buying, support bounce confirmed, EMA 21 floor, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair_label} {pair} BUY alert, {tf_spoken}, price broke previous high, retest holding, ADX {adx}, RSI {rsi}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "BUY {pair}, {tf_spoken}, bullish pin bar at EMA 21, buyers stepping in, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} BUY now, {tf_spoken}, oversold bounce, RSI {rsi} turning up from 40, ADX {adx} expansion, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Team {pair} BUY, {tf_spoken}, above EMA 200 bullish bias, pullback to EMA 21 done, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair_label} {pair} high probability BUY, {tf_spoken}, triple confluence, EMA 21 support, RSI 50 support, ADX {adx} strong, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} BUY, {tf_spoken}, bullish order block tapped, reacting up, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Attention {pair} BUY, {tf_spoken}, uptrend continuation, EMA 21 and 50 aligned up, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} BUY setup, {tf_spoken}, breakout retest buy, volume confirms, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Final call {pair} BUY, {tf_spoken}, bullish market structure, higher low formed at EMA 21, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
]

SELL_VNS = [
    "Alright team, high probability SELL forming, {pair_label} {pair}, {tf_spoken}, SELL now,,, bullish exhausting, retesting EMA twenty one resistance, RSI {rsi} down, ADX {adx} showing drop, confidence {conf} of six, entry {entry}, stop {sl}, take profit {tp}, lets secure win",
    "Team listen, {pair} perfect SELL setup, {tf_spoken}, price below EMA 200 bearish, EMA 21 below 50, RSI {rsi} weak, ADX {adx} confirms weakness, conf {conf} of six, entry {entry}, sl {sl}, tp {tp}, take now",
    "Boom, {pair} SELL alert, {tf_spoken}, bearish engulfing at resistance, EMA 9 below 21, RSI {rsi} not oversold, ADX {adx} strong down, conf {conf}, entry {entry}, stop {sl}, tp {tp}, send it",
    "Attention pride, {pair_label} {pair} SELL, {tf_spoken}, resistance holding, rejected from EMA 21, volume up, RSI {rsi}, ADX {adx} sellers control, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Yo team, {pair} SELL opportunity, {tf_spoken}, double top formed, MACD bearish, RSI {rsi}, ADX {adx}, textbook bearish retest, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair_label} {pair} SELL now, {tf_spoken}, trend down, price below EMA 200, pullback done at EMA 21, RSI {rsi}, ADX {adx}, confidence {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Beast mode SELL, {pair}, {tf_spoken}, bulls trapped, price rejecting below EMA 21, RSI {rsi} falling, ADX {adx} strong down, conf {conf}, entry {entry}, stop {sl}, tp {tp}",
    "Team {pair} SELL, {tf_spoken}, London bearish, price respecting EMA 21 resistance, RSI {rsi}, ADX {adx} solid, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Lions, {pair} SELL setup, {tf_spoken}, bearish divergence RSI, below MA 50, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} SELL forming, {tf_spoken}, death cross EMA 9 under 21, RSI {rsi} 50 minus, ADX {adx} strong, conf {conf}, entry {entry}, stop {sl}, tp {tp}",
    "Ok team {pair} SELL, {tf_spoken}, New York selling, resistance rejection confirmed, EMA 21 ceiling, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair_label} {pair} SELL alert, {tf_spoken}, price broke previous low, retest holding, ADX {adx}, RSI {rsi}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "SELL {pair}, {tf_spoken}, bearish pin bar at EMA 21, sellers stepping in, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} SELL now, {tf_spoken}, overbought drop, RSI {rsi} turning down from 60, ADX {adx} expansion, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Team {pair} SELL, {tf_spoken}, below EMA 200 bearish bias, pullback to EMA 21 done, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair_label} {pair} high probability SELL, {tf_spoken}, triple confluence, EMA 21 resistance, RSI 50 resistance, ADX {adx} strong, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} SELL, {tf_spoken}, bearish order block tapped, reacting down, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Attention {pair} SELL, {tf_spoken}, downtrend continuation, EMA 21 and 50 aligned down, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "{pair} SELL setup, {tf_spoken}, breakdown retest sell, volume confirms, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
    "Final call {pair} SELL, {tf_spoken}, bearish market structure, lower high formed at EMA 21, RSI {rsi}, ADX {adx}, conf {conf}, entry {entry}, sl {sl}, tp {tp}",
]

FOMO_TEXTS = [
    "Don't just watch! Others just profited from this signal in bot! Tap below and get yours in 3 seconds!",
    "🔥 12 traders just took this {pair} signal - you're missing out!",
    "⚡ {pair} pumping right now - entry closing in seconds!",
    "💰 {pair} just hit TP! Next signal loading - tap FAST!",
    "👀 47 users viewing {pair} right now - don't be last!",
    "🚀 {pair} whale alert! Smart money entering NOW!",
    "⏰ {pair} setup expires in 2 min - tap before it's gone!",
    "🔔 {pair} ALERT: 89% win rate on this pattern last week!",
    "💎 {pair} diamond setup - only 3% get this quality!",
    "⚠️ {pair} breaking out - 20 people already in profit!",
    "🎯 {pair} perfect retest - institutions buying here!",
    "🔥 {pair} momentum building - FOMO is real!",
    "💵 {pair} +$127 average profit today - your turn!",
    "🏆 {pair} top performer - 6 wins in a row!",
    "🌊 {pair} wave incoming - catch it or watch others win!",
]

def clear_user_states(uid, chat_id=None):
    with USER_LOCK:
        USER_AWAITING_BALANCE.pop(uid, None)
        USER_STATE_TICKET.pop(uid, None)
        if chat_id is not None:
            ADMIN_STATE.pop(chat_id, None)

def get_next_fomo(pair=""):
    global FOMO_INDEX
    with USER_LOCK:
        msg = FOMO_TEXTS[FOMO_INDEX % len(FOMO_TEXTS)]
        FOMO_INDEX += 1
    try:
        return msg.format(pair=pair) if "{pair}" in msg else msg
    except Exception:
        return msg

# ---------------------------------------------------------------------------
# Database (always closes connections cleanly)
# ---------------------------------------------------------------------------
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vortexdomain.db")

def open_db_conn():
    conn = sqlite3.connect(DB_PATH, timeout=60, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn

@contextmanager
def get_db():
    conn = open_db_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS subscribers (
                user_id BIGINT PRIMARY KEY,
                phone TEXT,
                expiry TIMESTAMP,
                plan TEXT,
                balance FLOAT DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id BIGINT,
                amount INT,
                plan TEXT,
                mpesa_code TEXT UNIQUE,
                date TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS pair_stats (
                pair TEXT PRIMARY KEY,
                wins INT DEFAULT 0,
                loss INT DEFAULT 0,
                blocked_until FLOAT DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS daily_stats (
                date DATE PRIMARY KEY,
                wins INT DEFAULT 0,
                loss INT DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS active_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id BIGINT,
                pair TEXT,
                direction TEXT,
                entry_price FLOAT,
                expiry TIMESTAMP,
                tf TEXT,
                entry_time TIMESTAMP,
                stake FLOAT DEFAULT 0,
                tp_price FLOAT DEFAULT 0,
                sl_price FLOAT DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                new_user BIGINT PRIMARY KEY,
                referrer BIGINT,
                paid BOOLEAN DEFAULT FALSE,
                date TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_stats (
                user_id BIGINT PRIMARY KEY,
                wins INT DEFAULT 0,
                loss INT DEFAULT 0,
                total_fixed FLOAT DEFAULT 0,
                total_real FLOAT DEFAULT 0,
                total_pips FLOAT DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS usdt_payments (
                txid TEXT PRIMARY KEY,
                user_id BIGINT,
                amount FLOAT,
                date TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS expiry_warned (
                user_id BIGINT,
                warn_type TEXT,
                PRIMARY KEY (user_id, warn_type)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS pending_activations (
                user_id BIGINT PRIMARY KEY,
                code TEXT,
                days INT,
                date TIMESTAMP
            )
        """)
        for col_sql in (
            "ALTER TABLE active_trades ADD COLUMN mode TEXT DEFAULT 'POCKET'",
            "ALTER TABLE active_trades ADD COLUMN tp2_price FLOAT DEFAULT 0",
            "ALTER TABLE active_trades ADD COLUMN trailing_active BOOLEAN DEFAULT 0",
        ):
            try:
                cur.execute(col_sql)
            except Exception:
                pass
    log.info("Database initialized")

init_db()

# ---------------------------------------------------------------------------
# User helpers
# ---------------------------------------------------------------------------
def save_user_balance(uid, bal):
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE subscribers SET balance=? WHERE user_id=?", (bal, uid))
            if cur.rowcount == 0:
                cur.execute(
                    "INSERT INTO subscribers (user_id, phone, expiry, plan, balance) "
                    "VALUES (?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET balance=excluded.balance",
                    (uid, "FREE", None, "FREE", bal),
                )
    except Exception as e:
        log.exception("save_user_balance: %s", e)

def get_user_balance(uid):
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT balance FROM subscribers WHERE user_id=?", (uid,))
            r = cur.fetchone()
            return float(r[0]) if r and r[0] is not None else 0.0
    except Exception:
        return 0.0

def is_active(uid):
    if ADMIN_ID and int(uid) == int(ADMIN_ID):
        return True
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT expiry FROM subscribers WHERE user_id=?", (uid,))
            res = cur.fetchone()
            if not res or not res[0]:
                return False
            exp = res[0]
            if isinstance(exp, str):
                exp = datetime.fromisoformat(exp.replace("Z", "+00:00"))
            if exp.tzinfo is None:
                exp = EAT.localize(exp)
            else:
                exp = exp.astimezone(EAT)
            return exp > datetime.now(EAT)
    except Exception as e:
        log.exception("is_active: %s", e)
        return False

def is_admin(uid):
    return bool(ADMIN_ID) and int(uid) == int(ADMIN_ID)

def send_admin_alert(text, reply_markup=None):
    if not ADMIN_ID:
        log.warning("ADMIN_ID not configured; skipped admin alert: %s", text[:120])
        return
    try:
        bot.send_message(ADMIN_ID, text, reply_markup=reply_markup)
    except Exception as e:
        log.warning("Failed sending admin alert: %s", e)

def get_pair_label(s):
    s = s.upper()
    if any(x in s for x in ["BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "AVAX", "LINK", "LTC"]):
        return "🟡 CRYPTO"
    if "XAU" in s or "XAG" in s:
        return "🟠 METAL"
    if any(x in s for x in ["US30", "NAS", "SPX"]):
        return "🟣 INDEX"
    return "🔵 FOREX"

def get_session():
    h = datetime.now(EAT).hour
    if 3 <= h < 11:
        return "TOKYO"
    if 10 <= h < 18:
        return "LONDON"
    if 15 <= h < 23:
        return "NEW YORK"
    return "OVERLAP"

def spoken_tf(tf):
    tf = str(tf).lower().strip()
    if "15min" in tf or tf == "15m":
        return "15 minute time frame"
    if "5min" in tf or tf == "5m":
        return "5 minute time frame"
    if "1h" in tf:
        return "1 hour time frame"
    if "4h" in tf:
        return "4 hour time frame"
    if "1m" in tf or tf == "1min":
        return "1 minute time frame"
    return f"{tf} time frame"

def main_menu(uid=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    if uid and is_admin(uid):
        markup.add(types.KeyboardButton("👑 Admin Panel"))
    markup.add(
        types.KeyboardButton("💎 Subscribe"),
        types.KeyboardButton("🌊 Market"),
        types.KeyboardButton("🔮 Best Setup"),
    )
    markup.add(
        types.KeyboardButton("📊 My Stats"),
        types.KeyboardButton("🎁 Referral"),
        types.KeyboardButton("💰 Balance"),
    )
    markup.add(
        types.KeyboardButton("💰 Risk Calc"),
        types.KeyboardButton("💹 PocketOption Mode"),
        types.KeyboardButton("📈 MT5 Mode"),
    )
    markup.add(
        types.KeyboardButton("🟡 CRYPTO"),
        types.KeyboardButton("🔵 FOREX"),
        types.KeyboardButton("🟣 INDEX/METAL"),
    )
    markup.add(types.KeyboardButton("🆘 Support"))
    row = []
    for p in ALL_PAIRS:
        row.append(types.KeyboardButton(f"{get_pair_label(p)} {p}"))
        if len(row) == 2:
            markup.add(*row)
            row = []
    if row:
        markup.add(*row)
    return markup

# ---------------------------------------------------------------------------
# Market data
# ---------------------------------------------------------------------------
def get_key():
    keys = [k.strip() for k in os.getenv("TWELVEDATA_KEYS", "").split(",") if k.strip()]
    if not keys:
        return None
    global key_index
    with USER_LOCK:
        k = keys[key_index % len(keys)]
        key_index += 1
    return k

def get_binance_klines(symbol, interval="5min", limit=80):
    try:
        bsym = BINANCE_MAP.get(symbol)
        if not bsym:
            return None
        tf = BINANCE_TF.get(str(interval).lower(), "5m")
        limit = min(limit, 1000)
        endpoints = [
            f"https://api.binance.com/api/v3/klines?symbol={bsym}&interval={tf}&limit={limit}",
            f"https://data-api.binance.vision/api/v3/klines?symbol={bsym}&interval={tf}&limit={limit}",
            f"https://api1.binance.com/api/v3/klines?symbol={bsym}&interval={tf}&limit={limit}",
        ]
        for url in endpoints:
            try:
                r = requests.get(url, timeout=5).json()
                if isinstance(r, list) and len(r) > 10:
                    return [
                        [int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5])]
                        for k in r
                    ]
            except Exception:
                continue
        return None
    except Exception:
        return None

def get_twelvedata_klines(symbol, interval="5min", limit=80):
    try:
        td_interval = TWELVEDATA_TF.get(str(interval).lower().strip(), str(interval).lower().strip())
        key_cache = f"{symbol}_{td_interval}_{limit}"
        with CACHE_LOCK:
            if key_cache in KLINES_CACHE:
                ts, data = KLINES_CACHE[key_cache]
                if time.time() - ts < 60:
                    return data
        for _ in range(3):
            k = get_key()
            if not k:
                return None
            url = (
                f"https://api.twelvedata.com/time_series"
                f"?symbol={symbol}&interval={td_interval}&outputsize={limit}&apikey={k}"
            )
            try:
                r = requests.get(url, timeout=6).json()
                if "code" in r and r["code"] == 429:
                    continue
                if "values" not in r:
                    continue
                klines = []
                for v in reversed(r["values"]):
                    try:
                        ts = int(
                            datetime.strptime(v["datetime"], "%Y-%m-%d %H:%M:%S").timestamp() * 1000
                        )
                        klines.append(
                            [
                                ts,
                                float(v["open"]),
                                float(v["high"]),
                                float(v["low"]),
                                float(v["close"]),
                                float(v.get("volume", 0)),
                            ]
                        )
                    except Exception:
                        continue
                if klines:
                    with CACHE_LOCK:
                        KLINES_CACHE[key_cache] = (time.time(), klines)
                    return klines
            except Exception:
                continue
        return None
    except Exception:
        return None

def get_klines(symbol, interval="5min", limit=80):
    try:
        if symbol in BINANCE_MAP:
            b = get_binance_klines(symbol, interval, limit)
            if b:
                return b
            key_cache = f"{symbol}_{interval}_{limit}"
            with CACHE_LOCK:
                if key_cache in KLINES_CACHE:
                    ts, data = KLINES_CACHE[key_cache]
                    if time.time() - ts < 300:
                        return data
            return None
        return get_twelvedata_klines(symbol, interval, limit)
    except Exception:
        return None

def get_live_price(pair):
    bsym = BINANCE_MAP.get(pair)
    if bsym:
        for host in (
            "https://api.binance.com",
            "https://api1.binance.com",
            "https://api2.binance.com",
            "https://api3.binance.com",
            "https://api4.binance.com",
        ):
            try:
                resp = requests.get(
                    f"{host}/api/v3/ticker/price",
                    params={"symbol": bsym},
                    timeout=6,
                )
                resp.raise_for_status()
                data = resp.json()
                price = data.get("price")
                if price is not None and float(price) > 0:
                    return float(price)
            except Exception as e:
                log.debug("Binance ticker failed %s: %s", pair, e)

        try:
            resp = requests.get(
                "https://fapi.binance.com/fapi/v1/ticker/price",
                params={"symbol": bsym},
                timeout=6,
            )
            resp.raise_for_status()
            data = resp.json()
            price = data.get("price")
            if price is not None and float(price) > 0:
                return float(price)
        except Exception as e:
            log.debug("Binance futures ticker failed %s: %s", pair, e)

    keys = [k.strip() for k in os.getenv("TWELVEDATA_KEYS", "").split(",") if k.strip()]
    for key in keys:
        try:
            resp = requests.get(
                "https://api.twelvedata.com/price",
                params={"symbol": pair, "apikey": key},
                timeout=8,
            )
            resp.raise_for_status()
            data = resp.json()
            price = data.get("price")
            if price is not None and float(price) > 0:
                return float(price)
        except Exception as e:
            log.debug("TwelveData price failed %s: %s", pair, e)

    for name, loader in (
        ("BinanceKlines", lambda: get_binance_klines(pair, "1m", 3)),
        ("Klines", lambda: get_klines(pair, "1min", 3)),
        ("TwelveDataKlines", lambda: get_twelvedata_klines(pair, "1min", 3)),
    ):
        try:
            kl = loader()
            if kl:
                price = float(kl[-1][4])
                if price > 0:
                    return price
        except Exception as e:
            log.debug("%s failed %s: %s", name, pair, e)
    return None

# ---------------------------------------------------------------------------
# Indicators & regime-aware signal engine
# ---------------------------------------------------------------------------
def wilder_rma(series, period):
    return series.ewm(alpha=1 / period, adjust=False).mean()

def check_news_spike(klines):
    try:
        atr = np.mean([float(k[2]) - float(k[3]) for k in klines[-14:]])
        last_body = abs(float(klines[-1][4]) - float(klines[-1][1]))
        return last_body > atr * 2.8
    except Exception:
        return False

def is_high_volatility_block(pair):
    now = time.time()
    with MARKET_STATE_LOCK:
        if pair in LOSS_COOLDOWN_PAIRS and now - LOSS_COOLDOWN_PAIRS[pair] < 1800:
            return True
        if pair in NEWS_PAIRS_BLOCK and now < NEWS_PAIRS_BLOCK[pair]:
            return True
    return False

def set_news_block(pair, duration_sec=900):
    if not pair:
        return
    with MARKET_STATE_LOCK:
        NEWS_PAIRS_BLOCK[pair] = time.time() + duration_sec

def set_loss_cooldown(pair):
    if not pair:
        return
    with MARKET_STATE_LOCK:
        LOSS_COOLDOWN_PAIRS[pair] = time.time()

def detect_regime(closes, atr, adx, ema21, ema50, ema200):
    price = closes[-1]
    atr_p = (atr / price * 100) if price else 0
    trend_up = price > ema200 and ema21 > ema50
    trend_down = price < ema200 and ema21 < ema50
    strong_trend = adx > 25 and (trend_up or trend_down)
    if atr_p > 1.8:
        return "HIGH_VOL"
    if strong_trend:
        return "TREND"
    return "RANGE"

def calc_pro(klines, mode="POCKET", channel_mode=False, pair=""):
    if not klines or len(klines) < 50:
        return None
    if check_news_spike(klines):
        return None

    closes = np.array([float(k[4]) for k in klines])
    highs = np.array([float(k[2]) for k in klines])
    lows = np.array([float(k[3]) for k in klines])
    vols = np.array([float(k[5]) for k in klines])

    close_s = pd.Series(closes)
    high_s = pd.Series(highs)
    low_s = pd.Series(lows)

    ema9 = close_s.ewm(span=9, adjust=False).mean().iloc[-1]
    ema21 = close_s.ewm(span=21, adjust=False).mean().iloc[-1]
    ema50 = close_s.ewm(span=50, adjust=False).mean().iloc[-1]
    ema200 = close_s.ewm(span=200, min_periods=50, adjust=False).mean().iloc[-1]

    delta = close_s.diff()
    gain = delta.where(delta > 0, 0.0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0.0)).ewm(alpha=1 / 14, adjust=False).mean()
    avg_gain = float(gain.iloc[-1])
    avg_loss = float(loss.iloc[-1])
    if avg_loss == 0.0:
        rsi = 100.0 if avg_gain > 0.0 else 50.0
    else:
        rs = avg_gain / avg_loss
        rsi = 100.0 - (100.0 / (1.0 + rs))

    tr = pd.concat(
        [high_s - low_s, (high_s - close_s.shift()).abs(), (low_s - close_s.shift()).abs()],
        axis=1,
    ).max(axis=1)
    atr = wilder_rma(tr, 14).iloc[-1]
    if pd.isna(atr) or atr == 0:
        atr = closes[-1] * 0.002

    up_move = high_s.diff()
    down_move = low_s.diff().abs()
    plus_dm_raw = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0))
    minus_dm_raw = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0))
    plus_dm = wilder_rma(plus_dm_raw, 14)
    minus_dm = wilder_rma(minus_dm_raw, 14)
    plus_di = 100 * (plus_dm / atr) if atr != 0 else pd.Series([0])
    minus_di = 100 * (minus_dm / atr) if atr != 0 else pd.Series([0])
    dx_series = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx_val = wilder_rma(dx_series.fillna(0), 14).iloc[-1]
    adx = float(adx_val) if not pd.isna(adx_val) else 0.0

    ema12 = close_s.ewm(span=12).mean()
    ema26 = close_s.ewm(span=26).mean()
    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=9).mean()
    macd_bull = macd_line.iloc[-1] > signal_line.iloc[-1]

    vol_avg = np.mean(vols[-20:]) if len(vols) >= 20 else np.mean(vols)
    vol_now = vols[-1]
    vol_ok = vol_now > vol_avg * 1.1 if vol_avg > 0 else True

    session = get_session()
    price = closes[-1]
    atr_p = atr / price * 100
    dist_ema = abs(price - ema21) / price * 100

    is_forex = (
        pair
        and pair not in BINANCE_MAP
        and not any(x in pair for x in ("XAU", "XAG", "US30", "NAS", "SPX"))
    )

    regime = detect_regime(closes, atr, adx, ema21, ema50, ema200)

    if regime == "HIGH_VOL":
        set_news_block(pair, 900)
        return None

    min_adx = 14 if is_forex else MIN_ADX_STRICT
    if regime == "RANGE":
        min_adx += 4
    if channel_mode:
        min_adx += 3

    min_atr_p = 0.02 if is_forex else MIN_ATR_P
    atr_max = 1.2 if is_forex else 2.0

    if atr_p > atr_max:
        set_news_block(pair, 900)
        return None

    if channel_mode:
        if adx < min_adx:
            return None
        if rsi < 32 or rsi > 78:
            return None
        if atr_p < min_atr_p:
            return None
        if dist_ema > MAX_SPREAD_P and not is_forex:
            return None
        if not vol_ok and not is_forex:
            return None
    else:
        if adx < (13 if is_forex else 18):
            return None

    if price > ema200 and ema21 > ema50 and rsi > 48:
        direction = "BUY"
    elif price < ema200 and ema21 < ema50 and rsi < 52:
        direction = "SELL"
    else:
        direction = "BUY" if closes[-1] > ema21 else "SELL"

    conf = 2
    if adx > 22:
        conf += 1
    if adx > 28:
        conf += 1
    if (price > ema200 and direction == "BUY") or (price < ema200 and direction == "SELL"):
        conf += 1
    if vol_ok:
        conf += 1
    if session in ("LONDON", "NEW YORK", "OVERLAP"):
        conf += 1
    if (macd_bull and direction == "BUY") or (not macd_bull and direction == "SELL"):
        conf += 1
    if regime == "TREND":
        conf = min(5, conf + 1)
    conf = min(5, conf)

    if conf <= 2:
        return None
    if channel_mode and conf < 4:
        return None

    entry = closes[-1]
    if mode == "POCKET":
        sl = entry - atr * 1.5 if direction == "BUY" else entry + atr * 1.5
        tp = entry + atr * 2.8 if direction == "BUY" else entry - atr * 2.8
        strength = "POCKET"
        tp2 = None
    else:
        sl = entry - atr * 2.0 if direction == "BUY" else entry + atr * 2.0
        tp = entry + atr * 3.0 if direction == "BUY" else entry - atr * 3.0
        tp2 = entry + atr * 5.0 if direction == "BUY" else entry - atr * 5.0
        strength = "MT5 STRONG" if conf >= 4 else "MT5"

    sl_p = abs(entry - sl) / entry * 100
    tp_p = abs(tp - entry) / entry * 100
    tp2_p = abs(tp2 - entry) / entry * 100 if tp2 else 0

    if mode == "MT5":
        if sl_p < 0.08 or sl_p > 2.5:
            return None
    else:
        if sl_p < 0.18 or sl_p > 1.2:
            return None
    if tp_p / sl_p < 1.7:
        return None

    rr = round(tp_p / sl_p, 2)
    rr2 = round(tp2_p / sl_p, 2) if tp2 else rr

    return {
        "direction": direction,
        "entry": entry,
        "sl": sl,
        "tp": tp,
        "tp2": tp2,
        "adx": adx,
        "rsi": rsi,
        "conf": conf,
        "strength": strength,
        "ema21": ema21,
        "ema50": ema50,
        "ema200": ema200,
        "ema9": ema9,
        "macd_bull": macd_bull,
        "atr": atr,
        "klines": klines,
        "sl_p": sl_p,
        "tp_p": tp_p,
        "tp2_p": tp2_p,
        "rr": rr,
        "rr2": rr2,
        "vol_ok": vol_ok,
        "session": session,
        "atr_p": atr_p,
        "regime": regime,
    }

# ---------------------------------------------------------------------------
# Chart & voice helpers
# ---------------------------------------------------------------------------
def generate_chart_pro(pair, sig, uid):
    try:
        klines = sig["klines"][-60:]
        opens = [float(k[1]) for k in klines]
        highs = [float(k[2]) for k in klines]
        lows = [float(k[3]) for k in klines]
        closes = [float(k[4]) for k in klines]
        times = [datetime.fromtimestamp(k[0] / 1000, tz=EAT) for k in klines]

        fig, ax = plt.subplots(figsize=(12, 6), facecolor="#121212")
        ax.set_facecolor("#121212")
        dates = mdates.date2num(times)
        avg_gap = np.mean(np.diff(dates)) if len(dates) > 1 else 0.01
        cw = avg_gap * 0.6

        for i in range(len(klines)):
            col = "#00ff88" if closes[i] >= opens[i] else "#ff4444"
            ax.plot([dates[i], dates[i]], [lows[i], highs[i]], color=col, linewidth=1)
            ax.add_patch(
                plt.Rectangle(
                    (dates[i] - cw / 2, min(opens[i], closes[i])),
                    cw,
                    max(abs(closes[i] - opens[i]), closes[i] * 0.0002),
                    facecolor=col,
                    edgecolor=col,
                )
            )

        cs = pd.Series([float(k[4]) for k in sig["klines"]])
        ax.plot(times, cs.ewm(span=9).mean().values[-60:], color="#FFD700", lw=1.2, label="EMA9")
        ax.plot(times, cs.ewm(span=21).mean().values[-60:], color="#1E90FF", lw=1.2, label="EMA21")
        ax.plot(times, cs.ewm(span=50).mean().values[-60:], color="#FFA500", lw=1, label="MA50")
        ax.plot(times, cs.ewm(span=200).mean().values[-60:], color="white", lw=1, label="MA200")

        ax.axhline(sig["entry"], color="#FFEB3B", ls="--", lw=1.4, label=f"Entry {sig['entry']:.4f}")
        ax.axhline(sig["sl"], color="#ff4444", ls=":", lw=1, label=f"SL -{sig['sl_p']:.2f}%")
        ax.axhline(sig["tp"], color="#00ff88", ls=":", lw=1, label=f"TP +{sig['tp_p']:.2f}%")
        if sig.get("tp2"):
            ax.axhline(sig["tp2"], color="#00E5FF", ls="-.", lw=1, label=f"TP2 +{sig['tp2_p']:.2f}%")

        ax.tick_params(colors="gray", labelsize=9)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=EAT))
        ax.grid(False)
        leg = ax.legend(loc="upper left", fontsize=7.5, facecolor="#1e1e1e", edgecolor="#333", framealpha=0.8)
        for t in leg.get_texts():
            t.set_color("white")

        banner = "#2E7D32" if sig["conf"] >= 4 else "#9E6A03"
        display_rr = "1:1.9" if "POCKET" in sig["strength"] else f"1:{sig['rr']}"
        fig.text(
            0.5,
            0.93,
            f"{BRAND_NAME} || {pair} {sig.get('tf', '5MIN')} {sig['direction']} {sig['strength']} | "
            f"ADX {sig['adx']:.0f} RSI {sig['rsi']:.0f} Conf {sig['conf']}/5 RR {display_rr} | {sig.get('regime', '')}",
            ha="center",
            fontsize=9,
            color="white",
            weight="bold",
            bbox=dict(facecolor=banner, alpha=0.95, pad=5, boxstyle="round,pad=0.4"),
        )
        plt.tight_layout(pad=0.8)
        buf = BytesIO()
        plt.savefig(buf, format="png", facecolor="#121212", dpi=150, bbox_inches="tight")
        buf.seek(0)
        plt.close(fig)
        return buf
    except Exception as e:
        log.exception("generate_chart_pro: %s", e)
        return None

def build_custom_vn_text(sig):
    try:
        direction = sig.get("direction", "BUY")
        pair = sig.get("pair", "BTC/USD")
        tf = sig.get("tf", "5min")
        pair_label = get_pair_label(pair)
        template = random.choice(BUY_VNS if direction == "BUY" else SELL_VNS)
        return template.format(
            pair_label=pair_label,
            pair=pair,
            tf_spoken=spoken_tf(tf),
            direction=direction,
            adx=f"{min(sig.get('adx', 32), 48):.0f}",
            conf=min(sig.get("conf", 5), 6),
            rsi=f"{int(sig.get('rsi', 50))}",
            entry=f"{sig.get('entry', 0):.5f}",
            sl=f"{sig.get('sl', 0):.5f}",
            tp=f"{sig.get('tp', 0):.5f}",
        )
    except Exception:
        return f"{sig.get('pair', 'BTC/USD')} {sig.get('direction', 'BUY')} entry {sig.get('entry', 0)}"

def send_manager_vn_to_channel(sig):
    mp3_path = None
    try:
        vn_text = build_custom_vn_text(sig)[:450]
        mp3_path = f"/tmp/vn_{sig.get('pair', 'BTC').replace('/', '')}_{int(time.time())}_{random.randint(100,999)}.mp3"
        gTTS(text=vn_text, lang="en", slow=False, tld="com").save(mp3_path)
        if os.path.exists(mp3_path):
            with open(mp3_path, "rb") as v:
                bot.send_voice(
                    CHANNEL_ID,
                    v,
                    caption=f"🎙️ MANAGER: {sig.get('tf', '').upper()} {sig.get('pair')} {sig.get('direction')} CONF {sig.get('conf', 5)}/5",
                    timeout=20,
                )
    except Exception as e:
        log.warning("Channel VN fail: %s", e)
    finally:
        if mp3_path and os.path.exists(mp3_path):
            try:
                os.remove(mp3_path)
            except Exception:
                pass

def check_mtf(pair, tf, direction):
    higher = {"5min": "15min", "5m": "15min", "15min": "1h", "15m": "1h", "1h": "4h", "4h": "1h", "1m": "5min", "1min": "5min"}.get(tf)
    if not higher:
        return True, "No higher TF", 0
    klines_h = get_klines(pair, higher, 80)
    if not klines_h:
        return True, "No MTF data", 0
    sig_h = calc_pro(klines_h, pair=pair)
    if not sig_h:
        return True, "No MTF setup", 0
    aligned = sig_h["direction"] == direction
    return aligned, f"{spoken_tf(higher)} {sig_h['direction']} ADX {sig_h['adx']:.0f}", sig_h["adx"]

def post_to_channel(sig, pair, tf):
    try:
        chart = generate_chart_pro(pair, sig, ADMIN_ID)
        fomo = get_next_fomo(pair)
        _, mtf_t, _ = check_mtf(pair, tf.lower(), sig["direction"])
        mode_icon = "💹 POCKET" if "POCKET" in sig["strength"] else "📈 MT5"
        caption = (
            f"{TF_LABELS.get(tf.lower().replace('min', 'm'), '')} {sig['direction']} "
            f"{get_pair_label(pair)} {pair}\n"
            f"{mode_icon} {pair} | {sig['session']} | TF: {tf.upper()} | Regime: {sig.get('regime', '')}\n"
            f"📊 CONF {sig['conf']}/5 | ADX {sig['adx']:.0f} | RSI {sig['rsi']:.0f}\n"
            f"📈 Entry: {sig['entry']:.5f}\n"
            f"✅ Aligned: {spoken_tf(tf)} {sig['direction']} + {mtf_t}\n\n"
            f"🔥 {fomo}\n\n⚠️ Educational only. Risk capital you can afford to lose."
        )
        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton(
                f"🤖 GET LIVE {tf.upper()} SIGNAL IN BOT", url=BOT_LINK
            )
        )
        if chart:
            bot.send_photo(CHANNEL_ID, chart, caption=caption, reply_markup=markup)
        else:
            bot.send_message(CHANNEL_ID, caption, reply_markup=markup)
        send_manager_vn_to_channel({**sig, "pair": pair, "tf": tf})
    except Exception as e:
        log.exception("post_to_channel: %s", e)

# ---------------------------------------------------------------------------
# Subscription / payment helpers
# ---------------------------------------------------------------------------
def extend_user_expiry(target_id, days):
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT expiry FROM subscribers WHERE user_id=?", (target_id,))
            r = cur.fetchone()
            base = datetime.now(EAT)
            if r and r[0]:
                exp = r[0]
                if isinstance(exp, str):
                    exp = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                if exp.tzinfo is None:
                    exp = EAT.localize(exp)
                else:
                    exp = exp.astimezone(EAT)
                if exp > base:
                    base = exp
            new_exp = base + timedelta(days=days)
            cur.execute(
                "INSERT INTO subscribers (user_id, phone, expiry, plan) VALUES (?,?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET expiry=?, plan=?",
                (target_id, f"ADMIN+{days}d", new_exp, f"{days}d", new_exp, f"{days}d"),
            )
            cur.execute("DELETE FROM expiry_warned WHERE user_id=?", (target_id,))
            return new_exp
    except Exception as e:
        log.exception("extend_user_expiry: %s", e)
        return None

def verify_tron_usdt(txid):
    for _ in range(3):
        try:
            url = f"https://apilist.tronscanapi.com/api/transaction-info?hash={txid}"
            r = requests.get(url, timeout=12).json()
            if r and r.get("contractRet") == "SUCCESS" and r.get("confirmed", True):
                for t in r.get("trc20TransferInfo", []):
                    to_addr = (t.get("to_address") or "").strip()
                    contract = (t.get("contract_address") or "").strip()
                    symbol = (t.get("symbol") or "").strip()
                    is_usdt = contract == USDT_CONTRACT or ("USDT" in symbol.upper() and contract != "")
                    if is_usdt and to_addr == MY_TRC20:
                        try:
                            decimals = int(t.get("decimals", 6))
                            amount = float(t.get("amount_str", "0")) / (10 ** decimals)
                        except Exception:
                            amount = 0.0
                        if amount > 0:
                            return True, round(amount, 2), to_addr
        except Exception:
            pass
        time.sleep(2)
    return False, 0, None

def auto_activate_usdt(uid, txid, amount):
    days = 7 if 15 <= amount < 35 else 30 if amount >= 35 else 0
    if days == 0:
        bot.send_message(uid, f"❌ Amount ${amount} not valid.")
        return False
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT txid FROM usdt_payments WHERE txid=?", (txid,))
            if cur.fetchone():
                bot.send_message(uid, "❌ TxID already used!")
                return False
            expiry = datetime.now(EAT) + timedelta(days=days)
            cur.execute(
                "INSERT INTO subscribers (user_id, phone, expiry, plan) VALUES (?,?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET expiry=?, plan=?",
                (uid, f"USDT${amount}", expiry, f"{days}d", expiry, f"{days}d"),
            )
            cur.execute(
                "INSERT INTO usdt_payments (txid, user_id, amount, date) VALUES (?,?,?,?)",
                (txid, uid, amount, datetime.now(EAT)),
            )
        bot.send_message(uid, f"✅ USDT CONFIRMED! ${amount} -> {days} days ACTIVE!")
        send_admin_alert(f"💰 AUTO USDT User {uid} ${amount}={days}d")
        return True
    except Exception as e:
        log.exception("auto_activate_usdt: %s", e)
        return False

def calc_risk_text(bal, risk_pct):
    try:
        stake = bal * (risk_pct / 100)
        fixed_win = stake * 1.92
        lots = round(stake / 200, 2) if stake > 0 else 0.01
        if lots < 0.01:
            lots = 0.01
        real_win = lots * 40 * 10
        net10 = fixed_win * 6 - stake * 4
        return (
            f"🧮 REAL RISK CALCULATOR\n\n"
            f"💼 Balance: ${bal:.2f}\n"
            f"⚠️ Risk: {risk_pct}% = ${stake:.2f}\n\n"
            f"💹 POCKET FIXED (1:1.92):\n"
            f"Win +${fixed_win:.2f} | Loss -${stake:.2f}\n"
            f"10 trades 60% WR = +${net10:.2f} NET\n\n"
            f"📈 MT5 REAL:\n"
            f"Lot: {lots} | SL 20 pips = -${stake:.2f}\n"
            f"TP 40 pips = +${real_win:.2f} (RR 1:2)\n\n"
            f"💡 Fixed = Pocket profit\n"
            f"💡 Real = actual price move (MT5)\n\n"
            f"Type new balance e.g. 250"
        )
    except Exception as e:
        return f"Calc error {e}"

# ---------------------------------------------------------------------------
# Signal sending
# ---------------------------------------------------------------------------
def send_signal_pro(uid, pair, tf):
    with USER_LOCK:
        mode = USER_MODE.get(uid, "POCKET")
    tf_l = tf.lower()
    if is_high_volatility_block(pair):
        bot.send_message(uid, f"⏸️ {pair} cooling 30 mins - volatile", reply_markup=main_menu(uid))
        return

    klines = get_klines(pair, tf_l, 80) or get_binance_klines(pair, tf_l, 80)
    if not klines:
        bot.send_message(
            uid,
            f"❌ {pair} {tf.upper()} data cooling, try 1m later",
            reply_markup=main_menu(uid),
        )
        return

    sig = calc_pro(klines, mode=mode, channel_mode=False, pair=pair)
    if not sig:
        bot.send_message(
            uid,
            f"❌ No strong setup {pair} {tf.upper()} now - {get_session()} | Regime filter active",
            reply_markup=main_menu(uid),
        )
        return

    sig["tf"] = tf.upper()
    sig["pair"] = pair
    mtf_aligned, mtf_text, _ = check_mtf(pair, tf_l, sig["direction"])
    final_conf = min(5, sig["conf"] + (1 if mtf_aligned else 0))
    sig["conf"] = final_conf

    mode_icon = "💹 POCKET" if mode == "POCKET" else "📈 MT5"
    display_rr = "1:1.9" if mode == "POCKET" else f"1:{sig['rr']}"
    bal = get_user_balance(uid)
    stake = bal * 0.02 if bal > 0 else 2.0

    caption = (
        f"{mode_icon} {get_pair_label(pair)} {pair} {tf.upper()} {sig['direction']} {sig['strength']}\n"
        f"Regime: {sig.get('regime', 'N/A')}\n"
        f"Entry: {sig['entry']:.5f}\n"
        f"SL: {sig['sl']:.5f} (-{sig['sl_p']:.2f}%) TP1: {sig['tp']:.5f} (+{sig['tp_p']:.2f}%)\n"
        f"RR {display_rr} ADX {sig['adx']:.0f} RSI {sig['rsi']:.0f} Conf {final_conf}/5\n"
        f"{'✅ ' + mtf_text if mtf_aligned else '⚠️ ' + mtf_text} | {sig['session']}\n"
        f"⏰ Result AFTER {tf.upper()} exact"
    )
    if bal > 0:
        caption += (
            f"\n\n💰 Bal ${bal:.0f} Stake ${stake:.2f} (2%) "
            f"Win Fixed +${stake * 1.9:.2f} Real +${stake * 2.5:.2f}"
        )

    bot.send_message(uid, caption, reply_markup=main_menu(uid))

    def after_signal():
        try:
            chart = generate_chart_pro(pair, sig, uid)
            if chart:
                bot.send_photo(
                    uid,
                    chart,
                    caption=f"{pair} {tf.upper()} {sig['direction']} ADX {sig['adx']:.0f}",
                )
        except Exception as e:
            log.exception("chart err: %s", e)

        mp3_path = None
        try:
            vn_text = build_custom_vn_text(sig)[:450]
            mp3_path = f"/tmp/vn_user_{uid}_{int(time.time())}_{random.randint(100,999)}.mp3"
            gTTS(text=vn_text, lang="en", slow=False).save(mp3_path)
            if os.path.exists(mp3_path):
                with open(mp3_path, "rb") as v:
                    bot.send_voice(
                        uid,
                        v,
                        caption=f"🎙️ {pair} {tf.upper()} {sig['direction']} CONF {sig['conf']}/5",
                        timeout=20,
                    )
        except Exception as e:
            log.warning("USER VN FAILED: %s", e)
            try:
                bot.send_message(uid, f"🎙️ VOICE: {build_custom_vn_text(sig)[:400]}")
            except Exception:
                pass
        finally:
            if mp3_path and os.path.exists(mp3_path):
                try:
                    os.remove(mp3_path)
                except Exception:
                    pass

        try:
            with get_db() as conn:
                cur = conn.cursor()
                now_eat = datetime.now(EAT)
                TF_MIN = {"1m": 1, "1min": 1, "5m": 5, "5min": 5, "15m": 15, "15min": 15, "1h": 60, "4h": 240}
                mins = TF_MIN.get(tf_l, 5)
                expiry = now_eat + timedelta(minutes=mins)
                cur.execute(
                    "INSERT INTO active_trades "
                    "(user_id, pair, direction, entry_price, expiry, tf, entry_time, stake, tp_price, sl_price, mode, tp2_price, trailing_active) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0)",
                    (
                        uid,
                        pair,
                        sig["direction"],
                        sig["entry"],
                        expiry.isoformat(),
                        tf_l,
                        now_eat.isoformat(),
                        stake,
                        sig["tp"],
                        sig["sl"],
                        mode,
                        float(sig["tp2"]) if sig.get("tp2") else 0.0,
                    ),
                )
        except Exception as e:
            log.exception("save trade err: %s", e)

        if final_conf >= 4 and sig["adx"] >= MIN_ADX_STRICT and mtf_aligned:
            sig_strict = calc_pro(klines, mode=mode, channel_mode=True, pair=pair)
            if sig_strict:
                post_to_channel(sig, pair, tf)

    threading.Thread(target=after_signal, daemon=True).start()

# ---------------------------------------------------------------------------
# Market scanner
# ---------------------------------------------------------------------------
def scan_one_job(args):
    symbol, tf_scan, mode = args
    try:
        if is_high_volatility_block(symbol):
            return None
        klines = get_klines(symbol, tf_scan, 80) or get_binance_klines(symbol, tf_scan, 80)
        if not klines:
            return None
        sig = calc_pro(klines, mode=mode, channel_mode=False, pair=symbol)
        if not sig:
            return None
        is_forex = symbol not in BINANCE_MAP
        if is_forex:
            if sig["adx"] < 13 or sig["conf"] < 2:
                return None
        else:
            if sig["adx"] < 18 or sig["conf"] < 3:
                return None
        label = get_pair_label(symbol)
        rr_text = "1:1.9" if mode == "POCKET" else f"1:{sig['rr']}"
        line = (
            f"{label} {symbol} {sig['direction']} ADX {sig['adx']:.0f} "
            f"Conf {sig['conf']}/5 RR {rr_text} ✅"
        )
        return (sig["adx"] + sig["conf"] * 10, line, symbol, tf_scan)
    except Exception:
        return None

def run_market_scan_thread(uid, tf):
    def scan_job():
        try:
            with USER_LOCK:
                mode = USER_MODE.get(uid, "POCKET")
            actual_tf = "15min" if mode == "MT5" else ("5min" if tf == "all" else tf.lower())
            bot.send_message(
                uid,
                f"🌊 SCAN {BRAND_NAME} {get_session()} {mode} 30 pairs {actual_tf.upper()}...",
            )
            good = []
            jobs = [(sym, actual_tf, mode) for sym in ALL_PAIRS]
            with ThreadPoolExecutor(max_workers=12) as ex:
                futures = {ex.submit(scan_one_job, j): j for j in jobs}
                for f in as_completed(futures):
                    res = f.result()
                    if res:
                        good.append(res)
            good = sorted(good, key=lambda x: x[0], reverse=True)[:15]
            if not good:
                bot.send_message(
                    uid,
                    f"🌊 {mode} No high-quality on {actual_tf.upper()} now",
                    reply_markup=main_menu(uid),
                )
                return
            kb = types.InlineKeyboardMarkup()
            for _, line, sym, tf_l in good[:8]:
                kb.add(
                    types.InlineKeyboardButton(
                        f"🔍 {line[:60]}", callback_data=f"deep_{sym}_{tf_l}"
                    )
                )
            msg = (
                f"🌊 HEATMAP {datetime.now(EAT).strftime('%H:%M')} {get_session()} {mode}\n\n"
                f"🔥 TOP {len(good)} ({actual_tf.upper()}):\n"
                + "\n".join([g[1] for g in good])
                + "\n\n⚠️ Edu only, risk 1-2%"
            )
            bot.send_message(uid, msg, reply_markup=kb)
        except Exception as e:
            log.exception("SCAN ERR: %s", e)

    threading.Thread(target=scan_job, daemon=True).start()

# ---------------------------------------------------------------------------
# Backtest (normalized intervals for Binance & Twelve Data)
# ---------------------------------------------------------------------------
def run_backtest(days=7, tf="5m", real_filters=True):
    TF_CANDLES = {"1m": 5, "1min": 5, "5m": 6, "5min": 6, "15m": 8, "15min": 8, "1h": 6, "4h": 6}
    wins = 0
    loss = 0
    TEST_PAIRS = [
        "BTC/USD", "ETH/USD", "BNB/USD", "SOL/USD", "XRP/USD",
        "EUR/USD", "GBP/USD", "USD/JPY", "XAU/USD", "US30/USD",
    ]
    limit = 600 if days <= 7 else 1000
    lookahead = TF_CANDLES.get(tf.lower(), 6)
    for pair in TEST_PAIRS:
        if pair in BINANCE_MAP:
            klines = get_binance_klines(pair, tf, limit)
        else:
            td_tf = TWELVEDATA_TF.get(tf.lower(), tf)
            klines = get_twelvedata_klines(pair, td_tf, limit)
        if not klines or len(klines) < 120:
            continue
        start = max(80, len(klines) - 450)
        i = start
        while i < len(klines) - lookahead - 1:
            slice_kl = klines[i - 80 : i]
            sig = calc_pro(slice_kl, mode="POCKET", channel_mode=real_filters, pair=pair)
            if not sig:
                i += 2
                continue
            try:
                direction = sig["direction"]
                sl = sig["sl"]
                tp = sig["tp"]
                entry = sig["entry"]
                outcome = None
                for j in range(i, min(i + lookahead, len(klines))):
                    high_j = float(klines[j][2])
                    low_j = float(klines[j][3])
                    if direction == "BUY":
                        if low_j <= sl:
                            outcome = False
                            break
                        if high_j >= tp:
                            outcome = True
                            break
                    else:
                        if high_j >= sl:
                            outcome = False
                            break
                        if low_j <= tp:
                            outcome = True
                            break
                if outcome is None:
                    final_close = float(klines[min(i + lookahead - 1, len(klines) - 1)][4])
                    outcome = (final_close > entry) if direction == "BUY" else (final_close < entry)
                if outcome:
                    wins += 1
                else:
                    loss += 1
                i += lookahead
            except Exception:
                i += 2
    total = wins + loss
    wr = int(wins / total * 100) if total else 0
    return wins, loss, wr, []

def run_backtest_all_tfs(days=7):
    all_tfs = ["1m", "5m", "15m", "1h", "4h"]
    grand_w = 0
    grand_l = 0
    per_tf = {}
    for tf in all_tfs:
        w, l, wr, _ = run_backtest(days=days, tf=tf)
        per_tf[tf] = (w, l, wr)
        grand_w += w
        grand_l += l
    total = grand_w + grand_l
    grand_wr = int(grand_w / total * 100) if total else 0
    return grand_w, grand_l, grand_wr, per_tf, []

# ---------------------------------------------------------------------------
# Handlers (ordered from most specific to least specific)
# ---------------------------------------------------------------------------
@bot.message_handler(commands=["start"])
def start_cmd(m):
    uid = m.from_user.id
    clear_user_states(uid, m.chat.id)
    txt = m.text or ""
    if "ref" in txt and not is_admin(uid):
        try:
            ref_id = int(txt.split("ref")[-1].split()[0])
            if ref_id != uid:
                with get_db() as conn:
                    cur = conn.cursor()
                    cur.execute(
                        "INSERT INTO referrals (new_user, referrer, paid, date) VALUES (?,?,False,?) "
                        "ON CONFLICT(new_user) DO NOTHING",
                        (uid, ref_id, datetime.now(EAT).isoformat()),
                    )
        except Exception:
            pass
    if is_admin(uid):
        bot.send_message(
            m.chat.id,
            f"👑 Welcome Admin {BRAND_NAME} VORTEXDOMAIN\nClick Admin Panel",
            reply_markup=main_menu(uid),
        )
    else:
        if is_active(uid):
            bot.send_message(
                m.chat.id,
                f"🔥 Welcome back to {BRAND_NAME}!\n✅ ACTIVE\nTap pair below:",
                reply_markup=main_menu(uid),
            )
        else:
            pay_cmd(m)

@bot.message_handler(commands=["admin"])
def admin_cmd(m):
    if not is_admin(m.from_user.id):
        return
    clear_user_states(m.from_user.id, m.chat.id)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("➕ Add User", callback_data="adm_add"),
        types.InlineKeyboardButton("➖ Remove User", callback_data="adm_remove"),
    )
    kb.add(
        types.InlineKeyboardButton("📊 Stats", callback_data="admin_stats"),
        types.InlineKeyboardButton("👥 Users", callback_data="admin_users"),
    )
    kb.add(
        types.InlineKeyboardButton("📊 Backtest MENU", callback_data="admin_backtest_menu"),
        types.InlineKeyboardButton("📊 True WR", callback_data="admin_true_wr"),
    )
    kb.add(
        types.InlineKeyboardButton("🧹 CLEAR TRADES", callback_data="admin_clear_confirm"),
        types.InlineKeyboardButton("👻 KILL GHOSTS", callback_data="admin_kill_ghosts"),
    )
    kb.add(types.InlineKeyboardButton("⚡ FORCE SETTLE NOW", callback_data="admin_force_settle"))
    bot.send_message(m.chat.id, f"👑 Admin {BRAND_NAME} VORTEXDOMAIN", reply_markup=kb)

@bot.message_handler(commands=["pay"])
def pay_cmd(m):
    clear_user_states(m.from_user.id, m.chat.id)
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("🇰🇪 KENYA M-PESA KSH 2000 / 7200", callback_data="pay_kenya"))
    kb.add(types.InlineKeyboardButton("🌍 INTERNATIONAL $16 / $50 USDT TRC20", callback_data="pay_intl"))
    txt = (
        f"💳 {BRAND_NAME} PAYMENT\n\n"
        f"🇰🇪 M-PESA: {MPESA_NUMBER} Name {MPESA_NAME}\n"
        f"7D=KSH2000 30D=KSH7200 BEST\n\n"
        f"🌍 USDT TRC20: {USDT_TRC20}\n"
        f"7D=$16 30D=$50 BEST\n\n"
        f"Send CODE or TxID after paying"
    )
    bot.send_message(m.chat.id, txt, reply_markup=kb)

@bot.message_handler(commands=["cancel"])
def cancel_cmd(m):
    clear_user_states(m.from_user.id, m.chat.id)
    bot.send_message(m.chat.id, "✅ Cancelled", reply_markup=main_menu(m.from_user.id))

@bot.message_handler(func=lambda m: m.text and "Main Menu" in m.text)
def back_to_main(m):
    clear_user_states(m.from_user.id, m.chat.id)
    bot.send_message(m.chat.id, "🏠 Main Menu", reply_markup=main_menu(m.from_user.id))

def _get_admin_state(chat_id):
    with USER_LOCK:
        return ADMIN_STATE.get(chat_id)

def _pop_admin_state(chat_id):
    with USER_LOCK:
        return ADMIN_STATE.pop(chat_id, None)

def _set_admin_state(chat_id, val):
    with USER_LOCK:
        ADMIN_STATE[chat_id] = val

@bot.message_handler(
    func=lambda m: _get_admin_state(m.chat.id) in ["await_add_id", "await_remove_id", "await_reply_id"]
    or (isinstance(_get_admin_state(m.chat.id), str) and _get_admin_state(m.chat.id).startswith("await_reply_"))
)
def admin_id_input(m):
    try:
        if not is_admin(m.from_user.id):
            _pop_admin_state(m.chat.id)
            return
        state = _get_admin_state(m.chat.id)
        if state and state.startswith("await_reply_"):
            target = int(state.split("_")[-1])
            bot.send_message(target, f"💬 Admin reply:\n\n{m.text}", reply_markup=main_menu(target))
            bot.send_message(m.chat.id, f"✅ Replied to {target}")
            _pop_admin_state(m.chat.id)
            return
        txt = m.text.strip()
        if "/cancel" in txt or "Main Menu" in txt:
            _pop_admin_state(m.chat.id)
            bot.send_message(m.chat.id, "❌ Cancelled", reply_markup=main_menu(m.from_user.id))
            return
        found = re.findall(r"\d{5,}", txt)
        if not found:
            bot.send_message(m.chat.id, f"❌ Send valid ID e.g. 123456789\nGot: {txt}")
            return
        target_id = int(found[0])
        with get_db() as conn:
            cur = conn.cursor()
            if state == "await_add_id":
                exp = datetime.now(EAT) + timedelta(days=30)
                cur.execute(
                    "INSERT INTO subscribers (user_id, phone, expiry, plan) VALUES (?,?,?,?) "
                    "ON CONFLICT(user_id) DO UPDATE SET expiry=?, plan=?",
                    (target_id, "ADMIN_ADD", exp, "30d", exp, "30d"),
                )
                bot.send_message(
                    m.chat.id,
                    f"✅ Added {target_id} 30 days",
                    reply_markup=main_menu(m.from_user.id),
                )
                try:
                    bot.send_message(
                        target_id,
                        f"✅ Admin activated you 30 days! Welcome to {BRAND_NAME} 🔥",
                        reply_markup=main_menu(target_id),
                    )
                except Exception:
                    pass
            else:
                cur.execute("DELETE FROM subscribers WHERE user_id=?", (target_id,))
                deleted = cur.rowcount
                if deleted > 0:
                    bot.send_message(
                        m.chat.id,
                        f"✅ Removed {target_id} - deleted",
                        reply_markup=main_menu(m.from_user.id),
                    )
                else:
                    bot.send_message(
                        m.chat.id,
                        f"⚠️ {target_id} not found in subscribers",
                        reply_markup=main_menu(m.from_user.id),
                    )
        _pop_admin_state(m.chat.id)
    except Exception as e:
        bot.send_message(m.chat.id, f"❌ Error {e}\nSend valid ID")
        _pop_admin_state(m.chat.id)

def _get_ticket_state(uid):
    with USER_LOCK:
        return USER_STATE_TICKET.get(uid)

@bot.message_handler(func=lambda m: _get_ticket_state(m.from_user.id) == "awaiting_ticket" and m.text)
def ticket_handler(m):
    uid = m.from_user.id
    if m.text.startswith("/"):
        with USER_LOCK:
            USER_STATE_TICKET.pop(uid, None)
        return
    with USER_LOCK:
        USER_STATE_TICKET.pop(uid, None)
    kb = types.InlineKeyboardMarkup().add(
        types.InlineKeyboardButton(f"💬 Reply to {uid}", callback_data=f"reply_ticket_{uid}")
    )
    send_admin_alert(
        f"🎫 TICKET from {uid} @{m.from_user.username or 'no_username'}\n\n{m.text}",
        reply_markup=kb,
    )
    bot.send_message(uid, "✅ Ticket sent to admin", reply_markup=main_menu(uid))

def _is_awaiting_balance(uid):
    with USER_LOCK:
        return bool(USER_AWAITING_BALANCE.get(uid))

@bot.message_handler(func=lambda m: _is_awaiting_balance(m.from_user.id) and m.text)
def save_balance_handler(m):
    try:
        uid = m.from_user.id
        txt = m.text.strip().replace("$", "").replace(",", "")
        if any(
            x in txt.upper()
            for x in [
                "CRYPTO", "FOREX", "INDEX", "BALANCE", "MAIN MENU", "MARKET",
                "SUBSCRIBE", "BEST", "STATS", "REFERRAL", "RISK", "POCKET",
                "MT5", "SUPPORT", "1MIN", "5MIN", "15MIN", "1HOUR", "4HOUR",
                "/USD", "BTC", "ETH", "XAU", "US30", "EUR",
            ]
        ):
            with USER_LOCK:
                USER_AWAITING_BALANCE.pop(uid, None)
            pair = next((p for p in ALL_PAIRS if p in m.text), None)
            if pair:
                with USER_LOCK:
                    USER_PAIR[uid] = pair
                mk = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
                mk.add(
                    types.KeyboardButton("⚡ 1MIN"),
                    types.KeyboardButton("⚡ 5MIN"),
                    types.KeyboardButton("⚡ 15MIN"),
                )
                mk.add(types.KeyboardButton("⏰ 1HOUR"), types.KeyboardButton("🕓 4HOUR"))
                mk.add(types.KeyboardButton("⬅️ Main Menu"))
                bot.send_message(uid, f"📊 You selected {pair}\nNow choose timeframe:", reply_markup=mk)
            return
        if len(txt) > 10:
            with USER_LOCK:
                USER_AWAITING_BALANCE.pop(uid, None)
            bot.send_message(m.chat.id, "❌ Invalid balance. Tap 💰 Balance to try again.", reply_markup=main_menu(uid))
            return
        bal = float(txt)
        if bal < 1 or bal > 1_000_000:
            bot.send_message(m.chat.id, "❌ Send 1 to 1000000 e.g. 50")
            return
        save_user_balance(uid, bal)
        with USER_LOCK:
            USER_AWAITING_BALANCE.pop(uid, None)
        bot.send_message(m.chat.id, f"✅ Balance ${bal} set", reply_markup=main_menu(uid))
    except Exception:
        with USER_LOCK:
            USER_AWAITING_BALANCE.pop(m.from_user.id, None)
        bot.send_message(m.chat.id, "❌ Send a valid number e.g. 50", reply_markup=main_menu(m.from_user.id))

@bot.message_handler(func=lambda m: m.text and re.match(r"^[a-fA-F0-9]{64}$", m.text.strip()))
def usdt_txid_handler(m):
    txid = m.text.strip()
    uid = m.from_user.id
    bot.send_message(uid, f"🔍 Checking {txid[:20]}...")

    def check():
        ok, amount, _ = verify_tron_usdt(txid)
        if not ok:
            bot.send_message(uid, "❌ Not found or not yet confirmed on TRON")
            return
        auto_activate_usdt(uid, txid, amount)

    threading.Thread(target=check, daemon=True).start()

@bot.message_handler(func=lambda m: m.text and re.match(r"^[A-Z0-9]{10}$", m.text.strip().upper()))
def mpesa_code(m):
    code = m.text.strip().upper()
    uid = m.from_user.id
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id FROM payments WHERE mpesa_code=?", (code,))
            if cur.fetchone():
                bot.send_message(uid, "❌ Code already used")
                return
    except Exception:
        pass
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("7 Days 2000", callback_data=f"paycode_{code}_7"),
        types.InlineKeyboardButton("30 Days 7200", callback_data=f"paycode_{code}_30"),
    )
    bot.send_message(uid, f"Code {code} - Which plan?", reply_markup=kb)

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "👑 Admin Panel")
def admin_panel_btn(m):
    if not is_admin(m.from_user.id):
        bot.send_message(m.chat.id, "❌ Not admin", reply_markup=main_menu(m.from_user.id))
        return
    admin_cmd(m)

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "💎 Subscribe")
def subscribe_btn(m):
    pay_cmd(m)

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "🟡 CRYPTO")
def crypto_filter(m):
    if not is_active(m.from_user.id):
        pay_cmd(m)
        return
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for p in ["BTC/USD", "ETH/USD", "BNB/USD", "SOL/USD", "XRP/USD", "ADA/USD", "DOGE/USD", "AVAX/USD"]:
        markup.add(types.KeyboardButton(f"{get_pair_label(p)} {p}"))
    markup.add(types.KeyboardButton("⬅️ Main Menu"))
    bot.send_message(m.chat.id, "🟡 CRYPTO - Tap pair", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "🔵 FOREX")
def forex_filter(m):
    if not is_active(m.from_user.id):
        pay_cmd(m)
        return
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for p in ["EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "USD/CAD", "EUR/JPY", "GBP/JPY", "EUR/GBP"]:
        markup.add(types.KeyboardButton(f"{get_pair_label(p)} {p}"))
    markup.add(types.KeyboardButton("⬅️ Main Menu"))
    bot.send_message(m.chat.id, "🔵 FOREX - Tap pair", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "🟣 INDEX/METAL")
def index_filter(m):
    if not is_active(m.from_user.id):
        pay_cmd(m)
        return
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for p in ["XAU/USD", "XAG/USD", "US30/USD", "NAS100/USD", "SPX500/USD"]:
        markup.add(types.KeyboardButton(f"{get_pair_label(p)} {p}"))
    markup.add(types.KeyboardButton("⬅️ Main Menu"))
    bot.send_message(m.chat.id, "🟣 INDEX/METAL - Tap pair", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "💹 PocketOption Mode")
def pocket_mode(m):
    with USER_LOCK:
        USER_MODE[m.from_user.id] = "POCKET"
    bot.send_message(
        m.chat.id,
        "💹 Mode = POCKET OPTION (1:1.9 fixed)\nNow tap pair + TF",
        reply_markup=main_menu(m.from_user.id),
    )

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "📈 MT5 Mode")
def mt5_mode(m):
    with USER_LOCK:
        USER_MODE[m.from_user.id] = "MT5"
    bot.send_message(
        m.chat.id,
        "📈 Mode = MT5 (RR 1:3 + Trail 1:5)\nNow tap pair + TF",
        reply_markup=main_menu(m.from_user.id),
    )

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "🎁 Referral")
def referral_menu(m):
    uid = m.from_user.id
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM referrals WHERE referrer=?", (uid,))
            count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM referrals WHERE referrer=? AND paid=True", (uid,))
            paid = cur.fetchone()[0]
    except Exception:
        count = paid = 0
    link = f"{BOT_LINK}?start=ref{uid}"
    bot.send_message(
        uid,
        f"🎁 REFERRAL Earn 10%\nLink: {link}\nInvited: {count} Paid: {paid} Bonus ${paid * 2}",
        reply_markup=main_menu(uid),
    )

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "💰 Balance")
def balance_menu(m):
    uid = m.from_user.id
    bal = get_user_balance(uid)
    stake = bal * 0.02 if bal > 0 else 2.0
    bot.send_message(
        uid,
        f"💰 BALANCE ${bal:.2f}\nStake 2% = ${stake:.2f} Win +${stake * 1.9:.2f}\n\n"
        f"Type ANY amount you want:\n5 or 10 or 50 or 250 or 1000\nCustom - not fixed!",
        reply_markup=main_menu(uid),
    )
    with USER_LOCK:
        USER_AWAITING_BALANCE[uid] = True

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "💰 Risk Calc")
def risk_calc_menu(m):
    try:
        uid = m.from_user.id
        bal = get_user_balance(uid) or 100
        with USER_LOCK:
            USER_CALC_STATE[uid] = {"bal": bal, "risk": 2}
        kb = types.InlineKeyboardMarkup(row_width=3)
        kb.add(
            types.InlineKeyboardButton("1%", callback_data="risk_1"),
            types.InlineKeyboardButton("2% ✅", callback_data="risk_2"),
            types.InlineKeyboardButton("5%", callback_data="risk_5"),
        )
        kb.add(
            types.InlineKeyboardButton("$50", callback_data="bal_50"),
            types.InlineKeyboardButton("$100", callback_data="bal_100"),
            types.InlineKeyboardButton("$1000", callback_data="bal_1000"),
        )
        bot.send_message(uid, calc_risk_text(bal, 2), reply_markup=kb)
    except Exception as e:
        log.exception("risk calc err: %s", e)

@bot.message_handler(func=lambda m: m.text and m.text.strip() == "🆘 Support")
def support_menu(m):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("💰 Deposit Issue", callback_data="sup_deposit"),
        types.InlineKeyboardButton("📡 Signals Issue", callback_data="sup_signals"),
    )
    kb.add(
        types.InlineKeyboardButton("📉 Losses Help", callback_data="sup_loss"),
        types.InlineKeyboardButton("🤖 Bot Issue", callback_data="sup_bot"),
    )
    kb.add(types.InlineKeyboardButton("🎫 Open Ticket", callback_data="sup_ticket"))
    bot.send_message(m.chat.id, f"🆘 SUPPORT {BRAND_NAME}", reply_markup=kb)

@bot.message_handler(func=lambda m: m.text in ["⚡ 1MIN", "⚡ 5MIN", "⚡ 15MIN", "⏰ 1HOUR", "🕓 4HOUR"])
def tf_after_pair(m):
    uid = m.from_user.id
    with USER_LOCK:
        USER_AWAITING_BALANCE.pop(uid, None)
    if not is_active(uid):
        pay_cmd(m)
        return
    tf_map = {
        "⚡ 1MIN": "1m",
        "⚡ 5MIN": "5min",
        "⚡ 15MIN": "15min",
        "⏰ 1HOUR": "1h",
        "🕓 4HOUR": "4h",
    }
    tf = tf_map.get(m.text)
    now_ts = time.time()
    with USER_LOCK:
        if now_ts - USER_LAST_SIGNAL_TS.get(uid, 0) < 4:
            bot.send_message(uid, "⏳ Please wait a few seconds between signal requests.")
            return
        USER_LAST_SIGNAL_TS[uid] = now_ts
        pair = USER_PAIR.get(uid)
    if not pair:
        bot.send_message(uid, "Tap pair first!", reply_markup=main_menu(uid))
        return
    bot.send_message(uid, f"🔍 Analyzing {pair} {tf.upper()}...", reply_markup=main_menu(uid))
    threading.Thread(target=send_signal_pro, args=(uid, pair, tf), daemon=True).start()

@bot.message_handler(
    func=lambda m: m.text
    and not _get_ticket_state(m.from_user.id)
    and not _get_admin_state(m.chat.id)
    and any(p in m.text for p in ALL_PAIRS)
    and not m.text.startswith("/")
)
def pair_tap_direct(m):
    try:
        uid = m.from_user.id
        if not is_active(uid):
            pay_cmd(m)
            return
        pair = next((p for p in ALL_PAIRS if p in m.text), None)
        if not pair:
            return
        with USER_LOCK:
            USER_PAIR[uid] = pair
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
        markup.add(
            types.KeyboardButton("⚡ 1MIN"),
            types.KeyboardButton("⚡ 5MIN"),
            types.KeyboardButton("⚡ 15MIN"),
        )
        markup.add(types.KeyboardButton("⏰ 1HOUR"), types.KeyboardButton("🕓 4HOUR"))
        markup.add(types.KeyboardButton("⬅️ Main Menu"))
        bot.send_message(uid, f"📊 You selected {pair}\nNow choose timeframe:", reply_markup=markup)
    except Exception:
        pass

@bot.message_handler(content_types=["video", "photo"])
def handle_win_proof(m):
    uid = m.from_user.id
    if not is_active(uid) and not is_admin(uid):
        return
    file_id = m.video.file_id if m.video else m.photo[-1].file_id
    with USER_LOCK:
        PENDING_WIN_PROOFS[uid] = file_id
    kb = types.InlineKeyboardMarkup().add(
        types.InlineKeyboardButton("✅ APPROVE +1D", callback_data=f"approve_win_{uid}"),
        types.InlineKeyboardButton("❌ REJECT", callback_data=f"reject_win_{uid}"),
    )
    send_admin_alert(f"🎬 Win proof from {uid}", reply_markup=kb)
    bot.send_message(uid, "✅ Proof sent to admin!")

@bot.callback_query_handler(func=lambda c: True)
def ALL_CALLBACKS(c):
    try:
        try:
            bot.answer_callback_query(c.id, "⏳")
        except Exception:
            pass
        data = c.data
        uid = c.from_user.id

        if data.startswith("risk_") or data.startswith("bal_"):
            try:
                with USER_LOCK:
                    if uid not in USER_CALC_STATE:
                        USER_CALC_STATE[uid] = {"bal": get_user_balance(uid) or 100, "risk": 2}
                    if "risk_" in data:
                        USER_CALC_STATE[uid]["risk"] = int(data.split("_")[1])
                    if "bal_" in data:
                        USER_CALC_STATE[uid]["bal"] = int(data.split("_")[1])
                        save_user_balance(uid, USER_CALC_STATE[uid]["bal"])
                    bal = USER_CALC_STATE[uid]["bal"]
                    risk = USER_CALC_STATE[uid]["risk"]
                kb = types.InlineKeyboardMarkup(row_width=3)
                kb.add(
                    types.InlineKeyboardButton(f"{'✅' if risk == 1 else ''}1%", callback_data="risk_1"),
                    types.InlineKeyboardButton(f"{'✅' if risk == 2 else ''}2%", callback_data="risk_2"),
                    types.InlineKeyboardButton(f"{'✅' if risk == 5 else ''}5%", callback_data="risk_5"),
                )
                kb.add(
                    types.InlineKeyboardButton("$50", callback_data="bal_50"),
                    types.InlineKeyboardButton("$100", callback_data="bal_100"),
                    types.InlineKeyboardButton("$1000", callback_data="bal_1000"),
                )
                bot.edit_message_text(
                    calc_risk_text(bal, risk),
                    c.message.chat.id,
                    c.message.message_id,
                    reply_markup=kb,
                )
            except Exception as e:
                log.exception("calc cb err: %s", e)
            return

        if data == "adm_add":
            if is_admin(uid):
                _set_admin_state(c.message.chat.id, "await_add_id")
                bot.send_message(
                    c.message.chat.id,
                    "➕ Send User ID to ADD:\nExample: 123456789\nOr /cancel",
                )
            return
        if data == "adm_remove":
            if is_admin(uid):
                _set_admin_state(c.message.chat.id, "await_remove_id")
                bot.send_message(
                    c.message.chat.id,
                    "➖ Send User ID to REMOVE:\nExample: 123456789\nOr /cancel",
                )
            return

        if data == "pay_intl":
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("📅 7 DAYS $16", callback_data="intl_7"),
                types.InlineKeyboardButton("📅 30 DAYS $50 [BEST]", callback_data="intl_30"),
            )
            bot.send_message(c.message.chat.id, "🌍 INTERNATIONAL - Choose plan", reply_markup=kb)
            return

        if data.startswith("have_code_"):
            days = 7 if "7" in data else 30
            price = 2000 if days == 7 else 7200
            bot.send_message(
                c.message.chat.id,
                f"📩 Paste your 10-character M-Pesa confirmation code here (e.g. QGH7X9K2LP) "
                f"for the {days}-day plan (KSH {price}).",
            )
            return

        if data.startswith("have_txid_"):
            days = 7 if "7" in data else 30
            price = "$16" if days == 7 else "$50"
            bot.send_message(
                c.message.chat.id,
                f"🔗 Paste your 64-character TRON (TRC20) TxID hash here for the {days}-day plan ({price} USDT).",
            )
            return

        if data.startswith("copy_"):
            if data == "copy_mpesa":
                bot.send_message(
                    c.message.chat.id,
                    f"📋 M-Pesa Number: {MPESA_NUMBER} ({MPESA_NAME})\n"
                    f"Send payment and paste your 10-character M-Pesa code here.",
                )
            else:
                bot.send_message(
                    c.message.chat.id,
                    f"📋 TRC20 Address:\n{USDT_TRC20}\n"
                    f"Send USDT (TRC20) and paste your 64-character TxID hash here.",
                )
            return

        if data.startswith("reply_ticket_"):
            try:
                target = int(data.split("_")[-1])
                _set_admin_state(c.message.chat.id, f"await_reply_{target}")
                bot.send_message(c.message.chat.id, f"✏️ Send reply to user {target}:")
            except Exception:
                pass
            return

        if data in ["pay_kenya", "back_pay"]:
            if data == "back_pay":
                pay_cmd(c.message)
            elif data == "pay_kenya":
                kb = types.InlineKeyboardMarkup(row_width=1)
                kb.add(
                    types.InlineKeyboardButton("📅 7 DAYS KSH 2000", callback_data="kenya_7"),
                    types.InlineKeyboardButton("📅 30 DAYS KSH 7200 [BEST]", callback_data="kenya_30"),
                    types.InlineKeyboardButton("⬅️ BACK", callback_data="back_pay"),
                )
                bot.send_message(c.message.chat.id, "🇰🇪 KENYA M-PESA Choose:", reply_markup=kb)
            return

        if data in ["kenya_7", "kenya_30", "intl_7", "intl_30"]:
            if data.startswith("kenya"):
                days = 7 if "7" in data else 30
                price = 2000 if days == 7 else 7200
                kb = types.InlineKeyboardMarkup(row_width=1)
                kb.add(
                    types.InlineKeyboardButton(f"📋 COPY {MPESA_NUMBER}", callback_data="copy_mpesa"),
                    types.InlineKeyboardButton("✅ I HAVE CODE", callback_data=f"have_code_{days}"),
                    types.InlineKeyboardButton("⬅️ BACK", callback_data="pay_kenya"),
                )
                bot.send_message(
                    c.message.chat.id,
                    f"🇰🇪 M-PESA - {days} DAYS - KSH {price}\nNumber: {MPESA_NUMBER} ({MPESA_NAME})\nAmount: {price}",
                    reply_markup=kb,
                )
            else:
                days = 7 if "7" in data else 30
                amount = 16 if days == 7 else 50
                kb = types.InlineKeyboardMarkup(row_width=1)
                kb.add(
                    types.InlineKeyboardButton("📋 COPY TRC20", callback_data=f"copy_usdt_{days}"),
                    types.InlineKeyboardButton("✅ I HAVE TxID", callback_data=f"have_txid_{days}"),
                    types.InlineKeyboardButton("⬅️ BACK", callback_data="pay_intl"),
                )
                bot.send_message(
                    c.message.chat.id,
                    f"🌍 BINANCE / TRON - {days} DAYS - ${amount}\nTRC20: {USDT_TRC20}",
                    reply_markup=kb,
                )
            return

        if data.startswith("deep_"):
            if not is_active(uid):
                pay_cmd(c.message)
                return
            d = data[5:]
            last = d.rfind("_")
            pair = d[:last]
            tf = d[last + 1 :]
            threading.Thread(target=send_signal_pro, args=(uid, pair, tf), daemon=True).start()
            return

        if data.startswith("paycode_"):
            _, code, days = data.split("_")
            days = int(days)
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO pending_activations (user_id, code, days, date) VALUES (?,?,?,?) "
                    "ON CONFLICT(user_id) DO UPDATE SET code=?, days=?, date=?",
                    (uid, code, days, datetime.now(EAT), code, days, datetime.now(EAT)),
                )
            kb = types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("✅ ACTIVATE", callback_data=f"doact_{uid}_{days}"),
                types.InlineKeyboardButton("❌ REJECT", callback_data=f"reject_{uid}"),
            )
            send_admin_alert(f"⚠️ M-PESA {uid} {days}D CODE {code}", reply_markup=kb)
            bot.send_message(uid, f"✅ Sent to admin {code}")
            return

        if data.startswith("doact_"):
            if not is_admin(uid):
                return
            parts = data.split("_")
            target = int(parts[1])
            days = int(parts[2])
            amount_ksh = 2000 if days == 7 else 7200
            now_eat = datetime.now(EAT)
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute("SELECT code FROM pending_activations WHERE user_id=?", (target,))
                pending = cur.fetchone()
                code = pending[0] if pending else f"MANUAL_{target}_{int(time.time())}"
                cur.execute("SELECT id FROM payments WHERE mpesa_code=?", (code,))
                if cur.fetchone():
                    bot.send_message(c.message.chat.id, f"❌ Code {code} already activated!")
                    return
                cur.execute(
                    "INSERT INTO payments (user_id, amount, plan, mpesa_code, date) VALUES (?,?,?,?,?)",
                    (target, amount_ksh, f"{days}d", code, now_eat.isoformat()),
                )
                cur.execute("DELETE FROM pending_activations WHERE user_id=?", (target,))
            new_exp = extend_user_expiry(target, days)
            bot.send_message(c.message.chat.id, f"✅ Activated {target} {days}d -> {new_exp}")
            try:
                bot.send_message(
                    target,
                    f"✅ Activated {days} days until {new_exp.strftime('%Y-%m-%d %H:%M EAT')}",
                    reply_markup=main_menu(target),
                )
            except Exception:
                pass
            return

        if data.startswith("reject_win_"):
            if not is_admin(uid):
                return
            target = int(data.split("_")[-1])
            with USER_LOCK:
                PENDING_WIN_PROOFS.pop(target, None)
            bot.send_message(c.message.chat.id, f"❌ Rejected win proof for {target}")
            try:
                bot.send_message(target, "❌ Win proof rejected by admin.")
            except Exception:
                pass
            return

        if data.startswith("reject_"):
            if not is_admin(uid):
                return
            target = int(data.split("_")[-1])
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute("DELETE FROM pending_activations WHERE user_id=?", (target,))
            bot.send_message(c.message.chat.id, f"❌ Rejected payment for {target}")
            try:
                bot.send_message(target, "❌ Payment code could not be verified. Contact support.")
            except Exception:
                pass
            return

        if data.startswith("admin_"):
            if not is_admin(uid):
                return
            if data == "admin_stats":
                now_iso = datetime.now(EAT).isoformat()
                with get_db() as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(*) FROM subscribers WHERE expiry > ?", (now_iso,))
                    active = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM active_trades")
                    trades = cur.fetchone()[0]
                bot.send_message(c.message.chat.id, f"📊 Active: {active}\n⏳ Trades: {trades}")
            elif data == "admin_users":
                with get_db() as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT user_id, expiry FROM subscribers ORDER BY expiry DESC LIMIT 30")
                    rows = cur.fetchall()
                msg = "👥 Last 30 Users:\n"
                for uid2, exp in rows:
                    msg += f"{uid2} -> {exp}\n"
                bot.send_message(c.message.chat.id, msg[:4000])
            elif data == "admin_backtest_menu":
                kb = types.InlineKeyboardMarkup(row_width=2)
                kb.add(
                    types.InlineKeyboardButton("⚡ 1MIN 7D", callback_data="bt_1m_7"),
                    types.InlineKeyboardButton("🔥 5MIN 7D", callback_data="bt_5m_7"),
                )
                kb.add(
                    types.InlineKeyboardButton("📈 15MIN 7D", callback_data="bt_15m_7"),
                    types.InlineKeyboardButton("💎 1HOUR 7D", callback_data="bt_1h_7"),
                )
                kb.add(types.InlineKeyboardButton("🏛️ 4HOUR 7D", callback_data="bt_4h_7"))
                kb.add(
                    types.InlineKeyboardButton("🌊 ALL TFS 7D", callback_data="bt_all_7"),
                    types.InlineKeyboardButton("🌊 ALL TFS 30D", callback_data="bt_all_30"),
                )
                kb.add(types.InlineKeyboardButton("📊 5MIN 30D", callback_data="bt_5m_30"))
                bot.send_message(c.message.chat.id, "📊 CHOOSE TIMEFRAME - TRUE WR", reply_markup=kb)
            elif data == "admin_clear_confirm":
                kb = types.InlineKeyboardMarkup(row_width=2)
                kb.add(
                    types.InlineKeyboardButton("✅ YES CLEAR ALL", callback_data="admin_clear_yes"),
                    types.InlineKeyboardButton("❌ NO", callback_data="admin_clear_no"),
                )
                bot.send_message(c.message.chat.id, "⚠️ Clear ALL active_trades?", reply_markup=kb)
            elif data == "admin_clear_yes":
                with get_db() as conn:
                    cur = conn.cursor()
                    cur.execute("DELETE FROM active_trades")
                bot.send_message(c.message.chat.id, "✅ ALL TRADES CLEARED")
            elif data == "admin_clear_no":
                bot.send_message(c.message.chat.id, "Cancelled")
            elif data == "admin_kill_ghosts":
                cutoff_15m = (datetime.now(EAT) - timedelta(minutes=15)).isoformat()
                cutoff_2h = (datetime.now(EAT) - timedelta(hours=2)).isoformat()
                with get_db() as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(*) FROM active_trades WHERE entry_time < ?", (cutoff_15m,))
                    cnt = cur.fetchone()[0]
                    cur.execute("DELETE FROM active_trades WHERE entry_time < ?", (cutoff_2h,))
                bot.send_message(c.message.chat.id, f"👻 Found {cnt} >15m, deleted >2h only")
            elif data == "admin_force_settle":
                today_eat = datetime.now(EAT).strftime("%Y-%m-%d")
                with get_db() as conn:
                    cur = conn.cursor()
                    cur.execute(
                        "SELECT id, user_id, pair, direction, entry_price, tf, stake "
                        "FROM active_trades ORDER BY entry_time DESC LIMIT 50"
                    )
                    rows = cur.fetchall()
                    settled = 0
                    for tid, uid2, pair, direction, entry, tf, stake in rows:
                        try:
                            live = get_live_price(pair)
                            if not live:
                                continue
                            win = (direction == "BUY" and live > entry) or (
                                direction == "SELL" and live < entry
                            )
                            stake_f = float(stake) if stake else 2.0
                            fixed = round(stake_f * 1.9, 2) if win else -stake_f
                            real = round(stake_f * 2.5, 2) if win else -stake_f
                            if win:
                                cur.execute(
                                    "INSERT INTO user_stats (user_id, wins, loss, total_fixed, total_real, total_pips) "
                                    "VALUES (?,1,0,?,?,0) ON CONFLICT(user_id) DO UPDATE SET "
                                    "wins=user_stats.wins+1, total_fixed=user_stats.total_fixed+?, total_real=user_stats.total_real+?",
                                    (uid2, fixed, real, fixed, real),
                                )
                                cur.execute(
                                    "INSERT INTO daily_stats (date, wins, loss) VALUES (?,1,0) "
                                    "ON CONFLICT(date) DO UPDATE SET wins=daily_stats.wins+1",
                                    (today_eat,),
                                )
                            else:
                                cur.execute(
                                    "INSERT INTO user_stats (user_id, wins, loss, total_fixed, total_real, total_pips) "
                                    "VALUES (?,0,1,?,?,0) ON CONFLICT(user_id) DO UPDATE SET "
                                    "loss=user_stats.loss+1, total_fixed=user_stats.total_fixed+?, total_real=user_stats.total_real+?",
                                    (uid2, fixed, real, fixed, real),
                                )
                                cur.execute(
                                    "INSERT INTO daily_stats (date, wins, loss) VALUES (?,0,1) "
                                    "ON CONFLICT(date) DO UPDATE SET loss=daily_stats.loss+1",
                                    (today_eat,),
                                )
                                set_loss_cooldown(pair)
                            try:
                                bot.send_message(
                                    uid2,
                                    f"{'✅ WIN' if win else '❌ LOSS'} {pair} {direction} {tf.upper()} (FORCE) "
                                    f"Fixed ${fixed:.2f} Real ${real:.2f}",
                                )
                            except Exception:
                                pass
                            cur.execute("DELETE FROM active_trades WHERE id=?", (tid,))
                            settled += 1
                        except Exception:
                            pass
                bot.send_message(c.message.chat.id, f"⚡ FORCED {settled} trades settled!")
            elif data == "admin_true_wr":
                today_eat = datetime.now(EAT).strftime("%Y-%m-%d")
                now_iso = datetime.now(EAT).isoformat()
                with get_db() as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT wins, loss FROM daily_stats WHERE date=?", (today_eat,))
                    r = cur.fetchone()
                    cur.execute("SELECT COUNT(*) FROM active_trades")
                    pending = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM active_trades WHERE expiry <= ?", (now_iso,))
                    expired = cur.fetchone()[0]
                if r:
                    w, l = r
                    tot = w + l
                    wr = int(w / tot * 100) if tot else 0
                    bot.send_message(
                        c.message.chat.id,
                        f"📊 TODAY TRUE WR: {w}W {l}L = {wr}% WR\n⏳ Pending: {pending} (Expired ready: {expired})",
                    )
                else:
                    bot.send_message(
                        c.message.chat.id,
                        f"No settled today yet\n⏳ Pending: {pending} Expired: {expired}",
                    )
            return

        if data.startswith("bt_"):
            if not is_admin(uid):
                return
            parts = data.split("_")
            if "all" in data:
                days = 7 if "_7" in data else 30
                bot.send_message(c.message.chat.id, f"⏳ Running ALL TFS {days}D...")

                def bt_all_job():
                    try:
                        gw, gl, gwr, per_tf, _ = run_backtest_all_tfs(days=days)
                        per100 = gwr * 3.8 - (100 - gwr) * 2
                        pnl_text = f"+${per100:.1f}" if per100 > 0 else f"-${abs(per100):.1f}"
                        msg = f"🌊 BACKTEST ALL TFS {days}D REAL\n\n"
                        for tf, (w, l, wr) in per_tf.items():
                            msg += f"{tf.upper()}: {w + l} sig - {w}W {l}L = {wr}% WR\n"
                        msg += (
                            f"\nTOTAL: {gw + gl} sig - {gw}W {gl}L = {gwr}% WR (BE 34.5%)\n\n"
                            f"💰 $2 risk RR 1:1.9\nPer 100 trades ({gwr}% WR): {pnl_text} Net\nTRUE WR ✅"
                        )
                        bot.send_message(c.message.chat.id, msg[:4000])
                    except Exception as e:
                        bot.send_message(c.message.chat.id, f"All TF err {e}")

                threading.Thread(target=bt_all_job, daemon=True).start()
            else:
                tf = parts[1]
                days = int(parts[2])
                bot.send_message(c.message.chat.id, f"⏳ Running {tf.upper()} {days}D...")

                def bt_job():
                    try:
                        w, l, wr, _ = run_backtest(days=days, tf=tf)
                        per100 = wr * 3.8 - (100 - wr) * 2
                        pnl_text = f"+${per100:.1f}" if per100 > 0 else f"-${abs(per100):.1f}"
                        msg = (
                            f"📊 BACKTEST {days}D {tf.upper()}\n\n"
                            f"Total: {w + l}\n✅ Wins: {w}\n❌ Loss: {l}\n"
                            f"📈 TRUE WR: {wr}% (BE 34.5%)\n"
                            f"💰 Per 100 trades ({wr}% WR): {pnl_text} Net\n"
                        )
                        bot.send_message(c.message.chat.id, msg[:4000])
                    except Exception as e:
                        bot.send_message(c.message.chat.id, f"Backtest err {e}")

                threading.Thread(target=bt_job, daemon=True).start()
            return

        if data.startswith("approve_win_"):
            if not is_admin(uid):
                return
            target = int(data.split("_")[-1])
            with USER_LOCK:
                PENDING_WIN_PROOFS.pop(target, None)
            extend_user_expiry(target, 1)
            bot.send_message(c.message.chat.id, f"✅ Approved +1D for {target}")
            try:
                bot.send_message(target, "✅ Win proof approved +1 day free!")
            except Exception:
                pass
            return

        if data.startswith("sup_"):
            if data == "sup_deposit":
                bot.send_message(
                    uid,
                    f"💰 DEPOSIT M-PESA {MPESA_NUMBER} KSH 2000=7d 7200=30d USDT {USDT_TRC20} $16=7d $50=30d",
                    reply_markup=main_menu(uid),
                )
            elif data == "sup_signals":
                bot.send_message(
                    uid,
                    "📡 SIGNALS: Tap pair then TF 1MIN/5MIN/15MIN/1H/4H",
                    reply_markup=main_menu(uid),
                )
            elif data == "sup_loss":
                bot.send_message(
                    uid,
                    "📉 LOSSES NORMAL. No system has fixed high win rate. Risk only what you can lose.",
                    reply_markup=main_menu(uid),
                )
            elif data == "sup_bot":
                bot.send_message(
                    uid,
                    f"🤖 BOT ISSUE /cancel /start ID {uid} Channel {CHANNEL_LINK}",
                    reply_markup=main_menu(uid),
                )
            elif data == "sup_ticket":
                with USER_LOCK:
                    USER_STATE_TICKET[uid] = "awaiting_ticket"
                bot.send_message(
                    uid,
                    "🎫 Send issue in ONE message /cancel to cancel",
                    reply_markup=main_menu(uid),
                )
            return
    except Exception as e:
        log.exception("CB ERR: %s", e)

@bot.message_handler(func=lambda m: True)
def catch_all(m):
    if m.text and "Market" in m.text:
        if not is_active(m.from_user.id):
            pay_cmd(m)
            return
        run_market_scan_thread(m.from_user.id, "5min")
    elif m.text and "Best Setup" in m.text:
        if not is_active(m.from_user.id):
            pay_cmd(m)
            return
        run_market_scan_thread(m.from_user.id, "all")
    elif m.text and "My Stats" in m.text:
        try:
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT wins, loss, total_fixed, total_real FROM user_stats WHERE user_id=?",
                    (m.from_user.id,),
                )
                r = cur.fetchone()
            if r:
                w, l, fixed, real = r
                tot = w + l
                wr = int(w / tot * 100) if tot else 0
                bot.send_message(
                    m.chat.id,
                    f"📊 Stats {w}W {l}L WR {wr}%\n💰 Fixed: ${fixed:.2f}\n💹 Real: ${real:.2f}",
                    reply_markup=main_menu(m.from_user.id),
                )
            else:
                bot.send_message(m.chat.id, "No stats yet", reply_markup=main_menu(m.from_user.id))
        except Exception:
            bot.send_message(m.chat.id, "No stats", reply_markup=main_menu(m.from_user.id))

# ---------------------------------------------------------------------------
# Trade settler (live SL/TP + MT5 trailing stop + expiry settlement)
# ---------------------------------------------------------------------------
def _is_permanent_telegram_error(err):
    if isinstance(err, ApiTelegramException):
        if err.error_code in (400, 403):
            desc = (err.description or "").lower()
            permanent_markers = (
                "bot was blocked by the user",
                "user is deactivated",
                "chat not found",
                "bot can't initiate conversation",
                "peer_id_invalid",
            )
            if any(m in desc for m in permanent_markers):
                return True
    return False

def trade_settler():
    log.info("[SETTLER] Reliable result settler with live SL/TP & trailing stop started")
    while True:
        conn = None
        try:
            time.sleep(10)
            conn = open_db_conn()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT id, user_id, pair, direction, entry_price, expiry, tf, stake,
                       tp_price, sl_price, COALESCE(mode, 'POCKET'),
                       COALESCE(tp2_price, 0), COALESCE(trailing_active, 0)
                FROM active_trades
                ORDER BY id ASC
                """
            )
            all_rows = cur.fetchall()
            now_eat = datetime.now(EAT)

            for (
                tid, uid, pair, direction, entry, expiry, tf, stake,
                tp_price, sl_price, mode, tp2_price, trailing_active
            ) in all_rows:
                try:
                    entry_f = float(entry)
                    stake_f = float(stake) if stake is not None else 2.0
                    direction_u = str(direction).upper()
                    tp_f = float(tp_price) if tp_price else 0.0
                    sl_f = float(sl_price) if sl_price else 0.0
                    tp2_f = float(tp2_price) if tp2_price else 0.0
                    mode_u = str(mode or "POCKET").upper()
                    is_trailing = bool(trailing_active)

                    expiry_raw = expiry
                    if isinstance(expiry_raw, datetime):
                        expiry_dt = expiry_raw
                    else:
                        expiry_text = str(expiry_raw).strip()
                        if expiry_text.endswith("Z"):
                            expiry_text = expiry_text[:-1] + "+00:00"
                        expiry_dt = datetime.fromisoformat(expiry_text)
                    if expiry_dt.tzinfo is None:
                        expiry_dt = EAT.localize(expiry_dt)
                    else:
                        expiry_dt = expiry_dt.astimezone(EAT)

                    is_expired = expiry_dt <= now_eat
                    if mode_u != "MT5" and not is_expired:
                        continue

                    live = None
                    attempts = 5 if is_expired else 2
                    for attempt in range(attempts):
                        try:
                            live = get_live_price(pair)
                            if live is not None and float(live) > 0:
                                live = float(live)
                                break
                            live = None
                        except Exception:
                            pass
                        if attempt < attempts - 1:
                            time.sleep(1.5)

                    if live is None:
                        if is_expired:
                            log.info("[SETTLER] No usable price for expired trade=%s pair=%s; retrying", tid, pair)
                        continue

                    settle_now = False
                    win = False
                    close_reason = "EXPIRY"

                    if mode_u == "MT5" and tp_f > 0 and sl_f > 0:
                        if direction_u == "BUY":
                            if live <= sl_f:
                                settle_now = True
                                win = is_trailing
                                close_reason = "TRAIL SL" if is_trailing else "SL HIT"
                            elif tp2_f > 0 and live >= tp2_f:
                                settle_now = True
                                win = True
                                close_reason = "TP2 TRAIL TARGET"
                            elif not is_trailing and live >= tp_f:
                                new_sl = entry_f + (tp_f - entry_f) * 0.4
                                cur.execute(
                                    "UPDATE active_trades SET sl_price=?, trailing_active=1 WHERE id=?",
                                    (new_sl, tid),
                                )
                                conn.commit()
                                try:
                                    bot.send_message(
                                        uid,
                                        f"🔒 TRAIL ACTIVATED {pair} BUY\n"
                                        f"TP1 {tp_f:.5f} hit! SL moved to {new_sl:.5f}, trailing to TP2 {tp2_f:.5f}",
                                    )
                                except Exception:
                                    pass
                                continue
                        elif direction_u == "SELL":
                            if live >= sl_f:
                                settle_now = True
                                win = is_trailing
                                close_reason = "TRAIL SL" if is_trailing else "SL HIT"
                            elif tp2_f > 0 and live <= tp2_f:
                                settle_now = True
                                win = True
                                close_reason = "TP2 TRAIL TARGET"
                            elif not is_trailing and live <= tp_f:
                                new_sl = entry_f - (entry_f - tp_f) * 0.4
                                cur.execute(
                                    "UPDATE active_trades SET sl_price=?, trailing_active=1 WHERE id=?",
                                    (new_sl, tid),
                                )
                                conn.commit()
                                try:
                                    bot.send_message(
                                        uid,
                                        f"🔒 TRAIL ACTIVATED {pair} SELL\n"
                                        f"TP1 {tp_f:.5f} hit! SL moved to {new_sl:.5f}, trailing to TP2 {tp2_f:.5f}",
                                    )
                                except Exception:
                                    pass
                                continue

                    if not settle_now:
                        if not is_expired:
                            continue
                        if direction_u == "BUY":
                            win = live > entry_f
                        elif direction_u == "SELL":
                            win = live < entry_f
                        else:
                            continue

                    if mode_u == "MT5" and tp_f > 0 and sl_f > 0 and abs(entry_f - sl_f) > 0:
                        risk_dist = abs(entry_f - sl_f)
                        move_dist = (live - entry_f) if direction_u == "BUY" else (entry_f - live)
                        r_mult = max(-1.0, move_dist / risk_dist)
                        real_profit = round(stake_f * r_mult, 2)
                        fixed_profit = round(stake_f * 1.9, 2) if win else -stake_f
                    else:
                        fixed_profit = round(stake_f * 1.9, 2) if win else -stake_f
                        real_profit = round(stake_f * 2.0, 2) if win else -stake_f

                    today_eat = datetime.now(EAT).strftime("%Y-%m-%d")

                    if win:
                        cur.execute(
                            """
                            INSERT INTO user_stats
                                (user_id, wins, loss, total_fixed, total_real, total_pips)
                            VALUES (?,1,0,?,?,0)
                            ON CONFLICT(user_id) DO UPDATE SET
                                wins=user_stats.wins+1,
                                total_fixed=user_stats.total_fixed+EXCLUDED.total_fixed,
                                total_real=user_stats.total_real+EXCLUDED.total_real
                            """,
                            (uid, fixed_profit, real_profit),
                        )
                        cur.execute(
                            """
                            INSERT INTO daily_stats (date, wins, loss)
                            VALUES (?,1,0)
                            ON CONFLICT(date) DO UPDATE SET wins=daily_stats.wins+1
                            """,
                            (today_eat,),
                        )
                        result_text = (
                            f"✅ WIN {pair} {direction_u} {str(tf).upper()} ({close_reason})\n"
                            f"Entry {entry_f:.5f} → {live:.5f}\n"
                            f"💰 Fixed +${fixed_profit:.2f} | Real +${real_profit:.2f}"
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO user_stats
                                (user_id, wins, loss, total_fixed, total_real, total_pips)
                            VALUES (?,0,1,?,?,0)
                            ON CONFLICT(user_id) DO UPDATE SET
                                loss=user_stats.loss+1,
                                total_fixed=user_stats.total_fixed+EXCLUDED.total_fixed,
                                total_real=user_stats.total_real+EXCLUDED.total_real
                            """,
                            (uid, fixed_profit, real_profit),
                        )
                        cur.execute(
                            """
                            INSERT INTO daily_stats (date, wins, loss)
                            VALUES (?,0,1)
                            ON CONFLICT(date) DO UPDATE SET loss=daily_stats.loss+1
                            """,
                            (today_eat,),
                        )
                        result_text = (
                            f"❌ LOSS {pair} {direction_u} {str(tf).upper()} ({close_reason})\n"
                            f"Entry {entry_f:.5f} → {live:.5f}\n"
                            f"💰 Fixed -${stake_f:.2f} | Real -${abs(real_profit):.2f}"
                        )
                        set_loss_cooldown(pair)

                    try:
                        bot.send_message(uid, result_text)
                    except Exception as send_err:
                        if _is_permanent_telegram_error(send_err):
                            log.warning(
                                "[SETTLER] Permanent Telegram error for user=%s trade=%s (%s); finalizing without retry",
                                uid, tid, send_err,
                            )
                        else:
                            conn.rollback()
                            log.warning(
                                "[SETTLER] Transient Telegram send failed; will retry trade=%s user=%s: %s",
                                tid, uid, send_err,
                            )
                            continue

                    cur.execute("DELETE FROM active_trades WHERE id=?", (tid,))
                    conn.commit()
                    log.info(
                        "[SETTLER] Finalized trade=%s user=%s win=%s reason=%s",
                        tid, uid, win, close_reason,
                    )
                except Exception as row_err:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                    log.exception("[SETTLER] Error settling trade=%s: %s", tid, row_err)

        except Exception as loop_err:
            try:
                if conn:
                    conn.rollback()
            except Exception:
                pass
            log.exception("[SETTLER] Loop/database error: %s", loop_err)
            time.sleep(10)
        finally:
            try:
                if conn:
                    conn.close()
            except Exception:
                pass

# ---------------------------------------------------------------------------
# Graceful shutdown for 4h50m relay restarts
# ---------------------------------------------------------------------------
def _graceful_shutdown(signum, frame):
    log.info("Received signal %s - stopping polling & checkpointing SQLite...", signum)
    try:
        bot.stop_polling()
    except Exception:
        pass
    try:
        with get_db() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        log.info("✅ SQLite WAL checkpoint completed")
    except Exception as e:
        log.warning("WAL checkpoint warning: %s", e)
    raise SystemExit(0)

signal.signal(signal.SIGTERM, _graceful_shutdown)
signal.signal(signal.SIGINT, _graceful_shutdown)

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not TOKEN:
        log.error("TOKEN environment variable is required")
        raise SystemExit(1)
    if not ADMIN_ID:
        log.warning("ADMIN_ID is not set or 0; admin panel & admin notifications will be disabled")

    threading.Thread(target=trade_settler, daemon=True).start()
    log.info("VORTEXDOMAIN | Bot started")

    try:
        bot.remove_webhook()
        time.sleep(1)
        log.info("✅ Webhook removed")
    except Exception as e:
        log.warning("Webhook remove: %s", e)

    while True:
        try:
            log.info("🦁 POLLING STARTED - BOT WILL RESPOND NOW")
            bot.infinity_polling(timeout=20, long_polling_timeout=15, skip_pending=False)
        except (SystemExit, KeyboardInterrupt):
            log.info("🛑 Bot stopped cleanly")
            break
        except Exception as e:
            log.exception("❌ Polling crashed %s - retry 8s", e)
            time.sleep(8)
