---
title: Introduction
description: What XfsNet is, what problem it solves and how it fits into ATM software.
lead: XfsNet is a .NET native library for CEN/XFS. It lets .NET applications talk to self-service devices — PIN pads, cash dispensers, card readers, printers and more — through C# objects instead of the raw C API.
---

## What is CEN/XFS?

**CEN/XFS** (eXtensions for Financial Services, CWA 16926) is the standard API that ATMs and kiosks use to control their peripherals. Every vendor ships *service providers* (SPs) for its hardware, and applications talk to them through the XFS Manager, `msxfs.dll`, on Windows.

The XFS API is a C API built around Win32 concepts:

- asynchronous requests (`WFSAsyncExecute`, `WFSAsyncGetInfo`, …) that complete by posting a **window message** to an `HWND`,
- results delivered in a `WFSRESULT` buffer that must be released with `WFSFreeResult`,
- hundreds of packed C structures with pointers, null-terminated string lists and version-dependent sizes,
- execute, service, user and system **events** delivered as more window messages.

Getting all of this right from .NET — threading, memory ownership, struct layouts, version differences — is a significant amount of delicate code. XfsNet does it once.

## What XfsNet gives you

XfsNet is a **.NET native XFS library**: it works directly with the standard XFS Manager (no COM, no ActiveX, no vendor middleware) and exposes everything as idiomatic .NET:

| XFS concept | XfsNet |
|---|---|
| `WFSOpen` / `WFSRegister` / `WFSLock` | `OpenAsync()`, `RegisterAsync()`, `LockAsync()` on `IXfsDevice` |
| `WFS_INF_*` (GetInfo) | `GetStatusAsync()`, `GetCapabilitiesAsync()`, … returning records |
| `WFS_CMD_*` (Execute) | `DispenseAsync()`, `GetPinAsync()`, `ReadRawDataAsync()`, … returning `XfsCommand<T>` |
| `WFS_xxx_COMPLETE` message | completion of the `XfsCommand` (`await cmd`) |
| Request ID returned by `WFSAsyncXxx` | `await cmd.Accepted`, `cmd.RequestId` |
| `WFSCancelAsyncRequest` | `CancellationToken`, `cmd.RequestCancel()`, `device.CancelAll()` |
| `WFS_EXECUTE_EVENT`, `WFS_SERVICE_EVENT`, … | typed C# events (`KeyPressed`, `ItemsTaken`, `DeviceStatusChanged`, …) |
| `hResult` error codes | `XfsException` / `XfsCanceledException` |
| `WFSVERSION` negotiation | `XfsVersion`, `XfsVersionRange`, `NegotiatedVersion` |
| `LOGICAL_SERVICES` configuration | automatic discovery in `AddXfsNet()` |

```csharp
using XfsNet.Core;
using XfsNet.PinPad;
using XfsNet.PinPad.Models;

using var pin = IPinPadDevice.Create("PinPad1", new XfsDeviceOptions { AppId = "MyAtmApp" });

pin.KeyPressed += (_, e) => Console.WriteLine($"Key: {e.Key.Character?.ToString() ?? "*"} {e.Completion}");
pin.DeviceStatusChanged += (_, e) => Console.WriteLine($"Device state: {e.State}");

await pin.OpenAsync();                        // WFSStartUp + WFSAsyncOpen + WFSAsyncRegister
PinStatus status = await pin.GetStatusAsync(); // WFS_INF_PIN_STATUS
PinCapabilities caps = await pin.GetCapabilitiesAsync();

var entry = await pin.GetPinAsync(new PinEntryRequest { MinLength = 4, MaxLength = 6, AutoEnd = true });
```

## Design principles

### A wrapper, not a framework

XfsNet is deliberately a **pure XFS wrapper**. One method call is one XFS request — nothing more:

- it does **not** read capabilities behind your back before a command,
- it does **not** retry, cache, reorder, or reset devices,
- it does **not** acknowledge VDM requests automatically,
- it does **not** decide what to do after a hardware error.

Anything that requires touching the XFS API itself (memory, structure layouts, matching results to requests) belongs to XfsNet. Anything that involves a **decision or a sequence** belongs to the layer above it — typically a *hardware abstraction layer* (HAL) in your ATM application.

!!! tip "Why this matters"
    In financial devices the dangerous bugs are the "helpful" ones: an automatic retry of a dispense, a silent reset that clears a jam report, an event acknowledged before the application has closed its sessions. Keeping the wrapper literal makes behaviour predictable and auditable.

### Idiomatic .NET at the edges

- **Records** for status, capabilities and request/response data, with `init` properties and sensible defaults.
- **Enums** (and `[Flags]` enums) for every XFS constant set, plus `*Constants` classes with the original `WFS_*` names when you need the raw value.
- **`XfsCommand<T>`** for every request, awaitable and cancellable.
- **C# events** with `EventArgs` that carry the XFS header (`EventId`, `RequestId`, `Timestamp`, …).
- **Interfaces** (`IPinPadDevice`, `ICashDispenserDevice`, …) as the only public surface, which makes your code mockable.

### Safety first

- Results are copied into managed objects and XFS memory is released by the library — you never handle native buffers.
- Version-dependent structures are read according to the **negotiated** service version, so an older SP's shorter structure is never over-read.
- Sensitive data — PIN blocks, keys, entered data, track data — is **never logged**.

## Supported environment

| | |
|---|---|
| Runtime | .NET 10, `net10.0-windows` (with Windows Forms) |
| .NET Framework | A .NET Standard version is coming soon — see [Roadmap & Notes](notes.md#a-netstandard-version-for-net-framework-projects-is-coming) |
| XFS API | CEN/XFS 3.x via `msxfs.dll` / `xfs_conf.dll` |
| Service versions | 3.00 – 3.40 by default (BCR 3.10 – 3.40, BIO 3.40) |
| Process architecture | x86 or x64 — must match the installed `msxfs.dll` (usually **x86** on ATMs) |
| Device classes | PIN, CDM, CIM, IDC, SIU, PTR, BCR, TTU, VDM, BIO, CAM |

The XFS service classes CHK, DEP, ALM, CEU, CRD and IPM are known to the library (`XfsServiceClass`) but not implemented yet; hosting skips them with a log entry.

## Where to go next

<div class="cards">
  <a class="card" href="getting-started.html"><h4>Quick start →</h4><p>Reference the libraries, configure the host and open your first device.</p></a>
  <a class="card" href="architecture.html"><h4>Architecture →</h4><p>Projects, public surface and how a request travels through the library.</p></a>
  <a class="card" href="commands.html"><h4>XFS commands →</h4><p>The <code>XfsCommand&lt;T&gt;</code> contract in detail.</p></a>
  <a class="card" href="test-tool.html"><h4>Test tool →</h4><p>Exercise devices on a real ATM through REST, Swagger and live event streams.</p></a>
</div>

## Contact

Questions, feedback or interest in the production API: {{contact}}.
