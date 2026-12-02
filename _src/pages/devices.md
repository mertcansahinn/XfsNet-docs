---
title: Devices Overview
description: The XFS device classes supported by XfsNet, their interfaces, namespaces and default version ranges.
lead: Each XFS service class is a separate library with a single public interface. All of them share IXfsDevice and follow the same conventions.
---

## Supported classes

| Class | Interface | Library / namespace | Spec | Versions |
|---|---|---|---|---|
| PIN | `IPinPadDevice` | `XfsNet.PinPad` | CWA 16926-6 | 3.00 – 3.40 |
| CDM | `ICashDispenserDevice` | `XfsNet.CashDispenser` | CWA 16926-5 | 3.00 – 3.40 |
| CIM | `ICashInDevice` | `XfsNet.CashIn` | CWA 16926-15 | 3.00 – 3.40 |
| IDC | `ICardReaderDevice` | `XfsNet.CardReader` | CWA 16926-4 | 3.00 – 3.40 |
| SIU | `ISensorsIndicatorsDevice` | `XfsNet.SensorsIndicators` | CWA 16926-10 | 3.00 – 3.40 |
| PTR | `IPrinterDevice` | `XfsNet.Printer` | CWA 16926-3 | 3.00 – 3.40 |
| BCR | `IBarcodeReaderDevice` | `XfsNet.BarcodeReader` | CWA 16926-76 | 3.10 – 3.40 |
| TTU | `ITextTerminalDevice` | `XfsNet.TextTerminal` | CWA 16926-9 | 3.00 – 3.40 |
| VDM | `IVendorDependentModeDevice` | `XfsNet.VendorDependentMode` | CWA 16926-11 | 3.00 – 3.40 |
| BIO | `IBiometricDevice` | `XfsNet.Biometric` | CWA 16926-19 | 3.40 |
| CAM | `ICameraDevice` | `XfsNet.Camera` | CWA 16926-71 | 3.00 – 3.40 |

Not yet implemented: CHK, DEP, ALM, CEU, CRD, IPM.

## Conventions shared by every device

- **Getting a device:** `[FromKeyedServices("name")]`, `IXfsDeviceRegistry`, or `IXxxDevice.Create(name, options)`.
- **Info categories** (`WFS_INF_*`) become `GetXxxAsync()` methods returning `XfsCommand<TModel>`, plus a blocking `GetXxx()`.
- **Commands** (`WFS_CMD_*`) become `XxxAsync()` methods returning `XfsCommand` / `XfsCommand<T>`.
- **Events** (`WFS_EXEE_*`, `WFS_SRVE_*`, `WFS_USRE_*`) become C# events with args deriving from `XfsEventArgs`.
- **Models** live in `XfsNet.<Class>.Models` as records; version-dependent members are documented as `(3.30+)` etc.
- **Constants:** `<Class>Constants` exposes every `#define` of the C header with its original name (`CdmConstants.WFS_ERR_CDM_NOTDISPENSABLE`, `PinConstants.WFS_PIN_GUIDANCE_PINPAD`, …).
- **Enums:** `<Class>InfoCategory`, `<Class>Command`, `<Class>Event` and field enums; flag sets are `[Flags]`.
- **Common commands** on every device: `GetServiceInfoAsync`, `GetTransactionStateAsync`, `SetTransactionStateAsync` (3.40 common API), `StatusChanged` (3.40 `WFS_SRVE_API_STATUS_CHANGED`).

```csharp
// Common 3.40 API: tell all SPs which transaction is running
foreach (var device in registry.GetAll().Where(d => d.IsOpen && d.NegotiatedVersion >= XfsVersion.V3_40))
    await device.SetTransactionStateAsync(XfsTransactionState.Active, transactionId: "TX-000123");
```

## Device guides

<div class="cards">
  <a class="card" href="device-pinpad.html"><h4>PIN Pad</h4><p>PIN entry, PIN blocks, data entry, key management.</p></a>
  <a class="card" href="device-card-reader.html"><h4>Card Reader</h4><p>Tracks, chip I/O, eject/retain, EMV contactless.</p></a>
  <a class="card" href="device-cash.html"><h4>Cash Dispenser & Cash-In</h4><p>Dispense, present, retract, cash-in transactions, cash units.</p></a>
  <a class="card" href="device-sensors.html"><h4>Sensors & Indicators</h4><p>Doors, operator switch, UPS, guidance lights.</p></a>
  <a class="card" href="device-printer.html"><h4>Printer</h4><p>Forms, raw data, media control, thresholds.</p></a>
  <a class="card" href="device-barcode-text.html"><h4>Barcode & Text Terminal</h4><p>Barcode reading, text display and keyboard input.</p></a>
  <a class="card" href="device-vdm.html"><h4>Vendor Dependent Mode</h4><p>Entering and leaving vendor maintenance mode correctly.</p></a>
  <a class="card" href="device-biometric-camera.html"><h4>Biometric & Camera</h4><p>Scan, match, clear biometric data; take pictures.</p></a>
</div>
