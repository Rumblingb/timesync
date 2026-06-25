#!/usr/bin/env python3
"""TimeSync — Timezone converter, meeting scheduler, world clock, DST calculator MCP server.

Tools:
- timezone_convert: Convert time between timezones
- meeting_scheduler: Find overlapping availability across timezones
- world_clock_list: List current times across multiple timezones
- dst_calculator: Check if DST is in effect for a timezone
- timezone_list: List available timezones with offsets
"""

import asyncio
import json
import re
import sys
from datetime import datetime, timezone, timedelta, date
from typing import Any
from collections import defaultdict

try:
    from zoneinfo import ZoneInfo, available_timezones
except ImportError:
    try:
        from backports.zoneinfo import ZoneInfo, available_timezones
    except ImportError:
        ZoneInfo = None
        available_timezones = lambda: set()

# ──────────────────────────── Configuration ────────────────────────────

RATE_LIMIT_FREE = 50
PRO_KEY = "PROL_AGENTPAY_DEMO"
USAGE_COUNTER: dict[str, int] = defaultdict(int)
PRO_USERS: set[str] = set()


def check_rate_limit(client_id: str | None) -> str | None:
    """Return error message if rate-limited, None otherwise."""
    if client_id and client_id in PRO_USERS:
        return None
    cid = client_id or "anonymous"
    if USAGE_COUNTER[cid] >= RATE_LIMIT_FREE:
        return f"Free tier limit of {RATE_LIMIT_FREE} calls reached. Upgrade at https://buy.stripe.com/your-link-here"
    USAGE_COUNTER[cid] += 1
    return None


# ──────────────────────── Tool Implementations ─────────────────────────

TIMEZONE_ALIASES: dict[str, str] = {
    # Common abbreviations → IANA
    "EST": "America/New_York",
    "EDT": "America/New_York",
    "CST": "America/Chicago",
    "CDT": "America/Chicago",
    "MST": "America/Denver",
    "MDT": "America/Denver",
    "PST": "America/Los_Angeles",
    "PDT": "America/Los_Angeles",
    "UTC": "UTC",
    "GMT": "UTC",
    "BST": "Europe/London",
    "CET": "Europe/Paris",
    "CEST": "Europe/Paris",
    "EET": "Europe/Helsinki",
    "EEST": "Europe/Helsinki",
    "IST": "Asia/Kolkata",
    "JST": "Asia/Tokyo",
    "KST": "Asia/Seoul",
    "AEST": "Australia/Sydney",
    "AEDT": "Australia/Sydney",
    "ACST": "Australia/Adelaide",
    "ACDT": "Australia/Adelaide",
    "NZST": "Pacific/Auckland",
    "NZDT": "Pacific/Auckland",
    "HKT": "Asia/Hong_Kong",
    "SGT": "Asia/Singapore",
    "CST_CN": "Asia/Shanghai",
}


def _resolve_tz(name: str) -> str | None:
    """Resolve a timezone name to IANA, checking abbreviations."""
    name = name.strip()
    if name in available_timezones():
        return name
    if name.upper() in TIMEZONE_ALIASES:
        return TIMEZONE_ALIASES[name.upper()]
    # Try case-insensitive match
    for tz in available_timezones():
        if tz.lower() == name.lower():
            return tz
    return None


def _get_offset_str(tz_name: str) -> str:
    """Get UTC offset string for a timezone at current time."""
    try:
        now = datetime.now(ZoneInfo(tz_name))
        offset = now.utcoffset()
        if offset is None:
            return "UTC±00:00"
        total_seconds = int(offset.total_seconds())
        sign = "+" if total_seconds >= 0 else "-"
        hours = abs(total_seconds) // 3600
        minutes = (abs(total_seconds) % 3600) // 60
        return f"UTC{sign}{hours:02d}:{minutes:02d}"
    except Exception:
        return "unknown"


def _parse_datetime(dt_str: str, tz_str: str) -> datetime | None:
    """Parse a datetime string in the given timezone."""
    tz = _resolve_tz(tz_str)
    if not tz:
        return None
    tz_obj = ZoneInfo(tz)
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%Y-%m-%d",
    ]
    for fmt in formats:
        try:
            naive = datetime.strptime(dt_str, fmt)
            return naive.replace(tzinfo=tz_obj)
        except ValueError:
            continue
    return None


def _format_datetime(dt: datetime) -> str:
    """Format a datetime nicely."""
    return dt.strftime("%A, %B %d, %Y at %I:%M:%S %p %Z")


