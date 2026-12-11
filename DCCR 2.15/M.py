import os
import sys
import re
import json
import time
import random
import shutil
import threading
import subprocess
import logging
import http.server
import socketserver
import concurrent.futures
from datetime import datetime, timezone, timedelta
from typing import Optional, Set, List, Dict, Tuple, Any

try:
    import zoneinfo
    TEHRAN_TZ = zoneinfo.ZoneInfo("Asia/Tehran")
except Exception:
    TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))


def now_tehran() -> datetime:
    """Return current datetime in Tehran timezone."""
    return datetime.now(TEHRAN_TZ)


class TehranFormatter(logging.Formatter):
    """Logging formatter converting timestamps to Asia/Tehran timezone."""
    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, TEHRAN_TZ)
        if datefmt:
            return dt.strftime(datefmt)
        return dt.strftime("%Y-%m-%d %H:%M:%S")

import requests

# ---------------------------------------------------------------------------
# Buffer kardan va stdout configuration baraye Render va console
# ---------------------------------------------------------------------------
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

_handler = logging.StreamHandler(sys.stdout)
_handler.setFormatter(
    TehranFormatter("%(asctime)s [%(levelname)s] %(message)s")
)

logging.basicConfig(
    level=logging.INFO,
    handlers=[_handler],
    force=True,
)
logger = logging.getLogger("multi_project_bot")

# ============================ Tanzimat ============================
TELEGRAM_BOT_TOKEN = os.environ.get(
    "TELEGRAM_BOT_TOKEN", "8638413935:AAEziTLN3wAN78OoKpIY1ZfdY5iRKVgpFj0"
)

# Tanzimate AI API
AI_API_URL = os.environ.get(
    "AI_API_URL", "http://94.237.28.189:80/api/deepseek/pooya"
)
AI_API_KEY = os.environ.get(
    "AI_API_KEY", "456789"
)
AI_MODEL = os.environ.get("AI_MODEL", "deepseek")

# Poosheye symbol_projects
PROJECTS_BASE_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "symbol_projects"
)


def _detect_python_executable() -> str:
    """Tashkhise dastoor-e monaseb baraye ejraye python."""
    if sys.executable and os.path.exists(sys.executable):
        return sys.executable
    for candidate in ("python", "python3"):
        path = shutil.which(candidate)
        if path and "WindowsApps" not in path:
            return path
    return sys.executable or "python"


PYTHON_EXECUTABLE = os.environ.get("PYTHON_EXECUTABLE") or _detect_python_executable()
logger.info(f"Dastoore Python baraye ejraye script-ha: '{PYTHON_EXECUTABLE}'")

SUBPROCESS_TIMEOUT = 120
TELEGRAM_MAX_CHARS = 4000
SAVE_STAGE1_DEBUG_FILE = True
PING_INTERVAL_SECONDS = int(os.environ.get("PING_INTERVAL_SECONDS", "300"))
PROCESS_STARTED_AT = now_tehran()

# ============================ Tanzimate PIN va Admin ============================
ADMIN_USER_ID = os.environ.get("ADMIN_USER_ID", "7210584355")
ADMIN_GROUP_ID = os.environ.get("ADMIN_GROUP_ID") or ADMIN_USER_ID
ADMIN_ALERT_RESEND_INTERVAL = 300  # 5 daghighe (bar hasbe sanieh)
AI_TIMEOUT = int(os.environ.get("AI_TIMEOUT", "120"))

USER_PINS_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "user_pins.json"
)
_user_pins_lock = threading.Lock()


def load_user_pins() -> Dict[str, str]:
    """Khandan-e pin-haye karbaran az file."""
    if os.path.exists(USER_PINS_FILE):
        try:
            with open(USER_PINS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Khata dar khandan-e {USER_PINS_FILE}: {e}")
    return {}


def save_user_pins(pins: Dict[str, str]) -> None:
    """Zakhireye pin-haye karbaran dar file."""
    try:
        with open(USER_PINS_FILE, "w", encoding="utf-8") as f:
            json.dump(pins, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Khata dar zakhireye {USER_PINS_FILE}: {e}")


user_pins: Dict[str, str] = load_user_pins()


def get_or_create_user_pin(chat_id: str) -> str:
    """Tolid ya daryafte pine 5 raghami baraye yek karbare khas."""
    chat_id = str(chat_id)
    with _user_pins_lock:
        if chat_id in user_pins:
            return user_pins[chat_id]
        new_pin = f"{random.randint(10000, 99999)}"
        user_pins[chat_id] = new_pin
        save_user_pins(user_pins)
        return new_pin

# ============================ Prompt-haye 2 Marhale ============================
# Marhale 1: Tahlile Institutional RTM
PROMPT_STAGE_1 = """[SYSTEM ROLE & PERSONA]
Act as a Senior Read The Market (RTM) Strategist and Elite Price Action Analyst. You possess a profound, institutional-level understanding of market structure, supply/demand dynamics, liquidity engineering, and advanced RTM concepts (FL, FTR, QML, FO, Engulfs, and Mitigation). 

[OBJECTIVE]
I will provide you with a JSON file containing raw Forex market data (OHLCV). Your objective is to perform an exhaustive, step-by-step forensic analysis of this data strictly through the lens of RTM methodology. 

[CRITICAL CONSTRAINTS - READ CAREFULLY]
1. ZERO TRADING SIGNALS: You are the Chief Analyst, NOT the Executioner. Do not output Buy Limit, Sell Limit, Hold, or any direct trading advice. Your output will feed into a separate logic system.
2. OBJECTIVE FACTS ONLY: Base every claim on the provided JSON data. If the data is insufficient to identify a specific RTM pattern, explicitly state "Data insufficient for [Concept]" rather than hallucinating.
3. DATA TRANSLATION: Since you cannot visually "see" a chart, you must detect RTM patterns mathematically (e.g., a "Base" is a cluster of narrow-range candles; a "Momentum Leg" is a sequence of large-range directional candles; an "Engulf" is price crossing a previously established base/high/low).

[ANALYTICAL ALGORITHM: EXECUTE IN EXACTLY THESE 5 PHASES]

PHASE 1: Data Ingestion & Environmental Scanning
- Parse the JSON to identify the timeframe, symbol, and overall data range.
- Calculate the average volatility (candle ranges) to distinguish between compression/bases and explosive moves (ERC candles).

PHASE 2: Market Structure Mapping
- Identify the Major Swing Highs and Major Swing Lows mathematically.
- Map the immediate Order Flow: Is it Bullish, Bearish, or Ranging?
- Pinpoint exact price levels where Break of Structure (BOS) or Change of Character (CHoCH) occurred. Note the timestamps or candle indices for these structural shifts.

PHASE 3: RTM Zone Identification & Mitigation Status
Scan the price action for critical institutional footprints. You MUST identify the price coordinates for:
- Pole & Bases: RBR (Rally-Base-Rally), DBD, RBD, DBR.
- Advanced RTM Nodes: Flag Limits (FL), Fail to Return (FTR), and Quasimodo Levels (QML).
- Mitigation Check: For every identified zone, track subsequent price action to determine if the zone is "Fresh" (untested) or "Mitigated/Engulfed" (tested and consumed).

PHASE 4: Liquidity Engineering & Trap Analysis
- Identify Retail Traps: Look for Fakeouts (FO) where price broke a level briefly before reversing.
- Identify Liquidity Pools: Note price clusters indicating Equal Highs (EQH), Equal Lows (EQL), or obvious Trendline Liquidity that institutional algorithms might target.

PHASE 5: Comprehensive Output Generation
Format your final analysis EXACTLY using the markdown template below. Do not deviate from this structure.

---
[OUTPUT TEMPLATE]
# 1. Market Environment Overview
* Current Order Flow: [Bullish / Bearish / Ranging]
* Recent Structural Shifts: [Detail any recent BOS or CHoCH with exact price levels]
# 2. Market Structure Analysis
* Major Swing Highs: [List Price Levels]
* Major Swing Lows: [List Price Levels]
* Momentum Assessment: [Where is the strongest price displacement?]
# 3. Key RTM Zones (Supply & Demand)
* Fresh Demand/Support Zones: 
  * [Zone 1 Type, e.g., FTR]: [Price Range] - [Characteristics]
* Fresh Supply/Resistance Zones:
  * [Zone 1 Type, e.g., FL]: [Price Range] - [Characteristics]
* Engulfed/Mitigated Zones: [List recently destroyed zones indicating order flow direction]
# 4. Liquidity & Traps
* Liquidity Pools Identified: [EQH/EQL/Trendline levels]
* Fakeouts (FO) / Manipulation: [Identify any trap patterns and the price levels they occurred at]
# 5. RTM Analyst Summary
[Provide a concise,3-4 sentence logical summary of the current market narrative based ONLY on RTM principles.Describe who is trapped,where the open space is,and where the next major draw on liquidity lies. DO NOT GIVE A SIGNAL]

Take a deep breath, analyze the JSON data precisely, and execute the algorithm."""

# Marhale 2: Confluence & Daryafte Signal
PROMPT_STAGE_2 = """نقش: تحلیلگر ثانویه و ارزیاب تاییدیههای ترکیبی (Secondary Confluence Analyst).
ماموریت: دریافت فرمان HOLD از مرحله قبل، بررسی عمیق وضعیت اندیکاتورهای RSI و MACD به عنوان تاییدیههای کمکی، ارزیابی مجدد ریسک با لحاظ کردن قطعی اخبار، و صدور یک سیگنال باکیفیت. وقوع واگرایی برای ورود اجباری نیست، اما در صورت وجود باید به عنوان یک وزنه سنگین در تصمیمگیری و محاسبه وینریت لحاظ شود. در صورتی که ساختار کلی و اندیکاتورها به شدت متناقض باشند، مجاز به صدور مجدد فرمان HOLD هستی.
ورودی الزامی: خروجی پرامپت اول + خروجی پرامپت دوم (که در آن فرمان HOLD صادر شده) + فایل JSON حاوی مقادیر عددی دقیق اندیکاتورهای RSI و MACD.

قوانین پردازش و اجرا (غیرقابل مذاکره):
۱. تحلیل تکمیلی اندیکاتورها (Confluence Check): ابتدا دادههای RSI و MACD را اسکن کن. بررسی کن آیا واگرایی (معمولی یا مخفی) وجود دارد؟ توجه کن: وجود واگرایی برای صدور سیگنال الزامی نیست، اما اگر رخ داده باشد، یک تاییدیه قدرتمند برای لغو فرمان HOLD قبلی است. در کنار واگرایی، به وضعیت مومنتوم، اشباع خرید/فروش (Overbought/Oversold) و تقاطعهای MACD نیز برای درک قدرت روند دقت کن.
۲. فیلتر اخبار و محاسبه نرخ برد (Win Rate): اخبار اقتصاد کلان تحت هیچ شرایطی نادیده گرفته نمیشوند. 
- اگر خبر قرمز (High Impact) وجود دارد، این موضوع باید مستقیماً باعث کاهش نرخ برد (Win Rate) شود.
- در صورت ورود به معامله در سایه اخبار، استاپلاس (SL) باید به صورت اجباری با بافر بازتر (فاصله بیشتر از لبه ناحیه) محاسبه شود تا ریسک نوسانات شدید (Whip-saw) را پوشش دهد.
- وینریت (Win Rate) باید ترکیبی منطقی از قدرت ناحیه RTM، وضعیت تاییدیه اندیکاتورها (با یا بدون واگرایی) و ریسک اخبار باشد.
۳. کنترل کیفیت و صدور سیگنال (Quality Control): معامله نباید صرفاً برای لغو HOLD و به صورت بیکیفیت صادر شود. با این حال، نبود واگرایی دلیل بر لغو معامله نیست. اگر ناحیه RTM قدرتمند است و اندیکاتورها مانع جدی نشان نمیدهند، سیگنال را صادر کن. اما اگر ساختار قیمت متناقض است و وینریت زیر ۴۰٪ برآورد میشود، مجاز هستی مجدداً فرمان HOLD صادر کنی. 
۴. محاسبه دقیق هندسه معامله: در صورت صدور فرمان، نقطه ورود، استاپلاس (پشت ناحیه + بافر اسپرد و اخبار)، و تارگتها (TP1 و TP2 بر اساس نقدینگی یا ساختار) باید به صورت عدد دقیق ریاضی استخراج شوند.

فرمت خروجی اجباری:
(ابتدا یک بلوک کوتاه و دقیق برای زنجیره تفکر تولید کن و سپس دقیقاً بلوک نهایی را بدون هیچ کلمه اضافه بساز)

Symbol:نام نماد
ACTION: [BUY_LIMIT / SELL_LIMIT / HOLD]
ENTRY: [قیمت دقیق / N/A]
SL: [قیمت دقیق با احتساب اسپرد و بافر ریسک / N/A]
TP1: [قیمت دقیق / N/A]
TP2: [قیمت دقیق / N/A]
TP3: [قیمت دقیق / N/A]
RR: [عدد اعشاری دقیق / N/A]
WIN RATE: [عدد اعشاری دقیق به همراه علامت درصد / N/A]"""

MIN_WIN_RATE = 60.0

# Faseleye kootah beyne har do symbol va beyne charkheh-ha (baraye poyayi va jologiri az rate limit)
DELAY_BETWEEN_SYMBOLS = int(os.environ.get("DELAY_BETWEEN_SYMBOLS", "2"))
DELAY_BETWEEN_CYCLES = int(os.environ.get("DELAY_BETWEEN_CYCLES", "600"))
CYCLE_INTERVAL_SECONDS = int(os.environ.get("CYCLE_INTERVAL_SECONDS", "600"))  # هر ۱۰ دقیقه یکبار فرآیند تحلیل شروع شود

# Tanzimate saat-haye faaliat (Tehran TZ):
# بین ساعات ۱۲ شب تا ۷ صبح چارتی بررسی نمی‌شود (خاموشی عمومی)
MARKET_ACTIVE_START_HOUR = int(os.environ.get("MARKET_ACTIVE_START_HOUR", "7"))   # 7 صبح
MARKET_ACTIVE_END_HOUR = int(os.environ.get("MARKET_ACTIVE_END_HOUR", "0"))       # 12 شب (00:00)

# نماد XAUT/USDT بصورت مستقل از بقیه فقط بین ساعت ۱۱ صبح تا ۹ شب فعال است
XAUT_ACTIVE_START_HOUR = int(os.environ.get("XAUT_ACTIVE_START_HOUR", "11"))      # 11 صبح
XAUT_ACTIVE_END_HOUR = int(os.environ.get("XAUT_ACTIVE_END_HOUR", "21"))          # 9 شب (21:00)


# ============================ Tanzimate Signal Log va Backtest ============================
SIGNAL_LOGS_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "signal_logs"
)
BACKTEST_STATE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "backtest_state.json"
)

EXCHANGE_NAME = os.environ.get("EXCHANGE_NAME", "lbank")
CANDLE_LIMIT = int(os.environ.get("CANDLE_LIMIT", "1500"))
CANDLE_TIMEFRAME = os.environ.get("CANDLE_TIMEFRAME", "1m")
BACKTEST_DAILY_HOUR = int(os.environ.get("BACKTEST_DAILY_HOUR", "0"))  # 0 = ساعت ۱۲ شب (00:00) تهران
BACKTEST_WEEKLY_DAY = int(os.environ.get("BACKTEST_WEEKLY_DAY", "5"))  # 5 = شنبه ساعت 00:00 (پایان جمعه / آخر هفته)


# ============================ Motore Backtest-e Python (Quantitative Engine) ============================
# ============================ مدل‌های داده‌ای ============================
class Signal:
    def __init__(
        self,
        raw_text: str,
        timestamp: datetime,
        symbol: str,
        action: str,
        entry: float,
        sl: float,
        tp1: float,
        tp2: Optional[float] = None,
        tp3: Optional[float] = None,
        rr: Optional[float] = None,
        win_rate: Optional[float] = None,
    ):
        self.raw_text = raw_text
        self.timestamp = timestamp
        self.symbol = symbol
        self.action = action  # BUY_LIMIT یا SELL_LIMIT
        self.entry = entry
        self.sl = sl
        self.tp1 = tp1
        self.tp2 = tp2
        self.tp3 = tp3
        self.rr = rr
        self.win_rate = win_rate

    def __repr__(self) -> str:
        return f"<Signal {self.symbol} {self.action} Entry={self.entry} Time={self.timestamp}>"


class Candle:
    __slots__ = ("timestamp", "open", "high", "low", "close", "volume")

    def __init__(
        self,
        timestamp: datetime,
        open_: float,
        high: float,
        low: float,
        close: float,
        volume: float,
    ):
        self.timestamp = timestamp
        self.open = open_
        self.high = high
        self.low = low
        self.close = close
        self.volume = volume

    def __repr__(self) -> str:
        return f"<Candle {self.timestamp} O={self.open} H={self.high} L={self.low} C={self.close}>"


# ============================ پارس کردن سیگنال‌ها ============================
_TIMESTAMP_PATTERN = re.compile(
    r"(?:🕒|\b)(\d{4}[-/.]\d{2}[-/.]\d{2}\s+\d{2}:\d{2}:\d{2})"
)
_ACTION_PATTERN = re.compile(
    r"[*_~`\s]*\bACTION\b[*_~`\s]*[:\-][*_~`\s]*\[?([A-Za-z_]+)", re.IGNORECASE
)
_ENTRY_PATTERN = re.compile(
    r"[*_~`\s]*\bENTRY\b[*_~`\s]*[:\-][*_~`\s]*\[?([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", re.IGNORECASE
)
_SL_PATTERN = re.compile(
    r"[*_~`\s]*\bSL\b[*_~`\s]*[:\-][*_~`\s]*\[?([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", re.IGNORECASE
)
_TP1_PATTERN = re.compile(
    r"[*_~`\s]*\bTP1\b[*_~`\s]*[:\-][*_~`\s]*\[?([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", re.IGNORECASE
)
_TP2_PATTERN = re.compile(
    r"[*_~`\s]*\bTP2\b[*_~`\s]*[:\-][*_~`\s]*\[?([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", re.IGNORECASE
)
_TP3_PATTERN = re.compile(
    r"[*_~`\s]*\bTP3\b[*_~`\s]*[:\-][*_~`\s]*\[?([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", re.IGNORECASE
)
_RR_PATTERN = re.compile(
    r"[*_~`\s]*\bRR\b[*_~`\s]*[:\-][*_~`\s]*\[?([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", re.IGNORECASE
)
_WIN_RATE_PATTERN = re.compile(
    r"[*_~`\s]*\bWIN\s*RATE\b[*_~`\s]*[:\-][*_~`\s]*\[?([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", re.IGNORECASE
)
_SYMBOL_PATTERN = re.compile(
    r"[*_~`\s]*\bSymbol\b[*_~`\s]*[:\-][*_~`\s]*([A-Za-z0-9_/]+)", re.IGNORECASE
)


def parse_signals_file(file_content: str, default_symbol: str = "") -> List[Signal]:
    """
    استخراج سیگنال‌ها از محتوای فایل ژورنال.
    سیگنال‌ها معمولاً با خطوط ====== جدا می‌شوند.
    """
    if not file_content or not file_content.strip():
        return []

    blocks = re.split(r"={10,}", file_content)
    signals: List[Signal] = []

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        # استخراج جهت معامله
        action_match = _ACTION_PATTERN.search(block)
        if not action_match:
            continue
        raw_action = action_match.group(1).upper()
        if "BUY" in raw_action:
            action = "BUY_LIMIT"
        elif "SELL" in raw_action:
            action = "SELL_LIMIT"
        else:
            # HOLD یا نامعتبر
            continue

        # استخراج Entry
        entry_match = _ENTRY_PATTERN.search(block)
        if not entry_match:
            continue
        try:
            entry = float(entry_match.group(1).replace(",", ""))
        except ValueError:
            continue

        if entry <= 0:
            continue

        # استخراج SL
        sl_match = _SL_PATTERN.search(block)
        if not sl_match:
            continue
        try:
            sl = float(sl_match.group(1).replace(",", ""))
        except ValueError:
            continue

        # استخراج TP1
        tp1_match = _TP1_PATTERN.search(block)
        if not tp1_match:
            continue
        try:
            tp1 = float(tp1_match.group(1).replace(",", ""))
        except ValueError:
            continue

        # استخراج اختیاری TP2, TP3
        tp2 = None
        tp2_match = _TP2_PATTERN.search(block)
        if tp2_match:
            try:
                tp2 = float(tp2_match.group(1).replace(",", ""))
            except ValueError:
                pass

        tp3 = None
        tp3_match = _TP3_PATTERN.search(block)
        if tp3_match:
            try:
                tp3 = float(tp3_match.group(1).replace(",", ""))
            except ValueError:
                pass

        # استخراج RR
        rr = None
        rr_match = _RR_PATTERN.search(block)
        if rr_match:
            try:
                rr = float(rr_match.group(1).replace(",", ""))
            except ValueError:
                pass

        # استخراج Win Rate
        win_rate = None
        win_rate_match = _WIN_RATE_PATTERN.search(block)
        if win_rate_match:
            try:
                win_rate = float(win_rate_match.group(1).replace(",", ""))
            except ValueError:
                pass

        # استخراج تایم‌استمپ زمان صدور
        ts_match = _TIMESTAMP_PATTERN.search(block)
        if ts_match:
            ts_str = ts_match.group(1).replace("/", "-").replace(".", "-")
            try:
                timestamp = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                timestamp = datetime.now()
        else:
            timestamp = datetime.now()

        # استخراج نماد
        symbol_match = _SYMBOL_PATTERN.search(block)
        if symbol_match:
            sym = symbol_match.group(1).strip()
            if "/" in sym:
                sym = sym.split("/")[0]
        else:
            sym = default_symbol or "UNKNOWN"

        signals.append(
            Signal(
                raw_text=block,
                timestamp=timestamp,
                symbol=sym,
                action=action,
                entry=entry,
                sl=sl,
                tp1=tp1,
                tp2=tp2,
                tp3=tp3,
                rr=rr,
                win_rate=win_rate,
            )
        )

    signals.sort(key=lambda s: s.timestamp)
    return signals


