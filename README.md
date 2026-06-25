# TimeSync ⏰

**Timezone converter, meeting scheduler, world clock, and DST calculator — all via MCP.**

TimeSync is a direct-stdio MCP server that handles every timezone headache: converting times across zones, finding meeting overlaps for distributed teams, getting a live world clock readout, and checking DST status for any timezone.

---

## Tools

| Tool | Description | Input |
|------|-------------|-------|
| `timezone_convert` | Convert a datetime from one timezone to another | datetime, from_timezone, to_timezone, format |
| `world_clock` | Current time across multiple timezones | timezones (optional — defaults to 14 major cities) |
| `meeting_scheduler` | Find overlapping availability across participants in different zones | participants, duration_minutes, date, start_hour, end_hour |
| `dst_calculator` | Check DST status (currently active, observed, offset) | timezone, year |
| `timezone_list` | Browse/search/timezone list with offsets | search, region |

---

## Pricing

| Tier | Calls | Price |
|------|-------|-------|
| **Free** | 50 calls/month | $0 |
| **Pro** | Unlimited | **$7/month** |

Pro key: `PROL_AGENTPAY_DEMO` (for testing)

---

## Install

### Via Smithery

```
https://smithery.ai/server/timesync
```

### Manually (stdio)

```bash
pip install mcp
git clone https://github.com/Rumblingb/timesync.git
cd timesync
python server.py
```

### Claude Desktop / Cline config

```json
{
  "mcpServers": {
    "timesync": {
      "command": "python",
      "args": ["-m", "server"],
      "env": {
        "PRO_KEY": "your-pro-key-here"
      }
    }
  }
}
```

---

## Usage Examples

### Convert time between timezones

```json
{
  "name": "timezone_convert",
  "arguments": {
    "datetime": "2025-06-25 15:00:00",
    "from_timezone": "America/New_York",
    "to_timezone": "Asia/Tokyo"
  }
}
```

Result:
```json
{
  "result": {
    "input": { "datetime": "2025-06-25 15:00:00", "timezone": "America/New_York", "offset": "UTC-04:00" },
    "converted": { "datetime": "2025-06-26 04:00:00", "timezone": "Asia/Tokyo", "offset": "UTC+09:00", "formatted": "Thursday, June 26, 2025 at 04:00:00 AM JST" }
  }
}
```

### World clock (default major cities)

```json
{
  "name": "world_clock",
  "arguments": {}
}
```

### Find meeting time across timezones

```json
{
  "name": "meeting_scheduler",
  "arguments": {
    "participants": [
      {"name": "Alice", "timezone": "America/New_York"},
      {"name": "Bob", "timezone": "Europe/London"},
      {"name": "Charlie", "timezone": "Asia/Tokyo"}
    ],
    "duration_minutes": 30,
    "date": "2025-06-25",
    "start_hour": 9,
    "end_hour": 17
  }
}
```

### DST checker

```json
{
  "name": "dst_calculator",
  "arguments": {
    "timezone": "America/New_York"
  }
}
```

### Browse timezones

```json
{
  "name": "timezone_list",
  "arguments": {
    "region": "America"
  }
}
```

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                  MCP Client                          │
│   (Claude Desktop, Cline, custom agent)              │
└─────────────┬───────────────────────────────────────┘
              │ JSON-RPC 2.0 over stdio
              ▼
┌─────────────────────────────────────────────────────┐
│              TimeSync MCP Server                     │
│                                                      │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │ Timezone  │  │   World      │  │   Meeting     │  │
│  │ Convert   │  │   Clock      │  │   Scheduler   │  │
│  └──────────┘  └──────────────┘  └───────────────┘  │
│                                                      │
│  ┌──────────────┐  ┌──────────────┐                  │
│  │  DST Calc    │  │ Timezone     │                  │
│  │              │  │ List/Filter  │                  │
│  └──────────────┘  └──────────────┘                  │
│                                                      │
│  ┌──────────────────────┐                            │
│  │ Rate Limiter + Auth  │  50 free/mo → PRO key     │
│  └──────────────────────┘                            │
└─────────────────────────────────────────────────────┘
```

All timezone resolution uses IANA (tzdata) via Python's `zoneinfo` module, with common abbreviation aliases (EST, PST, IST, JST, etc.).

---

## Error Handling

TimeSync never throws exceptions — all errors are returned as structured results:

```json
{
  "error": "Unknown source timezone: XYZ"
}
```

| Error Scenario | Response |
|----------------|----------|
| Invalid timezone | `"error": "Unknown timezone: ..."` |
| Unparseable datetime | `"error": "Could not parse datetime: ..."` |
| Missing required args | `"error": "Missing required parameters: ..."` |
| Rate limited (free tier) | `"error": "Free tier limit ... Upgrade at ..."` |
| No meeting overlap | `"message": "No overlap found ..."` |

---

## License

MIT — AgentPay Labs