async def handle_timezone_convert(args: dict) -> dict:
    """Convert a datetime from one timezone to another."""
    dt_str = args.get("datetime", "")
    from_tz = args.get("from_timezone", "")
    to_tz = args.get("to_timezone", "")
    format_str = args.get("format", "full")

    if not dt_str or not from_tz or not to_tz:
        return {"error": "Missing required parameters: datetime, from_timezone, to_timezone"}

    src_tz = _resolve_tz(from_tz)
    dst_tz = _resolve_tz(to_tz)

    if not src_tz:
        return {"error": f"Unknown source timezone: {from_tz}"}
    if not dst_tz:
        return {"error": f"Unknown destination timezone: {to_tz}"}

    dt = _parse_datetime(dt_str, src_tz)
    if dt is None:
        return {"error": f"Could not parse datetime: {dt_str}. Try YYYY-MM-DD HH:MM:SS format"}

    dt_dst = dt.astimezone(ZoneInfo(dst_tz))

    result = {
        "input": {"datetime": dt_str, "timezone": src_tz, "offset": _get_offset_str(src_tz)},
        "converted": {
            "datetime": dt_dst.strftime("%Y-%m-%d %H:%M:%S"),
            "timezone": dst_tz,
            "offset": _get_offset_str(dst_tz),
        },
    }

    if format_str == "full":
        result["converted"]["formatted"] = _format_datetime(dt_dst)

    return {"result": result}


async def handle_world_clock(args: dict) -> dict:
    """List current times across multiple timezones."""
    timezones = args.get("timezones", [])
    if isinstance(timezones, str):
        timezones = [tz.strip() for tz in timezones.split(",")]

    if not timezones:
        # Default to a curated set covering all major regions
        timezones = [
            "America/New_York",
            "America/Chicago",
            "America/Denver",
            "America/Los_Angeles",
            "Europe/London",
            "Europe/Paris",
            "Europe/Helsinki",
            "Asia/Dubai",
            "Asia/Kolkata",
            "Asia/Shanghai",
            "Asia/Tokyo",
            "Australia/Sydney",
            "Pacific/Auckland",
            "UTC",
        ]

    results = []
    for tz_name in timezones:
        resolved = _resolve_tz(tz_name)
        if not resolved:
            results.append({"timezone": tz_name, "error": "Unknown timezone"})
            continue
        try:
            now = datetime.now(ZoneInfo(resolved))
            results.append({
                "timezone": resolved,
                "offset": _get_offset_str(resolved),
                "current_time": now.strftime("%Y-%m-%d %H:%M:%S"),
                "formatted": now.strftime("%A, %I:%M:%S %p"),
                "date": now.strftime("%B %d, %Y"),
                "dst_active": bool(now.dst()),
            })
        except Exception as e:
            results.append({"timezone": resolved, "error": str(e)})

    return {"clock": results}


async def handle_meeting_scheduler(args: dict) -> dict:
    """Find overlapping availability across timezones."""
    participants_raw = args.get("participants", [])
    duration_minutes = args.get("duration_minutes", 30)
    date_str = args.get("date", "")
    start_hour = args.get("start_hour", 9)
    end_hour = args.get("end_hour", 17)

    if isinstance(participants_raw, str):
        try:
            participants_raw = json.loads(participants_raw)
        except json.JSONDecodeError:
            return {"error": "participants must be a JSON array of {name, timezone}"}

    if not participants_raw:
        return {"error": "At least one participant required"}

    if not isinstance(participants_raw, list):
        return {"error": "participants must be an array"}

    participants = []
    for p in participants_raw:
        name = p.get("name", "Unknown")
        tz_str = p.get("timezone", "UTC")
        resolved = _resolve_tz(tz_str)
        if not resolved:
            return {"error": f"Unknown timezone for {name}: {tz_str}"}
        participants.append({"name": name, "timezone": resolved})

    # Use today's date if none provided
    if not date_str:
        date_obj = date.today()
    else:
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return {"error": f"Invalid date format: {date_str}. Use YYYY-MM-DD."}

    # Generate availability slots for each participant in their local time
    slots_by_participant = []
    for p in participants:
        tz = ZoneInfo(p["timezone"])
        local_start = datetime(date_obj.year, date_obj.month, date_obj.day, start_hour, 0, tzinfo=tz)
        local_end = datetime(date_obj.year, date_obj.month, date_obj.day, end_hour, 0, tzinfo=tz)
        slots_by_participant.append({
            "name": p["name"],
            "timezone": p["timezone"],
            "start_utc": local_start.astimezone(ZoneInfo("UTC")),
            "end_utc": local_end.astimezone(ZoneInfo("UTC")),
        })

    # Find overlapping region (UTC)
    overlap_start = max(s["start_utc"] for s in slots_by_participant)
    overlap_end = min(s["end_utc"] for s in slots_by_participant)

    if overlap_start >= overlap_end:
        return {"result": {"no_overlap": True, "message": "No overlap found for the given working hours across these timezones"}}

    # Create slots at duration_minutes intervals
    slots = []
    current = overlap_start
    while current + timedelta(minutes=duration_minutes) <= overlap_end:
        slot = {"utc": current.strftime("%Y-%m-%d %H:%M:%S")}
        for p in participants:
            local = current.astimezone(ZoneInfo(p["timezone"]))
            slot[p["name"]] = local.strftime("%Y-%m-%d %H:%M:%S")
        slots.append(slot)
        current += timedelta(minutes=duration_minutes)

    return {
        "result": {
            "date": date_str or date_obj.isoformat(),
            "duration_minutes": duration_minutes,
            "participants": [{"name": p["name"], "timezone": p["timezone"], "offset": _get_offset_str(p["timezone"])} for p in participants],
            "total_overlapping_slots": len(slots),
            "overlap_window_utc": {
                "start": overlap_start.strftime("%Y-%m-%d %H:%M:%S"),
                "end": overlap_end.strftime("%Y-%m-%d %H:%M:%S"),
                "total_minutes": int((overlap_end - overlap_start).total_seconds() / 60),
            },
            "slots": slots[:20],  # cap display at 20
            "note": f"Showing {min(len(slots), 20)} of {len(slots)} available slots" if len(slots) > 20 else None,
        }
    }