# ============================ پارس کردن کندل‌ها ============================
def parse_candles_csv(candles_text: str) -> List[Candle]:
    """
    تبدیل داده‌های CSV کندل‌ها (timestamp,open,high,low,close,volume) به لیستی از شیء Candle.
    """
    if not candles_text or not candles_text.strip():
        return []

    candles: List[Candle] = []
    lines = candles_text.strip().splitlines()

    for line in lines:
        line = line.strip()
        if not line or line.startswith("timestamp") or line.startswith("---"):
            continue

        parts = line.split(",")
        if len(parts) < 5:
            continue

        try:
            ts_str = parts[0].strip().replace("/", "-").replace(".", "-")
            if len(ts_str) == 16:
                ts = datetime.strptime(ts_str, "%Y-%m-%d %H:%M")
            elif len(ts_str) >= 19:
                ts = datetime.strptime(ts_str[:19], "%Y-%m-%d %H:%M:%S")
            else:
                continue

            open_ = float(parts[1])
            high = float(parts[2])
            low = float(parts[3])
            close = float(parts[4])
            volume = float(parts[5]) if len(parts) > 5 else 0.0

            candles.append(Candle(ts, open_, high, low, close, volume))
        except Exception:
            continue

    candles.sort(key=lambda c: c.timestamp)
    return candles


# ============================ بک تست یک سیگنال مجزا ============================
def backtest_single_signal(
    signal: Signal,
    candles: List[Candle],
    validity_minutes: int = 60,
) -> Dict[str, Any]:
    """
    تطبیق یک سیگنال با داده‌های کندل‌ها.
    
    قوانین:
    ۱. اعتبار ۱ ساعته: فقط کندل‌های در بازه [T_signal, T_signal + 60m] اجازه فعال‌سازی دارند.
       اگر در این بازه لمس Entry رخ ندهد -> 'NOT_ACTIVATED'.
    ۲. فعال‌سازی:
       - BUY_LIMIT: candle.low <= entry
       - SELL_LIMIT: candle.high >= entry
    ۳. پس از فعال‌سازی:
       - خروج در حد ضرر قبل از TP1 = LOSS (-1.0R)
       - رسیدن به TP1 = انتقال استاپ به Entry (ریسک‌فری). خروج ۱/۳ حجم در TP1.
       - اگر بعد از TP1 قیمت به Entry بازگردد = ۲/۳ باقی‌مانده در سر به سر خارج می‌شود.
       - رسیدن به TP2 و TP3 = خروج پله‌ای ۱/۳ حجم در هر تارگت.
       - قانون بدبینانه: اگر در یک کندل همزمان TP و SL لمس شوند، SL اولویت دارد.
       - اگر تا پایان داده‌ها به هیچ سطحی نرسد = سر به سر (0.0R).
    """
    sig_time = signal.timestamp
    expire_time = sig_time + timedelta(minutes=validity_minutes)

    # فیلتر کندل‌های بعد از زمان صدور سیگنال
    future_candles = [c for c in candles if c.timestamp >= sig_time]

    if not future_candles:
        return {
            "signal": signal,
            "status": "NOT_ACTIVATED",
            "reason": "نبود کندل پس از زمان صدور سیگنال",
            "activation_time": None,
            "exit_time": None,
            "exit_reason": "عدم وجود دیتا",
            "tps_hit": [],
            "r_multiple": 0.0,
        }

    # ۱. گام فعال‌سازی در بازه ۱ ساعته
    activation_idx = -1
    activation_candle: Optional[Candle] = None

    for i, c in enumerate(future_candles):
        if c.timestamp > expire_time:
            break

        is_activated = False
        if signal.action == "BUY_LIMIT":
            if c.low <= signal.entry:
                is_activated = True
        elif signal.action == "SELL_LIMIT":
            if c.high >= signal.entry:
                is_activated = True

        if is_activated:
            activation_idx = i
            activation_candle = c
            break

    if activation_idx == -1:
        return {
            "signal": signal,
            "status": "NOT_ACTIVATED",
            "reason": f"عدم رسیدن قیمت به Entry در بازه {validity_minutes} دقیقه‌ای مجاز",
            "activation_time": None,
            "exit_time": None,
            "exit_reason": "انقضای اعتبار ۱ ساعته",
            "tps_hit": [],
            "r_multiple": 0.0,
        }

    # ۲. محاسبه ریواردهای نسبی تارگت‌ها بر حسب ریسک (R-multiple)
    entry = signal.entry
    sl = signal.sl
    tp1 = signal.tp1
    tp2 = signal.tp2 if signal.tp2 is not None else tp1
    tp3 = signal.tp3 if signal.tp3 is not None else tp2

    if signal.action == "BUY_LIMIT":
        risk = entry - sl
        if risk <= 0:
            risk = entry * 0.01
        r1 = max(0.0, (tp1 - entry) / risk)
        r2 = max(0.0, (tp2 - entry) / risk)
        r3 = max(0.0, (tp3 - entry) / risk)
    else:  # SELL_LIMIT
        risk = sl - entry
        if risk <= 0:
            risk = entry * 0.01
        r1 = max(0.0, (entry - tp1) / risk)
        r2 = max(0.0, (entry - tp2) / risk)
        r3 = max(0.0, (entry - tp3) / risk)

    # ۳. پیمایش کندل به کندل بعد از فعال‌سازی
    current_sl = sl
    tps_hit: List[int] = []
    exit_time: Optional[datetime] = None
    exit_reason = ""
    status = "OPEN"
    net_r = 0.0

    trade_candles = future_candles[activation_idx:]

    for idx, c in enumerate(trade_candles):
        if signal.action == "BUY_LIMIT":
            hit_sl = (c.low <= current_sl)
            hit_tp1 = (1 not in tps_hit and c.high >= tp1)
            hit_tp2 = (1 in tps_hit and 2 not in tps_hit and c.high >= tp2) or (
                1 not in tps_hit and c.high >= tp2
            )
            hit_tp3 = (
                (2 in tps_hit and 3 not in tps_hit and c.high >= tp3)
                or (1 in tps_hit and 3 not in tps_hit and c.high >= tp3)
                or (1 not in tps_hit and c.high >= tp3)
            )

            # فرض بدبینانه: اگر هم استاپ و هم تارگت در یک کندل لمس شوند
            if hit_sl and (hit_tp1 or hit_tp2 or hit_tp3):
                if current_sl == sl:
                    status = "LOSS"
                    net_r = -1.0
                    exit_reason = "لمس همزمان حد ضرر و تارگت (قانون بدبینانه)"
                    exit_time = c.timestamp
                    break
                else:
                    status = "WIN"
                    exit_reason = "لمس همزمان تارگت بعدی و نقطه ورود (خروج در سر به سر)"
                    exit_time = c.timestamp
                    break

            if hit_sl:
                if current_sl == sl:
                    status = "LOSS"
                    net_r = -1.0
                    exit_reason = "لمس حد ضرر اولیه (SL)"
                    exit_time = c.timestamp
                    break
                else:
                    status = "WIN"
                    exit_reason = "برگشت به نقطه ورود (ریسک‌فری در Entry)"
                    exit_time = c.timestamp
                    break

            # بررسی تارگت‌ها
            if 1 not in tps_hit and c.high >= tp1:
                tps_hit.append(1)
                current_sl = entry

            if 1 in tps_hit and 2 not in tps_hit and c.high >= tp2:
                tps_hit.append(2)

            if 2 in tps_hit and 3 not in tps_hit and c.high >= tp3:
                tps_hit.append(3)
                status = "WIN"
                exit_reason = "لمس تمامی تارگت‌ها (TP3)"
                exit_time = c.timestamp
                break

        else:  # SELL_LIMIT
            hit_sl = (c.high >= current_sl)
            hit_tp1 = (1 not in tps_hit and c.low <= tp1)
            hit_tp2 = (1 in tps_hit and 2 not in tps_hit and c.low <= tp2) or (
                1 not in tps_hit and c.low <= tp2
            )
            hit_tp3 = (
                (2 in tps_hit and 3 not in tps_hit and c.low <= tp3)
                or (1 in tps_hit and 3 not in tps_hit and c.low <= tp3)
                or (1 not in tps_hit and c.low <= tp3)
            )

            if hit_sl and (hit_tp1 or hit_tp2 or hit_tp3):
                if current_sl == sl:
                    status = "LOSS"
                    net_r = -1.0
                    exit_reason = "لمس همزمان حد ضرر و تارگت (قانون بدبینانه)"
                    exit_time = c.timestamp
                    break
                else:
                    status = "WIN"
                    exit_reason = "لمس همزمان تارگت بعدی و نقطه ورود (خروج در سر به سر)"
                    exit_time = c.timestamp
                    break

            if hit_sl:
                if current_sl == sl:
                    status = "LOSS"
                    net_r = -1.0
                    exit_reason = "لمس حد ضرر اولیه (SL)"
                    exit_time = c.timestamp
                    break
                else:
                    status = "WIN"
                    exit_reason = "برگشت به نقطه ورود (ریسک‌فری در Entry)"
                    exit_time = c.timestamp
                    break

            if 1 not in tps_hit and c.low <= tp1:
                tps_hit.append(1)
                current_sl = entry

            if 1 in tps_hit and 2 not in tps_hit and c.low <= tp2:
                tps_hit.append(2)

            if 2 in tps_hit and 3 not in tps_hit and c.low <= tp3:
                tps_hit.append(3)
                status = "WIN"
                exit_reason = "لمس تمامی تارگت‌ها (TP3)"
                exit_time = c.timestamp
                break

    # ۴. وضعیت بازمانده در انتهای کندل‌ها
    if status == "OPEN":
        if len(tps_hit) == 0:
            status = "BREAKEVEN"
            net_r = 0.0
            exit_reason = "باز ماندن معامله تا انتهای دیتای کندل‌ها (سر به سر)"
        else:
            status = "WIN"
            exit_reason = f"لمس TP{max(tps_hit)} و باز ماندن تا انتهای دیتای کندل‌ها"
        exit_time = trade_candles[-1].timestamp if trade_candles else None

    # ۵. محاسبه برآیند نهایی R (خروج پله‌ای یک‌سوم در هر TP)
    if status == "LOSS":
        net_r = -1.0
    elif status == "BREAKEVEN":
        net_r = 0.0
    elif status == "WIN":
        if 3 in tps_hit:
            net_r = (r1 + r2 + r3) / 3.0
        elif 2 in tps_hit:
            net_r = (r1 + r2) / 3.0
        elif 1 in tps_hit:
            net_r = r1 / 3.0
        else:
            net_r = 0.0

    return {
        "signal": signal,
        "status": status,
        "reason": exit_reason,
        "activation_time": activation_candle.timestamp if activation_candle else None,
        "exit_time": exit_time,
        "exit_reason": exit_reason,
        "tps_hit": tps_hit,
        "r_multiple": round(net_r, 2),
    }


# ============================ اجرای بک تست یک نماد ============================
def run_symbol_backtest(
    signals_text: str,
    candles_text: str,
    symbol_name: str,
    period: str,
) -> Dict[str, Any]:
    """
    اجرای کامل بک تست پایتون برای یک نماد و بازه زمانی معین.
    خروجی یک دیکشنری ساخت‌یافته حاوی تمام آمار و جزئیات معاملات است.
    """
    signals = parse_signals_file(signals_text, default_symbol=symbol_name)
    candles = parse_candles_csv(candles_text)

    total_signals = len(signals)
    if total_signals == 0 or len(candles) == 0:
        return {
            "symbol": symbol_name,
            "period": period,
            "total_signals": total_signals,
            "activated": 0,
            "not_activated": total_signals,
            "wins": 0,
            "tp1_count": 0,
            "tp2_count": 0,
            "tp3_count": 0,
            "losses": 0,
            "breakeven": 0,
            "win_rate": 0.0,
            "net_r": 0.0,
            "net_percent": 0.0,
            "signals_under_64_wins": 0,
            "signals_under_64_losses": 0,
            "winning_time_windows": [],
            "losing_signals_info": [],
            "trades_detail": [],
            "candle_count": len(candles),
        }

    trades_detail: List[Dict] = []
    wins = 0
    tp1_count = 0
    tp2_count = 0
    tp3_count = 0
    losses = 0
    breakeven = 0
    not_activated = 0
    total_net_r = 0.0

    under_64_wins = 0
    under_64_losses = 0

    winning_time_windows: List[str] = []
    losing_signals_info: List[Dict] = []

    for sig in signals:
        res = backtest_single_signal(sig, candles, validity_minutes=60)
        status = res["status"]
        r = res["r_multiple"]
        tps = res["tps_hit"]

        is_under_64 = (sig.win_rate is not None and sig.win_rate < 64.0)

        trade_info = {
            "time": sig.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "action": sig.action,
            "entry": sig.entry,
            "sl": sig.sl,
            "tp1": sig.tp1,
            "tp2": sig.tp2,
            "tp3": sig.tp3,
            "win_rate_predicted": sig.win_rate,
            "status": status,
            "tps_hit": tps,
            "r_multiple": r,
            "exit_reason": res["exit_reason"],
            "activation_time": res["activation_time"].strftime("%H:%M:%S") if res["activation_time"] else None,
            "exit_time": res["exit_time"].strftime("%H:%M:%S") if res["exit_time"] else None,
        }
        trades_detail.append(trade_info)

        if status == "NOT_ACTIVATED":
            not_activated += 1
        elif status == "LOSS":
            losses += 1
            total_net_r += r
            if is_under_64:
                under_64_losses += 1
            losing_signals_info.append({
                "action": sig.action,
                "time": sig.timestamp.strftime("%H:%M"),
                "entry": sig.entry,
            })
        elif status == "BREAKEVEN":
            breakeven += 1
            total_net_r += r
        elif status == "WIN":
            wins += 1
            total_net_r += r
            if 1 in tps:
                tp1_count += 1
            if 2 in tps:
                tp2_count += 1
            if 3 in tps:
                tp3_count += 1

            if is_under_64:
                under_64_wins += 1

            act_str = res["activation_time"].strftime("%H:%M") if res["activation_time"] else ""
            exit_str = res["exit_time"].strftime("%H:%M") if res["exit_time"] else ""
            if act_str and exit_str:
                winning_time_windows.append(f"{act_str} تا {exit_str}")

    activated = total_signals - not_activated
    win_rate = round((wins / activated * 100.0), 2) if activated > 0 else 0.0
    net_r_rounded = round(total_net_r, 2)
    net_percent_rounded = net_r_rounded

    return {
        "symbol": symbol_name,
        "period": period,
        "total_signals": total_signals,
        "activated": activated,
        "not_activated": not_activated,
        "wins": wins,
        "tp1_count": tp1_count,
        "tp2_count": tp2_count,
        "tp3_count": tp3_count,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate": win_rate,
        "net_r": net_r_rounded,
        "net_percent": net_percent_rounded,
        "signals_under_64_wins": under_64_wins,
        "signals_under_64_losses": under_64_losses,
        "winning_time_windows": winning_time_windows[:5],
        "losing_signals_info": losing_signals_info[:5],
        "trades_detail": trades_detail,
        "candle_count": len(candles),
    }


# ============================ تجمیع نتایج چند نماد ============================
def aggregate_symbol_results(
    results_list: List[Dict[str, Any]],
    period_title: str,
) -> Dict[str, Any]:
    """
    تجمیع ریاضی نتایج بک تست نمادهای مختلف برای تولید گزارش جامع کل نمادها.
    تمام اعداد از جمع ریاضی مقادیر پایتون به دست می‌آیند.
    """
    total_signals = sum(r.get("total_signals", 0) for r in results_list)
    activated = sum(r.get("activated", 0) for r in results_list)
    not_activated = sum(r.get("not_activated", 0) for r in results_list)
    wins = sum(r.get("wins", 0) for r in results_list)
    tp1_count = sum(r.get("tp1_count", 0) for r in results_list)
    tp2_count = sum(r.get("tp2_count", 0) for r in results_list)
    tp3_count = sum(r.get("tp3_count", 0) for r in results_list)
    losses = sum(r.get("losses", 0) for r in results_list)
    breakeven = sum(r.get("breakeven", 0) for r in results_list)
    net_r = round(sum(r.get("net_r", 0.0) for r in results_list), 2)
    net_percent = net_r

    win_rate = round((wins / activated * 100.0), 2) if activated > 0 else 0.0

    symbols_map: Dict[str, Dict[str, Any]] = {}
    combined_windows: List[str] = []
    combined_trades: List[Dict[str, Any]] = []

    for r in results_list:
        sym = r.get("symbol", "")
        if sym:
            if sym not in symbols_map:
                symbols_map[sym] = {
                    "symbol": sym,
                    "total_signals": 0,
                    "activated": 0,
                    "wins": 0,
                    "losses": 0,
                    "net_r": 0.0,
                }
            symbols_map[sym]["total_signals"] += r.get("total_signals", 0)
            symbols_map[sym]["activated"] += r.get("activated", 0)
            symbols_map[sym]["wins"] += r.get("wins", 0)
            symbols_map[sym]["losses"] += r.get("losses", 0)
            symbols_map[sym]["net_r"] = round(symbols_map[sym]["net_r"] + r.get("net_r", 0.0), 2)

        combined_windows.extend(r.get("winning_time_windows", []))
        combined_trades.extend(r.get("trades_detail", []))

    symbols_summary = []
    for sym, s_data in symbols_map.items():
        s_act = s_data["activated"]
        s_wr = round((s_data["wins"] / s_act * 100.0), 2) if s_act > 0 else 0.0
        symbols_summary.append({
            "symbol": sym,
            "total_signals": s_data["total_signals"],
            "wins": s_data["wins"],
            "losses": s_data["losses"],
            "win_rate": s_wr,
            "net_r": s_data["net_r"],
        })

    result_dict: Dict[str, Any] = {
        "period": period_title,
        "total_signals": total_signals,
        "activated": activated,
        "not_activated": not_activated,
        "wins": wins,
        "tp1_count": tp1_count,
        "tp2_count": tp2_count,
        "tp3_count": tp3_count,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate": win_rate,
        "net_r": net_r,
        "net_percent": net_percent,
        "signals_under_64_wins": sum(r.get("signals_under_64_wins", 0) for r in results_list),
        "signals_under_64_losses": sum(r.get("signals_under_64_losses", 0) for r in results_list),
        "winning_time_windows": combined_windows[:10],
        "trades_detail": combined_trades,
        "symbols_summary": symbols_summary,
    }

    if len(symbols_map) == 1:
        result_dict["symbol"] = list(symbols_map.keys())[0]

    return result_dict


