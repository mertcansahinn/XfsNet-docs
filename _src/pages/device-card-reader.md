---
title: Card Reader (IDC)
description: Using ICardReaderDevice – waiting for cards, reading tracks and chip data, chip I/O, eject and retain, EMV contactless.
lead: ICardReaderDevice wraps the IDC service class (CWA 16926-4): motorised and dip readers, magnetic tracks, chip cards (EMV) and EMV contactless.
---

## Reading a card

`ReadRawDataAsync` waits until a card is inserted, then reads the requested sources in one request. Combine sources with `|`.

```csharp
using XfsNet.CardReader;
using XfsNet.CardReader.Models;

using var idc = ICardReaderDevice.Create("CardReader1");

idc.InsertCard   += (_, _) => screen.Show("InsertCard");     // the reader is ready for a card
idc.MediaInserted += (_, _) => screen.Show("PleaseWait");
idc.MediaRemoved += (_, _) => screen.Show("ThankYou");       // customer took the card

await idc.OpenAsync();

var data = await idc.ReadRawDataAsync(IdcDataSource.Track1 | IdcDataSource.Track2 | IdcDataSource.Chip);

foreach (var item in data)
    Console.WriteLine($"{item.DataSource,-8} {item.Status,-10} {item.Data.Length} bytes");

var track2 = data.FirstOrDefault(d => d.DataSource == IdcDataSource.Track2 && d.Status == IdcDataStatus.Ok)?.Text;
var atr    = data.FirstOrDefault(d => d.DataSource == IdcDataSource.Chip)?.Data;     // answer to reset
```

Each `IdcCardData` has `DataSource`, `Status` (`Ok`, `Missing`, `Invalid`, `TooLong`, …), the raw `Data` bytes and `Text`.

!!! tip "Waiting with a timeout"
    `ReadRawDataAsync` waits indefinitely by default (`ExecuteTimeout`). Pass `timeout:` for an XFS-side timeout or a `CancellationToken` to stop waiting when the customer cancels on screen.

```csharp
try
{
    var data = await idc.ReadRawDataAsync(IdcDataSource.Track2, timeout: 60_000);
}
catch (XfsException ex) when (ex.GenericError == XfsErrorCode.Timeout)
{
    screen.Show("Idle");
}
```

## Chip communication

```csharp
// Power up / reset the chip and get the ATR
byte[]? atr = await idc.ChipPowerAsync(IdcChipPowerAction.Cold);

// Send an APDU (SELECT PSE) using protocol T=0
var selectPse = Convert.FromHexString("00A404000E315041592E5359532E444446303100");
IdcChipIo response = await idc.ChipIoAsync(new IdcChipIo(IdcChipProtocol.T0, selectPse));
Console.WriteLine(Convert.ToHexString(response.Data));
```

## Ejecting and retaining

```csharp
await idc.EjectCardAsync();                         // to the exit position
// Customer takes the card → MediaRemoved

IdcRetainResult retained = await idc.RetainCardAsync();   // capture into the retain bin
```

!!! note "Version-dependent input"
    Below XFS 3.20 `WFS_CMD_IDC_EJECT_CARD` takes no input, so `EjectCardAsync` sends `NULL` regardless of the `position` argument in older sessions.

A card that is not taken can be retained by the SP automatically — watch `MediaRetained` and `MediaRetainedOutsideCommand`, and `RetainBinThreshold` for a full bin.

## A complete card session

```csharp
public async Task<string?> CardSessionAsync(CancellationToken ct)
{
    try
    {
        await idc.SetGuidanceLightAsync(IdcGuidanceLight.MediumFlash, cancellationToken: ct);
        var data = await idc.ReadRawDataAsync(IdcDataSource.Track2 | IdcDataSource.Chip, cancellationToken: ct);
        await idc.SetGuidanceLightAsync(IdcGuidanceLight.Off);

        var track2 = data.FirstOrDefault(d => d.DataSource == IdcDataSource.Track2 && d.Status == IdcDataStatus.Ok);
        if (track2 is null)
        {
            await idc.EjectCardAsync();
            return null;
        }

        // … transaction …
        return track2.Text;
    }
    catch (OperationCanceledException)
    {
        await idc.SetGuidanceLightAsync(IdcGuidanceLight.Off);
        return null;
    }
}
```

## Other commands

| Area | Methods |
|---|---|
| Forms | `GetFormListAsync`, `QueryFormAsync`, `ReadTrackAsync`, `WriteTrackAsync`, `ParseDataAsync` |
| Raw data | `ReadRawDataAsync`, `WriteRawDataAsync` |
| Chip | `ChipPowerAsync`, `ChipIoAsync` |
| Media | `EjectCardAsync`, `RetainCardAsync`, `ParkCardAsync`, `ResetCountAsync`, `ResetAsync` |
| EMV contactless | `EmvClessConfigureAsync`, `EmvClessPerformTransactionAsync`, `EmvClessIssuerUpdateAsync`, `EmvClessQueryApplicationsAsync` |
| Misc | `SetKeyAsync`, `QueryIfmIdentifiersAsync`, `SetGuidanceLightAsync`, `PowerSaveControlAsync` |

## Events

| Event | When |
|---|---|
| `InsertCard` | The reader waits for a card (execute event) |
| `MediaInserted`, `MediaRemoved` | Card inserted / taken |
| `InvalidMedia`, `InvalidTrackData`, `TrackDetected` | Unreadable card, invalid track, track detected |
| `MediaRetained`, `MediaRetainedOutsideCommand`, `RetainBinThreshold`, `RetainBinInserted`, `RetainBinRemoved` | Retain bin handling |
| `CardAction`, `MediaDetected` | Card moved after power failure / reset |
| `EmvClessReadStatus` | Progress of a contactless read |
| `DevicePositionChanged`, `PowerSaveChanged`, `StatusChanged` | Device notifications |

!!! warning "Text encoding"
    `IdcCardData.Text` decodes the data as ASCII. Use `Data` (raw bytes) when you need a different encoding.
