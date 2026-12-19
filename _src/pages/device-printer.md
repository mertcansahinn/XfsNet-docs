---
title: Printer (PTR)
description: Using IPrinterDevice – forms, raw data, media control, retract, thresholds and printer events.
lead: IPrinterDevice wraps the PTR service class (CWA 16926-3): receipt, journal, passbook and document printers, as well as scanners (images and codelines).
---

## Printing a receipt with a form

XFS forms and media are defined in the SP's form files. Query them, then fill the fields by name:

```csharp
using XfsNet.Printer;
using XfsNet.Printer.Models;

using var ptr = IPrinterDevice.Create("ReceiptPrinter1");
ptr.MediaTaken         += (_, _) => screen.Show("ThankYou");
ptr.MediaAutoRetracted += (_, e) => journal.Write($"Receipt not taken, retracted to bin {e.BinNumber}");
await ptr.OpenAsync();

var forms  = await ptr.GetFormListAsync();          // forms defined in the SP
var fields = await ptr.QueryFieldAsync("RECEIPT");  // fields of a form (indexed fields: IndexCount > 0)

await ptr.PrintFormAsync(new PtrPrintFormRequest
{
    FormName = "RECEIPT",
    MediaControl = PtrMediaControl.Flush | PtrMediaControl.Cut | PtrMediaControl.Eject,
    Fields = new Dictionary<string, string>
    {
        ["DATE"]   = DateTime.Now.ToString("dd.MM.yyyy HH:mm"),
        ["AMOUNT"] = "1,500.00 USD",
        [PtrPrintFormRequest.FieldKey("LINE", 0)] = "Cash withdrawal",   // "LINE[0]"
        [PtrPrintFormRequest.FieldKey("LINE", 1)] = "Card **** 1234",
    },
});
```

## Raw data

Without forms, send printer-specific data and control the media separately:

```csharp
await ptr.RawDataAsync(Encoding.Latin1.GetBytes("Welcome\n"));   // use the encoding your printer expects
await ptr.ControlMediaAsync(PtrMediaControl.Flush | PtrMediaControl.Cut | PtrMediaControl.Eject);

// Some printers answer raw commands
byte[]? reply = await ptr.RawDataAsync(statusRequestBytes, expectInput: true);
```

## Status, supplies and thresholds

```csharp
ptr.PaperThreshold += (_, e) => maintenance.Notify($"Paper {e.PaperSource}: {e.State}");
ptr.TonerThreshold += (_, e) => maintenance.Notify("Toner low");

var status = await ptr.GetStatusAsync();
var upper = status.GetPaper(PtrSupply.Upper);     // paper state per supply
```

## Retract and reset

```csharp
ushort bin = await ptr.RetractMediaAsync(binNumber: 1);
await ptr.ResetCountAsync(bin);
await ptr.ResetAsync();
```

## Commands overview

| Area | Methods |
|---|---|
| Forms & media definitions | `GetFormListAsync`, `GetMediaListAsync`, `QueryFormAsync`, `QueryMediaAsync`, `QueryFieldAsync`, `LoadDefinitionAsync` |
| Printing | `PrintFormAsync`, `RawDataAsync`, `PrintRawFileAsync`, `DispensePaperAsync` |
| Media | `ControlMediaAsync`, `RetractMediaAsync`, `MediaExtentsAsync`, `ControlPassbookAsync`, `SetBlackMarkModeAsync` |
| Reading | `ReadFormAsync`, `ReadImageAsync`, `GetCodelineMappingAsync` |
| Maintenance | `ResetCountAsync`, `SupplyReplenishAsync`, `ResetAsync`, `SetGuidanceLightAsync`, `PowerSaveControlAsync` |

## Events

| Event | Meaning |
|---|---|
| `NoMedia`, `MediaInserted`, `MediaPresented`, `MediaTaken`, `MediaRejected` | Media handling during commands |
| `MediaInsertedOutsideCommand`, `MediaPresentedOutsideCommand` | Same notifications as **service** events |
| `MediaAutoRetracted`, `RetractBinStatus`, `RetractBinThreshold` | Retract handling |
| `FieldError`, `FieldWarning` | Form field problems while printing |
| `PaperThreshold`, `TonerThreshold`, `InkThreshold`, `LampThreshold` | Supplies |
| `MediaDetected`, `DefinitionLoaded`, `DevicePositionChanged`, `PowerSaveChanged`, `StatusChanged` | Other notifications |

!!! note "3.40 media control flags"
    `Rotate180` and `ClearBuffer` media control options are only usable with SPs that report `dwControlEx` (3.40).
