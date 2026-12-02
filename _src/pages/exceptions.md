---
title: Exception Handling
description: XfsException and XfsCanceledException – error codes, device-specific error names, phases and safe handling patterns.
lead: Every XFS error becomes an XfsException that tells you what failed, with which XFS error, in which phase and for which request.
---

## Exception types

| Type | Thrown when |
|---|---|
| `XfsException` | An XFS function or request returned an error (`hResult < 0`). |
| `XfsCanceledException` | A request was canceled (`WFS_ERR_CANCELED`, a token, `RequestCancel()`, `CancelAll()`). Derives from `TaskCanceledException`. See [Cancellation](cancellation.md). |
| `ArgumentException` & co. | Invalid arguments — thrown synchronously when the method is called. |
| `InvalidOperationException` | The device is not open, or is disposed — thrown synchronously. |
| `NotSupportedException` | The command does not exist in the negotiated version (e.g. SIU `SetGuidLightExAsync` before 3.40). |

## XfsException

```csharp
public class XfsException : Exception
{
    public int ErrorCode { get; }              // raw hResult, e.g. -14 or a device-specific code
    public XfsErrorCode GenericError { get; }  // ErrorCode as the generic enum
    public string ErrorName { get; }           // "WFS_ERR_HARDWARE_ERROR", "WFS_ERR_CDM_CASHUNITERROR", …
    public string? Function { get; }           // "WFSAsyncExecute", "WFSAsyncOpen", …
    public uint? CommandCode { get; }          // WFS_CMD_* / WFS_INF_* code
    public XfsRequestPhase? Phase { get; }     // Start, Completion – null for blocking calls
    public uint? RequestId { get; }            // set when the request was accepted
    public DateTime? CompletedAt { get; }      // SP completion timestamp
}
```

### Generic vs. device-specific errors

`ErrorCode` is the raw XFS `hResult`. Generic XFS errors (`-1` … `-59`) map to `XfsErrorCode`:

```csharp
catch (XfsException ex) when (ex.GenericError == XfsErrorCode.Timeout) { … }
catch (XfsException ex) when (ex.GenericError is XfsErrorCode.DevNotReady or XfsErrorCode.HardwareError) { … }
```

Device classes define their own error codes as `-(serviceClass * 100 + n)` — for example CDM errors (`WFS_ERR_CDM_*`) start at `-300`. For those, `GenericError` is not a named enum value, but `ErrorName` contains the device-specific name and every device library exposes its codes:

```csharp
catch (XfsException ex) when (ex.ErrorCode == CdmConstants.WFS_ERR_CDM_NOTDISPENSABLE)
{
    screen.Show("AmountNotAvailable");
}
catch (XfsException ex)
{
    log.LogError(ex, "Dispense failed: {Error} ({Code})", ex.ErrorName, ex.ErrorCode);
}
```

!!! tip "Use ErrorName in logs"
    `ErrorName` resolves both generic and device-specific codes to their `WFS_ERR_*` names, which is what vendors' documentation and SP traces use.

### Common generic errors

| `XfsErrorCode` | Meaning |
|---|---|
| `Canceled` | Request canceled — surfaces as `XfsCanceledException`. |
| `DevNotReady` | The device is not ready (e.g. in maintenance). |
| `HardwareError` | A hardware error occurred during the command. |
| `SoftwareError` | Internal SP software error. |
| `InvalidData` / `UnsupportedData` | Input data is invalid / not supported by this SP or version. |
| `UnsupportedCommand` / `UnsupportedCategory` | The SP does not implement this command / info category. |
| `Locked` / `NotLocked` | Another application holds the lock / unlock without lock. |
| `Timeout` | The request timed out (`ExecuteTimeout`, `InfoTimeout` or the `timeout` argument). |
| `ConnectionLost` | The connection to the SP was lost. |
| `InvalidHService` | Session handle is invalid (session closed by the SP or the XFS Manager). |
| `ServiceVersionTooLow` / `ServiceVersionTooHigh` | No common service version — see [Version Definition](versions.md). |
| `SequenceError` | Command not allowed in the current state (e.g. CIM `CashInAsync` without `CashInStartAsync`). |
| `UserError` / `FraudAttempt` | Reported by the SP for user mistakes or detected fraud. |

## The phase decides what you may do

```csharp
try
{
    await cdm.PresentAsync();
}
catch (XfsException ex) when (ex.Phase == XfsRequestPhase.Start)
{
    // Not sent. Safe to retry after fixing the cause (e.g. reopen the session).
}
catch (XfsException ex) when (ex.Phase == XfsRequestPhase.Completion)
{
    // Reached the SP – state may have changed. Re-read status before deciding.
    var status = await cdm.GetStatusAsync();
    // …
}
```

