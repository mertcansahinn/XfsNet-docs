---
title: XfsNet Adapter
description: {{kernel}}.Adapters.XfsNet connects an XfsNet card reader to the {{kernel}} EMV kernel – activation, APDU transport, options, errors and concurrency.
lead: {{kernel}}.Adapters.XfsNet implements the kernel's ICardTransceiver on top of an XfsNet ICardReaderDevice, using the IDC chip power and chip I/O commands.
---

## Requirements

| Item | Value |
|---|---|
| Target framework | `net10.0-windows` |
| References | `{{kernel}}.Abstractions`, `XfsNet.Core`, `XfsNet.CardReader` |
| Process bitness | The same as `msxfs.dll`. With the usual 32-bit XFS Manager the host application must run as **x86**. The adapter and XfsNet assemblies are AnyCPU. |
| Card reader | A motorised or dip IDC service with chip support (its capabilities report T=0 and/or T=1) |

```text
Application (e.g. ATM middleware)
 ├── {{kernel}}                    EMV processing (selection, ODA, CVM, risk management, cryptograms)
 │     └── ICardTransceiver
 │            ▲
 ├── {{kernel}}.Adapters.XfsNet    chip power, protocol detection, APDU transport
 │            │
 └── XfsNet.CardReader             ICardReaderDevice (IDC, CWA 16926-4)
```

## Who does what

| Task | Owner |
|---|---|
| Open and close the IDC device, register for events | Application |
| Wait for the card (`ReadRawDataAsync`, `InsertCard`, `MediaInserted`) | Application |
| Power the chip, read the ATR, choose T=0 or T=1 | Adapter (`ActivateAsync`) |
| Exchange APDUs, including the T=0 transport layer | Adapter (`TransmitAsync`) |
| EMV transaction processing | {{kernel}} |
| Power the chip off | Adapter (`DeactivateAsync`) |
| Eject or retain the card, guidance lights | Application |

The adapter does not own the device. It never opens, closes or disposes it.

## Quick start

```csharp
using {{kernel}}.Adapters.XfsNet;
using {{kernel}}.Contact;
using XfsNet.CardReader;
using XfsNet.CardReader.Models;

using var idc = ICardReaderDevice.Create("CardReader1");
await idc.OpenAsync();

// 1) The application waits for the card
await idc.ReadRawDataAsync(IdcDataSource.Chip, timeout: 60_000);

// 2) Cold reset (warm reset as a fallback), ATR, protocol
XfsCardTransceiver card = await XfsCardTransceiver.ActivateAsync(idc);

// 3) EMV processing
var kernel = new ContactKernel(terminalConfiguration);          // one instance per terminal
using IContactTransactionSession session = kernel.CreateSession(card);

var selection = await session.SelectApplicationAsync();
// ... the remaining kernel steps – see the Transaction Walkthrough ...

// 4) Power off the chip, then the application decides about the card
await card.DeactivateAsync();
await idc.EjectCardAsync();
```

If the application powers the chip itself and already knows the protocol, create the transceiver directly:

```csharp
var card = new XfsCardTransceiver(idc, ChipProtocol.T0);
```

## Activation

`XfsCardTransceiver.ActivateAsync(idc, options?)`:

1. Sends `WFS_CMD_IDC_CHIP_POWER` with a cold reset.
2. If the service provider returns `WFS_ERR_IDC_ATRNOTOBTAINED`, tries a warm reset. Turn this off with `WarmResetWhenColdResetFails = false`.
3. Reads the protocol from TD1 in the ATR. If TD1 is absent, the protocol is T=0, the ISO/IEC 7816-3 default.
4. Returns the transceiver. `Protocol` tells you the protocol in use, `GetAnswerToReset()` returns a copy of the ATR.

If no ATR comes back, or the ATR indicates neither T=0 nor T=1, activation fails with `CardCommunicationException`.

```csharp
XfsCardTransceiver card = await XfsCardTransceiver.ActivateAsync(idc);
Console.WriteLine($"Protocol {card.Protocol}, ATR {Convert.ToHexString(card.GetAnswerToReset() ?? [])}");
```

## APDU transport

The kernel works with command and response APDUs. The transport-level status words `'61xx'` and `'6Cxx'` must never reach it (EMV Book 3 §6.3.5). The adapter resolves them:

