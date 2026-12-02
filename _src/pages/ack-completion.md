---
title: Ack & Completion
description: The two phases of every asynchronous XFS request, how XfsNet exposes them, and why the difference decides whether a command may be retried.
lead: An asynchronous XFS request can fail in two very different places. Before it reaches the service provider — or after. XfsNet keeps the two apart so your application can make the right decision.
---

## The two phases

When you call `WFSAsyncExecute` (or any `WFSAsyncXxx` function), two things happen at different times:

<div class="diagram">
<svg viewBox="0 0 760 300" role="img" aria-label="Ack and completion sequence">
  <defs>
    <marker id="a1" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill" d="M0 0L10 5L0 10z"/></marker>
    <marker id="a2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill ok" d="M0 0L10 5L0 10z"/></marker>
    <marker id="a3" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill mu" d="M0 0L10 5L0 10z"/></marker>
    <marker id="a4" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill ev" d="M0 0L10 5L0 10z"/></marker>
  </defs>
  <text class="t-head" x="110" y="22" text-anchor="middle">Application</text>
  <text class="t-head" x="400" y="22" text-anchor="middle">XFS Manager</text>
  <text class="t-head" x="660" y="22" text-anchor="middle">Service provider / device</text>
  <line class="d-life" x1="110" y1="34" x2="110" y2="292"/>
  <line class="d-life" x1="400" y1="34" x2="400" y2="292"/>
  <line class="d-life" x1="660" y1="34" x2="660" y2="292"/>

  <path class="d-arrow" d="M110 58H396" marker-end="url(#a3)"/>
  <text x="122" y="51" class="t-mono">WFSAsyncExecute(…)</text>
  <path class="d-arrow ack" d="M396 88H114" marker-end="url(#a1)"/>
  <text x="140" y="81" class="t-mono">return hResult, RequestID</text>
  <rect x="122" y="98" width="230" height="40" rx="8" class="d-box"/>
  <text x="134" y="116" class="t-head">① Ack</text>
  <text x="134" y="131" class="t-mute">accepted (or rejected) – synchronous</text>

  <path class="d-arrow" d="M400 112H656" marker-end="url(#a3)"/>
  <text x="430" y="105" class="t-mono">WFPExecute → device works…</text>
  <path class="d-arrow evt" d="M656 168H114" marker-end="url(#a4)"/>
  <text x="430" y="161" class="t-mono">WFS_EXECUTE_EVENT (0..n)</text>

  <path class="d-arrow done" d="M656 228H114" marker-end="url(#a2)"/>
  <text x="380" y="221" class="t-mono">WFS_EXECUTE_COMPLETE (WFSRESULT)</text>
  <rect x="122" y="238" width="270" height="44" rx="8" class="d-box2"/>
  <text x="134" y="257" class="t-head">② Completion</text>
  <text x="134" y="273" class="t-mute">result or error – seconds or minutes later</text>
</svg>
</div>

1. **Ack (acknowledgement).** The `WFSAsyncXxx` call returns immediately. A success code plus a **request ID** means the XFS Manager accepted the request and passed it on. An error code means the request was **never created**.
2. **Completion.** Later — milliseconds for a status query, minutes for a PIN entry — the XFS Manager posts a `WFS_xxx_COMPLETE` message with a `WFSRESULT`. Its `hResult` tells whether the command succeeded.

## How XfsNet exposes them

| | Ack | Completion |
|---|---|---|
| Observe it | `await cmd.Accepted` → request ID | `await cmd` / `await cmd.Completion` → result |
| Request ID | becomes available (`cmd.RequestId`) | unchanged |
| Failure | `XfsException` with `Phase = XfsRequestPhase.Start` | `XfsException` with `Phase = XfsRequestPhase.Completion` |
| Did the command reach the SP? | **No** | **Yes** |
| Device state may have changed? | No | Possibly — fully or partially executed |
| Safe to retry blindly? | Yes | **No** for anything that moves media or money |

`await cmd` reports **both** kinds of failure, so a single `try/catch` is enough; the phase tells you which one happened.

```csharp
try
{
    var result = await cdm.DispenseAsync(request);
}
catch (XfsException ex) when (ex.Phase == XfsRequestPhase.Start)
{
    // Never reached the dispenser: e.g. invalid service handle, connection lost,
    // XFS Manager out of memory. Nothing moved. Fixing the cause and retrying is safe.
}
catch (XfsException ex) when (ex.Phase == XfsRequestPhase.Completion)
{
    // The dispenser received the command. ex.RequestId identifies it.
    // Notes may have been picked, moved or even presented. Check status/cash units
    // and follow your reconciliation procedure – do NOT dispense again automatically.
}
```

!!! danger "Never retry a completed money command blindly"
    A `HardwareError` on a dispense completion can mean "nothing happened" or "notes are stuck in the transport". Only the device state, cash unit counters and your journal can tell. Treat `Phase = Completion` on CDM/CIM/IDC retain/PTR print as *"outcome unknown until verified"*.

## Observing the ack explicitly

Most code just awaits the completion. Observe the ack when you need the request ID **before** the command completes — for journaling, for correlating execute events, or to show the customer that the device accepted the request:

```csharp
var cmd = pin.GetPinAsync(new PinEntryRequest { MinLength = 4, MaxLength = 6, AutoEnd = true });

uint id = await cmd.Accepted;
journal.Write($"PIN entry started (request {id})");
screen.Show("EnterPin");

var entry = await cmd;
journal.Write($"PIN entry finished: {entry.Completion}");
```

If the ack failed, `await cmd.Accepted` throws the same `XfsException` (`Phase = Start`) that `await cmd` would throw.

## Ack and cancellation

Cancellation interacts with both phases:

- **Canceled before the ack** — the request is sent, and canceled as soon as the request ID is known.
- **Canceled before it was even sent** (token already canceled) — `Accepted` and `Completion` end as canceled; `XfsCanceledException.SentToService` is `false`.
- **Canceled after the ack** — `WFSCancelAsyncRequest` is called; the result still comes from the completion (`WFS_ERR_CANCELED` → `XfsCanceledException`), or the normal result if the SP finished first.

Details in [Cancellation](cancellation.md).

## When the completion never comes

If a device's message loop stops unexpectedly, pending commands can no longer receive their completions. XfsNet then fails them with an `XfsException` in `Phase = Completion` whose message states that the **result is unknown**, and rejects new requests with `Phase = Start`. The `MessageLoopStopped` event is raised. See [Threading & Logging](threading.md#message-loop-safety-net).

## Timestamps

| Moment | Where |
|---|---|
| Completion time from the SP (`WFSRESULT.tsTimestamp`) | `cmd.CompletedAt`, `XfsException.CompletedAt`, `XfsCanceledException.CompletedAt` |
| Event time from the SP | `XfsEventArgs.Timestamp` (`DateTime.MinValue` when empty) |

Both are the SP's **local time**; `null` (or `MinValue`) when the SP leaves the field empty.

## Session operations

`OpenAsync`, `CloseAsync`, `LockAsync`, `UnlockAsync`, `RegisterAsync` and `DeregisterAsync` also have an ack and a completion internally, and their errors carry the same `Phase`. They return a plain `Task` because they are session management rather than device commands.

```csharp
try
{
    await cdm.LockAsync(timeout: 10_000);
}
catch (XfsException ex) when (ex.GenericError == XfsErrorCode.Timeout)
{
    // another application held the lock for longer than 10 s
}
```
