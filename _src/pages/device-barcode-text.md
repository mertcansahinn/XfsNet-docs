---
title: Barcode & Text Terminal
description: Using IBarcodeReaderDevice and ITextTerminalDevice – reading barcodes with symbology filters, writing to text terminals and reading keyboard input.
lead: Two smaller device classes: BCR (CWA 16926-76) for barcode scanners and TTU (CWA 16926-9) for text terminals with a display and keyboard.
---

## Barcode reader (BCR)

`ReadAsync` waits until a barcode is scanned. Pass the symbologies you accept, or `null` / an empty list for all.

```csharp
using XfsNet.BarcodeReader;

using var bcr = IBarcodeReaderDevice.Create("BarcodeReader1");
await bcr.OpenAsync();

var codes = await bcr.ReadAsync([BcrSymbology.QrCode, BcrSymbology.Code128], timeout: 30_000);

foreach (var code in codes)
    Console.WriteLine($"{code.Symbology}: {code.Text}");   // Data = raw bytes, Text = Latin-1
```

### Cancel when the customer leaves

```csharp
var read = bcr.ReadAsync([BcrSymbology.QrCode]);
await bcr.SetGuidanceLightAsync(BcrGuidanceLight.MediumFlash);

var finished = await Task.WhenAny(read.Completion, customerLeft.Task);
if (finished != read.Completion)
    read.RequestCancel();

await bcr.SetGuidanceLightAsync(BcrGuidanceLight.Off);
```

!!! note "Versions"
    The BCR class was introduced in XFS 3.10, so its default version range is 3.10 – 3.40.

Other members: `GetStatusAsync`, `GetCapabilitiesAsync`, `ResetAsync`, `PowerSaveControlAsync`; events `DevicePositionChanged`, `PowerSaveChanged`, `StatusChanged`.

## Text terminal (TTU)

### Writing and reading

```csharp
using XfsNet.TextTerminal;
using XfsNet.TextTerminal.Models;

using var ttu = ITextTerminalDevice.Create("TextTerminal1");
ttu.KeyPressed += (_, e) =>
    Console.WriteLine(e.CommandKey != TtuCommandKey.NoKey ? $"{e.CommandKey}" : $"{e.Key}");

await ttu.OpenAsync();
await ttu.ClearScreenAsync();
await ttu.WriteAsync(new TtuWriteRequest { Text = "Enter operator code:", Mode = TtuPositionMode.Absolute });

string? input = await ttu.ReadAsync(new TtuReadRequest
{
    NumberOfChars = 4,
    EchoMode = TtuEchoMode.Password,
    ActiveKeys = "0123456789",
    ActiveCommandKeys = [TtuCommandKey.Backspace],
    TerminateCommandKeys = [TtuCommandKey.Enter, TtuCommandKey.Cancel],
});
```

### Forms

```csharp
var forms = await ttu.GetFormListAsync();
var values = await ttu.ReadFormAsync("LOGIN", ["USER", "CODE"]);
Console.WriteLine(values["USER"]);
```

### LEDs and beeper

```csharp
if (ttu.NegotiatedVersion >= XfsVersion.V3_30)
    await ttu.SetLedExAsync(0, TtuLed.Continuous | TtuLed.Green);   // colours: 3.30+
else
    await ttu.SetLedAsync(0, TtuLed.Continuous);                    // flash rate only; colour flags are rejected
```

!!! info "Unicode"
    TTU Unicode fields (`lpszUNICODEFields`, `lpsUNICODEText`, …) are selected with `Unicode = true` on request models; in responses, whichever field the SP filled is read.

| Area | Methods |
|---|---|
| Display | `ClearScreenAsync`, `WriteAsync`, `WriteFormAsync`, `SetResolutionAsync`, `SetDisplayLightAsync` |
| Input | `ReadAsync`, `ReadFormAsync`, `DefineKeysAsync`, `GetKeyDetailAsync` |
| Forms | `GetFormListAsync`, `QueryFormAsync`, `QueryFieldsAsync` |
| Signals | `SetLedAsync`, `SetLedExAsync`, `BeepAsync` |
| Misc | `ResetAsync`, `PowerSaveControlAsync` |

Events: `KeyPressed`, `FieldError`, `FieldWarning`, `DevicePositionChanged`, `PowerSaveChanged`, `StatusChanged`.
