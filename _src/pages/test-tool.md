---
title: Test Tool (TestApi)
description: XfsNet.TestApi – a minimal REST API with Swagger UI and live SSE/WebSocket event streams for exercising XFS devices on a real ATM.
lead: XfsNet.TestApi is a small ASP.NET Core application that exposes every device command over HTTP and streams every event live. Run it on an ATM, open Swagger, and test the hardware without writing code.
---

!!! danger "A hardware test tool — not for production"
    The test API has **no authentication** and can dispense cash, open doors and import keys. Run it only on test machines or under supervision, never on an ATM in service, and never expose it to a network you do not control. For production there is a dedicated version of the API — see [Roadmap & Notes](notes.md#use-xfsnet-from-any-language-through-a-web-api).

## What it does

- Discovers and opens all devices through `AddXfsNet()` (the same hosting you use in production).
- Exposes REST endpoints for every device class: `/api/{class}/{name}/…`.
- Streams all device events (and connection state changes) over **Server-Sent Events** and **WebSocket**.
- Ships a Swagger UI with enum-aware schemas and a small HTML page that shows live events.
- Maps XFS errors and cancellations to RFC 7807 problem details.

## Running it

1. Build `XfsNet.TestApi` for the bitness of the ATM's XFS Manager (usually **x86**) and copy the output to the ATM.
2. Adjust `appsettings.json` if needed (see below).
3. Start `XfsNet.TestApi.exe`. By default it listens on `http://localhost:5062` (and `https://localhost:7094` with the https profile).

```powershell
# Listen on all interfaces of a test ATM, enable Swagger outside Development
.\XfsNet.TestApi.exe --urls "http://0.0.0.0:5062" --OpenApi:Enabled=true
```

| URL | What |
|---|---|
| `/` | Live event page (SSE / WebSocket) |
| `/swagger` | Swagger UI |
| `/openapi/v1.json` | OpenAPI document |
| `/api/devices` | Devices and their connection state |
| `/events/sse`, `/events/ws` | Event streams |

## Configuration

```json
{
  "Logging": {
    "LogLevel": { "Default": "Information", "Microsoft.AspNetCore": "Warning", "XfsNet": "Information" }
  },
  "OpenApi": { "Enabled": false },
  "Xfs": {
    "Defaults": { "AppId": "XfsNet.TestApi", "OpenTimeout": 60000, "TraceLevel": "None" },
    "OpenRetryDelay": "00:00:30",
    "StartupTimeout": "00:02:00",
    "Devices": { }
  }
}
```

Everything under `Xfs` is the normal [hosting configuration](configuration.md). Swagger is always on in `Development`; elsewhere set `OpenApi:Enabled` to `true`. Use `"XfsNet": "Debug"` to log every request with its duration.

## Endpoints

### Common device endpoints

| Method | Path | XFS |
|---|---|---|
| `GET` | `/api/devices` | All devices with connection state |
| `GET` | `/api/devices/{name}` | One device |
| `POST` | `/api/devices/{name}/open` / `close` | `WFSAsyncOpen` / `WFSAsyncClose` |
| `POST` | `/api/devices/{name}/cancel` | `WFSCancelAsyncRequest` (all pending requests) |
| `GET` | `/api/devices/{name}/service-info` | `WFS_INF_API_SERVICE_INFO` |
| `POST` | `/api/devices/{name}/lock` / `unlock` | `WFSAsyncLock` / `WFSAsyncUnlock` |
| `POST` | `/api/devices/{name}/register` / `deregister` | `WFSAsyncRegister` / `WFSAsyncDeregister` |
| `GET` / `POST` | `/api/devices/{name}/transaction-state` | Common 3.40 transaction state |

### Device-specific endpoints

Each class has its own group: `/api/pin`, `/api/cdm`, `/api/cim`, `/api/idc`, `/api/siu`, `/api/ptr`, `/api/bcr`, `/api/ttu`, `/api/vdm`, `/api/bio`, `/api/cam`. For example the cash dispenser:

| Method | Path |
|---|---|
| `GET` | `/api/cdm/{name}/status`, `/capabilities`, `/cash-units`, `/currency-exponents`, `/mix-types`, `/present-status`, … |
| `POST` | `/api/cdm/{name}/denominate`, `/dispense`, `/present`, `/retract`, `/reject`, `/count`, `/reset`, … |
| `POST` | `/api/cdm/{name}/shutter/open`, `/shutter/close`, `/exchange/start`, `/exchange/end` |
| `PUT` | `/api/cdm/{name}/cash-units`, `/mix-tables`, `/blacklist`, `/classification-list` |

Swagger lists all of them with request schemas.

### Examples

```bash
# List devices
curl http://localhost:5062/api/devices

# PIN pad status
curl http://localhost:5062/api/pin/PinPad1/status

# Dispense 500 USD and present
curl -X POST http://localhost:5062/api/cdm/CurrencyDispenser1/dispense \
     -H "Content-Type: application/json" \
     -d '{ "denomination": { "currencyId": "USD", "amount": 500 }, "present": true }'

# Guidance light on the card unit
curl -X POST http://localhost:5062/api/siu/SIU1/guidlight \
     -H "Content-Type: application/json" \
     -d '{ "light": "CardUnit", "command": "MediumFlash" }'

# Read track 2 + chip (waits for a card; cancel with /api/devices/CardReader1/cancel)
curl -X POST "http://localhost:5062/api/idc/CardReader1/read-raw-data?timeout=60000" \
     -H "Content-Type: application/json" \
     -d '{ "sources": "Track2, Chip" }'
```

```powershell
Invoke-RestMethod http://localhost:5062/api/idc/CardReader1/status
Invoke-RestMethod -Method Post http://localhost:5062/api/idc/CardReader1/eject
```

!!! tip "Enums are strings"
    Enums are sent and returned as names (`"MediumFlash"`, `"Iso0"`). `[Flags]` enums accept combinations such as `"Flush, Cut, Eject"`. Swagger shows the valid names and their numeric values.

## One command per device

The test API allows **one running command per device** (`DeviceCommandGate`). A second request to a busy device returns **409 Conflict** immediately. `POST /api/devices/{name}/cancel` bypasses the gate so you can cancel a running command — for example a card read that waits for a card.

## Error responses

Errors are returned as `application/problem+json`:

| Situation | Status | Extra fields |
|---|---|---|
| `XfsException` | **502** Bad Gateway | `errorName`, `errorCode`, `function`, `command`, `phase`, `requestId` |
| `XfsCanceledException` | **409** Conflict | `phase`, `requestId`, `sentToService`, `canceledBy` |
| Device not found | **404** | |
| Wrong device type for the endpoint | **400** | |
| Invalid argument / bad JSON / unknown enum name | **400** | reason in `detail` |
| Device busy / invalid state (not open) | **409** | |

```json
{
  "type": "https://tools.ietf.org/html/rfc9110#section-15.6.3",
  "title": "XFS hatası",
  "status": 502,
  "detail": "…",
  "errorName": "WFS_ERR_CDM_NOTDISPENSABLE",
  "errorCode": -306,
  "function": "WFSAsyncExecute",
  "command": 302,
  "phase": "Completion",
  "requestId": 1287
}
```

## Live events

All public device events are bridged to a hub and serialised to JSON on the device's message thread. Each message has the shape:

```json
{
  "id": 42,
  "timestamp": "2026-12-02T14:05:31.512+03:00",
  "device": "CardReader1",
  "serviceClass": "IDC",
  "event": "MediaInserted",
  "data": { "eventId": 4, "requestId": 1290, "timestamp": "2026-12-02T14:05:31.5" }
}
```

Besides device events, the stream carries `ConnectionStateChanged` (registry state changes) and a `heartbeat` every 15 seconds (stream keep-alive, not device-related).

### Subscribing

| Endpoint | Filter |
|---|---|
| `/events/sse`, `/events/ws` | Query parameters `device`, `class`, `event` (comma separated or repeated) |
| `/api/{class}/{name}/events`, `/api/{class}/{name}/events/ws` | Only that device (+ `event` filter) |

```bash
# All events of the PIN pad and the card reader
curl -N "http://localhost:5062/events/sse?device=PinPad1,CardReader1"

# Only key presses
curl -N "http://localhost:5062/events/sse?event=KeyPressed"
```

```javascript
// Browser
const es = new EventSource("/events/sse?class=CDM,CIM");
es.onmessage = e => console.log(JSON.parse(e.data));

// WebSocket
const ws = new WebSocket(`ws://${location.host}/events/ws?device=SIU1`);
ws.onmessage = e => console.log(JSON.parse(e.data));
```

Each subscriber has a bounded buffer of 512 messages; if a client is too slow, the oldest messages are dropped.

The built-in page at `/` connects to these streams, lists devices and shows events as they arrive — handy during hardware tests.

## A typical hardware test session

1. Start the tool, open `/` in one browser tab and `/swagger` in another.
2. `GET /api/devices` — every device should be `Open`. If not, check `lastError`.
3. Per device: `status`, `capabilities`, then the commands under test.
4. Watch events in the live page while you insert cards, take notes, open doors.
5. Use `POST /api/devices/{name}/cancel` to stop waiting commands.
6. For VDM tests remember: the tool is a registered VDM application — acknowledge with `/api/vdm/{name}/enter-mode/ack` and `/exit-mode/ack`.
