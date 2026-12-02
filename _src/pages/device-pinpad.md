---
title: PIN Pad (PIN)
description: Using IPinPadDevice – PIN entry, PIN blocks, numeric data entry, key details and keypad events.
lead: IPinPadDevice wraps the PIN service class (CWA 16926-6): secure PIN entry, PIN block generation, plain data entry, cryptography and key management on the encrypting PIN pad (EPP).
---

## Getting the device

```csharp
using XfsNet.PinPad;
using XfsNet.PinPad.Models;

// Hosting
public sealed class PinService([FromKeyedServices("PinPad1")] IPinPadDevice pin) { }

// Standalone
using var pin = IPinPadDevice.Create("PinPad1", new XfsDeviceOptions { AppId = "MyAtmApp" });
await pin.OpenAsync();
```

## Status and capabilities

```csharp
PinStatus status = await pin.GetStatusAsync();
Console.WriteLine($"Device {status.Device}, encryption {status.EncryptionState}");

PinCapabilities caps = await pin.GetCapabilitiesAsync();

// Keys loaded in the EPP
foreach (var key in await pin.GetKeyDetailAsync())
    Console.WriteLine($"{key.Name,-16} {key.Use,-30} loaded={key.Loaded}");

// Function keys (FDKs) the pad supports
var fk = await pin.GetFunctionKeyDetailAsync();
Console.WriteLine($"Function keys: {fk.FunctionKeys}");
```

## PIN entry and PIN block

PIN entry is a two-step flow in XFS: `GetPinAsync` collects the digits inside the EPP (they never reach your application), then `GetPinBlockAsync` encrypts them into a PIN block.

```csharp
pin.KeyPressed += (_, e) =>
{
    // e.Key.Character is null for digits during secure PIN entry – show a mask
    screen.PinMask(e.Completion);
};

var entry = await pin.GetPinAsync(new PinEntryRequest
{
    MinLength = 4,
    MaxLength = 6,
    AutoEnd = true,          // finish automatically at MaxLength
    Echo = '*',
});

switch (entry.Completion)
{
    case PinCompletion.Enter:
    case PinCompletion.Auto:
        byte[]? pinBlock = await pin.GetPinBlockAsync(new PinBlockRequest
        {
            Key = "PINKEY",
            CustomerData = pan.Substring(pan.Length - 13, 12),   // 12 rightmost PAN digits without check digit (ISO 0)
            Format = PinFormat.Iso0,
            Padding = 0x0F,
        });
        await host.AuthorizeAsync(pinBlock!);
        break;

    case PinCompletion.Cancel:
        screen.Show("TransactionCanceled");
        break;
}

Console.WriteLine($"{entry.Digits} digits entered");
```

!!! danger "Never log PIN-related data"
    Do not log `KeyPressed` details, PIN blocks, keys or customer data. XfsNet itself never logs command inputs or outputs.

### Canceling PIN entry

```csharp
using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(30));
try
{
    var entry = await pin.GetPinAsync(request, cancellationToken: timeout.Token);
}
catch (XfsCanceledException)
{
    screen.Show("Timeout");
}
```

## Plain data entry (amounts, menu choices)

`GetDataAsync` returns the pressed keys in clear — use it for amounts or menu selections, never for secrets.

```csharp
const PinFunctionKey Digits =
    PinFunctionKey.Key0 | PinFunctionKey.Key1 | PinFunctionKey.Key2 | PinFunctionKey.Key3 | PinFunctionKey.Key4 |
    PinFunctionKey.Key5 | PinFunctionKey.Key6 | PinFunctionKey.Key7 | PinFunctionKey.Key8 | PinFunctionKey.Key9;

var data = await pin.GetDataAsync(new PinGetDataRequest
{
    MaxLength = 6,
    AutoEnd = false,
    ActiveKeys = Digits | PinFunctionKey.Enter | PinFunctionKey.Cancel | PinFunctionKey.Clear,
    TerminateKeys = PinFunctionKey.Enter | PinFunctionKey.Cancel,
});

if (data.Completion == PinCompletion.Enter && uint.TryParse(data.Text, out var amount))
    await DispenseAsync(amount);
```

`PinDataResult.Keys` contains every `PinKeyPress` (`Completion`, `Digit`, `Character`, `FunctionKey`, `Fdk`); `Text` concatenates the characters.

## Cryptography and key management

The interface exposes the full command set, each as a single XFS request:

| Area | Methods |
|---|---|
| Keys | `ImportKeyAsync`, `ImportKeyExAsync`, `ImportKeyBlockAsync`, `DeriveKeyAsync`, `GenerateKcvAsync`, `GetKeyDetailAsync`, `GetKeyDetailExAsync`, `GetKeyDetail340Async` |
| Crypto | `CryptAsync`, `Crypt340Async`, `GetPinBlockExAsync`, `SetPinBlockDataAsync` |
| Local verification | `LocalDesAsync`, `CreateOffsetAsync`, `LocalVisaAsync`, `LocalEurochequeAsync`, `LocalBanksysAsync` |
| Initialisation & HSM | `InitializationAsync`, `HsmInitAsync`, `HsmSetTDataAsync`, `SetLogicalHsmAsync`, `QueryLogicalHsmDetailAsync` |
| Secure messaging | `SecureMsgSendAsync`, `SecureMsgReceiveAsync`, `EncIoAsync`, `SecureKeyEntryAsync` |
| Layout & feedback | `GetLayoutAsync`, `DefineLayoutAsync`, `KeypressBeepAsync`, `SetGuidanceLightAsync`, `MaintainPinAsync` |

```csharp
// Key check value of a loaded key
byte[]? kcv = await pin.GenerateKcvAsync("PINKEY", PinKeyCheckMode.Zero);
Console.WriteLine(Convert.ToHexString(kcv ?? []));

// Blink the PIN pad guidance light while waiting for input
await pin.SetGuidanceLightAsync(PinGuidanceLight.MediumFlash);
```

!!! note "Kept off the interface"
    Commands that require building native structures yourself — `StartAuthenticateAsync`, `AuthenticateAsync`, the generic `EncIoAsync<T>` and `SynchronizeCommandAsync` — are not on `IPinPadDevice`. The typed `EncIoAsync(PinEncIoData)` is.

## Events

| Event | When |
|---|---|
| `KeyPressed` | A key was pressed during `GetPin` / `GetData` / `SecureKeyEntry` (`PinKeyEventArgs`) |
| `EnterData` | The device is ready for data entry |
| `IllegalKeyAccess` | A key was used illegally |
| `Initialized` | The EPP was initialised |
| `LayoutReported`, `DukptKsn`, `OptRequired`, `HsmChanged`, `HsmTDataChanged`, `CertificateChanged` | Layout, DUKPT, HSM and certificate notifications |
| `DevicePositionChanged`, `PowerSaveChanged`, `StatusChanged` | Device position, power save, 3.40 status change |
| + all [common system events](events.md#common-system-events-ixfsdevice) | |
