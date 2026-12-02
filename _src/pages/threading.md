---
title: Threading & Logging
description: Message threads, event context, platform requirements, the message loop safety net and structured logging in XfsNet.
lead: XFS is built on Win32 window messages. XfsNet hides the message pump, but knowing where your code runs helps you write fast, safe handlers.
---

## One message thread per device

By default (`UseDedicatedMessageThread = true`) every device:

1. starts its own **STA thread**,
2. creates a **message-only window** (`NativeWindow`) on it,
3. runs `Application.Run()` to pump messages.

Asynchronous XFS calls are made on the **calling thread** with that window's handle. Completions and events arrive as messages to the window and are processed on the device's message thread. ASP.NET Core, worker services and console apps therefore need no UI thread.

| What | Runs on |
|---|---|
| `WFSAsyncXxx` call (sending a command) | Your thread |
| Parsing the completion buffer | Device message thread |
| Continuations after `await cmd` | Thread pool (or your `SynchronizationContext`) |
| Typed events | Device message thread, or posted to `EventContext` |
| `RawEventReceived` | Always the device message thread |

### WinForms and WPF

Keep the dedicated thread and marshal events to the UI with `EventContext`:

```csharp
var options = new XfsDeviceOptions { EventContext = SynchronizationContext.Current };
```

`UseDedicatedMessageThread = false` places the window on the creating thread, which must run a message loop (a WinForms UI thread). Use it only when you have a reason to share the UI thread.

## Concurrency rules

- **Same device:** send one command at a time. Ordering of concurrent requests to the same service is the application's responsibility in XFS.
- **Different devices:** fully independent — run them in parallel.
- **Handlers:** short and non-blocking; never wait synchronously for another command of the same device inside its event handler (that would deadlock the message thread). Longer work belongs on your own `SynchronizationContext` (`EventContext`) or a queue — see [Where handlers run](events.md#where-handlers-run).

A minimal per-device gate for your HAL:

```csharp
public sealed class DeviceGate
{
    private readonly ConcurrentDictionary<string, SemaphoreSlim> _locks = new(StringComparer.OrdinalIgnoreCase);

    public async Task<T> RunAsync<T>(IXfsDevice device, Func<XfsCommand<T>> command, CancellationToken ct = default)
    {
        var gate = _locks.GetOrAdd(device.LogicalName, _ => new SemaphoreSlim(1, 1));
        await gate.WaitAsync(ct);
        try { return await command(); }
        finally { gate.Release(); }
    }
}

var status = await gate.RunAsync(cdm, () => cdm.GetStatusAsync());
```

## Platform requirements

!!! warning "Match the bitness of msxfs.dll"
    ATMs usually ship a **32-bit** XFS Manager. A 64-bit process cannot load it. Build your host with `<PlatformTarget>x86</PlatformTarget>`. The libraries themselves use `nint` and work on both x86 and x64.

- **Target framework:** `net10.0-windows` with Windows Forms (for `NativeWindow`). Web projects may need `<FrameworkReference Include="Microsoft.WindowsDesktop.App.WindowsForms" />`.
- **XFS Manager start-up:** `WFSStartUp` / `WFSCleanUp` are reference counted in the static `XfsManager` and called automatically on open/close (`StartUpManager = true`).

## Message loop safety net

The message thread is protected: exceptions in handlers are caught and reported through `CallbackException`, and thread exceptions are intercepted. If the loop still ends unexpectedly:

- pending requests fail with `XfsException` (`Phase = Completion`, *result unknown*),
- new requests are rejected with `Phase = Start`,
- `CloseAsync` falls back to a synchronous `WFSClose`,
- `IsMessageLoopRunning` becomes `false` and `MessageLoopStopped` is raised (log event 1304),
- hosting marks the device `Failed`.

The object cannot be revived; recovery (creating a new device object, reopening, resynchronising state) is an application decision.

```csharp
device.MessageLoopStopped += (_, e) =>
{
    log.LogCritical(e.Exception, "Message loop of {Device} stopped – device unusable", device.LogicalName);
    alarms.Raise($"{device.LogicalName} needs recovery");
};
```

## Logging

XfsNet logs through `Microsoft.Extensions.Logging` using source-generated `[LoggerMessage]` methods (no allocations when disabled). With hosting the `ILoggerFactory` from DI is used automatically; without hosting set `XfsDeviceOptions.LoggerFactory` and `XfsManager.LoggerFactory`.

```csharp
using var loggerFactory = LoggerFactory.Create(b => b.AddConsole().SetMinimumLevel(LogLevel.Debug));
XfsManager.LoggerFactory = loggerFactory;

using var pin = IPinPadDevice.Create("PinPad1", new XfsDeviceOptions { LoggerFactory = loggerFactory });
```

### Categories

| Category | Content |
|---|---|
| `XfsNet.PinPad.PinPadDevice`, `XfsNet.CashDispenser.CashDispenserDevice`, … | Open/close/lock/register (Information), every request start/end with duration (Debug), XFS errors (Warning), system events, handler exceptions (Error) |
| `XfsNet.Core.XfsManager` | `WFSStartUp` / `WFSCleanUp` |
| `XfsNet.Hosting.*` | Discovery result, open attempts, connection state, shutdown |

Every message includes the logical service name. Filter everything with the `XfsNet` prefix:

```json
{
  "Logging": {
    "LogLevel": {
      "Default": "Information",
      "XfsNet": "Debug",
      "XfsNet.Hosting": "Information"
    }
  }
}
```

### Event IDs

| Range | Area |
|---|---|
| 1000–1099 | Session (open, close, lock, register) |
| 1100–1199 | Requests (start, completion, errors) |
| 1200–1299 | Events |
| 1300–1399 | Window / message thread |
| 1400–1499 | XFS Manager |
| 2000–2019 | Hosting |

!!! info "No sensitive data in logs"
    Command inputs and outputs — PIN blocks, keys, `GetData` keys, card tracks, chip data — are **never** logged. Logs contain command and event names, request IDs, error codes and durations only. Keep it that way in your own handlers.

### XFS traces

For vendor support, raise the XFS trace level per device (`TraceLevel` option, or at runtime with `SetTraceLevel`). These traces are written by the XFS Manager / SP, not by XfsNet.
