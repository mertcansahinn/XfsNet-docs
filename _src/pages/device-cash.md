---
title: Cash Dispenser & Cash-In
description: Using ICashDispenserDevice and ICashInDevice – dispense, present, retract, cash units, cash-in transactions and refused notes.
lead: The CDM (CWA 16926-5) and CIM (CWA 16926-15) classes move money. XfsNet maps every command one-to-one — sequencing and reconciliation stay in your hands.
---

!!! danger "Money commands and errors"
    For every command on this page, an `XfsException` with `Phase = Completion` means the device **received** the command. Notes may have moved. Never retry automatically — read status and cash unit counters and follow your reconciliation procedure. See [Ack & Completion](ack-completion.md).

## Cash dispenser (CDM)

### Information

```csharp
using XfsNet.CashDispenser;
using XfsNet.CashDispenser.Models;

using var cdm = ICashDispenserDevice.Create("CurrencyDispenser1");
await cdm.OpenAsync();

CdmStatus status = await cdm.GetStatusAsync();
Console.WriteLine($"{status.Device} dispenser={status.Dispenser} safe door={status.SafeDoor}");

// Amounts in XFS are integers; the exponent tells you the scale (USD, exponent 0 → whole dollars)
foreach (var e in await cdm.GetCurrencyExponentsAsync())
    Console.WriteLine($"{e.CurrencyId} exponent {e.Exponent}");

CdmCashUnitInfo units = await cdm.GetCashUnitInfoAsync();
foreach (var u in units.CashUnits)
    Console.WriteLine($"#{u.Number} {u.UnitId,-8} {u.Type,-12} {u.CurrencyId} {u.Values,6} count={u.Count,5} {u.Status}");
```

### Dispense and present

```csharp
cdm.ItemsPresented += (_, _) => screen.Show("TakeYourCash");
cdm.ItemsTaken     += (_, e) => journal.Write($"Cash taken at {e.Position}");

// Optional: let the SP calculate the mix first
CdmDenomination? mix = await cdm.DenominateAsync(new CdmDenominateRequest
{
    Denomination = new CdmDenomination { CurrencyId = "USD", Amount = 1500 },
});

// Dispense into the intermediate stacker, then present separately
var dispense = cdm.DispenseAsync(new CdmDispenseRequest
{
    Denomination = new CdmDenomination { CurrencyId = "USD", Amount = 1500 },
    Present = false,
});
journal.Write($"DISPENSE #{await dispense.Accepted}");
CdmDenomination? dispensed = await dispense;

await cdm.PresentAsync();          // opens the shutter, customer takes the notes → ItemsTaken
```

Set `Present = true` to dispense and present in one command.

### Notes not taken

```csharp
var present = await cdm.GetPresentStatusAsync();

// Retract to the retract cassette
IReadOnlyList<CdmItemNumber> retracted = await cdm.RetractAsync(new CdmRetractRequest
{
    RetractArea = CdmRetractArea.Retract,
    Index = 1,
});
```

### Execute events during a dispense

| Event | Meaning |
|---|---|
| `StartDispense` | Dispensing started (3.30+) |
| `DelayedDispense` | Dispensing will start after a delay |
| `SubDispenseOk` | A part of a bundle was dispensed successfully |
| `PartialDispense` | The dispense is split into several bundles |
| `IncompleteDispense` | Not all notes could be dispensed — `CdmDenominationEventArgs` describes what was |
| `NoteError` | Note error (double note, skew, …) |
| `CashUnitError` | A cash unit failed during the command |

```csharp
cdm.IncompleteDispense += (_, e) => journal.Write($"INCOMPLETE DISPENSE request {e.RequestId}");
cdm.CashUnitThreshold  += (_, e) => maintenance.Notify("Cash unit threshold reached");
cdm.SafeDoorOpened     += (_, _) => alarms.Raise("Safe door opened");
```

### Replenishment

```csharp
// Start an exchange for cassettes 1 and 2; the SP returns their current state
CdmCashUnitInfo current = await cdm.StartExchangeAsync(new CdmStartExchangeRequest
{
    ExchangeType = CdmExchangeType.ByHand,
    CashUnitNumbers = [1, 2],
});

// … operator replaces the cassettes, then the new counts are written back …
var updated = current with
{
    CashUnits = [.. current.CashUnits.Select(u => u with { InitialCount = 2000, Count = 2000 })],
};
await cdm.EndExchangeAsync(updated);
```

