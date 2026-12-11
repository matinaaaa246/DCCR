import sys
import time
import json
import ccxt
import pandas as pd

symbol = 'XAUT/USDT'
symbol_name = 'XAUT'
formatted_symbol = symbol.replace('/', '')
timeframe = '5m'
limit = 250

print(f"[{formatted_symbol}] Shorooe daryafte {limit} candle az LBank ({timeframe})...")

candles = None
for attempt in range(1, 4):
    try:
        exchange = ccxt.lbank({'enableRateLimit': True, 'timeout': 30000})
        exchange.has['fetchCurrencies'] = False
        candles = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
        if candles:
            print(f"[{formatted_symbol}] {len(candles)} candle ba movafaghiat daryaft shod (talash: {attempt}).")
            break
    except Exception as e:
        if attempt == 3:
            print(f"[{formatted_symbol}] Khata dar daryafte candle-ha az LBank bad az 3 bar talash: {e}", file=sys.stderr)
            sys.exit(1)
        print(f"[{formatted_symbol}] Khata dar talash {attempt}: {e}. Sabr baraye talashe mojadad...")
        time.sleep(2)

# ---------------------------------------------------------------------------
# 1) Formate 250 candle baraye Marhale 1 (Timestamp, Open, High, Low, Close, Volume)
# ---------------------------------------------------------------------------
formatted_data = []
for candle in candles:
    formatted_data.append({
        "Timestamp": candle[0],
        "Open": candle[1],
        "High": candle[2],
        "Low": candle[3],
        "Close": candle[4],
        "Volume": candle[5]
    })

# Prompt-e Marhale 1 (Institutional RTM Analysis)
prompt_stage_1 = """[SYSTEM ROLE & PERSONA]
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

file_1_name = f"{symbol_name}-1.txt"
with open(file_1_name, "w", encoding="utf-8") as f:
    f.write(prompt_stage_1.strip() + "\n\n")
    json.dump(formatted_data, f, indent=4)
print(f"[{formatted_symbol}] File {file_1_name} ba movafaghiat sakhte shod.")

# ---------------------------------------------------------------------------
# 2) Mohasebeye Andicator-haye RSI va MACD ruye candle-ha
# ---------------------------------------------------------------------------
df = pd.DataFrame(candles, columns=['Timestamp', 'Open', 'High', 'Low', 'Close', 'Volume'])
df['Time'] = pd.to_datetime(df['Timestamp'], unit='ms').dt.strftime('%Y.%m.%d %H:%M')

# Mohasebeye RSI (14)
delta = df['Close'].diff()
gain = delta.clip(lower=0)
loss = -delta.clip(upper=0)
avg_gain = gain.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
avg_loss = loss.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
rs = avg_gain / avg_loss.replace(0, float('nan'))
df['RSI'] = (100 - (100 / (1 + rs))).round(2)

# Mohasebeye MACD (12, 26, 9)
ema12 = df['Close'].ewm(span=12, adjust=False).mean()
ema26 = df['Close'].ewm(span=26, adjust=False).mean()
df['MACD'] = (ema12 - ema26).round(4)
df['MACD_Signal'] = df['MACD'].ewm(span=9, adjust=False).mean().round(4)
df['MACD_Hist'] = (df['MACD'] - df['MACD_Signal']).round(4)

# Estekhraje 100 candle-e akhar baraye tahlile vagaraee va andicator-ha
df_recent = df.iloc[-100:].copy()

indicators_list = []
for _, row in df_recent.iterrows():
    indicators_list.append({
        "time": row['Time'],
        "close": float(row['Close']),
        "high": float(row['High']),
        "low": float(row['Low']),
        "volume": float(row['Volume']),
        "rsi": float(row['RSI']) if pd.notna(row['RSI']) else None,
        "macd": float(row['MACD']) if pd.notna(row['MACD']) else None,
        "macd_signal": float(row['MACD_Signal']) if pd.notna(row['MACD_Signal']) else None,
        "macd_hist": float(row['MACD_Hist']) if pd.notna(row['MACD_Hist']) else None,
    })

prompt_stage_2 = """نقش: تحلیلگر ثانویه و ارزیاب تاییدیههای ترکیبی (Secondary Confluence Analyst).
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

file_2_name = f"{symbol_name}-2.txt"
with open(file_2_name, "w", encoding="utf-8") as f:
    f.write(prompt_stage_2.strip() + "\n\n### RSI & MACD INDICATORS DATA (last 100 candles):\n")
    json.dump(indicators_list, f, indent=4, ensure_ascii=False)
print(f"[{formatted_symbol}] File {file_2_name} ba movafaghiat sakhte shod ({len(indicators_list)} record RSI/MACD).")

# ---------------------------------------------------------------------------
# 3) Zakhireye MarketData.json baraye M.py
# ---------------------------------------------------------------------------
output_data = {
    "symbol": formatted_symbol,
    "symbol_name": symbol_name,
    "symbol_raw": symbol,
    "timeframe": timeframe,
    "stage1_candles_count": len(formatted_data),
    "stage1_candles": formatted_data,
    "stage2_indicators_window_candles": len(df_recent),
    "stage2_indicators_count": len(indicators_list),
    "stage2_indicators": indicators_list,
}

market_data_file = f"{symbol_name}-MarketData.json"
with open(market_data_file, "w", encoding="utf-8") as f:
    json.dump(output_data, f, indent=4, ensure_ascii=False)

print(f"[{formatted_symbol}] File {market_data_file} ba movafaghiat zakhire shod.")
