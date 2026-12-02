---
title: Architecture
description: XfsNet packages, the public surface, and how a command travels from your code to the service provider and back.
lead: A look at the building blocks — which packages exist, what your application sees, and what happens between calling a method and receiving its completion.
---

## The layers

<div class="diagram">
<svg viewBox="0 0 760 290" role="img" aria-label="XfsNet layers">
  <rect class="layer" x="20" y="10" width="720" height="56" rx="10"/>
  <text class="t-head" x="40" y="35">Your application / HAL</text>
  <text class="t-mute" x="40" y="54">transaction flow, retries, recovery, VDM acknowledgement, journaling</text>

  <rect class="layer hl" x="20" y="80" width="720" height="56" rx="10"/>
  <text class="t-head" x="40" y="105">XfsNet.Hosting</text>
  <text class="t-mute" x="40" y="124">AddXfsNet(): discovery, keyed singletons, IXfsDeviceRegistry, open on startup / close on shutdown</text>

  <rect class="layer hl" x="20" y="150" width="720" height="62" rx="10"/>
  <text class="t-head" x="40" y="174">Device libraries</text>
  <text class="t-mono" x="40" y="196">XfsNet.PinPad · CashDispenser · CashIn · CardReader · SensorsIndicators · Printer · …</text>

  <rect class="layer hl" x="20" y="226" width="720" height="56" rx="10"/>
  <text class="t-head" x="40" y="251">XfsNet.Core</text>
  <text class="t-mute" x="40" y="270">IXfsDevice, XfsCommand, XfsException, versions, device options, XFS configuration API</text>
</svg>
</div>

Below `XfsNet.Core` sit the XFS Manager (`msxfs.dll`) and the vendor's service providers.

| Package | Contents |
|---|---|
| `XfsNet.Core` | `IXfsDevice`, `XfsCommand`, `XfsException`, `XfsVersion`, `XfsDeviceOptions`, the XFS configuration API (`XfsConfig`) and common XFS constants |
| `XfsNet.PinPad` | PIN (CWA 16926-6) — `IPinPadDevice` |
| `XfsNet.CashDispenser` | CDM (CWA 16926-5) — `ICashDispenserDevice` |
| `XfsNet.CashIn` | CIM (CWA 16926-15) — `ICashInDevice` |
| `XfsNet.CardReader` | IDC (CWA 16926-4), chip and EMV contactless — `ICardReaderDevice` |
| `XfsNet.SensorsIndicators` | SIU (CWA 16926-10) — `ISensorsIndicatorsDevice` |
| `XfsNet.Printer` | PTR (CWA 16926-3) — `IPrinterDevice` |
| `XfsNet.BarcodeReader` | BCR (CWA 16926-76) — `IBarcodeReaderDevice` |
| `XfsNet.TextTerminal` | TTU (CWA 16926-9) — `ITextTerminalDevice` |
| `XfsNet.VendorDependentMode` | VDM (CWA 16926-11) — `IVendorDependentModeDevice` |
| `XfsNet.Biometric` | BIO (CWA 16926-19) — `IBiometricDevice` |
| `XfsNet.Camera` | CAM (CWA 16926-71) — `ICameraDevice` |
| `XfsNet.Hosting` | `AddXfsNet()`, discovery, registry, hosted lifecycle service |
| `XfsNet.TestApi` | ASP.NET Core minimal API for hardware testing (not a library) |

## Public surface

Applications use XfsNet **only through interfaces**. Implementations are not public, so your code cannot depend on them by accident — and every device is easy to replace with a simulator or a fake.

What you work with:

- `IXfsDevice` — the common surface: open/close, lock, register, service info, transaction state, cancellation and system events.
- One interface per device class (`IPinPadDevice`, `ICashDispenserDevice`, …), deriving from `IXfsDevice`.
- Models (records), request/response types, enums, `*Constants` classes with the original `WFS_*` names, event args.
- `XfsCommand` / `XfsCommand<T>`, `XfsException`, `XfsCanceledException`, `XfsRequestPhase`.
- `XfsDeviceOptions`, `XfsVersion`, `XfsVersionRange`, `XfsVersionInfo`, `XfsConfig`.
- Hosting types: `XfsHostingOptions`, `IXfsDeviceRegistry`, `XfsDeviceDescriptor`, `XfsDeviceStatus`, …

Native structures and memory handling never appear in the public API. A command that would need them is exposed with a typed model, or not at all.

