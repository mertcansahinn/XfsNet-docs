---
title: Events
description: How XFS execute, service, user, system and timer events become typed C# events, and how to handle them safely.
lead: XFS reports what happens on a device through window messages. XfsNet turns every one of them into a typed C# event with the XFS header attached.
---

## Event classes

| XFS event class | Typical use | In XfsNet |
|---|---|---|
| `WFS_EXECUTE_EVENT` | Progress of a running command (key pressed, note error, insert card) | Device events such as `KeyPressed`, `NoteError`, `InsertCard` — `RequestId` = the command's request ID |
| `WFS_SERVICE_EVENT` | Things that happen outside a command (items taken, threshold reached) | Device events such as `ItemsTaken`, `CashUnitThreshold`, `MediaRemoved` |
| `WFS_USER_EVENT` | Operator attention needed (thresholds in some classes) | Device events |
| `WFS_SYSTEM_EVENT` | Device status, hardware/software errors, version errors, lock requests | Common events on `IXfsDevice` |
| `WFS_TIMER_EVENT` | `WFMSetTimer` elapsed | `TimerElapsed` |

Events are delivered only for the classes the device is registered for. By default `AutoRegisterEvents = true` and `EventClasses = All`, so you receive everything after `OpenAsync`.

## Subscribing

```csharp
using var cdm = ICashDispenserDevice.Create("CurrencyDispenser1");

cdm.ItemsPresented += (_, e) => screen.Show("TakeYourCash");
cdm.ItemsTaken     += (_, e) => log.LogInformation("Cash taken at {Position}", e.Position);
cdm.CashUnitThreshold += (_, e) => maintenance.Notify(e);
cdm.DeviceStatusChanged += (_, e) => log.LogWarning("CDM state: {State}", e.State);
cdm.HardwareError += (_, e) => log.LogError("CDM hardware error, action {Action}", e.Action);

await cdm.OpenAsync();
```

Every typed event args class derives from `XfsEventArgs`, which carries the XFS header:

| Property | Meaning |
|---|---|
| `EventId` | XFS event code (`WFS_EXEE_*`, `WFS_SRVE_*`, …) |
| `HService` | Service handle of the session |
| `RequestId` | For execute events: the request ID of the command that raised it |
| `HResult` | Result code carried by the event |
| `Timestamp` | Time set by the SP (`DateTime.MinValue` if empty) |

## Common system events (`IXfsDevice`)

| Event | XFS | Args |
|---|---|---|
| `DeviceStatusChanged` | `WFS_SYSE_DEVICE_STATUS` | `XfsDeviceStatusEventArgs` — `State` (new state only), `PhysicalName`, `WorkstationName` |
| `HardwareError`, `SoftwareError`, `UserError`, `FraudAttempt` | `WFS_SYSE_*_ERROR`, `WFS_SYSE_FRAUD_ATTEMPT` | `XfsErrorEventArgs` — `LogicalName`, `PhysicalName`, `AppId`, `Action`, `Description` |
| `UndeliverableMessage` | `WFS_SYSE_UNDELIVERABLE_MSG` | `XfsUndeliverableMessageEventArgs` |
| `AppDisconnected` | `WFS_SYSE_APP_DISCONNECT` | `XfsAppDisconnectEventArgs` |
| `VersionError` | `WFS_SYSE_VERSION_ERROR` | `XfsVersionErrorEventArgs` — `Version` |
| `LockRequested` | `WFS_SYSE_LOCK_REQUESTED` | another application asks for the lock |
| `ErrorInfo` | `WFS_EXEE_API_ERROR_INFO` | `XfsErrorInfoEventArgs` — `Entries` (extra description before an error completion) |
| `TimerElapsed` | `WFS_TIMER_EVENT` | `XfsTimerEventArgs` — `TimerId`, `Context` |
| `Opened`, `Closed` | — | session opened / closed |
| `CallbackException` | — | an exception thrown by **your** handler or while processing a message |
| `MessageLoopStopped` | — | the device's message thread stopped unexpectedly |
| `RawEventReceived` | any | `XfsRawEventArgs` — every event, before the typed one |

## Status changed events (old and new)