| `Phase` | Meaning | Retry |
|---|---|---|
| `Start` | The `WFSAsyncXxx` call itself failed. No request was created. | Safe |
| `Completion` | The request reached the SP and completed with an error. | Only for idempotent queries (status, capabilities); never blindly for media/money commands |
| `null` | A blocking (synchronous) call failed. | Depends on the call |

Read [Ack & Completion](ack-completion.md) for the full explanation.

## Extra error information

Some SPs send `WFS_EXEE_API_ERROR_INFO` right **before** an error completion, with human-readable details. Subscribe to `ErrorInfo` and correlate by request ID:

```csharp
var details = new ConcurrentDictionary<uint, IReadOnlyList<string>>();
cdm.ErrorInfo += (_, e) => details[e.RequestId] = e.Entries;

try
{
    await cdm.DispenseAsync(request);
}
catch (XfsException ex) when (ex.RequestId is uint id && details.TryRemove(id, out var info))
{
    log.LogError("Dispense failed: {Error}. SP says: {Details}", ex.ErrorName, string.Join("; ", info));
}
```

Device errors outside commands arrive as system events: `HardwareError`, `SoftwareError`, `UserError`, `FraudAttempt` (`XfsErrorEventArgs` with the recommended `Action`).

## Patterns

### Translate errors at the HAL boundary

Keep XFS details out of business code by mapping them to your own result type:

```csharp
public enum DispenseOutcome { Ok, NotSent, AmountNotAvailable, UnknownNeedsReconciliation, Canceled }

public async Task<DispenseOutcome> DispenseAsync(uint amount, CancellationToken ct)
{
    try
    {
        await _cdm.DispenseAsync(new CdmDispenseRequest
        {
            Denomination = new CdmDenomination { CurrencyId = "USD", Amount = amount },
            Present = true,
        }, cancellationToken: ct);
        return DispenseOutcome.Ok;
    }
    catch (XfsCanceledException ex) when (!ex.SentToService)
    {
        return DispenseOutcome.NotSent;
    }
    catch (XfsCanceledException)
    {
        return DispenseOutcome.Canceled;   // SP confirmed cancellation
    }
    catch (XfsException ex) when (ex.Phase == XfsRequestPhase.Start)
    {
        return DispenseOutcome.NotSent;
    }
    catch (XfsException ex) when (ex.ErrorCode == CdmConstants.WFS_ERR_CDM_NOTDISPENSABLE)
    {
        return DispenseOutcome.AmountNotAvailable;
    }
    catch (XfsException ex)
    {
        _log.LogError(ex, "Dispense completion error {Error} for request {RequestId}", ex.ErrorName, ex.RequestId);
        return DispenseOutcome.UnknownNeedsReconciliation;
    }
}
```

!!! note "Catch order"
    `XfsCanceledException` does **not** derive from `XfsException` (it derives from `TaskCanceledException`), so the two can be caught independently. A generic `catch (OperationCanceledException)` also catches XFS cancellations.

### Retrying idempotent queries

```csharp
public static async Task<T> RetryQueryAsync<T>(Func<XfsCommand<T>> query, int attempts = 3)
{
    for (var i = 1; ; i++)
    {
        try
        {
            return await query();
        }
        catch (XfsException ex) when (i < attempts &&
            (ex.Phase == XfsRequestPhase.Start || ex.GenericError is XfsErrorCode.Timeout or XfsErrorCode.DevNotReady))
        {
            await Task.Delay(TimeSpan.FromMilliseconds(500 * i));
        }
    }
}

var status = await RetryQueryAsync(() => cdm.GetStatusAsync());
```

Only use this for queries (`GetStatusAsync`, `GetCapabilitiesAsync`, …) — never wrap execute commands that move media.

### Handling errors in the HTTP layer

The test tool maps exceptions to RFC 7807 problem details; you can do the same in your own API with `IExceptionHandler`:

```csharp
public sealed class XfsProblemHandler : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext http, Exception exception, CancellationToken ct)
    {
        if (exception is not XfsException ex) return false;

        http.Response.StatusCode = StatusCodes.Status502BadGateway;
        await http.Response.WriteAsJsonAsync(new ProblemDetails
        {
            Status = 502,
            Title = ex.ErrorName,
            Detail = ex.Message,
            Extensions = { ["phase"] = ex.Phase?.ToString(), ["requestId"] = ex.RequestId, ["errorCode"] = ex.ErrorCode },
        }, ct);
        return true;
    }
}
```

## When the device itself is gone

If a device's message thread stops unexpectedly, the device object becomes unusable:

- pending requests fail with `XfsException` (`Phase = Completion`, *result unknown*),
- new requests fail immediately with `Phase = Start`,
- `IsMessageLoopRunning` becomes `false` and `MessageLoopStopped` is raised,
- hosting marks the device as `Failed` in the registry.

Create a new device object to continue. See [Threading & Logging](threading.md#message-loop-safety-net).