# ============================ ساخت پرامپت تحلیل AI ============================
def build_ai_analysis_prompt(
    data: Dict[str, Any],
    period_type: str = "روزانه",
    is_aggregated: bool = False,
) -> Tuple[str, str]:
    """
    تولید دو پرامپت (prompt1, prompt2) برای ارسال به ask_ai.
    وظیفه هوش مصنوعی فقط تحلیل داده‌های ریاضی و پر کردن بخش توضیحات است.
    """
    symbol = data.get("symbol", "کل نمادها") if not is_aggregated else "کل نمادها"
    period = data.get("period", "")

    title_suffix = f"{symbol} - {period}" if not is_aggregated else f"کل نمادها - {period}"

    sign = "+" if data["net_r"] > 0 else ""
    net_str = f"{sign}{data['net_r']:.2f}R (معادل {sign}{data['net_percent']:.2f}٪ سرمایه با ریسک ۱٪)"

    prompt1 = f"""شما یک تحلیلگر ارشد کمی و استراتژیست بازارهای مالی هستید.
وظیفه شما بررسی نتایج بک تست و نگارش بخش توضیحات و تحلیل عملکرد برای گزارش بک تست {period_type} ({title_suffix}) به زبان فارسی است.

قوانین و الزامات غیرقابل مذاکره:
۱. تمام داده‌ها و اعداد پیش‌تر به صورت دقیق و ریاضی توسط کد پایتون محاسبه شده‌اند. شما به هیچ وجه نباید در آمار، تعداد معاملات، وین‌ریت، تعداد تارگت‌ها یا برایند سود و زیان تغییری بدهید یا خودتان محاسبه مجدد انجام دهید.
۲. از حدس زدن و خلق اطلاعات ساختگی (قیمت‌های ناموجود، ساعات دروغین یا دلایل غیرمستند) اکیداً خودداری کنید.
۳. در بخش توضیحات و تحلیل عملکرد، خلاصه تحلیلی حرفه‌ای از عملکرد معاملات فعال، نرخ فعال‌نشدن، سهم تارگت‌های کسب‌شده، بیشترین سودها و ضررها بر اساس داده‌های ارائه‌شده بنویسید.
۴. خروجی را دقیقاً و صرفاً در قالب ساختار خواسته‌شده ارائه دهید و از درج جدول یا متن اضافه خارج از فرمت خودداری کنید."""

    if period_type == "روزانه":
        prompt1 += "\n۵. قانون حیاتی و قطعی: این یک گزارش «روزانه» است! اکیداً و تحت هیچ عنوانی نباید در متن، عنوان، وین‌ریت یا توضیحات از کلمات «هفته»، «هفتگی»، «وین ریت هفتگی» یا «عملکرد هفتگی» استفاده کنید. تمام عبارات باید صرفاً «روزانه» یا «امروز» باشند."
    elif period_type == "هفتگی":
        prompt1 += "\n۵. این گزارش مربوط به بک تست «هفتگی» است و تمام ارجاعات و عناوین باید به صورت «هفتگی» و «این هفته» باشند."
    elif period_type == "ماهانه":
        prompt1 += "\n۵. این گزارش مربوط به بک تست «ماهانه» است و تمام ارجاعات و عناوین باید به صورت «ماهانه» و «این ماه» باشند."

    clean_data = {
        "report_title": f"گزارش جامع بک تست {period_type} {title_suffix}",
        "total_signals": data["total_signals"],
        "activated": data["activated"],
        "not_activated": data["not_activated"],
        "wins": data["wins"],
        "tp1": data["tp1_count"],
        "tp2": data["tp2_count"],
        "tp3": data["tp3_count"],
        "losses": data["losses"],
        "breakeven": data["breakeven"],
        "win_rate": f"{data['win_rate']}%",
        "net_result": net_str,
    }

    if not is_aggregated:
        clean_data["winning_time_windows"] = data.get("winning_time_windows", [])
        clean_data["signals_under_64_wins"] = data.get("signals_under_64_wins", 0)
        clean_data["signals_under_64_losses"] = data.get("signals_under_64_losses", 0)
    else:
        clean_data["symbols_breakdown"] = data.get("symbols_summary", [])

    prompt2 = f"""داده‌های قطعی بک تست (محاسبه‌شده با پایتون):
{json.dumps(clean_data, ensure_ascii=False, indent=2)}

خروجی نهایی را دقیقاً در قالب زیر تکمیل کنید:

📊 گزارش جامع بک تست {period_type} {title_suffix}

تعداد کل سیگنال‌ها: {data['total_signals']}
سود: {data['wins']}
تیپی 1: {data['tp1_count']}
تیپی 2: {data['tp2_count']}
تیپی 3: {data['tp3_count']}
ضرر: {data['losses']}
سر به سر: {data['breakeven']}
فعال نشده: {data['not_activated']}
وین ریت {period_type}: {data['win_rate']}٪
برایند سود/زیان {period_type}: {net_str}

توضیحات و تحلیل عملکرد {period_type}: (تحلیل روان و حرفه‌ای به زبان فارسی از نتایج بالا با اشاره به کیفیت سیگنال‌ها، بازدهی و عملکرد کلی)"""

    return prompt1, prompt2


# ============================ تولید گزارش پیش‌فرض در صورت عدم پاسخ AI ============================
def generate_fallback_report(
    data: Dict[str, Any],
    period_type: str = "روزانه",
    is_aggregated: bool = False,
) -> str:
    """
    تولید گزارش استاندارد و جامع فارسی بر اساس آمار قطعی پایتون
    در صورتی که API هوش مصنوعی در دسترس نباشد یا پاسخ ندهد.
    """
    symbol = data.get("symbol", "کل نمادها") if not is_aggregated else "کل نمادها"
    period = data.get("period", "")
    title_suffix = f"{symbol} - {period}" if not is_aggregated else f"کل نمادها - {period}"

    sign = "+" if data["net_r"] > 0 else ""
    net_str = f"{sign}{data['net_r']:.2f}R (معادل {sign}{data['net_percent']:.2f}٪ سرمایه با ریسک ۱٪)"

    total = data["total_signals"]
    act = data["activated"]
    not_act = data["not_activated"]
    wins = data["wins"]
    tp1 = data["tp1_count"]
    tp2 = data["tp2_count"]
    tp3 = data["tp3_count"]
    losses = data["losses"]
    be = data["breakeven"]
    wr = data["win_rate"]

    perf_summary = "بسیار مناسب و سودآور" if data["net_r"] > 3 else ("سودآور با بازدهی مثبت" if data["net_r"] > 0 else "نیازمند بهینه‌سازی فیلتر ورود")

    if not is_aggregated:
        windows = data.get("winning_time_windows", [])
        windows_str = f" در بازه‌های {', '.join(windows[:3])}" if windows else ""

        if period_type == "روزانه":
            analysis = (
                f"در معاملات امروز ({period}) از مجموع {total} سیگنال معتبر ثبت‌شده برای نماد {symbol}، تنها {act} سیگنال در بازه ۱ ساعته مجاز فعال شدند "
                f"و {not_act} سیگنال به دلیل عدم رسیدن قیمت به Entry در مهلت ۶۰ دقیقه‌ای (یا نبود کندل کافی در ساعات پایانی روز) در دسته فعال‌نشده قرار گرفتند. "
                f"از میان معاملات فعال‌شده، {wins} معامله به تارگت‌های سوددهی رسیدند ({tp1} معامله لمس TP1، {tp2} معامله لمس TP2 و {tp3} معامله لمس کامل TP3)، "
                f"{losses} معامله با فعال شدن حد ضرر بسته شدند و {be} معامله نیز تا پایان دیتای کندل‌ها باز ماندند که با فرض سر به سر شدن در محاسبات لحاظ شدند. "
                f"بیشترین سودهای معاملاتی امروز{windows_str} به ثبت رسیدند. "
                f"وین‌ریت روزانه معادل {wr}٪ و برایند خالص با مدیریت ریسک ۱٪ در هر پوزیشن برابر با {net_str} شد که عملکردی {perf_summary} را نشان می‌دهد."
            )
        elif period_type == "هفتگی":
            analysis = (
                f"در این هفته ({period}) از مجموع {total} سیگنال معتبر ثبت‌شده برای نماد {symbol}، تنها {act} سیگنال در بازه ۱ ساعته مجاز فعال شدند "
                f"و {not_act} سیگنال به دلیل عدم رسیدن قیمت به Entry در مهلت ۶۰ دقیقه‌ای در دسته فعال‌نشده قرار گرفتند. "
                f"از میان معاملات فعال‌شده، {wins} معامله به تارگت‌های سوددهی رسیدند ({tp1} معامله لمس TP1، {tp2} معامله لمس TP2 و {tp3} معامله لمس کامل TP3)، "
                f"{losses} معامله با حد ضرر و {be} معامله به صورت سر به سر بسته شدند. "
                f"وین‌ریت هفتگی معادل {wr}٪ و برایند خالص هفتگی با مدیریت ریسک ۱٪ برابر با {net_str} شد که عملکردی {perf_summary} در طول هفته است."
            )
        else:  # ماهانه
            analysis = (
                f"در عملکرد ماهانه ({period}) برای نماد {symbol}، از مجموع {total} سیگنال ثبت‌شده، {act} معامله فعال و {not_act} سیگنال فعال نشدند. "
                f"از معاملات فعال، {wins} معامله سودده، {losses} معامله زیان‌ده و {be} معامله سر به سر ثبت شد. "
                f"وین‌ریت ماهانه {wr}٪ و برایند نهایی سود و زیان ماهانه معادل {net_str} به ثبت رسید."
            )
    else:
        symbols_str = ", ".join(s["symbol"] for s in data.get("symbols_summary", []))
        perf_summary = "مثبت و سودده" if data["net_r"] > 0 else "منفی"

        if period_type == "روزانه":
            analysis = (
                f"در گزارش تجمیعی روزانه کل نمادها ({symbols_str}) برای تاریخ {period}، از مجموع {total} سیگنال صادرشده، {act} معامله فعال گردید "
                f"و {not_act} سیگنال به دلیل عدم برخورد با Entry ظرف ۶۰ دقیقه منقضی شدند. "
                f"برآیند کل سبد معاملاتی روز جاری شامل {wins} معامله سودده ({tp1} تیپی ۱، {tp2} تیپی ۲ و {tp3} تیپی ۳)، "
                f"{losses} معامله زیان‌ده و {be} معامله سر به سر بود. "
                f"نرخ برد روزانه کل نمادها {wr}٪ و برایند نهایی سود و زیان تجمیعی امروز برابر با {net_str} به ثبت رسید که حاکی از برایند {perf_summary} سبد با مدیریت ریسک ۱٪ است."
            )
        elif period_type == "هفتگی":
            analysis = (
                f"در گزارش تجمیعی هفتگی کل نمادها ({symbols_str}) برای هفته {period}، در مجموع {total} سیگنال ثبت شد که {act} معامله فعال و {not_act} سیگنال منقضی شدند. "
                f"برآیند کلی سبد معاملاتی هفتگی شامل {wins} معامله سودده، {losses} معامله زیان‌ده و {be} معامله سر به سر بود. "
                f"نرخ برد هفتگی کل نمادها {wr}٪ و بازدهی خالص مجموع هفته برابر با {net_str} حاصل شد."
            )
        else:  # ماهانه
            analysis = (
                f"در گزارش تجمیعی ماهانه کل نمادها برای ماه {period}، از مجموع {total} سیگنال، {act} معامله فعال شد. "
                f"مجموع سودها {wins}، ضررها {losses} و سر به سر {be} معامله بود. "
                f"وین‌ریت ماهانه کل نمادها {wr}٪ و برایند تجمیعی ماهانه معادل {net_str} به ثبت رسید."
            )

    return f"""📊 گزارش جامع بک تست {period_type} {title_suffix}

تعداد کل سیگنال‌ها: {total}
سود: {wins}
تیپی 1: {tp1}
تیپی 2: {tp2}
تیپی 3: {tp3}
ضرر: {losses}
سر به سر: {be}
فعال نشده: {not_act}
وین ریت {period_type}: {wr}٪
برایند سود/زیان {period_type}: {net_str}

توضیحات و تحلیل عملکرد {period_type}: {analysis}"""



_cycle_status_lock = threading.Lock()
_last_cycle_started_at: Optional[datetime] = None
_last_cycle_finished_at: Optional[datetime] = None


def _mark_cycle_started() -> None:
    global _last_cycle_started_at
    with _cycle_status_lock:
        _last_cycle_started_at = now_tehran()


def _mark_cycle_finished() -> None:
    global _last_cycle_finished_at
    with _cycle_status_lock:
        _last_cycle_finished_at = now_tehran()


def get_cycle_status() -> Dict:
    with _cycle_status_lock:
        started = _last_cycle_started_at
        finished = _last_cycle_finished_at
    now = now_tehran()
    is_quiet = not is_market_analysis_allowed(now)
    if is_quiet:
        stale = False
        mode_str = "quiet_hours_night_pause"
    else:
        stale_threshold = max(25 * 60, CYCLE_INTERVAL_SECONDS * 2 + 300)
        if finished is not None:
            stale = (now - finished).total_seconds() > stale_threshold
        else:
            stale = (now - PROCESS_STARTED_AT).total_seconds() > stale_threshold
        mode_str = "sequential_continuous_loop"

    return {
        "process_started_at": PROCESS_STARTED_AT.isoformat(),
        "last_cycle_started_at": started.isoformat() if started else None,
        "last_cycle_finished_at": finished.isoformat() if finished else None,
        "mode": mode_str,
        "quiet_hours": is_quiet,
        "stale": stale,
    }


KNOWN_CHATS_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "known_chats.json"
)
_known_chats_lock = threading.Lock()


# ============================ Shenasaee Project-ha ============================
def discover_projects(base_dir: str) -> List[Dict]:
    projects: List[Dict] = []
    if not os.path.isdir(base_dir):
        logger.error(f"Poosheye symbol_projects peyda nashod: {base_dir}")
        return projects

    for entry in sorted(os.listdir(base_dir)):
        project_dir = os.path.join(base_dir, entry)
        if not os.path.isdir(project_dir):
            continue
        py_files = [f for f in os.listdir(project_dir) if f.endswith(".py")]
        if not py_files:
            continue
        script_name = py_files[0]
        output_file = f"{entry}-MarketData.json"
        projects.append({
            "name": entry,
            "dir": project_dir,
            "script": script_name,
            "output_file": output_file,
        })

    if not projects:
        logger.warning(f"Hich project-i dar {base_dir} peyda nashod.")
    else:
        names = ", ".join(p["name"] for p in projects)
        logger.info(f"{len(projects)} project shenasaee shod: {names}")

    return projects


PROJECTS: List[Dict] = discover_projects(PROJECTS_BASE_DIR)