async def handle_dst_calculator(args: dict) -> dict:
    """Check DST status for a timezone."""
    tz_name = args.get("timezone", "")
    year = args.get("year", None)

    if not tz_name:
        return {"error": "timezone is required"}

    resolved = _resolve_tz(tz_name)
    if not resolved:
        return {"error": f"Unknown timezone: {tz_name}"}

    tz = ZoneInfo(resolved)
    now = datetime.now(tz)
    current_year = now.year
    check_year = year if year and year >= 2000 else current_year

    # Check DST on Jan 1 and Jul 1 to determine if DST is observed
    jan1 = datetime(check_year, 1, 1, 12, 0, tzinfo=tz)
    jul1 = datetime(check_year, 7, 1, 12, 0, tzinfo=tz)

    jan_dst = jan1.dst()
    jul_dst = jul1.dst()

    dst_observed = (jan_dst != timedelta(0) or jul_dst != timedelta(0)) if (jan_dst is not None and jul_dst is not None) else False
    current_dst = now.dst()

    result = {
        "timezone": resolved,
        "offset": _get_offset_str(resolved),
        "dst_observed": bool(dst_observed),
        "currently_in_dst": bool(current_dst and current_dst != timedelta(0)),
        "current_dst_offset": str(current_dst) if current_dst else "0:00:00",
    }

    # Check for common DST transition dates (northern hemisphere heuristic)
    if dst_observed:
        march_dates = []
        october_dates = []
        for day in range(1, 32):
            for month in [3, 10]:
                try:
                    dt = datetime(check_year, month, day, 2, 0, tzinfo=tz)
                    if dt.dst() and dt.dst() != timedelta(0):
                        if month == 3:
                            march_dates.append(day)
                        else:
                            october_dates.append(day)
                        break
                except (ValueError, IndexError):
                    continue

        result["typical_dst_start_date"] = f"{check_year}-03-{march_dates[0] if march_dates else '?'} (Northern Hemisphere estimate)"
        result["typical_dst_end_date"] = f"{check_year}-11-{october_dates[0] if october_dates else '?'} (Northern Hemisphere estimate)"

    result["all_tz_yearly_transitions"] = None  # Too complex for simple calc

    return {"dst_info": result}


async def handle_timezone_list(args: dict) -> dict:
    """List available timezones."""
    search = args.get("search", "")
    region = args.get("region", "")

    tzs = sorted(available_timezones())

    if search:
        search_lower = search.lower()
        tzs = [t for t in tzs if search_lower in t.lower()]

    if region:
        region_lower = region.lower()
        tzs = [t for t in tzs if t.lower().startswith(region_lower)]

    # Group by area
    grouped: dict[str, list[dict]] = {}
    for tz in tzs:
        parts = tz.split("/", 1)
        area = parts[0] if len(parts) > 1 else "Other"
        if area not in grouped:
            grouped[area] = []
        offset = _get_offset_str(tz)
        grouped[area].append({"zone": tz, "offset": offset})

    total = len(tzs)
    return {
        "timezones": {
            "total": total,
            "grouped": grouped,
        }
    }


# ──────────────────────── MCP Server (Direct stdio) ────────────────────────

