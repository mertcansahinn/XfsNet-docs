---
title: Vendor Dependent Mode (VDM)
description: Using IVendorDependentModeDevice – the protocol for entering and leaving vendor maintenance mode, acknowledgements and the active interface.
lead: VDM is the "traffic police" of an XFS system. When an engineer enters vendor maintenance, every XFS application must step aside — and come back afterwards. XfsNet gives you the requests, events and acknowledgements; the protocol is yours to implement.
---

## The protocol (CWA 16926-11 §2)

Every XFS application on the machine is expected to:

1. open a VDM session and register for its events,
2. check that VDM is `Inactive` before opening other services,
3. on an **enter-mode request**: close its other sessions, then acknowledge,
4. on an **exit-mode request**: acknowledge immediately,
5. on **mode exited**: reopen its sessions.

<div class="diagram">
<svg viewBox="0 0 760 120" role="img" aria-label="VDM states">
  <defs><marker id="av" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill" d="M0 0L10 5L0 10z"/></marker></defs>
  <rect class="d-box2" x="10" y="35" width="150" height="50" rx="10"/><text class="t-head" x="85" y="65" text-anchor="middle">Inactive</text>
  <path class="d-arrow ack" d="M162 60H200" marker-end="url(#av)"/>
  <rect class="d-box" x="202" y="35" width="160" height="50" rx="10"/><text class="t-head" x="282" y="58" text-anchor="middle">EnterPending</text><text class="t-mute" x="282" y="75" text-anchor="middle">apps close + ack</text>
  <path class="d-arrow ack" d="M364 60H400" marker-end="url(#av)"/>
  <rect class="d-box" x="402" y="35" width="150" height="50" rx="10"/><text class="t-head" x="477" y="58" text-anchor="middle">Active</text><text class="t-mute" x="477" y="75" text-anchor="middle">vendor mode</text>
  <path class="d-arrow ack" d="M554 60H590" marker-end="url(#av)"/>
  <rect class="d-box" x="592" y="35" width="158" height="50" rx="10"/><text class="t-head" x="671" y="58" text-anchor="middle">ExitPending</text><text class="t-mute" x="671" y="75" text-anchor="middle">apps ack</text>
  <path class="d-arrow done" d="M671 87 V105 H85 V89" marker-end="url(#av)"/>
</svg>
</div>

!!! warning "XfsNet never acknowledges on its own"
    Acknowledging is a business decision (are transactions finished? are sessions closed?). The library only exposes `EnterModeAcknowledgeAsync` / `ExitModeAcknowledgeAsync`. If no one acknowledges, the system cannot enter or leave the mode.

## Implementation

```csharp
using XfsNet.VendorDependentMode;

public sealed class VdmCoordinator(
    [FromKeyedServices("VDM1")] IVendorDependentModeDevice vdm,
    IXfsDeviceRegistry registry,
    ITransactionGate transactions,          // your own service: stop/resume customer transactions
    ILogger<VdmCoordinator> log) : IHostedService
{
    public async Task StartAsync(CancellationToken ct)
    {
        vdm.EnterModeRequested += async (_, _) =>
        {
            try
            {
                await transactions.StopAcceptingAsync();
                foreach (var d in registry.GetAll().Where(d => d.ServiceClass != XfsServiceClass.VDM && d.IsOpen))
                    await d.CloseAsync();

                await vdm.EnterModeAcknowledgeAsync();
            }
            catch (Exception ex) { log.LogError(ex, "VDM enter acknowledge failed"); }
        };

        vdm.ExitModeRequested += async (_, _) =>
        {
            try { await vdm.ExitModeAcknowledgeAsync(); }
            catch (Exception ex) { log.LogError(ex, "VDM exit acknowledge failed"); }
        };

        vdm.ModeEntered += (_, _) => log.LogWarning("System is in vendor dependent mode");
        vdm.ModeExited  += (_, _) => _ = ReopenAsync();

        var status = await vdm.GetStatusAsync(ct);
        if (status.Service != VdmServiceState.Inactive)
            log.LogWarning("VDM is {State} at startup – waiting before opening devices", status.Service);
    }

    private async Task ReopenAsync()
    {
        foreach (var d in registry.GetAll().Where(d => d.ServiceClass != XfsServiceClass.VDM && !d.IsOpen))
        {
            try { await d.OpenAsync(); }
            catch (XfsException ex) { log.LogError(ex, "Reopen of {Device} failed", d.LogicalName); }
        }
        await transactions.ResumeAsync();
    }

    public Task StopAsync(CancellationToken ct) => Task.CompletedTask;
}
```

!!! note "ModeEntered / ModeExited are system events"
    Make sure `System` is part of `EventClasses` (the default `All` includes it).

## Requesting the mode yourself

An operator application can request vendor mode. The request completes only after **all** registered applications — including this one — have acknowledged:

```csharp
await vdm.SetActiveInterfaceAsync(VdmInterface.Operator);

var request = vdm.EnterModeRequestAsync();   // completes when everyone acknowledged
// our own EnterModeRequested handler must acknowledge too!
await request;

// … vendor maintenance …

await vdm.ExitModeRequestAsync();
```

`EnterModeRequestAsync` accepts an optional `VdmAccessLevel` (`Basic`, `Intermediate`, `Full`), available from XFS 3.40.

## Status

```csharp
VdmStatus status = await vdm.GetStatusAsync();
Console.WriteLine($"Service state: {status.Service}");   // Inactive / EnterPending / Active / ExitPending

foreach (var app in status.Applications)                  // applications that still have to acknowledge
    Console.WriteLine(app);
```

| Member | Notes |
|---|---|
| `GetStatusAsync`, `GetCapabilitiesAsync`, `GetActiveInterfaceAsync` | Information |
| `EnterModeRequestAsync`, `ExitModeRequestAsync` | Ask for the mode change |
| `EnterModeAcknowledgeAsync`, `ExitModeAcknowledgeAsync` | Acknowledge a request |
| `SetActiveInterfaceAsync` | `Operator` or `Consumer` interface |
| `EnterModeRequested`, `ExitModeRequested`, `ModeEntered`, `ModeExited`, `InterfaceChanged`, `StatusChanged` | Events |

`wAccessLevel` / `fwSupportedAccessLevels` exist from XFS 3.40 only (they are not in the 3.30 header).

!!! info "The test tool is a VDM application too"
    While the [test tool](test-tool.md) is running it is a registered application. Enter/exit requests then wait until you call `/api/vdm/{name}/enter-mode/ack` or `/exit-mode/ack`.