| Situation | Adapter behaviour |
|---|---|
| T=0, case 1 | Sends P3 = `'00'` |
| T=0, case 2 | Sends P3 = Le. If the card answers `'6Cxx'`, repeats the command with P3 = `xx` |
| T=0, case 3 | Sends P3 = Lc |
| T=0, case 4 | Sends the command without Le. If the card answers `'61xx'`, sends GET RESPONSE with Le = `xx` |
| `'61xx'` repeated | Repeats GET RESPONSE and concatenates the data |
| T=0, case 4, warning `'62xx'` / `'63xx'` with no data | Sends GET RESPONSE with Le = `'00'`, then returns the data with the warning status |
| `'6Cxx'` to a command that carries data | Fails with `CardCommunicationException` |
| T=1 | Sends the APDU unchanged |

Two limits protect against misbehaving cards: at most 32 exchanges per APDU and at most 256 bytes of response data.

### Service providers that do the T=0 mapping themselves

Card reader service providers differ. Some expect a T=0 command TPDU in `WFS_CMD_IDC_CHIP_IO`; others accept an APDU and map it themselves. The default, `T0CommandEncoding.Tpdu`, makes the adapter do the mapping. If your service provider already does it, pass the APDU unchanged:

```csharp
var options = new XfsCardTransceiverOptions { T0CommandEncoding = T0CommandEncoding.Apdu };
XfsCardTransceiver card = await XfsCardTransceiver.ActivateAsync(idc, options);
```

`'61xx'` and `'6Cxx'` are still resolved in both modes.

!!! warning "Check this once per reader model"
    A wrong setting usually shows up as failing case 2 and case 4 commands. Verify `T0CommandEncoding` with real cards for every card reader model you support.

## Options

| Property | Default | Description |
|---|---|---|
| `ApduTimeout` | 30 s | Limit for one `TransmitAsync` call, including GET RESPONSE exchanges. When it elapses, the XFS request is cancelled. `null` = no adapter timeout. |
| `PowerTimeout` | 30 s | Limit for each chip power command |
| `T0CommandEncoding` | `Tpdu` | See above |
| `Protocol` | `null` | Forces T=0 or T=1 instead of reading the ATR |
| `WarmResetWhenColdResetFails` | `true` | Whether activation tries a warm reset after `ATRNOTOBTAINED` |

```csharp
var options = new XfsCardTransceiverOptions
{
    ApduTimeout = TimeSpan.FromSeconds(15),
    PowerTimeout = TimeSpan.FromSeconds(10),
    T0CommandEncoding = T0CommandEncoding.Apdu,
};
XfsCardTransceiver card = await XfsCardTransceiver.ActivateAsync(idc, options, cancellationToken);
```

## Errors

| XFS result | Exception seen by the kernel |
|---|---|
| `WFS_ERR_IDC_NOMEDIA`, `WFS_ERR_IDC_MEDIARETAINED` | `CardRemovedException` |
| `WFS_ERR_TIMEOUT` | `CardCommunicationException` |
| Any other `XfsException` | `CardCommunicationException`, with the `XfsException` as the inner exception |
| Cancelled through the kernel's `CancellationToken` | `OperationCanceledException` |
| Cancelled by someone else (e.g. `CancelAll` on the device) | `CardCommunicationException` |
| Adapter timeout | `CardCommunicationException` |

The kernel turns these exceptions into a terminated transaction. Exception messages contain the XFS function and error name, never card data.

```csharp
var result = await session.GenerateFirstCryptogramAsync(ct);
if (result.Outcome == TransactionOutcome.Terminated)
{
    // e.g. TerminationReason.CardRemoved or TerminationReason.CardCommunicationFailure
    log.LogWarning("Chip transaction terminated: {Reason}", result.Termination?.Reason);
}
```

Activation runs before a session exists, so handle its exceptions yourself:

```csharp
try
{
    card = await XfsCardTransceiver.ActivateAsync(idc, cancellationToken: ct);
}
catch (CardCommunicationException ex)
{
    // No usable chip: fall back according to your scheme rules, or eject the card
    log.LogWarning(ex, "Chip activation failed");
}
```

## Concurrency

XfsNet does not queue requests on a device. While a kernel session is running, the application must not send other commands to the same card reader. The kernel never calls `TransmitAsync` concurrently; if it is called concurrently on the same transceiver, the second call fails with `InvalidOperationException`.

Different card readers can run their own sessions in parallel. Each needs its own transceiver and its own session; one `ContactKernel` instance can serve all of them.

## Security

- The adapter writes no logs. It never puts APDU data, the PAN or other card data into exception messages.
- PIN entry is not part of the adapter. The kernel never receives the PIN; online and offline PIN go through the PIN pad, which is the application's responsibility (see [Cardholder verification](emv-transaction.md#cardholder-verification)).

## Testing

The adapter's transport logic is covered by unit tests that run without XFS or a card reader. Test against real hardware with your own integration test or sample application, one reader model at a time, paying particular attention to `T0CommandEncoding`.