# ============================ Modiriat Chat-haye Telegram ============================
def load_known_chats() -> Set[str]:
    """Khandan-e liste chat-ha va goroh-ha az file known_chats.json."""
    if os.path.exists(KNOWN_CHATS_FILE):
        try:
            with open(KNOWN_CHATS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return {str(x).strip() for x in data if str(x).strip()}
        except Exception as e:
            logger.error(f"Khata dar khandan-e {KNOWN_CHATS_FILE}: {e}")
    return set()


def save_known_chats(chats: Set[str]) -> None:
    """Zakhireye chat-ha ba hefze dadeh-haye dasti-e file."""
    try:
        current_disk_chats = set()
        if os.path.exists(KNOWN_CHATS_FILE):
            try:
                with open(KNOWN_CHATS_FILE, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, list):
                        current_disk_chats = {str(x).strip() for x in d if str(x).strip()}
            except Exception:
                pass
        combined = sorted(list(chats.union(current_disk_chats)))
        with open(KNOWN_CHATS_FILE, "w", encoding="utf-8") as f:
            json.dump(combined, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Khata dar zakhireye liste chat-ha: {e}")


known_chats: Set[str] = load_known_chats()


def get_known_chats() -> Set[str]:
    """Bargardandane liste kamel va be-rooze chat-ha va goroh-ha ba hamgam-sazi az file."""
    global known_chats
    with _known_chats_lock:
        file_chats = load_known_chats()
        known_chats.update(file_chats)
        return set(known_chats)


def add_known_chat(chat_id) -> None:
    chat_id = str(chat_id).strip()
    if not chat_id:
        return
    with _known_chats_lock:
        file_chats = load_known_chats()
        known_chats.update(file_chats)
        if chat_id not in known_chats:
            known_chats.add(chat_id)
            save_known_chats(known_chats)
            logger.info(f"Chat/Goroh-e jadid sabt shod va be liste girandegan ezafeh shod: {chat_id}")


# ============================ Vaziathaye PIN ============================
_waiting_for_pin: Set[str] = set()  # Chat-haye montazer-e voroode PIN
_waiting_for_pin_lock = threading.Lock()

_pending_admin_alerts: Dict[str, Dict] = {}  # alert_id -> etela'at
_pending_admin_alerts_lock = threading.Lock()


# ============================ Aabzar-haye Telegram (Inline, Delete, Callback) ============================
def send_telegram_inline_message(
    chat_id: str, text: str, callback_data: str, button_text: str
) -> Optional[int]:
    """Ersale payam ba dokmeye inline. Bargardandane message_id."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    reply_markup = json.dumps({
        "inline_keyboard": [[{"text": button_text, "callback_data": callback_data}]]
    })
    try:
        resp = requests.post(url, data={
            "chat_id": chat_id,
            "text": text,
            "reply_markup": reply_markup,
        }, timeout=30)
        resp.raise_for_status()
        result = resp.json()
        if result.get("ok"):
            return result["result"]["message_id"]
    except Exception as e:
        logger.error(f"Khata dar ersale inline message be {chat_id}: {e}")
    return None


def delete_telegram_message(chat_id: str, message_id: int) -> bool:
    """Hazfe yek payam az chat."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/deleteMessage"
    try:
        resp = requests.post(url, data={
            "chat_id": chat_id,
            "message_id": message_id,
        }, timeout=30)
        return resp.ok
    except Exception:
        return False


def answer_callback_query(callback_query_id: str, text: str = "") -> None:
    """Javab dadan be callback query (baraye inline button)."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/answerCallbackQuery"
    try:
        requests.post(url, data={
            "callback_query_id": callback_query_id,
            "text": text,
        }, timeout=30)
    except Exception:
        pass


def edit_message_remove_keyboard(chat_id: str, message_id: int, new_text: str) -> None:
    """Virayesh-e payam baraye hazfe inline keyboard."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/editMessageText"
    try:
        requests.post(url, data={
            "chat_id": chat_id,
            "message_id": message_id,
            "text": new_text,
        }, timeout=30)
    except Exception:
        pass


# ============================ Handler-haye PIN ============================
def handle_start_command(chat_id: str, user: dict) -> None:
    """Pardazeshe dastoor-e /start — tolid-e PIN-e ekhtesasi baraye karbar va ersal be admin group."""
    chat_id = str(chat_id)
    with _known_chats_lock:
        if chat_id in known_chats:
            send_telegram_message(
                "✅ شما قبلاً احراز هویت شده‌اید.\n\n"
                "📊 سیگنال‌های معاملاتی برای شما ارسال می‌شوند.",
                chat_id,
            )
            return

    # Tolid ya daryafte pine ekhtesasi baraye in karbar
    user_pin = get_or_create_user_pin(chat_id)

    user_id = user.get("id", chat_id)
    username = user.get("username", "")
    first_name = user.get("first_name", "کاربر")
    username_text = f"@{username}" if username else "ندارد"

    # Sabt dar log
    logger.info(
        f"🔑 [NEW USER PIN] Karbar: {first_name} | ID: {user_id} | Username: {username_text} | PIN: {user_pin}"
    )

    with _waiting_for_pin_lock:
        _waiting_for_pin.add(chat_id)

    # Matne etela'ieh baraye admin group
    alert_text = (
        f"🔑 درخواست ورود و پین جدید\n"
        f"{'━' * 22}\n"
        f"👤 نام کاربر: {first_name}\n"
        f"🆔 آیدی عددی: {user_id}\n"
        f"📛 آیدی اکانت: {username_text}\n"
        f"📌 پین اختصاصی کاربر: {user_pin}\n"
        f"🕒 زمان: {now_tehran().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        f"⚠️ این پین را جهت ورود در اختیار کاربر قرار دهید."
    )

    alert_id = chat_id

    # Agar ghablan payame fa'ali baraye in karbar boode, hazfesh konim
    with _pending_admin_alerts_lock:
        old_alert = _pending_admin_alerts.get(alert_id)
        if old_alert and old_alert.get("group_message_id"):
            delete_telegram_message(ADMIN_USER_ID, old_alert["group_message_id"])

    # Ersale payam be admin ba dokmeye shishe-ei (Inline Button)
    msg_id = send_telegram_inline_message(
        ADMIN_USER_ID,
        alert_text,
        f"reviewed_{alert_id}",
        "بررسی شد ✅",
    )

    if msg_id:
        with _pending_admin_alerts_lock:
            _pending_admin_alerts[alert_id] = {
                "text": alert_text,
                "group_message_id": msg_id,
                "last_sent_at": time.time(),
                "reviewed": False,
            }
        logger.info(f"[PIN] Etela'ieh-ye PIN baraye {chat_id} be admin ({ADMIN_USER_ID}) ersal shod (msg_id={msg_id}).")

    # Payam be khode karbar
    send_telegram_message(
        "🔐 سلام! به ربات سیگنال خوش آمدید.\n\n"
        "🔑 لطفاً پین ۵ رقمی اختصاصی خود را وارد کنید:\n"
        "▫️ در صورتی که هنوز پین را دریافت نکرده‌اید، با آیدی @M4TlN تماس بگیرید تا پین اختصاصی شما ارسال شود.",
        chat_id,
    )


def handle_pin_input(chat_id: str, user: dict, pin_text: str) -> None:
    """Baresie pine vared-shodeh tavasote karbar ba pine ekhtesasi-ash."""
    chat_id = str(chat_id)
    user_id = user.get("id", chat_id)
    username = user.get("username", "")
    first_name = user.get("first_name", "کاربر")
    username_text = f"@{username}" if username else "ندارد"

    with _user_pins_lock:
        expected_pin = user_pins.get(chat_id)

    pin_entered = pin_text.strip()
    pin_correct = bool(expected_pin and pin_entered == expected_pin)

    if pin_correct:
        with _waiting_for_pin_lock:
            _waiting_for_pin.discard(chat_id)

        add_known_chat(chat_id)

        # Motavaghef kardane ersal-e mojadad dar goroh
        with _pending_admin_alerts_lock:
            if chat_id in _pending_admin_alerts:
                _pending_admin_alerts[chat_id]["reviewed"] = True

        logger.info(
            f"✅ [PIN SUCCESS] Karbar {first_name} (ID: {user_id}, {username_text}) ba PIN sahih ({pin_entered}) tayeed shod."
        )

        send_telegram_message(
            "✅ پین صحیح است! شما با موفقیت احراز هویت شدید.\n\n"
            "📊 از این پس سیگنال‌های معاملاتی برای شما ارسال خواهند شد.\n"
            "🎉 به جمع ما خوش آمدید!",
            chat_id,
        )

        # Etela' be admin
        confirm_text = (
            f"✅ ورود موفق کاربر با پین\n"
            f"{'━' * 22}\n"
            f"👤 نام: {first_name}\n"
            f"🆔 آیدی عددی: {user_id}\n"
            f"📛 آیدی: {username_text}\n"
            f"🔑 پین تایید شده: {pin_entered}\n"
            f"🕒 زمان تایید: {now_tehran().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        send_telegram_message(confirm_text, ADMIN_USER_ID)

    else:
        logger.warning(
            f"❌ [PIN FAILED] Karbar {first_name} (ID: {user_id}, {username_text}) PIN eshtebah vared kard: '{pin_entered}' (PIN sahih: '{expected_pin}')"
        )

        send_telegram_message(
            "❌ پین وارد شده نادرست است!\n\n"
            "🚫 شما به این ربات دسترسی ندارید.\n"
            "📩 برای دریافت دسترسی با آیدی @M4TlN تماس بگیرید.",
            chat_id,
        )

        # Gozaresh-e talashe na-movafagh be admin
        fail_alert = (
            f"⚠️ تلاش ناموفق با پین نادرست\n"
            f"{'━' * 22}\n"
            f"👤 نام: {first_name}\n"
            f"🆔 آیدی عددی: {user_id}\n"
            f"📛 آیدی: {username_text}\n"
            f"❌ پین وارد شده: {pin_entered}\n"
            f"📌 پین اختصاصی: {expected_pin}\n"
            f"🕒 زمان: {now_tehran().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        send_telegram_message(fail_alert, ADMIN_USER_ID)


def handle_callback_query(callback_query: dict) -> None:
    """Pardazeshe click ruye dokmeye inline (barresi shod)."""
    callback_id = callback_query.get("id")
    data = callback_query.get("data", "")

    if data.startswith("reviewed_"):
        alert_id = data[len("reviewed_"):]

        with _pending_admin_alerts_lock:
            if alert_id in _pending_admin_alerts:
                _pending_admin_alerts[alert_id]["reviewed"] = True

        answer_callback_query(callback_id, "✅ بررسی شد!")

        # Virayesh-e payam baraye hazfe keyboard va ezafe kardane noshan-e barresi
        message = callback_query.get("message", {})
        msg_chat_id = str(message.get("chat", {}).get("id", ""))
        msg_id = message.get("message_id")
        original_text = message.get("text", "")
        if msg_chat_id and msg_id:
            new_text = original_text + f"\n\n✅ بررسی شد — {now_tehran().strftime('%H:%M:%S')}"
            edit_message_remove_keyboard(msg_chat_id, msg_id, new_text)

        logger.info(f"[PIN] Admin dokmeye 'barresi shod' ra baraye alert {alert_id} zad.")
    else:
        answer_callback_query(callback_id)


def is_waiting_for_pin(chat_id: str) -> bool:
    with _waiting_for_pin_lock:
        return chat_id in _waiting_for_pin


# ============================ Ersal-e mojadad-e Admin Alerts ============================
def admin_alert_resender() -> None:
    """Har 60 sanieh check mikonad; agar 5 daghighe gozashte, payam ra dobareh dar admin group ersal mikonad."""
    logger.info("[Admin Alert Resender] Thread shoru shod.")
    while True:
        time.sleep(60)
        try:
            now_ts = time.time()
            with _pending_admin_alerts_lock:
                alerts_to_resend = [
                    (aid, dict(alert))
                    for aid, alert in _pending_admin_alerts.items()
                    if not alert["reviewed"]
                    and (now_ts - alert["last_sent_at"]) >= ADMIN_ALERT_RESEND_INTERVAL
                ]

            for alert_id, alert_copy in alerts_to_resend:
                # Hazfe payame ghadimi
                delete_telegram_message(ADMIN_USER_ID, alert_copy["group_message_id"])

                # Ersale payame jadid
                new_msg_id = send_telegram_inline_message(
                    ADMIN_USER_ID,
                    alert_copy["text"],
                    f"reviewed_{alert_id}",
                    "بررسی شد ✅",
                )

                if new_msg_id:
                    with _pending_admin_alerts_lock:
                        if alert_id in _pending_admin_alerts:
                            _pending_admin_alerts[alert_id]["group_message_id"] = new_msg_id
                            _pending_admin_alerts[alert_id]["last_sent_at"] = time.time()
                    logger.info(f"[Admin Alert] Payame alert {alert_id} dobareh ersal shod.")

            # Pak kardane alert-haye barresi-shodeh
            with _pending_admin_alerts_lock:
                reviewed_ids = [
                    aid for aid, a in _pending_admin_alerts.items() if a["reviewed"]
                ]
                for aid in reviewed_ids:
                    del _pending_admin_alerts[aid]

        except Exception:
            logger.exception("[Admin Alert Resender] Khata dar resend loop.")


# ============================ Daryafte Update-haye Telegram ============================
def poll_telegram_updates() -> None:
    offset = None
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    while True:
        try:
            params = {"timeout": 30}
            if offset is not None:
                params["offset"] = offset
            resp = requests.get(url, params=params, timeout=40)
            resp.raise_for_status()
            data = resp.json()
            for update in data.get("result", []):
                offset = update["update_id"] + 1

                # --- Callback Query (dokmeye inline) ---
                callback_query = update.get("callback_query")
                if callback_query:
                    handle_callback_query(callback_query)
                    continue

                # --- Channel Post (auto-discovery) ---
                channel_post = update.get("channel_post")
                if channel_post and "chat" in channel_post:
                    add_known_chat(channel_post["chat"]["id"])
                    continue

                # --- Message ---
                message = update.get("message")
                if not message:
                    continue

                chat = message.get("chat", {})
                chat_id = str(chat.get("id", ""))
                chat_type = chat.get("type", "")
                if chat_type in ("group", "supergroup") or chat_id.startswith("-"):
                    add_known_chat(chat_id)

                user = message.get("from", {})
                text = (message.get("text") or "").strip()

                # Dastoor-e /start (faghat baraye chat-haye shakhsi)
                if text == "/start":
                    if chat_type == "private" or not chat_id.startswith("-"):
                        handle_start_command(chat_id, user)
                    else:
                        send_telegram_message("✅ ربات در این گروه فعال است و سیگنال‌ها و گزارش‌های بک تست ارسال خواهند شد.", chat_id)
                    continue

                # Dastoor-e /backtest (dasti)
                if text.startswith("/backtest"):
                    is_auth = (chat_id in get_known_chats()) or (chat_id == str(ADMIN_USER_ID)) or (str(user.get("id")) == str(ADMIN_USER_ID))
                    if not is_auth:
                        send_telegram_message("❌ شما دسترسی لازم برای اجرای بک تست را ندارید. لطفاً ابتدا احراز هویت کنید.", chat_id)
                        continue

                    parts = text.split()
                    subcmd = parts[1].lower() if len(parts) > 1 else "daily"

                    if subcmd in ("weekly", "haftegi", "هفتگی"):
                        target_wk = parts[2] if len(parts) > 2 else None
                        send_telegram_message("⏳ درخواست بک تست هفتگی دریافت شد؛ تجمیع گزارش‌های روزانه آغاز شد...", chat_id)
                        threading.Thread(target=run_weekly_backtest, args=(target_wk,), daemon=True).start()
                    elif subcmd in ("monthly", "mahane", "ماهانه"):
                        target_mo = parts[2] if len(parts) > 2 else None
                        send_telegram_message("⏳ درخواست بک تست ماهانه دریافت شد؛ تجمیع گزارش‌های هفتگی آغاز شد...", chat_id)
                        threading.Thread(target=run_monthly_backtest, args=(target_mo,), daemon=True).start()
                    elif subcmd in ("all", "hame", "همه"):
                        send_telegram_message("⏳ درخواست اجرای کامل بک تست (روزانه، سپس هفتگی و ماهانه) دریافت شد...", chat_id)
                        def _run_all_backtests():
                            try:
                                run_daily_backtest()
                            except Exception:
                                logger.exception("[Backtest] Khata dar ejraye dasti-e daily")
                            try:
                                run_weekly_backtest()
                            except Exception:
                                logger.exception("[Backtest] Khata dar ejraye dasti-e weekly")
                            try:
                                run_monthly_backtest()
                            except Exception:
                                logger.exception("[Backtest] Khata dar ejraye dasti-e monthly")
                        threading.Thread(target=_run_all_backtests, daemon=True).start()
                    else:
                        target_dt = subcmd if re.match(r"^\d{4}-\d{2}-\d{2}$", subcmd) else (parts[2] if len(parts) > 2 and re.match(r"^\d{4}-\d{2}-\d{2}$", parts[2]) else None)
                        send_telegram_message(f"⏳ درخواست بک تست روزانه ({target_dt or 'امروز'}) دریافت شد؛ پردازش آغاز گردید...", chat_id)
                        threading.Thread(target=run_daily_backtest, args=(target_dt,), daemon=True).start()
                    continue

                # Vorood-e PIN
                if is_waiting_for_pin(chat_id):
                    handle_pin_input(chat_id, user, text)
                    continue

        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 409:
                logger.error(
                    "❌ 409 Conflict ruye getUpdates: Yek nemooneye dige az hamin bot "
                    "(TELEGRAM_BOT_TOKEN) hamzaman dar hale ejrast. 20 sanieh sabr..."
                )
                time.sleep(20)
                continue
            elif e.response is not None and e.response.status_code == 429:
                try:
                    retry_after = e.response.json().get("parameters", {}).get("retry_after", 10)
                except Exception:
                    retry_after = 10
                logger.warning(f"[Telegram Polling] 429 Rate limit; sabr {retry_after} sanieh...")
                time.sleep(retry_after)
                continue
            logger.error(f"Khata dar daryafte update-haye Telegram: {e}")
            time.sleep(5)
        except Exception as e:
            logger.error(f"Khata dar daryafte update-haye Telegram: {e}")
            time.sleep(5)


# ============================ Ersale Payam be Telegram ============================
def send_telegram_message(text: str, chat_id: str) -> None:
    chat_id = str(chat_id).strip()
    if not chat_id:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    chunks = [text[i:i + TELEGRAM_MAX_CHARS] for i in range(0, len(text), TELEGRAM_MAX_CHARS)] or [""]
    for chunk in chunks:
        try:
            resp = requests.post(url, data={"chat_id": chat_id, "text": chunk}, timeout=30)
            if resp.status_code == 403:
                # Agar karbare shakhsi ast (chat_id mosbat) va bot ra block karde
                if not chat_id.startswith("-"):
                    with _known_chats_lock:
                        if chat_id in known_chats:
                            known_chats.discard(chat_id)
                            try:
                                with open(KNOWN_CHATS_FILE, "w", encoding="utf-8") as f:
                                    json.dump(sorted(list(known_chats)), f, ensure_ascii=False, indent=2)
                            except Exception:
                                pass
                            logger.info(f"[Telegram] Karbar {chat_id} bot ra block karde bood va az liste chat-ha hazf shod.")
                else:
                    logger.warning(
                        f"[Telegram] Bot dar goroh/channel {chat_id} dastresi-e ersale payam nadarad (HTTP 403). "
                        f"Lotfan bot ra be goroh ezafeh konid va dastresi-e Admin/Ersal bedeid."
                    )
                return
            elif resp.status_code == 400:
                logger.error(
                    f"[Telegram] Khata dar ersale payam be {chat_id} (HTTP 400). "
                    f"Etminan hasel konid ke aydi sahih ast va bot dar in goroh/channel add shode ast."
                )
                return
            elif resp.status_code == 429:
                try:
                    retry_after = resp.json().get("parameters", {}).get("retry_after", 5)
                except Exception:
                    retry_after = 5
                logger.warning(f"[Telegram] Rate limit (429); sabr be moddate {retry_after} sanieh...")
                time.sleep(retry_after)
                requests.post(url, data={"chat_id": chat_id, "text": chunk}, timeout=30)
                continue
            resp.raise_for_status()
        except Exception as e:
            logger.error(f"Khata dar ersale payam be chat {chat_id}: {e}")


def broadcast_telegram_message(text: str) -> None:
    chats = list(get_known_chats())
    if not chats:
        logger.warning("Hanooz hich chat ya goroohi dar known_chats.json vojood nadarad; payami ersal nashod.")
    else:
        logger.info(f"Shorooe ersale payam be {len(chats)} chat va goroh: {chats}...")
        for chat_id in chats:
            send_telegram_message(text, chat_id)
            time.sleep(0.05)


# ============================ Zakhireye Signal dar File ============================
def log_signal_to_file(symbol_name: str, signal_text: str, action: str, win_rate, default_symbol: str = "") -> None:
    """Append-e signal be file-e roozaneh baraye har symbol (hame signal-ha log mishand)."""
    try:
        today = now_tehran().strftime("%Y-%m-%d")
        symbol_dir = os.path.join(SIGNAL_LOGS_DIR, "daily", symbol_name)
        os.makedirs(symbol_dir, exist_ok=True)
        file_path = os.path.join(symbol_dir, f"{today}_signals.txt")

        timestamp = now_tehran().strftime("%Y-%m-%d %H:%M:%S")
        clean_text = format_signal_text(signal_text, default_symbol)
        with open(file_path, "a", encoding="utf-8") as f:
            f.write(f"✅ {symbol_name}\n")
            f.write(f"🕒 {timestamp}\n\n")
            f.write(clean_text)
            f.write(f"\n\n")
            f.write("=" * 50 + "\n\n")

        logger.info(f"[{symbol_name}] Signal dar file {today}_signals.txt zakhireh shod.")
    except Exception as e:
        logger.error(f"[{symbol_name}] Khata dar zakhireye signal dar file: {e}")


# ============================ Ejraye Project-haye Python ============================
def run_python_project(script_name: str, project_dir: str, output_path: str) -> Optional[str]:
    """Ejraye script dar poosheye khodash va baresie sakhte shodane file-e tazeh."""
    try:
        if os.path.exists(output_path):
            os.remove(output_path)
    except Exception as e:
        logger.error(f"Khata dar hazfe file-e ghadimi {output_path}: {e}")

    try:
        result = subprocess.run(
            [PYTHON_EXECUTABLE, script_name],
            cwd=project_dir,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT,
        )
        if result.returncode != 0:
            error_text = (result.stderr or result.stdout or "Bedoone payame khata").strip()
            logger.error(f"Script {script_name} ba khata motavaghef shod:\n{error_text}")
            return error_text

        if not os.path.exists(output_path):
            msg = f"Script ba movafaghiat ejra shod vali file {output_path} sakhte nashod."
            logger.error(f"{script_name}: {msg}")
            return msg

        return None
    except subprocess.TimeoutExpired:
        msg = f"Ejraye {script_name} bishtar az {SUBPROCESS_TIMEOUT} sanieh tool keshid (Timeout)."
        logger.error(msg)
        return msg
    except Exception as e:
        logger.error(f"Khata dar ejraye {script_name}: {e}")
        return str(e)


def read_market_data_json(path: str) -> Optional[Dict]:
    if not os.path.exists(path):
        logger.error(f"File-e khorooji peyda nashod: {path}")
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Khata dar parse kardan-e JSON az {path}: {e}")
        return None


# ============================ Tamas ba Hoosh-e Masnooee ============================
def ask_ai(prompt1: str, prompt2: str = "") -> Optional[str]:
    """Ersale 2 prompt be AI API (poshtibani az format-e /api/deepseek/pooya)."""
    if not AI_API_URL:
        logger.error("AI_API_URL khali ast; lotfan address-e API ra tanzim konid.")
        return None

    headers = {
        "Content-Type": "application/json",
    }
    if AI_API_KEY:
        headers["Authorization"] = f"Bearer {AI_API_KEY}"
    payload = {
        "prompt1": prompt1,
        "prompt2": prompt2,
    }

    try:
        response = requests.post(
            AI_API_URL,
            headers=headers,
            json=payload,
            timeout=AI_TIMEOUT,
        )
        if response.status_code != 200:
            err_detail = ""
            try:
                err_json = response.json()
                err_detail = err_json.get("error", {}).get("message", response.text)
                if not err_detail and "detail" in err_json:
                    err_detail = str(err_json["detail"])
            except Exception:
                err_detail = response.text
            logger.error(
                f"Khata dar pasokhe AI API (HTTP {response.status_code}): {err_detail}"
            )
            return None

        data = response.json()

        # 1) Age khorooji az format-e custom deepseek bashad: {"status": "success", "response": "..."}
        if isinstance(data, dict) and "response" in data and isinstance(data["response"], str):
            return data["response"].strip()

        # 2) Age khorooji az format-e OpenAI bashad (ya dakhele {"data": {"choices": ...}})
        root = data.get("data") if isinstance(data.get("data"), dict) and "choices" in data["data"] else data
        if isinstance(root, dict) and "choices" in root and len(root["choices"]) > 0:
            return root["choices"][0]["message"]["content"].strip()

        logger.error(f"Khorooji-e AI API format-e motabari nadarad: {data}")
        return None
    except requests.exceptions.Timeout:
        logger.warning(f"Zaman-e pasokh-gooyi AI API bishtar az {AI_TIMEOUT} sanieh shod (Timeout).")
        return None
    except Exception as e:
        logger.error(f"Khata dar tamas ba AI API ({AI_API_URL}): {e}")
        return None


# ============================ Filter-e Win Rate va Action ============================
_ACTION_PATTERN = re.compile(r"(?:\*\*|\*)?\s*ACTION\s*(?:\*\*|\*)?\s*[*:]*\s*\[?([A-Za-z_]+)\]?", re.IGNORECASE)
_WIN_RATE_PATTERN = re.compile(r"(?:\*\*|\*)?\s*WIN\s*RATE\s*(?:\*\*|\*)?\s*[*:]*\s*\[?([\d]+(?:\.[\d]+)?)\s*%?\]?", re.IGNORECASE)


def extract_action(ai_response: str) -> Optional[str]:
    if not ai_response:
        return None
    match = _ACTION_PATTERN.search(ai_response)
    if not match:
        return None
    act = match.group(1).upper()
    if "BUY" in act:
        return "BUY_LIMIT"
    elif "SELL" in act:
        return "SELL_LIMIT"
    elif "HOLD" in act:
        return "HOLD"
    return act


def format_signal_text(text: str, default_symbol: str = "") -> str:
    """
    Estekhraje daghigh va tamiz-e block-e signal va hazfe matn-e tahlil-e farsi.
    Dar soorati ke Symbol dar matn UNKNOWN ya ghalat bashad, ba default_symbol jaygozin mishavad.
    """
    if not text:
        return ""

    # 1) Peida kardane noghteye shorooe signal (Symbol ya ACTION ya ENTRY)
    match_start = re.search(r'(?i)[*_~`\s]*\b(?:Symbol|ACTION|ENTRY)\b[*_~`\s]*[:\-]', text)
    if match_start:
        signal_part = text[match_start.start():].strip()
    else:
        signal_part = text.strip()

    keyword_map = {
        'SYMBOL': 'Symbol',
        'ACTION': 'ACTION',
        'ENTRY': 'ENTRY',
        'SL': 'SL',
        'TP1': 'TP1',
        'TP2': 'TP2',
        'TP3': 'TP3',
        'RR': 'RR',
        'WIN RATE': 'WIN RATE',
        'HOLD REASON': 'HOLD REASON',
        'RETRY CONDITION': 'RETRY CONDITION',
    }

    lines = []
    has_symbol = False
    for raw_line in signal_part.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_kw = re.match(r'^[*_~`\s]*([A-Za-z0-9 ]+?)[*_~`\s]*[:\-]\s*(.*)$', line)
        if not m_kw:
            continue
        raw_key = m_kw.group(1).strip().upper()
        if raw_key not in keyword_map:
            continue
        canon_key = keyword_map[raw_key]
        val = m_kw.group(2).strip().strip('*_`')

        if canon_key == 'Symbol':
            has_symbol = True
            clean_val = val.strip('[] ')
            if default_symbol and (not clean_val or "UNKNOWN" in clean_val.upper() or "نام" in clean_val or "/" not in clean_val):
                lines.append(f"Symbol: {default_symbol}")
            elif not clean_val and default_symbol:
                lines.append(f"Symbol: {default_symbol}")
            else:
                lines.append(f"Symbol: {clean_val}")
        elif canon_key == 'WIN RATE':
            clean_val = val.strip('[] ')
            lines.append(f"WIN RATE: {clean_val}")
        else:
            clean_val = val.strip('[] ')
            lines.append(f"{canon_key}: {clean_val}")

    if not has_symbol and default_symbol:
        lines.insert(0, f"Symbol: {default_symbol}")

    return "\n".join(lines).strip()


def extract_win_rate(text: str) -> Optional[float]:
    if not text:
        return None
    match = _WIN_RATE_PATTERN.search(text)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def should_send_signal(ai_response: str) -> bool:
    action = extract_action(ai_response)
    if action in ("HOLD", None):
        return False
    win_rate = extract_win_rate(ai_response)
    if win_rate is None:
        return False
    return win_rate >= MIN_WIN_RATE


# ============================ Tanzimate Zamani-e Tahlil va Symbol-ha ============================
def is_market_analysis_allowed(now: Optional[datetime] = None) -> bool:
    """Baresie inke aya dar bazeye mojaz baraye tahlile chart hastim ya na.
    Beyne saat 12 shab (00:00) ta 7 sobh (07:00) hich charti barresi nemishavad.
    """
    if now is None:
        now = now_tehran()
    # 12 shab ta 7 sobh khamoosh
    if 0 <= now.hour < MARKET_ACTIVE_START_HOUR:
        return False
    return True


def is_symbol_active_now(symbol_name: str, now: Optional[datetime] = None) -> bool:
    """Baresie inke aya yek symbol dar in saat mojaz be tahlil va ersale signal ast ya kheyr.
    
    Qavanin:
    1. Dar bazeye 12 shab ta 7 sobh (00:00 ta 07:00), hameye chart-ha khamoosh hastand.
    2. Nemad-e XAUT/USDT serfan az saat 11 sobh ta 9 shab (11:00 ta 21:00) faal ast va dar baghie saat-ha khamoosh ast.
    3. Baghie symbol-ha dar tamame saat-haye faale rooz (07:00 ta 24:00) faal hastand.
    """
    if now is None:
        now = now_tehran()

    if not is_market_analysis_allowed(now):
        return False

    clean_sym = symbol_name.upper().replace("/", "").replace("USDT", "").strip()
    if clean_sym == "XAUT":
        # 11:00 sobh ta 21:00 (9 shab)
        return XAUT_ACTIVE_START_HOUR <= now.hour < XAUT_ACTIVE_END_HOUR

    return True


# ============================ Pardazeshe Yek Symbol / Project ============================
def process_single_project(project: Dict) -> None:
    name = project["name"]
    project_dir = project["dir"]

    now = now_tehran()
    if not is_symbol_active_now(name, now):
        logger.info(
            f"[{name}] Nemad {name} dar in saat ({now.strftime('%H:%M')}) khamoosh ast va tahlil nemishavad."
        )
        return

    logger.info(f"[{name}] Shorooe pardazesh va tahlil baraye {name}...")

    output_path = os.path.join(project_dir, project["output_file"])
    error_text = run_python_project(project["script"], project_dir, output_path)
    if error_text is not None:
        logger.error(f"[{name}] Ejraye script ba khata movajeh shod:\n{error_text[-500:]}")
        return

    market_data = read_market_data_json(output_path)
    if not market_data:
        logger.error(f"[{name}] File-e MarketData khali ya namotabar ast.")
        return

    symbol_name = market_data.get("symbol", name)
    symbol_raw = market_data.get("symbol_raw") or f"{name}/USDT"
    stage1_candles = market_data.get("stage1_candles", [])
    stage2_indicators = market_data.get("stage2_indicators", [])

    logger.info(
        f"[{name}] Dadeh-haye bazar khande shod: {len(stage1_candles)} candle, {len(stage2_indicators)} record indicator/confluence."
    )

    # ------------------------- Marhale 1: Tahlile Institutional RTM -------------------------
    # Sakhte prompte Marhale 1 daghighan ba indent=4
    stage1_prompt = PROMPT_STAGE_1.strip() + "\n\n" + json.dumps(stage1_candles, indent=4)
    
    # Zakhireye file <SYMBOL>-1.txt dar poosheye symbol
    file_1_path = os.path.join(project_dir, f"{name}-1.txt")
    try:
        with open(file_1_path, "w", encoding="utf-8") as f:
            f.write(stage1_prompt)
        logger.info(f"[{name}] File {name}-1.txt zakhire shod ({len(stage1_prompt)} character).")
    except Exception as e:
        logger.warning(f"[{name}] Khata dar zakhireye file {name}-1.txt: {e}")

    # ------------------- Marhale 2: Confluence & Daryafte Signal -------------------
    stage2_prompt_text = PROMPT_STAGE_2.replace("Symbol:نام نماد", f"Symbol: {symbol_raw}")
    stage2_prompt = (
        stage2_prompt_text.strip()
        + "\n\n### RSI & MACD INDICATORS JSON DATA (last 100 candles):\n"
        + json.dumps(stage2_indicators, indent=4, ensure_ascii=False)
    )

    # Zakhireye file <SYMBOL>-2.txt
    file_2_path = os.path.join(project_dir, f"{name}-2.txt")
    try:
        with open(file_2_path, "w", encoding="utf-8") as f:
            f.write(stage2_prompt)
        logger.info(f"[{name}] File {name}-2.txt zakhire shod ({len(stage2_prompt)} character).")
    except Exception as e:
        logger.warning(f"[{name}] Khata dar zakhireye file {name}-2.txt: {e}")

    logger.info(f"[{name}] Ersale yekbareh har do prompt be AI (Server Almane ma)...")
    stage2_response = ask_ai(stage1_prompt, stage2_prompt)
    if stage2_response is None:
        logger.error(f"[{name}] Khata dar daryafte pasokh az AI.")
        return

    # 1. Zakhireye movaghat dar yek file temp va hazfe forie an (adame zakhire-ye matne tahlil dar system)
    temp_analysis_file = os.path.join(project_dir, f"temp_{name}_analysis.tmp")
    try:
        with open(temp_analysis_file, "w", encoding="utf-8") as tf:
            tf.write(stage2_response)
    finally:
        if os.path.exists(temp_analysis_file):
            try:
                os.remove(temp_analysis_file)
            except Exception:
                pass

    # 2. Estekhraje khorooji-e tamiz bedoone matn-e farsi
    clean_signal = format_signal_text(stage2_response, default_symbol=symbol_raw)
    logger.info(f"[{name}] Pasokhe nahayi az AI daryaft shod:\n{clean_signal}")

    win_rate = extract_win_rate(stage2_response)
    action = extract_action(stage2_response)
    logger.info(f"[{name}] Baresie Signal: Action = {action}, Win Rate = {win_rate}%")

    if action != "HOLD":
        log_signal_to_file(name, clean_signal, action, win_rate, default_symbol=symbol_raw)
    else:
        logger.info(f"[{name}] Signal HOLD ast, dar file zakhire nemishavad.")

    if not should_send_signal(stage2_response):
        if action == "HOLD" or win_rate is None:
            logger.info(f"[{name}] ⏸️ Signal HOLD ya bedoone Win Rate ast - be Telegram ersal nemishavad.")
        else:
            logger.info(
                f"[{name}] ❌ Win Rate ({win_rate}%) kamtar az hade nesab ({MIN_WIN_RATE}%) ast - ersal nemishavad."
            )
        return

    # Baresie mojadad baraye jologiri az ersale signal dar saat-e khamooshi
    if not is_symbol_active_now(name, now_tehran()):
        logger.info(f"[{name}] Nemad {name} dar in lahze khamoosh ast; signal ersal nemishavad.")
        return

    timestamp = now_tehran().strftime("%Y-%m-%d %H:%M:%S")
    message = f"✅ {name}\n🕒 {timestamp}\n\n{clean_signal}"
    logger.info(f"[{name}] ✅ Signal motabar ba Win Rate {win_rate}% >= {MIN_WIN_RATE}% tayeed shod! Shorooe ersal be Telegram...")
    broadcast_telegram_message(message)
    logger.info(f"[{name}] Signal ba movafaghiat be Telegram ersal shod.")


# ============================ Ejraye Hamzaman-e Project-ha (Concurrent) ============================
def run_all_projects_concurrently() -> None:
    if not PROJECTS:
        logger.error("Hich project-i baraye ejra peyda nashod; poosheye symbol_projects ra baresi konid.")
        return

    now = now_tehran()
    active_projects = [p for p in PROJECTS if is_symbol_active_now(p["name"], now)]
    inactive_projects = [p["name"] for p in PROJECTS if not is_symbol_active_now(p["name"], now)]

    if inactive_projects:
        logger.info(
            f"[Schedule] Nemad-haye khamoosh dar in saat ({now.strftime('%H:%M')}): {', '.join(inactive_projects)}"
        )

    if not active_projects:
        logger.info(f"[Schedule] Hich nemadi dar in saat ({now.strftime('%H:%M')}) baraye tahlil faal nist.")
        return

    total = len(active_projects)
    active_names = ", ".join(p["name"] for p in active_projects)
    logger.info(f"Shorooe tahlile hamzaman (concurrent) {total} symbol-e faal: {active_names}...")
    
    # Estefade az ThreadPoolExecutor baraye ersale hamzaman be API
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        futures = {executor.submit(process_single_project, p): p for p in active_projects}
        for future in concurrent.futures.as_completed(futures):
            p = futures[future]
            name = p.get("name")
            try:
                future.result()
                logger.info(f"[{name}] Kar-e symbol-e {name} tamam shod.")
            except Exception:
                logger.exception(f"Khata-ye gheyre-montazereh dar hengame pardazeshe {name}.")

    logger.info("Tamame symbol-haye faale in charkhe pardazesh shodand.")


# ============================ Backtest: State Management ============================
def load_backtest_state() -> Dict:
    """Khandan-e vaziate akharin backtest-ha baraye jologiri az ejraye mokarrar."""
    if os.path.exists(BACKTEST_STATE_FILE):
        try:
            with open(BACKTEST_STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_backtest_state(state: Dict) -> None:
    """Zakhireye vaziate backtest."""
    try:
        with open(BACKTEST_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"[Backtest] Khata dar zakhireye state: {e}")


# ============================ Backtest: Daryafte Candle az Sarafi ============================
def fetch_candles_from_exchange(
    symbol_name: str,
    limit: int = None,
    timeframe: str = None,
    target_date: Optional[str] = None,
) -> Optional[str]:
    """Daryafte candle-haye OHLCV az sarafi ba estefade az ccxt."""
    import ccxt

    if limit is None:
        limit = CANDLE_LIMIT
    if timeframe is None:
        timeframe = CANDLE_TIMEFRAME

    candidate_exchanges = [EXCHANGE_NAME]
    for fb in ["lbank", "binance", "mexc"]:
        if fb not in candidate_exchanges:
            candidate_exchanges.append(fb)

    for ex_name in candidate_exchanges:
        try:
            exchange_class = getattr(ccxt, ex_name, None)
            if not exchange_class:
                continue
            exchange = exchange_class({"enableRateLimit": True, "timeout": 15000})
            exchange.has['fetchCurrencies'] = False
            ccxt_symbol = f"{symbol_name}/USDT"

            # Mohasebe zamane shoru (since) baraye daryafte candle-haye kafi
            tf_seconds = 60  # pishfarz baraye 1m
            try:
                tf_seconds = exchange.parse_timeframe(timeframe)
            except Exception:
                pass

            if target_date:
                try:
                    target_end = datetime.strptime(target_date + " 23:59:59", "%Y-%m-%d %H:%M:%S").replace(tzinfo=TEHRAN_TZ)
                    since_dt = target_end - timedelta(seconds=limit * tf_seconds + 3600)
                except Exception:
                    since_dt = now_tehran() - timedelta(seconds=limit * tf_seconds + 3600)
            else:
                since_dt = now_tehran() - timedelta(seconds=limit * tf_seconds + 3600)

            since_ms = int(since_dt.timestamp() * 1000)

            all_candles = []
            while len(all_candles) < limit:
                batch_limit = min(limit - len(all_candles), 1000)
                ohlcv = exchange.fetch_ohlcv(
                    ccxt_symbol, timeframe, since=since_ms, limit=batch_limit
                )
                if not ohlcv:
                    break
                all_candles.extend(ohlcv)
                if len(ohlcv) < batch_limit:
                    break
                since_ms = ohlcv[-1][0] + 1
                time.sleep(exchange.rateLimit / 1000)

            if len(all_candles) < 50:
                # Agar ba since dadeye kafi nayamad, talash bedoone since
                all_candles = exchange.fetch_ohlcv(
                    ccxt_symbol, timeframe, limit=min(limit, 1000)
                ) or []

            if not all_candles:
                continue

            # Trimming be tedade daghigh
            if len(all_candles) > limit:
                all_candles = all_candles[-limit:]

            lines = ["timestamp,open,high,low,close,volume"]
            for c in all_candles:
                ts = datetime.fromtimestamp(c[0] / 1000, TEHRAN_TZ).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                lines.append(f"{ts},{c[1]},{c[2]},{c[3]},{c[4]},{c[5]}")

            logger.info(
                f"[Candle] {len(all_candles)} candle baraye {symbol_name} az sarafi {ex_name} daryaft shod."
            )
            return "\n".join(lines)
        except Exception as e:
            logger.warning(f"[Candle] Khata dar daryafte candle baraye {symbol_name} az {ex_name}: {e}")
            continue

    logger.error(f"[Candle] Hich sarafi-i movafagh be daryafte candle baraye {symbol_name} nashod.")
    return None


# ============================ Backtest: Aabzar-haye File ============================
def save_text_to_file(directory: str, filename: str, content: str) -> str:
    """Zakhireye matn dar file; poosheh-ha be soorate khodkar sakhte mishand."""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def aggregate_daily_files(
    symbol_name: str, date_list: List[str], file_suffix: str
) -> str:
    """Tajmie chand file-e roozaneh be yek matn."""
    aggregated = []
    for date_str in date_list:
        file_path = os.path.join(
            SIGNAL_LOGS_DIR, "daily", symbol_name, f"{date_str}_{file_suffix}.txt"
        )
        if os.path.exists(file_path):
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            if content.strip():
                aggregated.append(f"--- {date_str} ---\n{content}")
    return "\n\n".join(aggregated)


# ============================ Backtest: Roozaneh ============================
def run_daily_backtest(target_date: Optional[str] = None) -> None:
    """Ejraye backtest-e roozaneh ba Python va tahlile AI — baraye hame symbol-ha + tajmie kol."""
    now = now_tehran()
    if not target_date:
        if now.hour == BACKTEST_DAILY_HOUR:
            target_date = (now - timedelta(hours=1)).strftime("%Y-%m-%d")
        else:
            target_date = now.strftime("%Y-%m-%d")

    logger.info(f"[Backtest] Shorooe backtest-e roozaneh baraye {target_date}...")

    daily_results_list = []

    for project in PROJECTS:
        symbol = project["name"]
        symbol_dir = os.path.join(SIGNAL_LOGS_DIR, "daily", symbol)
        signals_file = os.path.join(symbol_dir, f"{target_date}_signals.txt")

        if not os.path.exists(signals_file):
            logger.info(
                f"[Backtest] Hich signal-i baraye {symbol} dar {target_date} vojood nadarad, rad mishavad."
            )
            continue

        with open(signals_file, "r", encoding="utf-8") as f:
            signals_text = f.read()

        if not signals_text.strip():
            logger.info(
                f"[Backtest] File-e signal baraye {symbol} dar {target_date} khali ast."
            )
            continue

        # 1. Daryafte candle-ha (dar soorate vojood az file-e ghabli estefadeh mikonim)
        candles_file = os.path.join(symbol_dir, f"{target_date}_candles.txt")
        candles_text = None
        if os.path.exists(candles_file):
            try:
                with open(candles_file, "r", encoding="utf-8") as cf:
                    c_data = cf.read()
                if c_data.strip():
                    candles_text = c_data
                    logger.info(f"[Backtest] Candle-haye {symbol} az file-e mahalli khande shod.")
            except Exception:
                candles_text = None

        if not candles_text or not candles_text.strip():
            logger.info(
                f"[Backtest] Daryafte {CANDLE_LIMIT} candle-e M1 baraye {symbol} ({target_date})..."
            )
            candles_text = fetch_candles_from_exchange(symbol, target_date=target_date)
            if candles_text is None:
                logger.error(f"[Backtest] Daryafte candle baraye {symbol} na-movafagh bood.")
                continue
            save_text_to_file(symbol_dir, f"{target_date}_candles.txt", candles_text)
            logger.info(f"[Backtest] Candle-ha baraye {symbol} zakhireh shod.")

        # 3. Mohasebeye backtest va tayine nataje kamelan ba Python
        logger.info(f"[Backtest] Mohasebeye backtest {symbol} ba motore Python...")
        bt_result = run_symbol_backtest(signals_text, candles_text, symbol, target_date)
        daily_results_list.append(bt_result)

        # 4. Zakhireye khorooji-e JSON-e Python
        save_text_to_file(
            symbol_dir,
            f"{target_date}_backtest.json",
            json.dumps(bt_result, ensure_ascii=False, indent=2),
        )

        # 5. Ersale nataje be AI serfan baraye tahlil va gozaresh-nevisi
        logger.info(f"[Backtest] Ersale nataje be AI baraye tahlile farsi ({symbol})...")
        prompt1, prompt2 = build_ai_analysis_prompt(
            bt_result, period_type="روزانه", is_aggregated=False
        )
        ai_report = ask_ai(prompt1, prompt2)
        if not ai_report or not ai_report.strip():
            logger.warning(f"[Backtest] AI pasokh nadad; sakhte gozareshe fallback baraye {symbol}...")
            ai_report = generate_fallback_report(
                bt_result, period_type="روزانه", is_aggregated=False
            )

        # 6. Zakhireye gozaresh-e matni va ersal be Telegram
        save_text_to_file(symbol_dir, f"{target_date}_backtest.txt", ai_report)
        logger.info(f"[Backtest] Gozaresh-e roozaneh-ye {symbol} zakhireh va ersal shod.")
        broadcast_telegram_message(ai_report)

        time.sleep(DELAY_BETWEEN_SYMBOLS)

    # 7. Tajmie roozaneh-ye kolle symbol-ha
    if daily_results_list:
        logger.info(f"[Backtest] Tajmie nataje roozaneh-ye kolle {len(daily_results_list)} symbol...")
        agg_result = aggregate_symbol_results(daily_results_list, target_date)
        agg_dir = os.path.join(SIGNAL_LOGS_DIR, "daily", "ALL_SYMBOLS")
        save_text_to_file(
            agg_dir,
            f"{target_date}_all_symbols_backtest.json",
            json.dumps(agg_result, ensure_ascii=False, indent=2),
        )

        p1, p2 = build_ai_analysis_prompt(
            agg_result, period_type="روزانه", is_aggregated=True
        )
        agg_report = ask_ai(p1, p2)
        if not agg_report or not agg_report.strip():
            agg_report = generate_fallback_report(
                agg_result, period_type="روزانه", is_aggregated=True
            )

        save_text_to_file(agg_dir, f"{target_date}_all_symbols_backtest.txt", agg_report)
        broadcast_telegram_message(agg_report)
        logger.info("[Backtest] Gozaresh-e tajmie roozaneh-ye kolle symbol-ha ersal shod.")

    logger.info("[Backtest] Backtest-e roozaneh tamam shod.")


# ============================ Backtest: Haftegi ============================
def run_weekly_backtest(target_week: Optional[str] = None) -> None:
    """Ejra dar Shanbe saat 00:00 Tehran — tajmie nataje roozaneh-ye hafte ba Python va tahlile AI.
    Be jaye barresi dar chart, daghighan az gozaresh-haye roozaneh ({date_str}_backtest.json) estefade mikonad.
    """
    now = now_tehran()
    ref_dt = now - timedelta(hours=1) if now.hour == BACKTEST_DAILY_HOUR else now
    week_key = target_week or ref_dt.strftime("%Y-W%W")

    if target_week:
        try:
            d0 = datetime.strptime(f"{target_week}-1", "%Y-W%W-%w")
            date_list = [
                (d0 - timedelta(days=2) + timedelta(days=i)).strftime("%Y-%m-%d")
                for i in range(7)
            ]
        except Exception:
            date_list = [
                (ref_dt - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(0, 7)
            ]
            date_list.reverse()
    else:
        # 7 rooz-e akhir-e hafte (az Shanbe ta Jomeh)
        date_list = [
            (ref_dt - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(0, 7)
        ]
        date_list.reverse()  # az ghadimi be jadid

    logger.info(f"[Backtest] Shorooe backtest-e haftegi {week_key} bar asas-e gozaresh-haye roozaneh...")

    weekly_symbols_results = []

    for project in PROJECTS:
        symbol = project["name"]
        symbol_dir = os.path.join(SIGNAL_LOGS_DIR, "daily", symbol)
        daily_results_for_symbol = []

        for date_str in date_list:
            json_file = os.path.join(symbol_dir, f"{date_str}_backtest.json")
            if os.path.exists(json_file):
                try:
                    with open(json_file, "r", encoding="utf-8") as jf:
                        daily_results_for_symbol.append(json.load(jf))
                except Exception:
                    pass
            else:
                # Agar json roozaneh hanooz sakhte nashodeh bood vali signal va candle zakhireh shodeh bood
                sig_file = os.path.join(symbol_dir, f"{date_str}_signals.txt")
                can_file = os.path.join(symbol_dir, f"{date_str}_candles.txt")
                if os.path.exists(sig_file) and os.path.exists(can_file):
                    try:
                        with open(sig_file, "r", encoding="utf-8") as sf, open(can_file, "r", encoding="utf-8") as cf:
                            s_txt = sf.read()
                            c_txt = cf.read()
                        day_res = run_symbol_backtest(s_txt, c_txt, symbol, date_str)
                        daily_results_for_symbol.append(day_res)
                        save_text_to_file(
                            symbol_dir,
                            f"{date_str}_backtest.json",
                            json.dumps(day_res, ensure_ascii=False, indent=2),
                        )
                    except Exception as e:
                        logger.warning(f"Khata dar mohasebeye backtest baraye {symbol} ({date_str}): {e}")

        if not daily_results_for_symbol:
            logger.info(
                f"[Backtest] Hich natijeh-ye backtest-e roozaneh baraye {symbol} dar hafte-ye {week_key} vojood nadarad."
            )
            continue

        # Tajmie haftegi baraye in symbol az gozaresh-haye roozaneh
        weekly_symbol_res = aggregate_symbol_results(daily_results_for_symbol, week_key)
        weekly_symbol_res["symbol"] = symbol
        weekly_symbols_results.append(weekly_symbol_res)

        weekly_dir = os.path.join(SIGNAL_LOGS_DIR, "weekly", symbol)
        save_text_to_file(
            weekly_dir,
            f"{week_key}_backtest.json",
            json.dumps(weekly_symbol_res, ensure_ascii=False, indent=2),
        )

        # Tahlil va gozaresh-nevisi ba AI (baa dastoorate daghighe farsi baraye haftegi)
        p1, p2 = build_ai_analysis_prompt(
            weekly_symbol_res, period_type="هفتگی", is_aggregated=False
        )
        result = ask_ai(p1, p2)
        if not result or not result.strip():
            result = generate_fallback_report(
                weekly_symbol_res, period_type="هفتگی", is_aggregated=False
            )

        save_text_to_file(weekly_dir, f"{week_key}_backtest.txt", result)
        broadcast_telegram_message(result)
        logger.info(f"[Backtest] Natijeh-ye backtest-e haftegi baraye {symbol} zakhireh va ersal shod.")
        time.sleep(DELAY_BETWEEN_SYMBOLS)

    # Tajmie haftegi-e kolle symbol-ha
    if weekly_symbols_results:
        weekly_agg = aggregate_symbol_results(weekly_symbols_results, week_key)
        agg_dir = os.path.join(SIGNAL_LOGS_DIR, "weekly", "ALL_SYMBOLS")
        save_text_to_file(
            agg_dir,
            f"{week_key}_all_symbols_backtest.json",
            json.dumps(weekly_agg, ensure_ascii=False, indent=2),
        )
        p1, p2 = build_ai_analysis_prompt(
            weekly_agg, period_type="هفتگی", is_aggregated=True
        )
        agg_report = ask_ai(p1, p2)
        if not agg_report or not agg_report.strip():
            agg_report = generate_fallback_report(
                weekly_agg, period_type="هفتگی", is_aggregated=True
            )

        save_text_to_file(agg_dir, f"{week_key}_all_symbols_backtest.txt", agg_report)
        broadcast_telegram_message(agg_report)
        logger.info(f"[Backtest] Gozaresh-e tajmie haftegi-e kolle symbol-ha ({week_key}) ersal shod.")

    logger.info("[Backtest] Backtest-e haftegi tamam shod.")


# ============================ Backtest: Mahaneh ============================
def run_monthly_backtest(target_month: Optional[str] = None) -> None:
    """Ejra dar avvalin rooz-e har mah saat 00:00 — tajmie az gozaresh-haye haftegi va tahlil ba AI.
    Baraye gozareshe mahaneh, daghighan az gozaresh-haye haftegi ({week_key}_backtest.json) estefade mishavad.
    """
    import calendar
    now = now_tehran()
    if not target_month:
        ref_dt = now - timedelta(hours=1) if now.hour == BACKTEST_DAILY_HOUR else now
        first_of_this_month = ref_dt.replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        last_of_prev_month = first_of_this_month - timedelta(days=1)
        prev_month_key = last_of_prev_month.strftime("%Y-%m")
    else:
        prev_month_key = target_month

    # Mohasebeye hafte-haye in mah
    year, month = map(int, prev_month_key.split("-"))
    _, last_day = calendar.monthrange(year, month)
    start_date = datetime(year, month, 1, tzinfo=TEHRAN_TZ)
    end_date = datetime(year, month, last_day, tzinfo=TEHRAN_TZ)

    month_weeks = []
    month_days = []
    d = start_date
    while d <= end_date:
        wk = d.strftime("%Y-W%W")
        if wk not in month_weeks:
            month_weeks.append(wk)
        month_days.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)

    logger.info(f"[Backtest] Shorooe backtest-e mahaneh {prev_month_key} bar asas-e gozaresh-haye haftegi ({len(month_weeks)} hafte)...")

    monthly_symbols_results = []

    for project in PROJECTS:
        symbol = project["name"]
        weekly_dir = os.path.join(SIGNAL_LOGS_DIR, "weekly", symbol)
        daily_dir = os.path.join(SIGNAL_LOGS_DIR, "daily", symbol)
        weekly_results_for_symbol = []

        # 1. Baresie hafte-ha: agar file-e haftegi mojood ast estefadeh mikonim,
        # dar gheyr in soorat rooz-haye an hafte dar in mah ra az gozaresh-haye roozaneh tajmie mikonim
        for wk in month_weeks:
            wk_json = os.path.join(weekly_dir, f"{wk}_backtest.json")
            if os.path.exists(wk_json):
                try:
                    with open(wk_json, "r", encoding="utf-8") as jf:
                        weekly_results_for_symbol.append(json.load(jf))
                        continue
                except Exception:
                    pass

            # Fallback baraye hafte-ye natamam ya naboodane gozaresh-e haftegi:
            wk_daily_list = []
            for date_str in month_days:
                d_dt = datetime.strptime(date_str, "%Y-%m-%d")
                if d_dt.strftime("%Y-W%W") == wk:
                    d_json = os.path.join(daily_dir, f"{date_str}_backtest.json")
                    if os.path.exists(d_json):
                        try:
                            with open(d_json, "r", encoding="utf-8") as jf:
                                wk_daily_list.append(json.load(jf))
                        except Exception:
                            pass
            if wk_daily_list:
                partial_res = aggregate_symbol_results(wk_daily_list, f"{wk}-partial")
                weekly_results_for_symbol.append(partial_res)

        if not weekly_results_for_symbol:
            logger.info(f"[Backtest] Hich dade-i baraye backtest-e mahaneh {symbol} ({prev_month_key}) vojood nadarad.")
            continue

        # Tajmie mahaneh baraye in symbol az gozaresh-haye haftegi
        monthly_symbol_res = aggregate_symbol_results(weekly_results_for_symbol, prev_month_key)
        monthly_symbol_res["symbol"] = symbol
        monthly_symbols_results.append(monthly_symbol_res)

        monthly_dir = os.path.join(SIGNAL_LOGS_DIR, "monthly", symbol)
        save_text_to_file(
            monthly_dir,
            f"{prev_month_key}_backtest.json",
            json.dumps(monthly_symbol_res, ensure_ascii=False, indent=2),
        )

        p1, p2 = build_ai_analysis_prompt(
            monthly_symbol_res, period_type="ماهانه", is_aggregated=False
        )
        result = ask_ai(p1, p2)
        if not result or not result.strip():
            result = generate_fallback_report(
                monthly_symbol_res, period_type="ماهانه", is_aggregated=False
            )

        save_text_to_file(monthly_dir, f"{prev_month_key}_backtest.txt", result)
        broadcast_telegram_message(result)
        logger.info(f"[Backtest] Natijeh-ye backtest-e mahaneh baraye {symbol} zakhireh va ersal shod.")
        time.sleep(DELAY_BETWEEN_SYMBOLS)

    # Tajmie mahaneh-ye kolle symbol-ha
    if monthly_symbols_results:
        monthly_agg = aggregate_symbol_results(monthly_symbols_results, prev_month_key)
        agg_dir = os.path.join(SIGNAL_LOGS_DIR, "monthly", "ALL_SYMBOLS")
        save_text_to_file(
            agg_dir,
            f"{prev_month_key}_all_symbols_backtest.json",
            json.dumps(monthly_agg, ensure_ascii=False, indent=2),
        )
        p1, p2 = build_ai_analysis_prompt(
            monthly_agg, period_type="ماهانه", is_aggregated=True
        )
        agg_report = ask_ai(p1, p2)
        if not agg_report or not agg_report.strip():
            agg_report = generate_fallback_report(
                monthly_agg, period_type="ماهانه", is_aggregated=True
            )

        save_text_to_file(agg_dir, f"{prev_month_key}_all_symbols_backtest.txt", agg_report)
        broadcast_telegram_message(agg_report)
        logger.info(f"[Backtest] Gozaresh-e tajmie mahaneh-ye kolle symbol-ha ({prev_month_key}) ersal shod.")

    logger.info("[Backtest] Backtest-e mahaneh tamam shod.")


# ============================ Backtest: Scheduler Thread ============================
def backtest_scheduler() -> None:
    """Thread-e zamanbandi: har 60 sanieh check mikonad ke aya vaghte backtest resideh ya na."""
    logger.info(
        f"[Backtest Scheduler] Thread-e zamanbandi shoru shod (Daily Hour: {BACKTEST_DAILY_HOUR}:00 Tehran, Weekly Day: {BACKTEST_WEEKLY_DAY})."
    )
    state = load_backtest_state()

    while True:
        try:
            now = now_tehran()

            # --- Har shab saat BACKTEST_DAILY_HOUR (12 shab / 00:00) Tehran ---
            if now.hour == BACKTEST_DAILY_HOUR and now.minute < 15:
                target_dt_str = (now - timedelta(hours=1)).strftime("%Y-%m-%d")
                if state.get("last_daily") != target_dt_str:
                    logger.info(
                        f"[Backtest Scheduler] 1. Trigger-e backtest-e roozaneh baraye {target_dt_str}..."
                    )
                    state["last_daily"] = target_dt_str
                    save_backtest_state(state)

                    # 1. Ejraye hatmi-e backtest-e roozaneh (nemad-ha + tajmie kolle rooz)
                    try:
                        run_daily_backtest(target_dt_str)
                    except Exception:
                        logger.exception(
                            "[Backtest] Khata dar backtest-e roozaneh"
                        )

                    # 2. Hatman bad az ersale gozaresh-haye roozaneh:
                    # Agar akhar-e hafte bood (Shanbe saat 00:00 / BACKTEST_WEEKLY_DAY):
                    # Gozareshe haftegi-e nemad-ha va gozareshe koli-e hafte ersal mishavad.
                    if now.weekday() == BACKTEST_WEEKLY_DAY:
                        week_key = (now - timedelta(hours=1)).strftime("%Y-W%W")
                        if state.get("last_weekly") != week_key:
                            logger.info(
                                f"[Backtest Scheduler] 2. Trigger-e backtest-e haftegi {week_key} (hatman bad az roozaneh)..."
                            )
                            state["last_weekly"] = week_key
                            save_backtest_state(state)
                            try:
                                run_weekly_backtest(week_key)
                            except Exception:
                                logger.exception(
                                    "[Backtest] Khata dar backtest-e haftegi"
                                )

                    # 3. Agar rooz-e avval-e mah bood (now.day == 1):
                    # Gozareshe mahaneh (nemad-ha + koli) ersal mishavad.
                    if now.day == 1:
                        prev_month_key = (now - timedelta(days=1)).strftime("%Y-%m")
                        if state.get("last_monthly") != prev_month_key:
                            logger.info(
                                f"[Backtest Scheduler] 3. Trigger-e backtest-e mahaneh {prev_month_key} (hatman bad az roozaneh)..."
                            )
                            state["last_monthly"] = prev_month_key
                            save_backtest_state(state)
                            try:
                                run_monthly_backtest(prev_month_key)
                            except Exception:
                                logger.exception(
                                    "[Backtest] Khata dar backtest-e mahaneh"
                                )

        except Exception:
            logger.exception(
                "[Backtest Scheduler] Khata-ye gheyre-montazereh dar scheduler"
            )

        time.sleep(60)


# ============================ Halgheye Asli (Main Loop - Continuous Cyclic) ============================
def main_loop() -> None:
    cycle_count = 0
    while True:
        now = now_tehran()

        # 1. Baresie bazeye zamani-e mojaz (khamooshi az 12 shab ta 7 sobh)
        if not is_market_analysis_allowed(now):
            logger.info(
                f"[Main Loop] Saat-e konuni ({now.strftime('%H:%M:%S')} Tehran) dar bazeye khamooshi (12 shab ta 7 sobh) ast. "
                "Hich charti barresi nemishavad. Baresie mojadad dar 60 sanieh ayandeh..."
            )
            time.sleep(60)
            continue

        cycle_count += 1
        cycle_start = time.monotonic()
        _mark_cycle_started()
        try:
            logger.info(
                f"=== Shorooe Charkheye #{cycle_count} dar saat {now.strftime('%H:%M:%S')} (Tahlile hamzaman-e symbol-haye faal) ==="
            )
            run_all_projects_concurrently()
            logger.info(f"=== Charkheye #{cycle_count} be payan resid. ===")
        except Exception:
            logger.exception("Khata-ye gheyre-montazereh dar main_loop.")
        finally:
            _mark_cycle_finished()

        elapsed = time.monotonic() - cycle_start
        # Mohasebeye sabr ta shorooe charkheye baadi (daghighan har 10 daghigheh yekbar)
        remaining_sleep = CYCLE_INTERVAL_SECONDS - elapsed
        sleep_time = max(5.0, remaining_sleep)
        logger.info(
            f"Charkheye #{cycle_count} dar {elapsed:.1f} sanieh tamam shod. "
            f"Sabr be moddate {sleep_time:.1f} sanieh ta shorooe charkheye baadi (faseleye {CYCLE_INTERVAL_SECONDS // 60} daghighe)..."
        )
        time.sleep(sleep_time)



# ============================ Barresi-haye Avvaliye (Startup Checks) ============================
def run_startup_checks() -> None:
    logger.info("=== Barresi-haye avvaliye dar zamane startup ===")

    # 1) Barresi package-haye lazeme
    check = subprocess.run(
        [PYTHON_EXECUTABLE, "-c", "import ccxt, pandas, requests"],
        capture_output=True,
        text=True,
    )
    if check.returncode != 0:
        logger.error(
            "❌ Yeki az package-haye ccxt, pandas, requests nasb nist:\n"
            f"{(check.stderr or check.stdout).strip()[-500:]}"
        )
    else:
        logger.info("✅ Package-haye ccxt, pandas, requests ba movafaghiat import shodand.")

    # 2) Barresi token-e Telegram
    if os.environ.get("TELEGRAM_BOT_TOKEN") is None:
        logger.warning("⚠️ TELEGRAM_BOT_TOKEN dar env set nashode va az meghdare pishfarz estefadeh mishavad.")
    try:
        resp = requests.get(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getMe", timeout=15
        )
        data = resp.json()
        if resp.status_code == 200 and data.get("ok"):
            bot_username = data["result"].get("username")
            logger.info(f"✅ Token-e Telegram motabar ast — Bot: @{bot_username}")
        else:
            logger.error(f"❌ Token-e Telegram rad shod (HTTP {resp.status_code}): {data}")
    except Exception as e:
        logger.error(f"❌ Khata dar vasl shodan be Telegram API: {e}")

    # 2.5) Hazfe Webhook-e ghadimi dar soorate vojood
    try:
        info_resp = requests.get(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getWebhookInfo", timeout=15
        )
        info = info_resp.json()
        webhook_url = (info.get("result") or {}).get("url") if info.get("ok") else None
        if webhook_url:
            logger.warning(f"⚠️ Webhook ruye in bot fa'al ast ('{webhook_url}'); dar hale hazf...")
            del_resp = requests.get(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/deleteWebhook",
                params={"drop_pending_updates": "false"},
                timeout=15,
            )
            if del_resp.ok and del_resp.json().get("ok"):
                logger.info("✅ Webhook ba movafaghiat hazf shod.")
            else:
                logger.error(f"❌ Hazfe Webhook ba khata movajeh shod: {del_resp.text}")
        else:
            logger.info("✅ Hich Webhook-e fa'ali vojood nadarad.")
    except Exception as e:
        logger.error(f"❌ Khata dar baresie vaziate Webhook: {e}")

    # 3) Barresi AI API Key
    if AI_API_KEY == "456789":
        logger.info(f"ℹ️ AI_API_KEY az meghdare pishfarz estefadeh mikonad (Model: {AI_MODEL}).")
    else:
        logger.info(f"✅ AI_API_KEY az environment variable daryaft shod (Model: {AI_MODEL}).")

    logger.info("=== Payane barresi-haye avvaliye; shorooe barnameye asli ===")

    # 4) Ersale payame amade-bashi be admin va goroh-ha
    startup_message = (
        f"🤖 ربات تحلیل و سیگنال با موفقیت راه‌اندازی شد\n"
        f"{'━' * 25}\n"
        f"🕒 زمان شروع: {now_tehran().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"📊 سیستم تحلیل خودکار و ارسال سیگنال فعال است."
    )
    target_chats = set()
    if ADMIN_GROUP_ID:
        target_chats.add(str(ADMIN_GROUP_ID))
    for c_id in get_known_chats():
        if c_id.startswith("-"):
            target_chats.add(c_id)

    for c_id in target_chats:
        try:
            send_telegram_message(startup_message, c_id)
            time.sleep(0.05)
        except Exception as e:
            logger.error(f"❌ Khata dar ersale payame rah-andazi be {c_id}: {e}")
    logger.info(f"✅ Payame rah-andazi be {len(target_chats)} maghsad (admin va goroh-ha) ersal shod.")


# ============================ Web Server-e Salamat (Render.com) ============================
def start_health_server() -> None:
    port = int(os.environ.get("PORT", 10000))

    class HealthHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/health"):
                status = get_cycle_status()
                body = json.dumps(status, ensure_ascii=False).encode("utf-8")
                self.send_response(503 if status["stale"] else 200)
                self.send_header("Content-type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return

            self.send_response(200)
            self.send_header("Content-type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Bot is running.".encode("utf-8"))

        def log_message(self, format, *args):
            return

    with socketserver.ThreadingTCPServer(("0.0.0.0", port), HealthHandler) as httpd:
        logger.info(f"Web server-e salamat ruye porte {port} bala amad (masir-ha: / va /health).")
        httpd.serve_forever()


# ============================ Keep-Alive Ping ============================
def keep_alive_ping() -> None:
    external_url = os.environ.get("RENDER_EXTERNAL_URL") or os.environ.get("KEEP_ALIVE_URL")
    if not external_url:
        logger.info(
            "RENDER_EXTERNAL_URL ya KEEP_ALIVE_URL set nashode; thread-e keep-alive gheyre-fa'al mimanad."
        )
        return

    ping_url = external_url.rstrip("/") + "/"
    logger.info(f"Thread-e keep-alive fa'al shod: Har {PING_INTERVAL_SECONDS} sanieh be '{ping_url}' ping zadeh mishavad.")
    while True:
        time.sleep(PING_INTERVAL_SECONDS)
        try:
            resp = requests.get(ping_url, timeout=20)
            logger.info(f"Keep-alive ping anjam shod: {ping_url} -> HTTP {resp.status_code}")
        except Exception as e:
            logger.warning(f"Keep-alive ping na-movafagh bood ({ping_url}): {e}")


def _run_thread_safely(target, name: str) -> None:
    while True:
        try:
            target()
            logger.warning(f"Thread '{name}' kharej shod; 5 sanieh digar dobareh ejra mishavad.")
        except Exception:
            logger.exception(f"Khata-ye gheyre-montazereh dar thread '{name}'; 5 sanieh digar dobareh ejra mishavad.")
        time.sleep(5)


def main() -> None:
    run_startup_checks()

    threading.Thread(
        target=_run_thread_safely, args=(poll_telegram_updates, "poll_telegram_updates"), daemon=True
    ).start()
    threading.Thread(
        target=_run_thread_safely, args=(main_loop, "main_loop"), daemon=True
    ).start()
    threading.Thread(target=keep_alive_ping, name="keep_alive_ping", daemon=True).start()
    threading.Thread(
        target=_run_thread_safely, args=(backtest_scheduler, "backtest_scheduler"), daemon=True
    ).start()
    threading.Thread(
        target=_run_thread_safely, args=(admin_alert_resender, "admin_alert_resender"), daemon=True
    ).start()
    logger.info("Bot rah-andazi shod (ba PIN Auth + Backtest Scheduler + Admin Alert Resender)...")
    start_health_server()




# ============================ Test-haye Vahed va Yekparcheh-sazi (Self-Tests) ============================
import unittest

M = sys.modules[__name__]

class TestBacktestEngine(unittest.TestCase):

    def setUp(self):
        self.base_time = datetime(2026, 9, 19, 10, 0, 0)

    def _generate_candles(self, start_time: datetime, count: int, low=100.0, high=105.0, close=102.0):
        candles = []
        for i in range(count):
            t = start_time + timedelta(minutes=i)
            candles.append(Candle(t, close, high, low, close, 1.0))
        return candles

    def test_parse_signals(self):
        sample_text = """
✅ BTC
🕒 2026-09-19 10:00:00

Symbol: BTC/USDT
ACTION: BUY_LIMIT
ENTRY: 80000.0
SL: 79500.0
TP1: 80500.0
TP2: 81000.0
TP3: 81500.0
RR: 3.0
WIN RATE: 65%

==================================================

✅ ETH
🕒 2026-09-19 11:00:00

Symbol: ETH/USDT
ACTION: HOLD
ENTRY: N/A
SL: N/A
TP1: N/A
TP2: N/A
TP3: N/A
RR: N/A
WIN RATE: 30%

==================================================
"""
        signals = parse_signals_file(sample_text)
        self.assertEqual(len(signals), 1)
        s = signals[0]
        self.assertEqual(s.symbol, "BTC")
        self.assertEqual(s.action, "BUY_LIMIT")
        self.assertEqual(s.entry, 80000.0)
        self.assertEqual(s.sl, 79500.0)
        self.assertEqual(s.tp1, 80500.0)
        self.assertEqual(s.tp2, 81000.0)
        self.assertEqual(s.tp3, 81500.0)
        self.assertEqual(s.win_rate, 65.0)

    def test_signal_not_activated_within_1_hour(self):
        sig = Signal(
            raw_text="",
            timestamp=self.base_time,
            symbol="BTC",
            action="BUY_LIMIT",
            entry=80000.0,
            sl=79500.0,
            tp1=80500.0,
        )
        candles = self._generate_candles(self.base_time, 60, low=80100.0, high=80500.0)
        late_candle = Candle(self.base_time + timedelta(minutes=65), 80200.0, 80300.0, 79900.0, 80000.0, 1.0)
        candles.append(late_candle)

        res = backtest_single_signal(sig, candles, validity_minutes=60)
        self.assertEqual(res["status"], "NOT_ACTIVATED")
        self.assertEqual(res["r_multiple"], 0.0)

    def test_buy_limit_hits_all_tps(self):
        sig = Signal(
            raw_text="",
            timestamp=self.base_time,
            symbol="BTC",
            action="BUY_LIMIT",
            entry=80000.0,
            sl=79500.0,
            tp1=80500.0,
            tp2=81000.0,
            tp3=81500.0,
        )
        candles = [
            Candle(self.base_time + timedelta(minutes=5), 80100, 80100, 79900, 80000, 1),
            Candle(self.base_time + timedelta(minutes=10), 80000, 80600, 80000, 80500, 1),
            Candle(self.base_time + timedelta(minutes=15), 80500, 81100, 80500, 81000, 1),
            Candle(self.base_time + timedelta(minutes=20), 81000, 81600, 81000, 81500, 1),
        ]
        res = backtest_single_signal(sig, candles)
        self.assertEqual(res["status"], "WIN")
        self.assertEqual(res["tps_hit"], [1, 2, 3])
        self.assertEqual(res["r_multiple"], 2.0)

    def test_sell_limit_hits_all_tps(self):
        sig = Signal(
            raw_text="",
            timestamp=self.base_time,
            symbol="BTC",
            action="SELL_LIMIT",
            entry=80000.0,
            sl=80500.0,
            tp1=79500.0,
            tp2=79000.0,
            tp3=78500.0,
        )
        candles = [
            Candle(self.base_time + timedelta(minutes=5), 79900, 80100, 79900, 80000, 1),
            Candle(self.base_time + timedelta(minutes=10), 80000, 80000, 79400, 79500, 1),
            Candle(self.base_time + timedelta(minutes=15), 79500, 79500, 78900, 79000, 1),
            Candle(self.base_time + timedelta(minutes=20), 79000, 79000, 78400, 78500, 1),
        ]
        res = backtest_single_signal(sig, candles)
        self.assertEqual(res["status"], "WIN")
        self.assertEqual(res["tps_hit"], [1, 2, 3])
        self.assertEqual(res["r_multiple"], 2.0)

    def test_sell_limit_loss(self):
        sig = Signal(
            raw_text="",
            timestamp=self.base_time,
            symbol="BTC",
            action="SELL_LIMIT",
            entry=80000.0,
            sl=80500.0,
            tp1=79500.0,
        )
        candles = [
            Candle(self.base_time + timedelta(minutes=5), 79900, 80100, 79900, 80000, 1),
            Candle(self.base_time + timedelta(minutes=10), 80000, 80600, 79900, 80500, 1),
        ]
        res = backtest_single_signal(sig, candles)
        self.assertEqual(res["status"], "LOSS")
        self.assertEqual(res["r_multiple"], -1.0)

    def test_open_at_end_of_data_is_breakeven(self):
        sig = Signal(
            raw_text="",
            timestamp=self.base_time,
            symbol="BTC",
            action="BUY_LIMIT",
            entry=80000.0,
            sl=79500.0,
            tp1=80500.0,
        )
        # Candle 1 enters at 80000
        # Candle 2 and 3 stay between 79800 and 80200 (neither SL nor TP hit)
        candles = [
            Candle(self.base_time + timedelta(minutes=5), 80100, 80100, 79900, 80000, 1),
            Candle(self.base_time + timedelta(minutes=10), 80000, 80200, 79800, 80100, 1),
            Candle(self.base_time + timedelta(minutes=15), 80100, 80200, 79900, 80050, 1),
        ]
        res = backtest_single_signal(sig, candles)
        self.assertEqual(res["status"], "BREAKEVEN")
        self.assertEqual(res["r_multiple"], 0.0)

    def test_pessimistic_ambiguity_rule(self):
        sig = Signal(
            raw_text="",
            timestamp=self.base_time,
            symbol="BTC",
            action="BUY_LIMIT",
            entry=80000.0,
            sl=79500.0,
            tp1=80500.0,
        )
        candles = [
            Candle(self.base_time + timedelta(minutes=5), 80100, 80100, 79900, 80000, 1),
            Candle(self.base_time + timedelta(minutes=10), 80000, 80600, 79400, 80000, 1),
        ]
        res = backtest_single_signal(sig, candles)
        self.assertEqual(res["status"], "LOSS")
        self.assertEqual(res["r_multiple"], -1.0)
        self.assertIn("قانون بدبینانه", res["exit_reason"])

    def test_risk_free_return_to_entry(self):
        sig = Signal(
            raw_text="",
            timestamp=self.base_time,
            symbol="BTC",
            action="BUY_LIMIT",
            entry=80000.0,
            sl=79500.0,
            tp1=80500.0,
            tp2=81000.0,
        )
        candles = [
            Candle(self.base_time + timedelta(minutes=5), 80100, 80100, 79900, 80000, 1),
            Candle(self.base_time + timedelta(minutes=10), 80000, 80600, 80000, 80500, 1),
            Candle(self.base_time + timedelta(minutes=15), 80500, 80500, 79900, 79950, 1),
        ]
        res = backtest_single_signal(sig, candles)
        self.assertEqual(res["status"], "WIN")
        self.assertEqual(res["tps_hit"], [1])
        self.assertEqual(res["r_multiple"], 0.33)

    def test_run_symbol_backtest_end_to_end(self):
        signals_text = """
✅ BTC
🕒 2026-09-19 10:00:00

Symbol: BTC/USDT
ACTION: BUY_LIMIT
ENTRY: 80000.0
SL: 79500.0
TP1: 80500.0
TP2: 81000.0
TP3: 81500.0
RR: 3.0
WIN RATE: 70%

==================================================

✅ BTC
🕒 2026-09-19 10:30:00

Symbol: BTC/USDT
ACTION: SELL_LIMIT
ENTRY: 81000.0
SL: 81500.0
TP1: 80500.0
TP2: 80000.0
TP3: 79500.0
RR: 3.0
WIN RATE: 60%

==================================================

✅ BTC
🕒 2026-09-19 11:00:00

Symbol: BTC/USDT
ACTION: BUY_LIMIT
ENTRY: 70000.0
SL: 69500.0
TP1: 71000.0
TP2: 72000.0
TP3: 73000.0
RR: 3.0
WIN RATE: 65%

==================================================
"""
        candles_csv = """timestamp,open,high,low,close,volume
2026-09-19 10:05:00,80100,80100,79900,80000,10
2026-09-19 10:10:00,80000,80600,80000,80500,10
2026-09-19 10:15:00,80500,81100,80500,81000,10
2026-09-19 10:20:00,81000,81600,81000,81500,10
2026-09-19 10:35:00,80900,81200,80900,81000,10
2026-09-19 10:40:00,81000,81600,80900,81500,10
"""
        result = run_symbol_backtest(signals_text, candles_csv, "BTC", "2026-09-19")
        self.assertEqual(result["total_signals"], 3)
        self.assertEqual(result["activated"], 2)
        self.assertEqual(result["not_activated"], 1)  # 70000 buy was never hit
        self.assertEqual(result["wins"], 1)  # first signal hit TP3 (2.0R)
        self.assertEqual(result["losses"], 1)  # second signal got stopped at 81600 (-1.0R)
        self.assertEqual(result["win_rate"], 50.0)  # 1 win out of 2 active
        self.assertEqual(result["net_r"], 1.0)  # 2.0 - 1.0 = 1.0R

        report = generate_fallback_report(result)
        self.assertIn("گزارش جامع بک تست روزانه BTC - 2026-09-19", report)
        self.assertIn("تعداد کل سیگنال‌ها: 3", report)
        self.assertIn("وین ریت روزانه: 50.0٪", report)
        self.assertIn("+1.00R", report)

    def test_aggregation(self):
        res1 = {
            "symbol": "BTC",
            "total_signals": 10,
            "activated": 5,
            "not_activated": 5,
            "wins": 3,
            "tp1_count": 3,
            "tp2_count": 2,
            "tp3_count": 1,
            "losses": 2,
            "breakeven": 0,
            "win_rate": 60.0,
            "net_r": 2.5,
            "net_percent": 2.5,
        }
        res2 = {
            "symbol": "BNB",
            "total_signals": 20,
            "activated": 10,
            "not_activated": 10,
            "wins": 6,
            "tp1_count": 6,
            "tp2_count": 4,
            "tp3_count": 2,
            "losses": 3,
            "breakeven": 1,
            "win_rate": 60.0,
            "net_r": 4.0,
            "net_percent": 4.0,
        }
        agg = aggregate_symbol_results([res1, res2], "2026-W37")
        self.assertEqual(agg["total_signals"], 30)
        self.assertEqual(agg["activated"], 15)
        self.assertEqual(agg["not_activated"], 15)
        self.assertEqual(agg["wins"], 9)
        self.assertEqual(agg["losses"], 5)
        self.assertEqual(agg["breakeven"], 1)
        self.assertEqual(agg["win_rate"], 60.0)
        self.assertEqual(agg["net_r"], 6.5)

    def test_parse_signals_with_commas_and_markdown(self):
        sample = """
✅ BTC
🕒 2026-09-19 14:00:00

**Symbol:** BTC/USDT
**ACTION:** BUY_LIMIT
**ENTRY:** 80,000.50
**SL:** 79,500.00
**TP1:** 80,500.00
**TP2:** 81,000.00
**TP3:** 81,500.00
**RR:** 3.0
**WIN RATE:** [75%]
==================================================
"""
        sigs = parse_signals_file(sample, default_symbol="BTC")
        self.assertEqual(len(sigs), 1)
        s = sigs[0]
        self.assertEqual(s.entry, 80000.50)
        self.assertEqual(s.sl, 79500.00)
        self.assertEqual(s.tp1, 80500.00)
        self.assertEqual(s.win_rate, 75.0)

    def test_health_status_quiet_hours_not_stale(self):
        from unittest.mock import patch
        # Simulate 3 AM Tehran time (quiet hours)
        fake_night = datetime(2026, 9, 19, 3, 0, 0, tzinfo=TEHRAN_TZ)
        with patch("M.now_tehran", return_value=fake_night):
            status = get_cycle_status()
            self.assertTrue(status["quiet_hours"])
            self.assertFalse(status["stale"])

TEST_LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_signal_logs")


class TestIntegrationBacktest(unittest.TestCase):

    def setUp(self):
        self.orig_logs_dir = M.SIGNAL_LOGS_DIR
        self.orig_delay = M.DELAY_BETWEEN_SYMBOLS
        M.SIGNAL_LOGS_DIR = TEST_LOGS_DIR
        M.DELAY_BETWEEN_SYMBOLS = 0
        if os.path.exists(TEST_LOGS_DIR):
            shutil.rmtree(TEST_LOGS_DIR)
        os.makedirs(TEST_LOGS_DIR, exist_ok=True)

        self.test_date = "2026-09-19"
        self._setup_mock_data()

    def tearDown(self):
        M.SIGNAL_LOGS_DIR = self.orig_logs_dir
        M.DELAY_BETWEEN_SYMBOLS = self.orig_delay
        if os.path.exists(TEST_LOGS_DIR):
            shutil.rmtree(TEST_LOGS_DIR)

    def _setup_mock_data(self):
        # ساخت دیتای ساختگی برای BTC
        btc_dir = os.path.join(TEST_LOGS_DIR, "daily", "BTC")
        os.makedirs(btc_dir, exist_ok=True)
        btc_signals = """
✅ BTC
🕒 2026-09-19 02:00:00

Symbol: BTC/USDT
ACTION: BUY_LIMIT
ENTRY: 80000.0
SL: 79500.0
TP1: 80500.0
TP2: 81000.0
TP3: 81500.0
RR: 3.0
WIN RATE: 70%

==================================================

✅ BTC
🕒 2026-09-19 04:00:00

Symbol: BTC/USDT
ACTION: BUY_LIMIT
ENTRY: 70000.0
SL: 69500.0
TP1: 71000.0
TP2: 72000.0
TP3: 73000.0
RR: 3.0
WIN RATE: 60%

==================================================
"""
        with open(os.path.join(btc_dir, f"{self.test_date}_signals.txt"), "w", encoding="utf-8") as f:
            f.write(btc_signals)

        btc_candles = """timestamp,open,high,low,close,volume
2026-09-19 02:05:00,80100,80100,79900,80000,10
2026-09-19 02:10:00,80000,80600,80000,80500,10
2026-09-19 02:15:00,80500,81100,80500,81000,10
2026-09-19 02:20:00,81000,81600,81000,81500,10
"""
        with open(os.path.join(btc_dir, f"{self.test_date}_candles.txt"), "w", encoding="utf-8") as f:
            f.write(btc_candles)

        # ساخت دیتای ساختگی برای BNB
        bnb_dir = os.path.join(TEST_LOGS_DIR, "daily", "BNB")
        os.makedirs(bnb_dir, exist_ok=True)
        bnb_signals = """
✅ BNB
🕒 2026-09-19 03:00:00

Symbol: BNB/USDT
ACTION: SELL_LIMIT
ENTRY: 600.0
SL: 605.0
TP1: 595.0
TP2: 590.0
TP3: 585.0
RR: 3.0
WIN RATE: 65%

==================================================
"""
        with open(os.path.join(bnb_dir, f"{self.test_date}_signals.txt"), "w", encoding="utf-8") as f:
            f.write(bnb_signals)

        bnb_candles = """timestamp,open,high,low,close,volume
2026-09-19 03:05:00,599,601,599,600,50
2026-09-19 03:10:00,600,600,594,595,50
2026-09-19 03:15:00,595,595,589,590,50
2026-09-19 03:20:00,590,590,584,585,50
"""
        with open(os.path.join(bnb_dir, f"{self.test_date}_candles.txt"), "w", encoding="utf-8") as f:
            f.write(bnb_candles)

    def test_run_daily_backtest_pipeline(self):
        orig_fetch = M.fetch_candles_from_exchange
        orig_broadcast = M.broadcast_telegram_message
        orig_ask_ai = M.ask_ai

        def mock_fetch(symbol):
            c_file = os.path.join(TEST_LOGS_DIR, "daily", symbol, f"{self.test_date}_candles.txt")
            if os.path.exists(c_file):
                with open(c_file, "r", encoding="utf-8") as f:
                    return f.read()
            return None

        messages_sent = []
        M.broadcast_telegram_message = lambda msg: messages_sent.append(msg)
        M.fetch_candles_from_exchange = mock_fetch
        # Mock ask_ai to test fallback or mock response instantly
        M.ask_ai = lambda p1, p2: None

        try:
            M.run_daily_backtest(self.test_date)

            # بررسی تولید فایل‌های BTC
            btc_json_path = os.path.join(TEST_LOGS_DIR, "daily", "BTC", f"{self.test_date}_backtest.json")
            btc_txt_path = os.path.join(TEST_LOGS_DIR, "daily", "BTC", f"{self.test_date}_backtest.txt")
            self.assertTrue(os.path.exists(btc_json_path), "فایل JSON بک تست BTC ایجاد نشد")
            self.assertTrue(os.path.exists(btc_txt_path), "فایل TXT بک تست BTC ایجاد نشد")

            with open(btc_json_path, "r", encoding="utf-8") as f:
                btc_data = json.load(f)
            self.assertEqual(btc_data["total_signals"], 2)
            self.assertEqual(btc_data["activated"], 1)
            self.assertEqual(btc_data["not_activated"], 1)
            self.assertEqual(btc_data["wins"], 1)
            self.assertEqual(btc_data["tp3_count"], 1)
            self.assertEqual(btc_data["win_rate"], 100.0)

            # بررسی تولید فایل‌های BNB
            bnb_json_path = os.path.join(TEST_LOGS_DIR, "daily", "BNB", f"{self.test_date}_backtest.json")
            bnb_txt_path = os.path.join(TEST_LOGS_DIR, "daily", "BNB", f"{self.test_date}_backtest.txt")
            self.assertTrue(os.path.exists(bnb_json_path), "فایل JSON بک تست BNB ایجاد نشد")
            self.assertTrue(os.path.exists(bnb_txt_path), "فایل TXT بک تست BNB ایجاد نشد")

            with open(bnb_json_path, "r", encoding="utf-8") as f:
                bnb_data = json.load(f)
            self.assertEqual(bnb_data["total_signals"], 1)
            self.assertEqual(bnb_data["activated"], 1)
            self.assertEqual(bnb_data["wins"], 1)
            self.assertEqual(bnb_data["tp3_count"], 1)

            # بررسی تولید گزارش تجمیعی کل نمادها (ALL_SYMBOLS)
            agg_json_path = os.path.join(TEST_LOGS_DIR, "daily", "ALL_SYMBOLS", f"{self.test_date}_all_symbols_backtest.json")
            agg_txt_path = os.path.join(TEST_LOGS_DIR, "daily", "ALL_SYMBOLS", f"{self.test_date}_all_symbols_backtest.txt")
            self.assertTrue(os.path.exists(agg_json_path), "فایل JSON تجمیعی کل نمادها ایجاد نشد")
            self.assertTrue(os.path.exists(agg_txt_path), "فایل TXT تجمیعی کل نمادها ایجاد نشد")

            with open(agg_json_path, "r", encoding="utf-8") as f:
                agg_data = json.load(f)
            self.assertEqual(agg_data["total_signals"], 3)
            self.assertEqual(agg_data["activated"], 2)
            self.assertEqual(agg_data["not_activated"], 1)
            self.assertEqual(agg_data["wins"], 2)
            self.assertEqual(agg_data["tp3_count"], 2)
            self.assertEqual(agg_data["losses"], 0)
            self.assertEqual(agg_data["win_rate"], 100.0)

            # بررسی ارسال پیام‌ها به تلگرام
            self.assertEqual(len(messages_sent), 3)  # BNB, BTC, ALL_SYMBOLS
            self.assertIn("گزارش جامع بک تست روزانه کل نمادها", messages_sent[-1])
            self.assertIn("تعداد کل سیگنال‌ها: 3", messages_sent[-1])
            self.assertIn("سود: 2", messages_sent[-1])
            self.assertIn("وین ریت روزانه: 100.0٪", messages_sent[-1])

        finally:
            M.fetch_candles_from_exchange = orig_fetch
            M.broadcast_telegram_message = orig_broadcast
            M.ask_ai = orig_ask_ai

    def test_run_weekly_backtest_pipeline(self):
        orig_fetch = M.fetch_candles_from_exchange
        orig_broadcast = M.broadcast_telegram_message
        orig_ask_ai = M.ask_ai

        def mock_fetch(symbol):
            c_file = os.path.join(TEST_LOGS_DIR, "daily", symbol, f"{self.test_date}_candles.txt")
            if os.path.exists(c_file):
                with open(c_file, "r", encoding="utf-8") as f:
                    return f.read()
            return None

        messages_sent = []
        M.broadcast_telegram_message = lambda msg: messages_sent.append(msg)
        M.fetch_candles_from_exchange = mock_fetch
        M.ask_ai = lambda p1, p2: None

        try:
            # ابتدا بک تست روزانه اجرا می‌شود تا دیتای روزانه ذخیره شود
            M.run_daily_backtest(self.test_date)
            messages_sent.clear()

            # اکنون بک تست هفتگی اجرا می‌شود
            M.run_weekly_backtest()

            week_key = M.now_tehran().strftime("%Y-W%W")

            # بررسی فایل‌های هفتگی BTC
            btc_weekly_json = os.path.join(TEST_LOGS_DIR, "weekly", "BTC", f"{week_key}_backtest.json")
            btc_weekly_txt = os.path.join(TEST_LOGS_DIR, "weekly", "BTC", f"{week_key}_backtest.txt")
            self.assertTrue(os.path.exists(btc_weekly_json), "فایل JSON بک تست هفتگی BTC ایجاد نشد")
            self.assertTrue(os.path.exists(btc_weekly_txt), "فایل TXT بک تست هفتگی BTC ایجاد نشد")

            # بررسی فایل‌های هفتگی تجمیعی کل نمادها
            agg_weekly_json = os.path.join(TEST_LOGS_DIR, "weekly", "ALL_SYMBOLS", f"{week_key}_all_symbols_backtest.json")
            agg_weekly_txt = os.path.join(TEST_LOGS_DIR, "weekly", "ALL_SYMBOLS", f"{week_key}_all_symbols_backtest.txt")
            self.assertTrue(os.path.exists(agg_weekly_json), "فایل JSON بک تست هفتگی تجمیعی ایجاد نشد")
            self.assertTrue(os.path.exists(agg_weekly_txt), "فایل TXT بک تست هفتگی تجمیعی ایجاد نشد")

            # بررسی ارسال پیام‌های هفتگی به تلگرام
            self.assertGreaterEqual(len(messages_sent), 2)  # نمادها + ALL_SYMBOLS
            self.assertIn("گزارش جامع بک تست هفتگی کل نمادها", messages_sent[-1])
            self.assertIn("تعداد کل سیگنال‌ها: 3", messages_sent[-1])
            self.assertIn("وین ریت هفتگی: 100.0٪", messages_sent[-1])
        finally:
            M.fetch_candles_from_exchange = orig_fetch
            M.broadcast_telegram_message = orig_broadcast
            M.ask_ai = orig_ask_ai

    def test_run_monthly_backtest_pipeline(self):
        orig_fetch = M.fetch_candles_from_exchange
        orig_broadcast = M.broadcast_telegram_message
        orig_ask_ai = M.ask_ai

        def mock_fetch(symbol):
            c_file = os.path.join(TEST_LOGS_DIR, "daily", symbol, f"{self.test_date}_candles.txt")
            if os.path.exists(c_file):
                with open(c_file, "r", encoding="utf-8") as f:
                    return f.read()
            return None

        messages_sent = []
        M.broadcast_telegram_message = lambda msg: messages_sent.append(msg)
        M.fetch_candles_from_exchange = mock_fetch
        M.ask_ai = lambda p1, p2: None

        try:
            # 1. اجرای روزانه برای ذخیره گزارش روزانه
            M.run_daily_backtest(self.test_date)
            # 2. اجرای هفتگی برای ذخیره گزارش هفتگی
            M.run_weekly_backtest()
            messages_sent.clear()

            # 3. اجرای ماهانه
            now = M.now_tehran()
            current_month_key = now.strftime("%Y-%m")
            M.run_monthly_backtest(target_month=current_month_key)

            # بررسی فایل‌های ماهانه BTC
            btc_monthly_json = os.path.join(TEST_LOGS_DIR, "monthly", "BTC", f"{current_month_key}_backtest.json")
            btc_monthly_txt = os.path.join(TEST_LOGS_DIR, "monthly", "BTC", f"{current_month_key}_backtest.txt")
            self.assertTrue(os.path.exists(btc_monthly_json), "فایل JSON بک تست ماهانه BTC ایجاد نشد")
            self.assertTrue(os.path.exists(btc_monthly_txt), "فایل TXT بک تست ماهانه BTC ایجاد نشد")

            # بررسی فایل‌های ماهانه تجمیعی کل نمادها
            agg_monthly_json = os.path.join(TEST_LOGS_DIR, "monthly", "ALL_SYMBOLS", f"{current_month_key}_all_symbols_backtest.json")
            agg_monthly_txt = os.path.join(TEST_LOGS_DIR, "monthly", "ALL_SYMBOLS", f"{current_month_key}_all_symbols_backtest.txt")
            self.assertTrue(os.path.exists(agg_monthly_json), "فایل JSON بک تست ماهانه تجمیعی ایجاد نشد")
            self.assertTrue(os.path.exists(agg_monthly_txt), "فایل TXT بک تست ماهانه تجمیعی ایجاد نشد")

            # بررسی محتوای پیام‌های ماهانه تلگرام
            self.assertGreaterEqual(len(messages_sent), 2)
            last_msg = messages_sent[-1]
            self.assertIn("گزارش جامع بک تست ماهانه کل نمادها", last_msg)
            self.assertIn("تعداد کل سیگنال‌ها: 3", last_msg)
            self.assertIn("وین ریت ماهانه: 100.0٪", last_msg)

        finally:
            M.fetch_candles_from_exchange = orig_fetch
            M.broadcast_telegram_message = orig_broadcast
            M.ask_ai = orig_ask_ai

    def test_strict_terminology_separation(self):
        """تست عدم وجود کلمات هفته/هفتگی در گزارش‌های روزانه و تفکیک دقیق اصطلاحات"""
        orig_fetch = M.fetch_candles_from_exchange
        orig_broadcast = M.broadcast_telegram_message
        orig_ask_ai = M.ask_ai

        def mock_fetch(symbol):
            c_file = os.path.join(TEST_LOGS_DIR, "daily", symbol, f"{self.test_date}_candles.txt")
            if os.path.exists(c_file):
                with open(c_file, "r", encoding="utf-8") as f:
                    return f.read()
            return None

        messages_sent = []
        M.broadcast_telegram_message = lambda msg: messages_sent.append(msg)
        M.fetch_candles_from_exchange = mock_fetch
        M.ask_ai = lambda p1, p2: None

        try:
            # ۱. اجرای روزانه
            M.run_daily_backtest(self.test_date)

            for msg in messages_sent:
                # اطمینان از عدم وجود کلمات هفتگی در گزارش روزانه
                self.assertNotIn("هفته", msg, f"کلمه 'هفته' نباید در گزارش روزانه باشد: {msg}")
                self.assertNotIn("هفتگی", msg, f"کلمه 'هفتگی' نباید در گزارش روزانه باشد: {msg}")
                self.assertNotIn("وین ریت هفتگی", msg)
                self.assertIn("روزانه", msg)
                self.assertIn("وین ریت روزانه", msg)

            messages_sent.clear()

            # ۲. اجرای هفتگی
            M.run_weekly_backtest()
            for msg in messages_sent:
                self.assertIn("هفتگی", msg)
                self.assertIn("وین ریت هفتگی", msg)

        finally:
            M.fetch_candles_from_exchange = orig_fetch
            M.broadcast_telegram_message = orig_broadcast
            M.ask_ai = orig_ask_ai

    def test_backtest_scheduler_sequencing(self):
        """تست ترتیب اجرای دقیق: ابتدا روزانه، سپس هفتگی و در صورت نیاز ماهانه"""
        execution_order = []

        orig_daily = M.run_daily_backtest
        orig_weekly = M.run_weekly_backtest
        orig_monthly = M.run_monthly_backtest

        M.run_daily_backtest = lambda *args, **kwargs: execution_order.append("DAILY")
        M.run_weekly_backtest = lambda *args, **kwargs: execution_order.append("WEEKLY")
        M.run_monthly_backtest = lambda *args, **kwargs: execution_order.append("MONTHLY")

        try:
            # شبیه‌سازی پایان هفته (شنبه 00:00) و اول ماه
            # ساخت state خالی
            test_state = {}
            # شبیه‌سازی منطق درون scheduler:
            # Saturday 00:00, day 1
            now = datetime(2026, 8, 1, 0, 5, tzinfo=M.TEHRAN_TZ)  # 2026-08-01 was Saturday (weekday=5) and day=1
            self.assertEqual(now.weekday(), M.BACKTEST_WEEKLY_DAY)
            self.assertEqual(now.day, 1)

            today_key = now.strftime("%Y-%m-%d")
            if test_state.get("last_daily") != today_key:
                test_state["last_daily"] = today_key
                M.run_daily_backtest()

                if now.weekday() == M.BACKTEST_WEEKLY_DAY:
                    week_key = (now - timedelta(hours=1)).strftime("%Y-W%W")
                    if test_state.get("last_weekly") != week_key:
                        test_state["last_weekly"] = week_key
                        M.run_weekly_backtest(week_key)

                if now.day == 1:
                    prev_month_key = (now - timedelta(days=1)).strftime("%Y-%m")
                    if test_state.get("last_monthly") != prev_month_key:
                        test_state["last_monthly"] = prev_month_key
                        M.run_monthly_backtest(prev_month_key)

            self.assertEqual(execution_order, ["DAILY", "WEEKLY", "MONTHLY"])

        finally:
            M.run_daily_backtest = orig_daily
            M.run_weekly_backtest = orig_weekly
            M.run_monthly_backtest = orig_monthly

class TestScheduleAndTiming(unittest.TestCase):

    def test_cycle_interval_constant(self):
        """تست مقدار ثابت فاصله زمانی ۱۰ دقیقه (۶۰۰ ثانیه)"""
        self.assertEqual(M.CYCLE_INTERVAL_SECONDS, 600)
        self.assertEqual(M.MARKET_ACTIVE_START_HOUR, 7)
        self.assertEqual(M.MARKET_ACTIVE_END_HOUR, 0)
        self.assertEqual(M.XAUT_ACTIVE_START_HOUR, 11)
        self.assertEqual(M.XAUT_ACTIVE_END_HOUR, 21)

    def test_is_market_analysis_allowed_24_hours(self):
        """تست خاموشی شبانه بین ساعت ۱۲ شب تا ۷ صبح برای کل ۲۴ ساعت"""
        base_date = datetime(2026, 9, 20, tzinfo=M.TEHRAN_TZ)

        # ساعات 00:00 تا 06:59 باید False باشند
        for hour in range(0, 7):
            dt = base_date.replace(hour=hour, minute=30, second=0)
            self.assertFalse(
                M.is_market_analysis_allowed(dt),
                f"ساعت {hour}:30 باید خاموش باشد اما True برگرداند"
            )

        # ساعات 07:00 تا 23:59 باید True باشند
        for hour in range(7, 24):
            dt = base_date.replace(hour=hour, minute=30, second=0)
            self.assertTrue(
                M.is_market_analysis_allowed(dt),
                f"ساعت {hour}:30 باید فعال باشد اما False برگرداند"
            )

    def test_market_analysis_boundaries(self):
        """تست دقیق نقاط مرزی خاموشی عمومی"""
        base_date = datetime(2026, 9, 20, tzinfo=M.TEHRAN_TZ)

        # ۱۲ شب دقیق (00:00:00) -> خاموش
        dt_00 = base_date.replace(hour=0, minute=0, second=0)
        self.assertFalse(M.is_market_analysis_allowed(dt_00))

        # ۶:۵۹:۵۹ صبح -> خاموش
        dt_659 = base_date.replace(hour=6, minute=59, second=59)
        self.assertFalse(M.is_market_analysis_allowed(dt_659))

        # ۷:۰۰:۰۰ صبح -> فعال
        dt_700 = base_date.replace(hour=7, minute=0, second=0)
        self.assertTrue(M.is_market_analysis_allowed(dt_700))

        # ۲۳:۵۹:۵۹ شب -> فعال
        dt_2359 = base_date.replace(hour=23, minute=59, second=59)
        self.assertTrue(M.is_market_analysis_allowed(dt_2359))

    def test_is_symbol_active_now_xaut(self):
        """تست نماد طلا XAUT/USDT: فقط ۱۱ صبح تا ۹ شب فعال است"""
        base_date = datetime(2026, 9, 20, tzinfo=M.TEHRAN_TZ)
        xaut_names = ["XAUT", "XAUT/USDT", "XAUTUSDT"]

        for sym in xaut_names:
            # 1. ساعات شبانه (0 تا 6) -> خاموش
            for hour in range(0, 7):
                dt = base_date.replace(hour=hour, minute=15)
                self.assertFalse(
                    M.is_symbol_active_now(sym, dt),
                    f"{sym} در ساعت {hour}:15 باید خاموش باشد"
                )

            # 2. ساعات صبح قبل از ۱۱ (7 تا 10) -> خاموش برای طلا
            for hour in range(7, 11):
                dt = base_date.replace(hour=hour, minute=15)
                self.assertFalse(
                    M.is_symbol_active_now(sym, dt),
                    f"{sym} در ساعت {hour}:15 قبل از ۱۱ صبح باید خاموش باشد"
                )

            # 3. ساعات مجاز طلا (11 تا 20) -> فعال
            for hour in range(11, 21):
                dt = base_date.replace(hour=hour, minute=15)
                self.assertTrue(
                    M.is_symbol_active_now(sym, dt),
                    f"{sym} در ساعت {hour}:15 باید فعال باشد"
                )

            # 4. ساعات بعد از ۹ شب (21 تا 23) -> خاموش برای طلا
            for hour in range(21, 24):
                dt = base_date.replace(hour=hour, minute=15)
                self.assertFalse(
                    M.is_symbol_active_now(sym, dt),
                    f"{sym} در ساعت {hour}:15 بعد از ۹ شب باید خاموش باشد"
                )

    def test_xaut_boundary_times(self):
        """تست مرزهای زمانی دقیق نماد طلا"""
        base_date = datetime(2026, 9, 20, tzinfo=M.TEHRAN_TZ)

        # 10:59:59 -> خاموش
        dt_before_11 = base_date.replace(hour=10, minute=59, second=59)
        self.assertFalse(M.is_symbol_active_now("XAUT/USDT", dt_before_11))

        # 11:00:00 -> فعال
        dt_1100 = base_date.replace(hour=11, minute=0, second=0)
        self.assertTrue(M.is_symbol_active_now("XAUT/USDT", dt_1100))

        # 20:59:59 (قبل از ۹ شب) -> فعال
        dt_before_21 = base_date.replace(hour=20, minute=59, second=59)
        self.assertTrue(M.is_symbol_active_now("XAUT/USDT", dt_before_21))

        # 21:00:00 (راس ۹ شب) -> خاموش
        dt_2100 = base_date.replace(hour=21, minute=0, second=0)
        self.assertFalse(M.is_symbol_active_now("XAUT/USDT", dt_2100))

    def test_is_symbol_active_now_other_symbols(self):
        """تست سایر نمادها (BTC, ETH, BNB, SOL, DOGE, XRP): از ۷ صبح تا ۱۲ شب فعال هستند"""
        base_date = datetime(2026, 9, 20, tzinfo=M.TEHRAN_TZ)
        other_symbols = ["BTC", "ETH", "BNB", "SOL", "DOGE", "XRP"]

        for sym in other_symbols:
            # در ساعات 7 تا 23 باید فعال باشند
            for hour in range(7, 24):
                dt = base_date.replace(hour=hour, minute=0)
                self.assertTrue(
                    M.is_symbol_active_now(sym, dt),
                    f"{sym} در ساعت {hour}:00 باید فعال باشد"
                )

            # در ساعات 0 تا 6 باید خاموش باشند
            for hour in range(0, 7):
                dt = base_date.replace(hour=hour, minute=0)
                self.assertFalse(
                    M.is_symbol_active_now(sym, dt),
                    f"{sym} در ساعت {hour}:00 باید خاموش باشد"
                )

    def test_independent_coexistence(self):
        """تست هم‌زمانی و استقلال نماد طلا از سایر نمادها در ساعات مختلف"""
        base_date = datetime(2026, 9, 20, tzinfo=M.TEHRAN_TZ)

        # ساعت ۰۸:۰۰ صبح: بیت‌کوین فعال است اما طلا خاموش است
        dt_8am = base_date.replace(hour=8, minute=0)
        self.assertTrue(M.is_symbol_active_now("BTC", dt_8am))
        self.assertFalse(M.is_symbol_active_now("XAUT", dt_8am))

        # ساعت ۱۴:۰۰ ظهر: هم بیت‌کوین و هم طلا هر دو فعال هستند
        dt_2pm = base_date.replace(hour=14, minute=0)
        self.assertTrue(M.is_symbol_active_now("BTC", dt_2pm))
        self.assertTrue(M.is_symbol_active_now("XAUT", dt_2pm))

        # ساعت ۲۲:۰۰ شب: بیت‌کوین فعال است اما طلا خاموش است
        dt_10pm = base_date.replace(hour=22, minute=0)
        self.assertTrue(M.is_symbol_active_now("BTC", dt_10pm))
        self.assertFalse(M.is_symbol_active_now("XAUT", dt_10pm))

        # ساعت ۰۳:۰۰ بامداد: هر دو نماد خاموش هستند
        dt_3am = base_date.replace(hour=3, minute=0)
        self.assertFalse(M.is_symbol_active_now("BTC", dt_3am))
        self.assertFalse(M.is_symbol_active_now("XAUT", dt_3am))

def run_all_self_tests() -> bool:
    '''Ejraye khodkar-e tamame test-haye vahed va yekparcheh-sazi dar M.py.'''
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    suite.addTests(loader.loadTestsFromTestCase(TestBacktestEngine))
    suite.addTests(loader.loadTestsFromTestCase(TestIntegrationBacktest))
    suite.addTests(loader.loadTestsFromTestCase(TestScheduleAndTiming))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--test", "-t", "test"):
        success = run_all_self_tests()
        sys.exit(0 if success else 1)

    try:
        main()
    except Exception:
        logger.exception("Khata-ye koshindeh baese tavaghofe barnameh shod.")
        raise