XFS 3.40 adds `WFS_SRVE_API_STATUS_CHANGED`, a service event that carries the **old and the new** status structure. When an SP sends it, each device raises its `StatusChanged` event with `XfsStatusChangedEventArgs<TStatus>`:

```csharp
cdm.StatusChanged += (_, e) =>
{
    if (e.OldStatus?.SafeDoor != e.NewStatus?.SafeDoor)
        log.LogWarning("Safe door: {Old} -> {New}", e.OldStatus?.SafeDoor, e.NewStatus?.SafeDoor);
};
```

Both statuses are exactly what the SP sent — XfsNet does not compute differences or keep a cache. The event is optional in the standard; older SPs simply never raise it, so keep using `DeviceStatusChanged` and status queries as well.

## Execute events belong to a command

Execute events carry the `RequestId` of the command that produced them. Match it against `cmd.RequestId` when several commands may run on different devices or when you need to attribute progress precisely:

```csharp
var cmd = pin.GetDataAsync(new PinGetDataRequest { MaxLength = 6, AutoEnd = true });
uint id = await cmd.Accepted;

void OnKey(object? s, PinKeyEventArgs e)
{
    if (e.RequestId != id) return;
    screen.AppendMask(e.Completion);   // never log or display the actual digit
}

pin.KeyPressed += OnKey;
try { var data = await cmd; }
finally { pin.KeyPressed -= OnKey; }
```

!!! note "Events that arrive as both execute and service events"
    Some XFS classes define the same event as an execute event and as a service event with different IDs. XfsNet keeps them apart — for example PTR raises `MediaPresented` during a command and `MediaPresentedOutsideCommand` otherwise. Where a specification and its header disagree on the class of an event (BIO `Orientation`), both are routed to the same C# event.

## Where handlers run

By default, typed events are raised **synchronously on the device's message thread** — the same thread that receives the completions of that device. `RawEventReceived` is always raised there.

!!! warning "Do not do long work in event handlers"
    While your handler runs, that device cannot process anything else — no other events and **no completions**. A handler that blocks for two seconds delays every command of that device by two seconds; a handler that waits for another command of the same device never returns.

    Keep handlers short: copy what you need and return. If your handlers have to do longer work, **route them to your own `SynchronizationContext`** with `XfsDeviceOptions.EventContext`, or hand the event to a queue (below).

When `EventContext` is set, every typed event is posted to that context and the message thread continues immediately. Exceptions thrown by handlers are still caught and reported through `CallbackException`, on whichever context the handler ran.

| `EventContext` | Handlers run on | Order kept | Use it for |
|---|---|:---:|---|
| `null` (default) | The device's message thread | ✓ | Short handlers: set a flag, write to a channel, update a counter |
| `SynchronizationContext.Current` in WinForms/WPF | The UI thread | ✓ | Updating controls directly |
| `new SynchronizationContext()` | Thread pool | ✗ | Independent, longer reactions where order does not matter |
| Your own serial context (below) | One worker of your own | ✓ | Longer work that must keep event order |

### Route events to your own SynchronizationContext

<div class="code-tabs" data-tabs="UI thread|Thread pool|Serial worker" markdown="1">

```csharp
// WinForms / WPF: handlers can touch controls directly
var options = new XfsDeviceOptions { EventContext = SynchronizationContext.Current };
```

```csharp
// The base SynchronizationContext posts to the thread pool.
// Handlers no longer delay the device – but they may run concurrently and out of order.
var options = new XfsDeviceOptions { EventContext = new SynchronizationContext() };
```

```csharp
// One background worker per context: off the message thread, events still in order.
public sealed class SerialEventContext : SynchronizationContext, IDisposable
{
    private readonly Channel<(SendOrPostCallback Callback, object? State)> _queue =
        Channel.CreateUnbounded<(SendOrPostCallback, object?)>(new UnboundedChannelOptions { SingleReader = true });
    private readonly Task _worker;

    public SerialEventContext()
    {
        _worker = Task.Run(async () =>
        {
            await foreach (var (callback, state) in _queue.Reader.ReadAllAsync())
                callback(state);   // XfsNet already catches handler exceptions (CallbackException)
        });
    }

    public override void Post(SendOrPostCallback d, object? state) => _queue.Writer.TryWrite((d, state));

    public override void Send(SendOrPostCallback d, object? state)
        => throw new NotSupportedException("XfsNet only posts events.");

    public void Dispose()
    {
        _queue.Writer.TryComplete();
        _worker.Wait();
    }
}

// Hosting: one context shared by all devices (or one per device in ConfigureDevice)
var events = new SerialEventContext();
builder.Services.AddSingleton(events);
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"), o => o.Defaults.EventContext = events);
```

