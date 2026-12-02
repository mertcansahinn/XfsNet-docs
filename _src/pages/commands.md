---
title: XFS Commands
description: The XfsCommand and XfsCommand<T> contract – one method, one XFS request; awaiting, Accepted, RequestId, CompletedAt and Task interop.
lead: Every GetInfo and Execute request is represented by an XfsCommand. It starts exactly once, can be awaited like a task, and exposes both phases of an XFS request.
---

## One method = one XFS request

All device methods that map to a single XFS request — `GetStatusAsync`, `GetCapabilitiesAsync`, `DispenseAsync`, `GetPinAsync`, `ReadRawDataAsync`, … — return:

- `XfsCommand<T>` when the request produces data (`XfsCommand<CdmStatus>`, `XfsCommand<PinEntryResult>`, …),
- `XfsCommand` when it does not (`ResetAsync`, `EjectCardAsync`, `PresentAsync`, …).

A command **never** sends a second request. If dispensing requires you to look at capabilities or cash units first, that is your code's (or your HAL's) job:

```csharp
// ✅ explicit, auditable sequence – each line is one XFS request
var caps  = await cdm.GetCapabilitiesAsync();
var units = await cdm.GetCashUnitInfoAsync();
var mix   = await cdm.DenominateAsync(new CdmDenominateRequest { /* … */ });
var notes = await cdm.DispenseAsync(new CdmDispenseRequest { /* … */ });
```

Session operations (`OpenAsync`, `CloseAsync`, `LockAsync`, `UnlockAsync`, `RegisterAsync`, `DeregisterAsync`) are composite operations and return a plain `Task`.

## Awaiting a command

`await cmd` is the same as `await cmd.Completion` — it waits for the **completion** of the request and returns its result.

```csharp
CdmStatus status = await cdm.GetStatusAsync();      // XfsCommand<CdmStatus>
await cdm.ResetAsync();                             // XfsCommand

PinEntryResult entry = await pin.GetPinAsync(new PinEntryRequest { MinLength = 4, MaxLength = 12 });
```

Both an acknowledgement failure and a completion failure surface here as an `XfsException`; `ex.Phase` tells them apart. See [Ack & Completion](ack-completion.md) and [Exception Handling](exceptions.md).

## The command starts immediately — once

The request is sent **when the method is called**, not when it is awaited. Reading `Accepted`, `Completion` or `RequestId` never sends anything again.

```csharp
var cmd = idc.ReadRawDataAsync(IdcDataSource.Track2 | IdcDataSource.Chip);   // request is already on its way

ShowMessage("Please insert your card");      // runs while the reader waits for a card

var data = await cmd;                         // completion
var again = await cmd;                        // same result – no second request
```

This also means you can start independent requests on **different** devices and await them together:

```csharp
var pinStatus = pin.GetStatusAsync();
var idcStatus = idc.GetStatusAsync();
var cdmStatus = cdm.GetStatusAsync();

await Task.WhenAll(pinStatus.Completion, idcStatus.Completion, cdmStatus.Completion);

Console.WriteLine($"PIN {pinStatus.Completion.Result.Device}, IDC {idcStatus.Completion.Result.Device}");
```