```csharp
// ✅ the public way
ICashDispenserDevice cdm = registry.GetDevice<ICashDispenserDevice>("cdm001");

// ✅ without hosting
using var pin = IPinPadDevice.Create("PinPad1", new XfsDeviceOptions { AppId = "MyAtmApp" });
```

## How a command flows

<div class="diagram">
<svg viewBox="0 0 760 330" role="img" aria-label="Command flow">
  <defs>
    <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="head-fill mu" d="M0 0L10 5L0 10z"/></marker>
  </defs>
  <text class="t-head" x="70" y="24" text-anchor="middle">Your code</text>
  <text class="t-head" x="290" y="24" text-anchor="middle">XfsNet device</text>
  <text class="t-head" x="510" y="24" text-anchor="middle">XFS Manager</text>
  <text class="t-head" x="690" y="24" text-anchor="middle">Service provider</text>
  <line class="d-life" x1="70" y1="36" x2="70" y2="320"/>
  <line class="d-life" x1="290" y1="36" x2="290" y2="320"/>
  <line class="d-life" x1="510" y1="36" x2="510" y2="320"/>
  <line class="d-life" x1="690" y1="36" x2="690" y2="320"/>

  <path class="d-arrow" d="M70 62H286" marker-end="url(#ah)"/>
  <text x="80" y="55" class="t-mono">cdm.DispenseAsync(req)</text>
  <path class="d-arrow" d="M290 92H506" marker-end="url(#ah)"/>
  <text x="300" y="85" class="t-mono">WFS_CMD_CDM_DISPENSE</text>
  <path class="d-arrow" d="M510 112H686" marker-end="url(#ah)"/>
  <text x="520" y="105" class="t-mono">execute</text>
  <path class="d-arrow ack" d="M506 140H294" marker-end="url(#ah)"/>
  <text x="318" y="133" class="t-mono">accepted + RequestID (ack)</text>
  <path class="d-arrow ack" d="M286 160H74" marker-end="url(#ah)"/>
  <text x="96" y="153" class="t-mono">cmd.Accepted ✓</text>

  <path class="d-arrow evt" d="M686 200H294" marker-end="url(#ah)"/>
  <text x="318" y="193" class="t-mono">execute event</text>
  <path class="d-arrow evt" d="M286 220H74" marker-end="url(#ah)"/>
  <text x="96" y="213" class="t-mono">StartDispense event</text>

  <path class="d-arrow done" d="M686 270H294" marker-end="url(#ah)"/>
  <text x="318" y="263" class="t-mono">completion (result / error)</text>
  <path class="d-arrow done" d="M286 300H74" marker-end="url(#ah)"/>
  <text x="96" y="293" class="t-mono">await cmd ✓ (CdmDenomination)</text>
</svg>
</div>

1. **Start.** The method validates its arguments and sends exactly one XFS request. Invalid arguments or a closed session throw immediately.
2. **Acknowledgement.** The XFS Manager accepts the request and assigns a request ID — `cmd.Accepted` completes. If the request is rejected, the command fails with `Phase = Start` and nothing reached the device.
3. **Events.** While the command runs, execute events arrive as C# events; their `RequestId` matches `cmd.RequestId`.
4. **Completion.** The service provider finishes the command. The result is converted into a typed model and `await cmd` returns it — or throws `XfsException` with `Phase = Completion`.

Details: [XFS Commands](commands.md), [Ack & Completion](ack-completion.md), [Events](events.md).

## Session operations

Session operations are not single device commands, so they return plain `Task`:

| Method | XFS |
|---|---|
| `OpenAsync()` | Start-up (shared by all devices) + open + optional event registration |
| `CloseAsync()` | Close the session |
| `LockAsync()` / `UnlockAsync()` | Exclusive access to the service |
| `RegisterAsync()` / `DeregisterAsync()` | Event class registration |

Every async method also has a blocking counterpart (`Open()`, `GetStatus()`, `GetCapabilities()`, …) for scripts and tools.

## Responsibility split: XfsNet vs. HAL

| Concern | XfsNet | Your HAL / application |
|---|:---:|:---:|
| Talking to the XFS Manager, request matching, memory | ✓ | |
| Structure layouts and version-dependent reading | ✓ | |
| Mapping errors to `XfsException` | ✓ | |
| Discovering and opening logical services | ✓ (Hosting) | |
| Serializing commands to the same device | | ✓ |
| Retry / recovery / reset policy | | ✓ |
| Reading capabilities to decide what to call | | ✓ |
| VDM enter/exit acknowledgement | | ✓ |
| Caching status, business validation | | ✓ |