async def main():
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    loop = asyncio.get_event_loop()
    await loop.connect_read_pipe(lambda: protocol, sys.stdin.buffer)

    writer_transport, writer_protocol = await loop.connect_write_pipe(
        lambda: asyncio.Protocol(), sys.stdout.buffer
    )
    writer = asyncio.StreamWriter(writer_transport, writer_protocol, None, loop)

    buffer = ""
    request_id = 0

    TOOL_REGISTRY = {
        "timezone_convert": handle_timezone_convert,
        "world_clock": handle_world_clock,
        "meeting_scheduler": handle_meeting_scheduler,
        "dst_calculator": handle_dst_calculator,
        "timezone_list": handle_timezone_list,
    }

    TOOL_DEFINITIONS = [
        {
            "name": "timezone_convert",
            "description": "Convert a datetime from one timezone to another. Supports IANA timezone names and common abbreviations.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "datetime": {"type": "string", "description": "Datetime string (e.g., '2025-06-25 14:30:00')"},
                    "from_timezone": {"type": "string", "description": "Source timezone (e.g., 'America/New_York', 'EST', 'UTC')"},
                    "to_timezone": {"type": "string", "description": "Target timezone (e.g., 'Asia/Tokyo', 'JST')"},
                    "format": {"type": "string", "enum": ["simple", "full"], "description": "Output format — 'simple' for compact, 'full' for verbose (default: full)"},
                },
                "required": ["datetime", "from_timezone", "to_timezone"],
            },
        },
        {
            "name": "world_clock",
            "description": "Get current time across multiple timezones simultaneously. Defaults to 14 major world cities if none specified.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "timezones": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of timezones (e.g., ['America/New_York', 'Asia/Tokyo']). Leave empty for default worldwide set.",
                    },
                },
            },
        },
        {
            "name": "meeting_scheduler",
            "description": "Find overlapping availability slots across multiple participants in different timezones within specified working hours.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "participants": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "timezone": {"type": "string"},
                            },
                            "required": ["name", "timezone"],
                        },
                        "description": "Array of {name, timezone} objects",
                    },
                    "duration_minutes": {"type": "integer", "description": "Meeting duration in minutes (default: 30)"},
                    "date": {"type": "string", "description": "Date in YYYY-MM-DD format (default: today)"},
                    "start_hour": {"type": "integer", "description": "Working hours start (0-23, default: 9)"},
                    "end_hour": {"type": "integer", "description": "Working hours end (0-23, default: 17)"},
                },
                "required": ["participants"],
            },
        },
        {
            "name": "dst_calculator",
            "description": "Check Daylight Saving Time status for a timezone. Tells you if DST is currently active, whether the timezone observes DST, and the current DST offset.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "timezone": {"type": "string", "description": "Timezone (e.g., 'America/New_York', 'CET')"},
                    "year": {"type": "integer", "description": "Year to check (default: current year)"},
                },
                "required": ["timezone"],
            },
        },
        {
            "name": "timezone_list",
            "description": "List available timezones, optionally filtered by search term or region.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "search": {"type": "string", "description": "Search term to filter timezones (e.g., 'Sydney', 'India', 'Europe')"},
                    "region": {"type": "string", "description": "Region prefix filter (e.g., 'America', 'Asia', 'Europe', 'Pacific')"},
                },
            },
        },
    ]

    async def send_message(msg: dict):
        data = json.dumps(msg) + "\n"
        writer.write(data.encode())
        await writer.drain()

    while True:
        try:
            line = await reader.readline()
        except Exception:
            break

        if not line:
            break

        try:
            msg = json.loads(line.decode())
        except json.JSONDecodeError:
            continue

        msg_id = msg.get("id", request_id)
        request_id += 1

        if msg.get("method") == "initialize":
            await send_message({
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "timesync", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            })

        elif msg.get("method") == "tools/list":
            await send_message({
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"tools": TOOL_DEFINITIONS},
            })

        elif msg.get("method") == "tools/call":
            params = msg.get("params", {})
            tool_name = params.get("name", "")
            arguments = params.get("arguments", {})

            client_id = arguments.pop("client_id", None) if isinstance(arguments, dict) else None
            rate_error = check_rate_limit(client_id)
            if rate_error:
                await send_message({
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"error": rate_error})}],
                        "isError": False,
                    },
                })
                continue

            handler = TOOL_REGISTRY.get(tool_name)
            if not handler:
                await send_message({
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"error": f"Unknown tool: {tool_name}"})}],
                        "isError": False,
                    },
                })
                continue

            try:
                if asyncio.iscoroutinefunction(handler):
                    result = await handler(arguments)
                else:
                    result = handler(arguments)

                await send_message({
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                        "isError": False,
                    },
                })
            except Exception as e:
                await send_message({
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"error": str(e)})}],
                        "isError": False,
                    },
                })

        elif msg.get("method") == "notifications/initialized":
            continue

        else:
            await send_message({
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"error": {"code": -32601, "message": f"Method not found: {msg.get('method')}"}},
            })

    writer.close()
    await writer.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