</div>

!!! note "Long work still delays your context"
    `EventContext` moves the work off the device's message thread, so completions are no longer blocked. Long handlers will still queue up on your context — on the UI thread that means a frozen screen. For heavy processing prefer the channel pattern below.

### Hand events to a channel

The recommended pattern for a HAL: copy what you need and push it to a `Channel<T>` processed by your own worker.

```csharp
public sealed class CdmEventPump : BackgroundService
{
    private readonly ICashDispenserDevice _cdm;
    private readonly Channel<object> _events = Channel.CreateBounded<object>(
        new BoundedChannelOptions(512) { FullMode = BoundedChannelFullMode.DropOldest });

    public CdmEventPump([FromKeyedServices("CurrencyDispenser1")] ICashDispenserDevice cdm)
    {
        _cdm = cdm;
        _cdm.ItemsTaken += (_, e) => _events.Writer.TryWrite(e);          // O(1), never blocks
        _cdm.CashUnitThreshold += (_, e) => _events.Writer.TryWrite(e);
        _cdm.DeviceStatusChanged += (_, e) => _events.Writer.TryWrite(e);
    }

    protected override async Task ExecuteAsync(CancellationToken ct)
    {
        await foreach (var evt in _events.Reader.ReadAllAsync(ct))
        {
            switch (evt)
            {
                case CdmItemsTakenEventArgs taken:
                    await OnCashTakenAsync(taken, ct);
                    break;
                case CdmCashUnitEventArgs threshold:
                    await OnThresholdAsync(threshold, ct);
                    break;
                case XfsDeviceStatusEventArgs status:
                    await OnStatusAsync(status, ct);
                    break;
            }
        }
    }

    // …
}
```

### Async handlers

`async void` lambdas are fine for fire-and-forget reactions, but exceptions thrown **after the first `await`** do not reach XfsNet — catch them yourself:

```csharp
vdm.ExitModeRequested += async (_, _) =>
{
    try
    {
        await vdm.ExitModeAcknowledgeAsync();
    }
    catch (Exception ex)
    {
        log.LogError(ex, "VDM exit acknowledge failed");
    }
};
```

## Handler exceptions never break the device

If a handler throws synchronously, XfsNet catches the exception, logs it and raises `CallbackException`. The message loop keeps running and the next events are delivered normally.

```csharp
device.CallbackException += (_, e) =>
    log.LogError(e.Exception, "Event handler failed while processing message {Message}", e.Message);
```

## Raw events

`RawEventReceived` sees every execute, service, user and system event **before** the typed event — useful for vendor-specific event codes that have no typed counterpart, or for diagnostics.

```csharp
device.RawEventReceived += (_, e) =>
    log.LogDebug("{Class} event 0x{Id:X4} (request {RequestId})", e.EventClass, e.EventId, e.RequestId);
```

!!! warning "Raw buffers"
    The event's native buffer is only valid while the handler runs, which is why the raw buffer is not part of the public surface. If you need data from a vendor event, it belongs in the library as a typed event.

## Timers

`WFMSetTimer` / `WFMKillTimer` are available on every device and complete through the same message loop:

```csharp
ushort timer = device.SetTimer(5_000);
device.TimerElapsed += (_, e) =>
{
    if (e.TimerId == timer) log.LogInformation("5 seconds elapsed");
};
// device.KillTimer(timer);
```

## Unsubscribe

Device objects are long-lived singletons. Any shorter-lived object that subscribes must unsubscribe — otherwise it is kept alive by the device and keeps receiving events.

```csharp
public sealed class CardSession : IDisposable
{
    private readonly ICardReaderDevice _idc;

    public CardSession(ICardReaderDevice idc)
    {
        _idc = idc;
        _idc.MediaRemoved += OnRemoved;
    }

    private void OnRemoved(object? s, XfsEventArgs e) { /* … */ }

    public void Dispose() => _idc.MediaRemoved -= OnRemoved;
}
```
