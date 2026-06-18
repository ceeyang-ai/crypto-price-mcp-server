"""Crypto Price MCP Server — real-time cryptocurrency data via CoinGecko free API.

Tools:
- get_price         — Current price of any crypto in any currency
- get_market_data   — Market cap, volume, supply, all-time high
- get_trending      — Top 15 trending coins on CoinGecko
- search_coins      — Search coins by name or symbol
- get_historical_prices — Historical daily OHLC prices
- get_global_stats  — Overall crypto market stats
- get_coin_info     — Detailed coin information (links, categories, genesis date)
- get_top_gainers   — Top 30 gainers/losers in the last 24h
- convert_currency  — Convert between any two cryptos or fiat currencies
"""

from __future__ import annotations

import json
import sys
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

# ── CoinGecko API client ──────────────────────────────────────────────────────

BASE_URL = "https://api.coingecko.com/api/v3"
TIMEOUT = 15  # seconds


class CoinGeckoError(Exception):
    """Raised when the CoinGecko API returns an error or rate-limit response."""


def _request(path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
    """Make a GET request to the CoinGecko API and return parsed JSON."""
    url = f"{BASE_URL}/{path.lstrip('/')}"
    headers = {
        "Accept": "application/json",
        "User-Agent": "crypto-price-mcp-server/0.1.0",
    }
    try:
        with httpx.Client(timeout=TIMEOUT) as client:
            resp = client.get(url, params=params, headers=headers)

        if resp.status_code == 429:
            raise CoinGeckoError(
                "Rate limited by CoinGecko free API (30 calls/min). "
                "Wait a moment and retry."
            )
        if resp.status_code == 404:
            raise CoinGeckoError(f"Resource not found: {path}")
        if resp.status_code >= 400:
            raise CoinGeckoError(
                f"CoinGecko API error {resp.status_code}: {resp.text[:200]}"
            )

        data = resp.json()
        return data  # type: ignore[return-value]
    except httpx.TimeoutException:
        raise CoinGeckoError("CoinGecko API timed out (15s). Please retry.")
    except httpx.RequestError as exc:
        raise CoinGeckoError(f"Network error contacting CoinGecko: {exc}")


def _format_price(v: Any) -> str:
    """Pretty-format a price value."""
    if v is None:
        return "N/A"
    if isinstance(v, float):
        if v < 0.001:
            return f"{v:.8f}"
        if v < 1:
            return f"{v:.6f}"
        if v < 1000:
            return f"{v:.2f}"
        return f"{v:,.2f}"
    return str(v)


def _format_pct(v: Any) -> str:
    """Format a percentage value."""
    if v is None:
        return "N/A"
    return f"{v:+.2f}%" if isinstance(v, (int, float)) else str(v)


# ── MCP Server ────────────────────────────────────────────────────────────────

mcp = FastMCP("crypto-price-mcp-server", log_level="WARNING")


# ── Tool: get_price ───────────────────────────────────────────────────────────

@mcp.tool()
def get_price(
    coin_id: str = "bitcoin",
    vs_currency: str = "usd",
    include_market_cap: bool = False,
    include_24hr_vol: bool = False,
    include_24hr_change: bool = False,
) -> str:
    """Get the current price of a cryptocurrency in any fiat or other crypto.

    Args:
        coin_id: CoinGecko coin ID (e.g., 'bitcoin', 'ethereum', 'solana').
        vs_currency: Target currency ('usd', 'eur', 'jpy', 'btc', etc.).
        include_market_cap: Include market cap in the response.
        include_24hr_vol: Include 24h trading volume.
        include_24hr_change: Include 24h price change percentage.
    """
    params: dict[str, Any] = {
        "ids": coin_id,
        "vs_currencies": vs_currency,
    }
    if include_market_cap:
        params["include_market_cap"] = "true"
    if include_24hr_vol:
        params["include_24hr_vol"] = "true"
    if include_24hr_change:
        params["include_24hr_change"] = "true"

    data = _request("simple/price", params)
    if not isinstance(data, dict):
        return "Error: unexpected response format"

    coin_data = data.get(coin_id)
    if coin_data is None:
        available = list(data.keys())
        return f"Coin '{coin_id}' not found. Available: {', '.join(available[:10])}"

    lines = [f"**{coin_id.upper()}** ({vs_currency.upper()})"]
    price = _format_price(coin_data.get(vs_currency))
    lines.append(f"• Price: {price}")

    mc_key = f"{vs_currency}_market_cap"
    if include_market_cap and mc_key in coin_data:
        mc = coin_data[mc_key]
        lines.append(f"• Market Cap: {f'${mc:,.0f}' if mc else 'N/A'}")

    vol_key = f"{vs_currency}_24h_vol"
    if include_24hr_vol and vol_key in coin_data:
        vol = coin_data[vol_key]
        lines.append(f"• 24h Volume: {f'${vol:,.0f}' if vol else 'N/A'}")

    chg_key = f"{vs_currency}_24h_change"
    if include_24hr_change and chg_key in coin_data:
        lines.append(f"• 24h Change: {_format_pct(coin_data[chg_key])}")

    return "\n".join(lines)


# ── Tool: get_market_data ─────────────────────────────────────────────────────

@mcp.tool()
def get_market_data(
    coin_id: str = "bitcoin",
    vs_currency: str = "usd",
) -> str:
    """Get detailed market data for a cryptocurrency.

    Returns market cap rank, current price, market cap, volume, supply info,
    all-time high, and 24h price change percentages.

    Args:
        coin_id: CoinGecko coin ID (e.g., 'bitcoin', 'ethereum').
        vs_currency: Target currency.
    """
    data = _request(f"coins/{coin_id}", {
        "localization": "false",
        "tickers": "false",
        "community_data": "false",
        "developer_data": "false",
        "sparkline": "false",
    })
    if not isinstance(data, dict):
        return f"Coin '{coin_id}' not found or API error."

    md = data.get("market_data", {}) or {}
    lines = [
        f"**{data.get('name', coin_id)}** ({data.get('symbol', '').upper()})",
        f"• Market Cap Rank: #{md.get('market_cap_rank', 'N/A')}",
    ]

    # Current price
    prices = md.get("current_price") or {}
    price = _format_price(prices.get(vs_currency))
    lines.append(f"• Current Price ({vs_currency.upper()}): {price}")

    # Market cap
    caps = md.get("market_cap") or {}
    cap = caps.get(vs_currency)
    if cap:
        lines.append(f"• Market Cap: {f'${cap:,.0f}'}")

    # Volume
    vols = md.get("total_volume") or {}
    vol = vols.get(vs_currency)
    if vol:
        lines.append(f"• 24h Volume: {f'${vol:,.0f}'}")

    # Supply
    circ = md.get("circulating_supply")
    if circ:
        lines.append(f"• Circulating Supply: {f'{circ:,.0f}'}")
    total_supply = md.get("total_supply")
    if total_supply:
        lines.append(f"• Total Supply: {f'{total_supply:,.0f}'}")
    max_supply = md.get("max_supply")
    if max_supply:
        lines.append(f"• Max Supply: {f'{max_supply:,.0f}'}")

    # All-time high
    ath = md.get("ath") or {}
    ath_price = ath.get(vs_currency)
    if ath_price:
        ath_date = (md.get("ath_date") or {}).get(vs_currency, "")
        ath_date_str = f" ({ath_date[:10]})" if ath_date else ""
        lines.append(f"• All-Time High: {_format_price(ath_price)}{ath_date_str}")
        ath_change = md.get("ath_change_percentage", {}).get(vs_currency)
        if ath_change is not None:
            lines.append(f"• From ATH: {_format_pct(ath_change)}")

    # 24h change
    chg24 = md.get("price_change_percentage_24h")
    if chg24 is not None:
        lines.append(f"• 24h Change: {_format_pct(chg24)}")
    chg7 = md.get("price_change_percentage_7d")
    if chg7 is not None:
        lines.append(f"• 7d Change: {_format_pct(chg7)}")
    chg30 = md.get("price_change_percentage_30d")
    if chg30 is not None:
        lines.append(f"• 30d Change: {_format_pct(chg30)}")

    # High/low 24h
    highs = md.get("high_24h") or {}
    lows = md.get("low_24h") or {}
    high = highs.get(vs_currency)
    low = lows.get(vs_currency)
    if high:
        lines.append(f"• 24h High: {_format_price(high)}")
    if low:
        lines.append(f"• 24h Low: {_format_price(low)}")

    return "\n".join(lines)


# ── Tool: get_trending ────────────────────────────────────────────────────────

@mcp.tool()
def get_trending() -> str:
    """Get the top 15 trending coins on CoinGecko right now.

    Returns coin name, symbol, market cap rank, price in USD/BTC, and 24h change.
    """
    data = _request("search/trending")
    if not isinstance(data, dict):
        return "No trending data available."

    coins = data.get("coins", [])
    if not coins:
        return "No trending coins found."

    lines = ["🔥 **Trending Coins (Top 15)**", ""]
    for idx, entry in enumerate(coins[:15], 1):
        item = entry.get("item", {})
        name = item.get("name", "Unknown")
        symbol = item.get("symbol", "").upper()
        rank = item.get("market_cap_rank")
        rank_str = f"#{rank}" if rank else "N/A"
        price_btc = item.get("price_btc")
        price_str = f"{price_btc:.8f} BTC" if price_btc else ""
        score = item.get("score", 0)
        lines.append(f"{idx}. **{name}** ({symbol}) — Rank {rank_str}")
        if price_str:
            lines.append(f"   Price: {price_str} | Score: {score}")
        lines.append("")

    return "\n".join(lines).rstrip()


# ── Tool: search_coins ────────────────────────────────────────────────────────

@mcp.tool()
def search_coins(query: str) -> str:
    """Search for cryptocurrencies by name or symbol.

    Args:
        query: Search term (e.g., 'bitcoin', 'eth', 'solana').
    """
    data = _request("search", {"query": query})
    if not isinstance(data, dict):
        return "Search unavailable."

    coins = data.get("coins", [])
    if not coins:
        return f"No results for '{query}'."

    lines = [f"🔍 **Search results for '{query}'**", ""]
    for idx, coin in enumerate(coins[:15], 1):
        name = coin.get("name", "?")
        symbol = coin.get("symbol", "?").upper()
        coin_id = coin.get("id", "?")
        rank = coin.get("market_cap_rank")
        rank_str = f"#{rank}" if rank else "unranked"
        lines.append(f"{idx}. **{name}** ({symbol}) — `{coin_id}` — Rank {rank_str}")

    return "\n".join(lines)


# ── Tool: get_historical_prices ───────────────────────────────────────────────

@mcp.tool()
def get_historical_prices(
    coin_id: str = "bitcoin",
    vs_currency: str = "usd",
    days: int = 7,
) -> str:
    """Get historical daily price data for a cryptocurrency.

    Args:
        coin_id: CoinGecko coin ID.
        vs_currency: Target currency.
        days: Number of days of historical data (1, 7, 14, 30, 90, 180, 365, max).
    """
    data = _request(f"coins/{coin_id}/market_chart", {
        "vs_currency": vs_currency,
        "days": str(days),
    })
    if not isinstance(data, dict):
        return f"Historical data unavailable for '{coin_id}'."

    prices = data.get("prices", [])
    if not prices:
        return "No price data available."

    # Summary stats
    vals = [p[1] for p in prices if len(p) >= 2]
    if not vals:
        return "No valid price points."

    first_ts = prices[0][0] / 1000
    last_ts = prices[-1][0] / 1000
    from datetime import datetime
    from_date = datetime.utcfromtimestamp(first_ts).strftime("%Y-%m-%d")
    to_date = datetime.utcfromtimestamp(last_ts).strftime("%Y-%m-%d")

    open_price = vals[0]
    high = max(vals)
    low = min(vals)
    close = vals[-1]
    change = close - open_price
    change_pct = (change / open_price) * 100 if open_price else 0

    lines = [
        f"📈 **{coin_id.upper()}** — {days}d ({from_date} → {to_date})",
        f"   Currency: {vs_currency.upper()}",
        f"   Data Points: {len(prices)}",
        "",
        "Summary:",
        f"   Open:  {_format_price(open_price)}",
        f"   Close: {_format_price(close)}",
        f"   High:  {_format_price(high)}",
        f"   Low:   {_format_price(low)}",
        f"   Change: {_format_price(change)} ({_format_pct(change_pct)})",
        "",
        "Recent prices (last 5):",
    ]

    for ts, price in prices[-5:]:
        dt = datetime.utcfromtimestamp(ts / 1000).strftime("%m-%d %H:%M")
        lines.append(f"   {dt} — {_format_price(price)}")

    return "\n".join(lines)


# ── Tool: get_global_stats ────────────────────────────────────────────────────

@mcp.tool()
def get_global_stats() -> str:
    """Get the overall cryptocurrency market statistics.

    Returns total market cap, 24h volume, BTC dominance, ETH dominance,
    and number of cryptocurrencies / exchanges tracked.
    """
    import math

    data = _request("global")
    if not isinstance(data, dict):
        return "Global stats unavailable."

    gd = data.get("data", {})
    if not gd:
        return "Global stats data unavailable."

    def _fmt(v: Any) -> str:
        if v is None:
            return "N/A"
        if isinstance(v, (int, float)):
            if abs(v) >= 1_000_000_000_000:
                return f"${v / 1_000_000_000_000:,.2f}T"
            elif abs(v) >= 1_000_000_000:
                return f"${v / 1_000_000_000:,.2f}B"
            elif abs(v) >= 1_000_000:
                return f"${v / 1_000_000:,.2f}M"
            return f"${v:,.0f}"
        return str(v)

    lines = ["🌐 **Global Crypto Market Stats**", ""]

    mc = gd.get("total_market_cap", {}).get("usd")
    lines.append(f"• Total Market Cap: {_fmt(mc)}")

    vol = gd.get("total_volume", {}).get("usd")
    lines.append(f"• 24h Volume: {_fmt(vol)}")

    btc_dom = gd.get("market_cap_percentage", {}).get("btc")
    if btc_dom is not None:
        lines.append(f"• BTC Dominance: {btc_dom:.1f}%")

    eth_dom = gd.get("market_cap_percentage", {}).get("eth")
    if eth_dom is not None:
        lines.append(f"• ETH Dominance: {eth_dom:.1f}%")

    coins_count = gd.get("active_cryptocurrencies")
    if coins_count:
        lines.append(f"• Active Cryptocurrencies: {coins_count:,}")

    exchanges = gd.get("markets")
    if exchanges:
        lines.append(f"• Markets/Exchanges: {exchanges:,}")

    # Volume change
    vol_change = gd.get("market_cap_change_percentage_24h_usd")
    if vol_change is not None:
        lines.append(f"• 24h Market Cap Change: {_format_pct(vol_change)}")

    return "\n".join(lines)


# ── Tool: get_coin_info ────────────────────────────────────────────────────────

@mcp.tool()
def get_coin_info(coin_id: str = "bitcoin") -> str:
    """Get detailed information about a cryptocurrency.

    Returns description, categories, links (website, explorers, reddit, twitter),
    genesis date, and origin details.

    Args:
        coin_id: CoinGecko coin ID (e.g., 'bitcoin', 'ethereum').
    """
    data = _request(f"coins/{coin_id}", {
        "localization": "false",
        "tickers": "false",
        "market_data": "false",
        "community_data": "true",
        "developer_data": "false",
        "sparkline": "false",
    })
    if not isinstance(data, dict):
        return f"Coin '{coin_id}' not found."

    lines = [
        f"ℹ️ **{data.get('name', coin_id)}** ({data.get('symbol', '').upper()})",
    ]

    genesis = data.get("genesis_date")
    if genesis:
        lines.append(f"• Genesis Date: {genesis}")

    categ = data.get("categories", [])
    if categ and categ != [""]:
        lines.append(f"• Categories: {', '.join(c for c in categ if c)}")

    # Links
    links = data.get("links", {}) or {}
    homepage = (links.get("homepage") or [None])[0]
    if homepage:
        lines.append(f"• Website: {homepage}")

    explorers = links.get("blockchain_site", [])
    real_explorers = [e for e in explorers if e]
    if real_explorers:
        lines.append(f"• Explorer: {real_explorers[0]}")

    subs = links.get("subreddit_url")
    if subs:
        lines.append(f"• Reddit: {subs}")

    twitter_screen = links.get("twitter_screen_name")
    if twitter_screen:
        lines.append(f"• Twitter/X: @{twitter_screen}")

    # Description
    desc = (data.get("description") or {}).get("en", "")
    if desc:
        clean_desc = desc.replace("\n", " ").replace("\r", "")
        if len(clean_desc) > 500:
            clean_desc = clean_desc[:500] + "..."
        lines.append(f"\n📝 {clean_desc}")

    return "\n".join(lines)


# ── Tool: get_top_gainers ─────────────────────────────────────────────────────

@mcp.tool()
def get_top_gainers(
    limit: int = 10,
    vs_currency: str = "usd",
) -> str:
    """Get the top gainers (and losers) in the cryptocurrency market over 24h.

    Returns top N coins sorted by 24h price change, with price and volume data.

    Args:
        limit: Number of results (max 30).
        vs_currency: Target currency.
    """
    limit = min(max(1, limit), 30)
    data = _request("coins/markets", {
        "vs_currency": vs_currency,
        "order": "volume_desc",
        "per_page": 50,
        "page": 1,
        "sparkline": "false",
    })
    if not isinstance(data, list):
        return "Market data unavailable."

    # Sort by 24h price change descending
    sorted_coins = sorted(
        data,
        key=lambda c: c.get("price_change_percentage_24h") or float("-inf"),
        reverse=True,
    )

    lines = [f"📊 **Top {limit} Gainers (24h)** — {vs_currency.upper()}", ""]
    for idx, coin in enumerate(sorted_coins[:limit], 1):
        name = coin.get("name", "?")
        symbol = coin.get("symbol", "?").upper()
        chg = coin.get("price_change_percentage_24h")
        price = coin.get("current_price")
        vol = coin.get("total_volume")

        chg_str = _format_pct(chg) if chg is not None else "N/A"
        price_str = _format_price(price) if price else "N/A"
        vol_str = f"${vol:,.0f}" if vol else "N/A"

        lines.append(
            f"{idx}. **{name}** ({symbol}) — {chg_str}"
        )
        lines.append(f"   Price: {price_str} | Volume: {vol_str}")

    return "\n".join(lines)


# ── Tool: convert_currency ────────────────────────────────────────────────────

@mcp.tool()
def convert_currency(
    coin_id: str = "bitcoin",
    amount: float = 1.0,
    vs_currency: str = "usd",
) -> str:
    """Convert an amount of cryptocurrency to another currency.

    Uses real-time exchange rates from CoinGecko.

    Args:
        coin_id: CoinGecko coin ID to convert FROM.
        amount: Amount of the coin (e.g., 0.5 for half a coin).
        vs_currency: Target currency to convert TO.
    """
    data = _request("simple/price", {
        "ids": coin_id,
        "vs_currencies": vs_currency,
    })
    if not isinstance(data, dict):
        return "Conversion unavailable."

    coin_data = data.get(coin_id)
    if coin_data is None:
        return f"Coin '{coin_id}' not found."

    rate = coin_data.get(vs_currency)
    if rate is None:
        return f"Exchange rate {coin_id}→{vs_currency} not available."

    converted = amount * rate
    return (
        f"💱 **{amount} {coin_id.upper()}** = **{_format_price(converted)} {vs_currency.upper()}**\n"
        f"   Rate: 1 {coin_id.upper()} = {_format_price(rate)} {vs_currency.upper()}"
    )


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