!!! warning "Serialize requests to the same device"
    The XFS specification leaves ordering of concurrent requests to the **same** service to the application. XfsNet does not queue them for you. Send one command at a time per device, or put a small gate in your HAL (the test tool uses one — see [DeviceCommandGate](test-tool.md#one-command-per-device)).

## Members

| Member | Type | Description |
|---|---|---|
| `Completion` | `Task` / `Task<T>` | Completes when the `WFS_xxx_COMPLETE` message is processed. Faults with `XfsException`, cancels with `XfsCanceledException`. |
| `Accepted` | `Task<uint>` | Completes with the request ID when the `WFSAsyncXxx` call succeeds (the **ack**). Fails with the same error if the ack fails. |
| `RequestId` | `uint?` | The XFS request ID; `null` until the ack. |
| `CompletedAt` | `DateTime?` | Completion timestamp written by the SP (`WFSRESULT.tsTimestamp`, local time). `null` if missing or the completion never arrived. |
| `RequestCancel()` | `bool` | Requests cancellation of this request at any stage. See [Cancellation](cancellation.md). |
| `ConfigureAwait(bool)` | awaitable | Same semantics as `Task.ConfigureAwait`. |
| `GetAwaiter()` | awaiter | Makes `await cmd` work. |

## Two phases: Accepted and Completion

```csharp
var cmd = cdm.DispenseAsync(request);           // starts here, once

uint requestId = await cmd.Accepted;            // ack – failure here: Phase = Start
journal.Write($"DISPENSE requested, id={requestId}");

CdmDenomination? result = await cmd;            // completion – failure here: Phase = Completion
journal.Write($"DISPENSE completed at {cmd.CompletedAt:HH:mm:ss.fff}");
```

!!! note "Unobserved Accepted failures"
    If you only await the completion, a failed acknowledgement is considered observed — you will not get `UnobservedTaskException` noise from `Accepted`.

## Correlating execute events

Execute events (`WFS_EXECUTE_EVENT`) belong to a running command. Their `XfsEventArgs.RequestId` equals `cmd.RequestId`:

```csharp
var cmd = cdm.DispenseAsync(request);
uint id = await cmd.Accepted;

void OnNoteError(object? s, CdmNoteErrorEventArgs e)
{
    if (e.RequestId == id)
        log.LogWarning("Note error during dispense {RequestId}", id);
}

cdm.NoteError += OnNoteError;
try
{
    await cmd;
}
finally
{
    cdm.NoteError -= OnNoteError;
}
```

## Completion time

`CompletedAt` is the time the **service provider** wrote into the completion (`tsTimestamp`), useful for journals and for measuring device time independent of thread scheduling:

```csharp
var sw = Stopwatch.StartNew();
var print = ptr.PrintFormAsync(form);
await print;
log.LogDebug("Print took {Elapsed} ms (SP completed at {At})", sw.ElapsedMilliseconds, print.CompletedAt);
```

On failure the same value is on the exception: `XfsException.CompletedAt`. For events the equivalent is `XfsEventArgs.Timestamp`.

## Working with `Task`-based APIs

`XfsCommand` has **no implicit conversion to `Task`**. Wherever an API expects a task — `Task.WhenAll`, `Task.WhenAny`, `WaitAsync`, `ContinueWith`, Polly, retry decorators, `Func<Task<T>>` — pass `.Completion` explicitly:

```csharp
// WhenAny: first barcode or 30 seconds
var read = bcr.ReadAsync();
var winner = await Task.WhenAny(read.Completion, Task.Delay(30_000));
if (winner != read.Completion)
    read.RequestCancel();

// WaitAsync with a timeout on the client side
var status = await idc.GetStatusAsync().Completion.WaitAsync(TimeSpan.FromSeconds(5));

// A method that takes Func<Task<T>>
Task<T> Measure<T>(Func<Task<T>> action) { /* … */ }
var caps = await Measure(() => cdm.GetCapabilitiesAsync().Completion);
```

!!! info "Why no implicit conversion?"
    With an implicit conversion, an API that has both `Foo(Task)` and `Foo<T>(Task<T>)` overloads could silently pick the non-generic one and discard your result. Requiring `.Completion` turns that mistake into a compile error.

## Blocking variants

For scripts, diagnostics and simple tools, most info and session operations have synchronous counterparts. They return the result directly and throw `XfsException` with `Phase = null`:

```csharp
using var cam = ICameraDevice.Create("Camera1");
cam.Open();
CamStatus status = cam.GetStatus();
CamCapabilities caps = cam.GetCapabilities();
cam.Close();
```

Prefer the async API in services: blocking calls tie up a thread for the whole duration of the request.

## Validation errors are synchronous

Argument validation and "session is not open" errors are thrown **when the method is called**, before a command object exists:

```csharp
try
{
    var cmd = cdm.DispenseAsync(null!);   // ArgumentNullException – thrown right here
}
catch (ArgumentException) { /* programming error */ }

// Device not open → InvalidOperationException, also synchronous
```

## Patterns

### A command with a client-side deadline

```csharp
public static async Task<T> WithDeadline<T>(XfsCommand<T> cmd, TimeSpan deadline)
{
    using var cts = new CancellationTokenSource(deadline);
    using var reg = cts.Token.Register(() => cmd.RequestCancel());
    return await cmd;   // XfsCanceledException (CanceledBy = RequestCancel) if the deadline hits
}

var codes = await WithDeadline(bcr.ReadAsync(), TimeSpan.FromSeconds(20));
```

### Journal every request

```csharp
public async Task<T> Journaled<T>(string name, XfsCommand<T> cmd)
{
    try
    {
        var id = await cmd.Accepted;
        _journal.Write($"{name} #{id} started");
        var result = await cmd;
        _journal.Write($"{name} #{id} ok at {cmd.CompletedAt:O}");
        return result;
    }
    catch (XfsException ex)
    {
        _journal.Write($"{name} #{ex.RequestId} failed in {ex.Phase}: {ex.ErrorName}");
        throw;
    }
}

var dispensed = await Journaled("DISPENSE", cdm.DispenseAsync(request));
```
