"""DeepSeek CNY pricing, peak/off-peak tiers and price eras.

Source of truth (fetched 2026-12-08, CNY per 1M tokens):

    https://api-docs.deepseek.com/zh-cn/quick_start/pricing

    deepseek-flash   cache hit 0.04 peak / 0.02 off-peak
                     cache miss 2.00 peak / 1.00 off-peak
                     output      8.00 peak / 4.00 off-peak
    deepseek-v4-pro  cache hit 0.30 / 0.15, miss 9.00 / 4.50, output 27.00 / 13.50

Peak windows are Beijing time, Monday to Friday, 09:00-12:00 and 14:00-18:00,
excluding Chinese statutory holidays. Everything else (weekends, holidays,
nights) is off-peak at exactly half the peak rate.

Historical era before 2026-09-10 12:00 Beijing kept for older records:
    deepseek-v4-flash 3.00 / 9.00 / 0.10 peak, deepseek-v4-pro 9.00 / 27.00 / 0.30.

Anything not in the table is UNPRICED: the monitor reports it as unknown and
never invents a number. Peak/off-peak holiday dates come from the State Council
2026 arrangement (国办发明电〔2025〕7号).
"""
from __future__ import annotations

from datetime import datetime
from typing import NamedTuple

from .util import CN

CURRENCY = "CNY"
PRICING_SOURCE = "https://api-docs.deepseek.com/zh-cn/quick_start/pricing"
PRICING_FETCHED_AT = "2026-12-08"
PRICING_NOTE = "人民币/百万 token；高峰=周一至周五 09:00-12:00、14:00-18:00（北京时间，不含法定节假日），其余时段按高峰半价"

# 2026 Chinese statutory holidays (State Council 国办发明电〔2025〕7号).
CN_HOLIDAYS = frozenset(
    [
        "2026-01-01", "2026-01-02", "2026-01-03",
        "2026-02-15", "2026-02-16", "2026-02-17", "2026-02-18", "2026-02-19",
        "2026-02-20", "2026-02-21", "2026-02-22", "2026-02-23",
        "2026-04-04", "2026-04-05", "2026-04-06",
        "2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05",
        "2026-06-19", "2026-06-20", "2026-06-21",
        "2026-09-25", "2026-09-26", "2026-09-27",
        "2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04",
        "2026-10-05", "2026-10-06", "2026-10-07",
    ]
)

PEAK_WINDOWS = ((9 * 60, 12 * 60), (14 * 60, 18 * 60))

V41_EFFECTIVE_MS = int(datetime(2026, 9, 10, 12, 0, tzinfo=CN).timestamp() * 1000)


class Rate(NamedTuple):
    cache_hit: float
    cache_miss: float
    output: float


class Era(NamedTuple):
    id: str
    since_ms: int
    label: str
    rates: dict[str, Rate]
    routes: dict[str, str]  # retired model name -> billed model name


LEGACY_RATES = {
    "deepseek-v4-flash": Rate(0.10, 3.00, 9.00),
    "deepseek-v4-flash-vision-exp": Rate(0.10, 3.00, 9.00),
    "deepseek-v4-pro": Rate(0.30, 9.00, 27.00),
}

V41_RATES = {
    "deepseek-flash": Rate(0.04, 2.00, 8.00),
    "deepseek-v4-pro": Rate(0.30, 9.00, 27.00),
}

ERAS = [
    Era("legacy", 0, "2026-08 价（V4-Flash / V4-Pro 各自独立计价）", LEGACY_RATES, {}),
    Era(
        "v41",
        V41_EFFECTIVE_MS,
        "V4.1 Flash 价（2026-09-10 12:00 起）",
        V41_RATES,
        {
            # Retired names are still callable and are served/billed as V4.1 Flash.
            "deepseek-v4-flash": "deepseek-flash",
            "deepseek-v4-flash-vision-exp": "deepseek-flash",
        },
    ),
]

ALIASES = {
    "deepseekv41flash": "deepseek-flash",
    "deepseekv41": "deepseek-flash",
    "deepseekflashv41": "deepseek-flash",
    "deepseekv4flash": "deepseek-v4-flash",
    "deepseekv4pro": "deepseek-v4-pro",
    "deepseekchat": "deepseek-flash",
    "deepseekreasoner": "deepseek-flash",
}


def normalize_model(model: str | None) -> str:
    return "".join(ch for ch in str(model or "").lower() if ch.isalnum())


def era_at(ts_ms: int) -> Era:
    chosen = ERAS[0]
    for era in ERAS:
        if ts_ms >= era.since_ms:
            chosen = era
    return chosen


def resolve_rate(model: str | None, ts_ms: int) -> tuple[Rate, str, Era] | None:
    """Return (rate, billed_model_name, era) or None when the model is unpriced."""
    norm = normalize_model(model)
    if not norm:
        return None
    era = era_at(ts_ms)
    name = ALIASES.get(norm, norm)
    # exact match on a normalized key, e.g. "deepseek-flash"
    for key, rate in era.rates.items():
        if normalize_model(key) == normalize_model(name):
            return rate, key, era
    # retired model routed to its billed successor inside this era
    for src, dst in era.routes.items():
        if normalize_model(src) == normalize_model(name):
            for key, rate in era.rates.items():
                if normalize_model(key) == normalize_model(dst):
                    return rate, key, era
    return None


def is_peak(ts_ms: int) -> bool:
    dt = datetime.fromtimestamp(ts_ms / 1000, CN)
    day = dt.strftime("%Y-%m-%d")
    if dt.weekday() >= 5 or day in CN_HOLIDAYS:
        return False
    minutes = dt.hour * 60 + dt.minute
    return any(start <= minutes < end for start, end in PEAK_WINDOWS)


def tier(ts_ms: int) -> str:
    return "peak" if is_peak(ts_ms) else "offpeak"


def cost_cny(
    model: str | None,
    ts_ms: int,
    cache_hit: int,
    cache_miss: int,
    output: int,
) -> float | None:
    resolved = resolve_rate(model, ts_ms)
    if resolved is None:
        return None
    rate, _, _ = resolved
    factor = 1.0 if is_peak(ts_ms) else 0.5
    total = (
        cache_miss * rate.cache_miss
        + cache_hit * rate.cache_hit
        + output * rate.output
    ) / 1_000_000.0
    return round(total * factor, 8)


def rate_table() -> list[dict]:
    out = []
    for era in ERAS:
        for name, rate in era.rates.items():
            out.append(
                {
                    "era": era.id,
                    "era_label": era.label,
                    "since": era.since_ms,
                    "model": name,
                    "cache_hit": rate.cache_hit,
                    "cache_miss": rate.cache_miss,
                    "output": rate.output,
                    "currency": CURRENCY,
                }
            )
    return out