Other commands: `CountAsync`, `RejectAsync`, `OpenShutterAsync`, `CloseShutterAsync`, `SetCashUnitInfoAsync`, `SetTellerInfoAsync`, `SetMixTableAsync`, `CalibrateCashUnitAsync`, `TestCashUnitsAsync`, `OpenSafeDoorAsync`, `PrepareDispenseAsync`, `SetBlacklistAsync`, `SetClassificationListAsync`, `SetGuidanceLightAsync`, `PowerSaveControlAsync`, `ResetAsync`.

### Several dispensers

Machines with two towers or a coin dispenser have several CDM logical services. Each is an `ICashDispenserDevice`:

```csharp
public sealed class Dispensers(
    [FromKeyedServices("cdm001")] ICashDispenserDevice notesTower1,
    [FromKeyedServices("cdm002")] ICashDispenserDevice notesTower2,
    [FromKeyedServices("Coin1")]  ICashDispenserDevice coins);
```

## Cash-in (CIM)

### A deposit transaction

```csharp
using XfsNet.CashIn;
using XfsNet.CashIn.Models;

using var cim = ICashInDevice.Create("CashAcceptor1");
cim.InsertItems  += (_, _) => screen.Show("InsertNotes");
cim.InputRefused += (_, e) => screen.Show($"NotesRefused:{e.Reason}");
cim.ItemsTaken   += (_, _) => screen.Show("ThankYou");
await cim.OpenAsync();

// NoteId → currency/value mapping
var noteTypes = await cim.GetBanknoteTypesAsync();

await cim.CashInStartAsync(new CimCashInStartRequest { UseRecycleUnits = true });

IReadOnlyList<CimNoteNumber> escrow = await cim.CashInAsync();   // notes accepted into escrow
foreach (var n in escrow)
    Console.WriteLine($"note {n.NoteId}: {n.Count}");

if (await customer.ConfirmAsync(escrow))
{
    CimCashUnitInfo stored = await cim.CashInEndAsync();         // move escrow to cassettes
}
else
{
    await cim.CashInRollbackAsync();                             // return the notes
}
```

`CashInAsync` can be called several times within one transaction to accept more notes. Calling it without `CashInStartAsync` completes with `SequenceError`.

### Status of the current transaction

```csharp
CimCashInStatus cashIn = await cim.GetCashInStatusAsync();
CimCashUnitInfo info = await cim.GetCashUnitInfoAsync();
```

### Recycling, replenishment and configuration

| Area | Methods |
|---|---|
| Transaction | `CashInStartAsync`, `CashInAsync`, `CashInEndAsync`, `CashInRollbackAsync`, `RetractAsync`, `SetCashInLimitAsync` |
| Shutters & positions | `OpenShutterAsync`, `CloseShutterAsync`, `GetPositionCapabilitiesAsync`, `GetPresentStatusAsync` |
| Cash units | `GetCashUnitInfoAsync`, `SetCashUnitInfoAsync`, `StartExchangeAsync`, `EndExchangeAsync`, `CashUnitCountAsync`, `ReplenishAsync`, `GetReplenishTargetsAsync`, `GetDepleteSourcesAsync` |
| Note handling | `ConfigureCashInUnitsAsync`, `ConfigureNoteTypesAsync`, `ConfigureNoteReaderAsync`, `GetItemInfoAsync`, `GetAllItemsInfoAsync`, blacklist / classification list |
| P6 signatures | `GetP6InfoAsync`, `GetP6SignatureAsync`, `CreateP6SignatureAsync`, `CompareP6SignatureAsync` |
| Misc | `DeviceLockControlAsync`, `SetModeAsync`, `OpenSafeDoorAsync`, `SetGuidanceLightAsync`, `PowerSaveControlAsync`, `ResetAsync` |

### Events

| Event | Meaning |
|---|---|
| `InsertItems` | Device is ready for notes |
| `InputRefused` | Notes were refused (`Reason`) |
| `SubCashIn` | Notes accepted during a multi-step cash-in |
| `NoteError`, `CashUnitError` | Note or unit errors |
| `ItemsPresented`, `ItemsTaken`, `ItemsInserted` | Customer interaction at the positions |
| `CashUnitThreshold`, `CashUnitInfoChanged`, `CountsChanged` | Cash unit changes |
| `IncompleteReplenish`, `IncompleteDeplete` | Replenish/deplete did not finish |
| `InputP6`, `InfoAvailable`, `CountAccuracyChanged`, `ShutterStatusChanged`, `SafeDoorOpened`, `SafeDoorClosed`, `StatusChanged` | Other notifications |
