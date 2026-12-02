---
title: Cancellation
description: Cancel XFS requests with CancellationToken, RequestCancel or CancelAll, and interpret XfsCanceledException.
lead: XFS cancellation is a request, not a guarantee — the service provider decides whether the command can still be stopped. XfsNet makes every stage safe and tells you exactly what happened.
---

## Three ways to cancel

| API | Scope | XFS |
|---|---|---|
| `CancellationToken` argument | One command | `WFSCancelAsyncRequest(hService, requestId)` |
| `cmd.RequestCancel()` | One command, no token needed | `WFSCancelAsyncRequest(hService, requestId)` |
| `device.CancelAll()` / `CancelAsyncRequest(0)` | Every pending request of the device | `WFSCancelAsyncRequest(hService, 0)` |

```csharp
// 1) Token
using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(30));
var card = await idc.ReadRawDataAsync(IdcDataSource.Track2, cancellationToken: cts.Token);

// 2) Per request
var read = bcr.ReadAsync();
cancelButton.Click += (_, _) => read.RequestCancel();
var codes = await read;

// 3) Everything on the device
idc.CancelAll();
```

## Cancellation is a request

After `WFSCancelAsyncRequest`, the **completion still decides** the outcome:

- the SP stops the command → completion with `WFS_ERR_CANCELED` → `XfsCanceledException`,
- the SP had already finished (or cannot stop) → the **normal result** or the normal error.

```csharp
var dispense = cdm.DispenseAsync(request);
dispense.RequestCancel();

try
{
    var result = await dispense;   // may still succeed – the notes may already be out!
}
catch (XfsCanceledException)
{
    // the SP confirmed the cancellation
}
```

!!! warning "Customer-facing commands"
    Commands like dispense or card retain may be impossible to cancel once the mechanism moves. Always handle the success path after a cancellation request.

## Safe at every stage

`RequestCancel()` and the token work regardless of timing:

| Stage | What happens | Result |
|---|---|---|
| Token canceled before the call | Nothing is sent. | `XfsCanceledException`, `SentToService = false`, `Phase = Start` |
| Canceled before the ack | A flag is set; cancellation is sent as soon as the request ID arrives. | Comes from the completion |
| Canceled after the ack | `WFSCancelAsyncRequest` is called. | Comes from the completion |
| Already completed | Nothing happens. | `RequestCancel()` returns `false` |

Combining a token and `RequestCancel()` is harmless — at most two cancel requests reach the SP for the same request ID. A race between the acknowledgement and the cancellation is handled internally.

## XfsCanceledException

```csharp
public sealed class XfsCanceledException : TaskCanceledException
{
    public string Function { get; }          // e.g. "WFSAsyncExecute"
    public uint? CommandCode { get; }
    public uint? RequestId { get; }
    public bool SentToService { get; }       // RequestId is not null
    public XfsRequestPhase Phase { get; }    // Start (never sent) or Completion (sent, canceled by SP)
    public XfsCancelSource CanceledBy { get; }
    public DateTime? CompletedAt { get; }
}
```

`CanceledBy` tells you **who** canceled:

| `XfsCancelSource` | Meaning |
|---|---|
| `Token` | Your `CancellationToken` |
| `RequestCancel` | `cmd.RequestCancel()` |
| `External` | Something else: `CancelAll()`, another application, or the SP itself |

Because it derives from `TaskCanceledException`:

- existing `catch (OperationCanceledException)` blocks keep working,
- the task status is `Canceled`, not `Faulted`,
- ASP.NET Core and `BackgroundService` treat it as a normal cancellation.

```csharp
try
{
    var entry = await pin.GetPinAsync(pinRequest, cancellationToken: ct);
}
catch (XfsCanceledException ex) when (ex.CanceledBy == XfsCancelSource.External)
{
    log.LogWarning("PIN entry canceled by another party (request {RequestId})", ex.RequestId);
}
catch (OperationCanceledException)
{
    // our own token or RequestCancel – the customer pressed Cancel on screen
}
```

## Timeouts vs. cancellation

There are two different mechanisms:

| | XFS timeout | Client-side cancellation |
|---|---|---|
| Configured with | `ExecuteTimeout` / `InfoTimeout` / `timeout:` argument | `CancellationToken`, `RequestCancel()` |
| Who enforces it | The XFS Manager / SP | XfsNet sends `WFSCancelAsyncRequest` |
| Result | `XfsException` with `GenericError == Timeout` | `XfsCanceledException` |

```csharp
// SP-side timeout: completes with WFS_ERR_TIMEOUT after 30 s
try { await bcr.ReadAsync(timeout: 30_000); }
catch (XfsException ex) when (ex.GenericError == XfsErrorCode.Timeout) { /* no barcode */ }

// Client-side: cancel after 30 s
using var cts = new CancellationTokenSource(30_000);
try { await bcr.ReadAsync(cancellationToken: cts.Token); }
catch (XfsCanceledException) { /* canceled */ }
```

## Patterns

### Customer presses "Cancel" while waiting for a card

```csharp
public sealed class CardWait
{
    private XfsCommand<IReadOnlyList<IdcCardData>>? _read;

    public async Task<IReadOnlyList<IdcCardData>?> WaitForCardAsync(ICardReaderDevice idc)
    {
        _read = idc.ReadRawDataAsync(IdcDataSource.Track1 | IdcDataSource.Track2 | IdcDataSource.Chip);
        try
        {
            return await _read;
        }
        catch (XfsCanceledException)
        {
            return null;   // customer canceled
        }
    }

    // Called from the UI
    public void Cancel() => _read?.RequestCancel();
}
```

### Linked tokens: transaction timeout + application shutdown

```csharp
public async Task<PinEntryResult?> AskPinAsync(CancellationToken appStopping)
{
    using var tx = CancellationTokenSource.CreateLinkedTokenSource(appStopping);
    tx.CancelAfter(TimeSpan.FromSeconds(45));

    try
    {
        return await _pin.GetPinAsync(new PinEntryRequest { MinLength = 4, MaxLength = 6 }, cancellationToken: tx.Token);
    }
    catch (XfsCanceledException) when (!appStopping.IsCancellationRequested)
    {
        return null;   // transaction timeout
    }
}
```

### Cancel everything when entering maintenance

```csharp
vdm.EnterModeRequested += async (_, _) =>
{
    foreach (var device in registry.GetAll())
        if (device.IsOpen && device.ServiceClass != XfsServiceClass.VDM)
            device.CancelAll();

    // close sessions, then acknowledge – see the VDM guide
};
```

## Closing with pending requests

Cancel and await your own commands **before** calling `CloseAsync()`, so that every request ends with a clear outcome in your journal. Do not rely on closing the session to finish requests that are still pending.

```csharp
cmd.RequestCancel();
try { await cmd; } catch (OperationCanceledException) { } catch (XfsException) { }
await device.CloseAsync();
```
