"""Integration tests for crypto-price-mcp-server — uses real CoinGecko API calls."""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from crypto_price_mcp_server import (
    get_price,
    get_market_data,
    get_trending,
    search_coins,
    get_historical_prices,
    get_global_stats,
    get_coin_info,
    get_top_gainers,
    convert_currency,
)

tests_run = 0
tests_passed = 0
tests_failed = []


def check(name: str, result: str, *conditions: str):
    global tests_run, tests_passed
    tests_run += 1
    print(f"\n{'='*60}")
    print(f"[TEST] {name}")
    print(f"{'='*60}")
    print(result)
    ok = True
    for cond in conditions:
        if cond not in result:
            print(f"  ✗ MISSING: '{cond}'")
            ok = False
    if ok:
        print(f"  ✓ PASS")
        tests_passed += 1
    else:
        tests_failed.append(name)
        print(f"  ✗ FAIL")


# ── Test 1: get_price ────────────────────────────────────────────────────
print("\n" + "█"*60)
print("██ TEST SUITE: crypto-price-mcp-server")
print("█"*60)

check(
    "get_price() — default (bitcoin/usd)",
    get_price(),
    "BITCOIN", "USD", "Price:"
)

check(
    "get_price(ethereum, eur, with 24h change)",
    get_price("ethereum", "eur", include_24hr_change=True),
    "ETHEREUM", "EUR", "24h Change"
)

# ── Test 2: get_market_data ─────────────────────────────────────────────
check(
    "get_market_data(solana)",
    get_market_data("solana"),
    "Solana", "SOL", "Market Cap Rank", "Current Price", "24h Change"
)

# ── Test 3: get_trending ────────────────────────────────────────────────
check(
    "get_trending()",
    get_trending(),
    "Trending"
)

# ── Test 4: search_coins ────────────────────────────────────────────────
check(
    "search_coins('cardano')",
    search_coins("cardano"),
    "cardano", "ADA"
)

# ── Test 5: get_historical_prices ──────────────────────────────────────
check(
    "get_historical_prices(bitcoin, 1 day)",
    get_historical_prices("bitcoin", days=1),
    "BITCOIN", "1d", "Open:", "Close:", "High:", "Low:"
)

# ── Test 6: get_global_stats ────────────────────────────────────────────
check(
    "get_global_stats()",
    get_global_stats(),
    "Global Crypto Market", "Total Market Cap", "BTC Dominance"
)

# ── Test 7: get_coin_info ───────────────────────────────────────────────
check(
    "get_coin_info(ethereum)",
    get_coin_info("ethereum"),
    "ETHEREUM", "ETH"
)

# ── Test 8: get_top_gainers ──────────────────────────────────────────────
check(
    "get_top_gainers(limit=5)",
    get_top_gainers(limit=5),
    "Top 5 Gainers"
)

# ── Test 9: convert_currency ─────────────────────────────────────────────
check(
    "convert_currency(bitcoin, 0.5, usd)",
    convert_currency("bitcoin", 0.5, "usd"),
    "BITCOIN", "USD", "Rate"
)

# ── Test 10: get_price with non-existent coin ────────────────────────────
check(
    "get_price(nonexistentcoin) — error handling",
    get_price("nonexistentcoin12345"),
    "not found"
)

# ── Test 11: get_historical_prices (90 days) ────────────────────────────
check(
    "get_historical_prices(ethereum, 90 days)",
    get_historical_prices("ethereum", days=90),
    "ETHEREUM", "90d", "High:", "Low:"
)

# ── Summary ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print(f"RESULTS: {tests_passed}/{tests_run} passed")
if tests_failed:
    print(f"FAILED: {', '.join(tests_failed)}")
    sys.exit(1)
else:
    print("ALL TESTS PASSED ✓")
    sys.exit(0)
