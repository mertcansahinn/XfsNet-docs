---
title: Device Options
description: XfsDeviceOptions – application id, timeouts, event registration, message thread, versions and logging for each device.
lead: XfsDeviceOptions controls how a single device opens its session, which timeouts it uses, where events are raised and how it logs.
---

## Where options come from

- **With hosting:** `XfsHostingOptions.Defaults` is cloned for every device, then the matching `Devices["name"]` entry is applied, then `ConfigureDevice` runs.
- **Without hosting:** pass an instance to the factory: `IPinPadDevice.Create("PinPad1", options)`.

`IXfsDevice.Options` exposes the options a device was created with.

## Reference

| Property | Default | XFS / meaning |
|---|---|---|
| `AppId` | `"XfsNet"` | `lpszAppID` of `WFSOpen`. Shown in SP traces and VDM application lists. |
| `TraceLevel` | `None` | `dwTraceLevel` of `WFSOpen` (`Api`, `AllApi`, `Spi`, `AllSpi`, `Manager`). |
| `OpenTimeout` | `60000` | `WFSOpen` timeout in ms. `0` = `WFS_INDEFINITE_WAIT`. |
| `InfoTimeout` | `30000` | Default timeout for GetInfo requests. |
| `ExecuteTimeout` | `WFS_INDEFINITE_WAIT` | Default timeout for Execute requests — infinite, because many commands wait for a customer (PIN entry, card insertion, taking notes). |
| `LockTimeout` | `30000` | Default timeout for `WFSLock`. |
| `ServiceVersions` | `null` | Service version range offered in `WFSOpen`. `null` = the device class default. See [Version Definition](versions.md). |
| `ApiVersions` | `XfsManager.DefaultApiVersions` | API version range for `WFSStartUp`. |
| `StartUpManager` | `true` | Call `WFSStartUp` automatically on open (reference counted, shared by all devices). |
| `AutoRegisterEvents` | `true` | Call `WFSRegister` right after a successful open. |
| `EventClasses` | `All` | Event classes registered automatically (`Service`, `User`, `System`, `Execute`). |
| `UseDedicatedMessageThread` | `true` | Each device runs its own STA thread with a message-only window. Set `false` to use the creating thread's message loop (WinForms UI thread). |
| `CreateAppHandle` | `false` | Create a device-specific `hApp` with `WFSCreateAppHandle`. |
| `AppHandle` | `WFS_DEFAULT_HAPP` | An externally created `hApp` (when `CreateAppHandle` is `false`). |
| `EventContext` | `null` | `SynchronizationContext` that typed events are posted to. `null` = raised synchronously on the device's message thread — keep handlers short, or set a context for longer work ([Events](events.md#where-handlers-run)). |
| `LoggerFactory` | `null` | Logger factory for device logs. Hosting sets it from DI automatically. |

Many commands also take an optional `uint? timeout` argument that overrides `InfoTimeout` / `ExecuteTimeout` for one call:

```csharp
// Wait at most 30 seconds for a barcode, regardless of ExecuteTimeout
var codes = await bcr.ReadAsync([BcrSymbology.QrCode], timeout: 30_000);
```

## Examples

### A typical production setup

```json
{
  "Xfs": {
    "Defaults": {
      "AppId": "ContosoATM",
      "TraceLevel": "None",
      "OpenTimeout": 60000,
      "InfoTimeout": 30000,
      "LockTimeout": 30000,
      "EventClasses": "All"
    },
    "Devices": {
      "CurrencyDispenser1": { "ExecuteTimeout": 180000 },
      "ReceiptPrinter1":    { "ExecuteTimeout": 60000 }
    }
  }
}
```

### Per-device configuration in code

```csharp
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"), o =>
{
    o.ConfigureDevice = (descriptor, options) =>
    {
        switch (descriptor.ServiceClass)
        {
            case XfsServiceClass.VDM:
                // VDM ModeEntered/ModeExited are system events – make sure System is registered
                options.EventClasses = XfsEventClass.System | XfsEventClass.Service;
                break;

            case XfsServiceClass.PTR when descriptor.LogicalName.StartsWith("Journal"):
                options.ExecuteTimeout = 20_000;
                break;
        }
    };
});
```

### WinForms: raise events on the UI thread

```csharp
public partial class MainForm : Form
{
    private readonly IPinPadDevice _pin;

    public MainForm()
    {
        InitializeComponent();

        _pin = IPinPadDevice.Create("PinPad1", new XfsDeviceOptions
        {
            AppId = "PinPadDemo",
            EventContext = SynchronizationContext.Current,   // UI thread
        });
        _pin.KeyPressed += (_, e) => statusLabel.Text = $"Key: {e.Key.Character?.ToString() ?? "*"}";
    }

    protected override async void OnLoad(EventArgs e)
    {
        base.OnLoad(e);
        await _pin.OpenAsync();
    }
}
```

!!! tip "Dedicated thread vs. UI thread"
    Keep `UseDedicatedMessageThread = true` (default) even in WinForms and use `EventContext` to marshal events to the UI. Setting it to `false` makes XFS completions depend on your UI thread pumping messages — a long-running UI handler would then delay every device completion.

### Manual event registration

```csharp
var options = new XfsDeviceOptions { AutoRegisterEvents = false };
using var idc = ICardReaderDevice.Create("CardReader1", options);

await idc.OpenAsync();
await idc.RegisterAsync(XfsEventClass.Execute | XfsEventClass.Service | XfsEventClass.System);
// …
await idc.DeregisterAsync(XfsEventClass.None);   // None + default hWnd = remove all registrations
```

### XFS traces for a support case

```csharp
// Temporarily raise the trace level of a running device (WFMSetTraceLevel)
device.SetTraceLevel(XfsTraceLevel.AllApi | XfsTraceLevel.AllSpi);
// … reproduce …
device.SetTraceLevel(XfsTraceLevel.None);
```
