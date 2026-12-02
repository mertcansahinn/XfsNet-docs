---
title: Hosting & Dependency Injection
description: Configure XfsNet with AddXfsNet, discover logical services, inject devices and observe their connection state.
lead: XfsNet.Hosting turns the XFS configuration of the machine into ready-to-use, dependency-injected device singletons that are opened when your application starts.
---

## Registering XfsNet

`AddXfsNet` has two overloads: bind options from configuration, or configure them in code. Both can be combined.

<div class="code-tabs" data-tabs="From configuration|In code|Both" markdown="1">

```csharp
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"));
```

```csharp
builder.Services.AddXfsNet(o =>
{
    o.Defaults.AppId = "MyAtmApp";
    o.Defaults.OpenTimeout = 60_000;
    o.OpenRetryDelay = TimeSpan.FromSeconds(15);
    o.IncludeClasses = [XfsServiceClass.PIN, XfsServiceClass.IDC, XfsServiceClass.CDM];
});
```

```csharp
// Values are bound from configuration first, then the delegate runs.
// Use it for settings that cannot come from JSON (delegates, simulators).
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"), o =>
{
    o.Filter = service => !service.LogicalName.StartsWith("Test", StringComparison.OrdinalIgnoreCase);
    o.ConfigureDevice = (descriptor, options) =>
    {
        if (descriptor.ServiceClass == XfsServiceClass.CDM)
            options.ExecuteTimeout = 180_000;
    };
});
```

</div>

## What happens at startup

<div class="diagram">
<svg viewBox="0 0 760 120" role="img" aria-label="Startup pipeline">
  <defs><marker id="ah2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill" d="M0 0L10 5L0 10z"/></marker></defs>
  <rect class="d-box" x="10" y="30" width="160" height="60" rx="10"/><text class="t-head" x="90" y="56" text-anchor="middle">Discovery</text><text class="t-mute" x="90" y="75" text-anchor="middle">LOGICAL_SERVICES</text>
  <path class="d-arrow ack" d="M172 60H200" marker-end="url(#ah2)"/>
  <rect class="d-box" x="202" y="30" width="160" height="60" rx="10"/><text class="t-head" x="282" y="56" text-anchor="middle">Registration</text><text class="t-mute" x="282" y="75" text-anchor="middle">keyed singletons</text>
  <path class="d-arrow ack" d="M364 60H392" marker-end="url(#ah2)"/>
  <rect class="d-box" x="394" y="30" width="160" height="60" rx="10"/><text class="t-head" x="474" y="56" text-anchor="middle">Create</text><text class="t-mute" x="474" y="75" text-anchor="middle">StartingAsync</text>
  <path class="d-arrow ack" d="M556 60H584" marker-end="url(#ah2)"/>
  <rect class="d-box2" x="586" y="30" width="164" height="60" rx="10"/><text class="t-head" x="668" y="56" text-anchor="middle">Open (parallel)</text><text class="t-mute" x="668" y="75" text-anchor="middle">StartAsync + retries</text>
</svg>
</div>

1. **Discovery.** `XfsConfig.GetLogicalServices()` enumerates `LOGICAL_SERVICES` through `xfs_conf.dll` (the registry is never read directly). The `class` value of each service (`"CDM"`, `"cdm"`, …) is parsed into `XfsServiceClass`.
2. **Mapping.** Each class with an implementation is mapped to its interface. Classes without an implementation (CHK, DEP, …) are skipped and logged. Several logical services of the same class become several devices.
3. **Registration.** Every device is registered as a singleton — keyed by logical name, as its plain interface, in `IEnumerable<T>`, and additionally as `IXfsDevice`.
4. **Lifecycle.** A hosted lifecycle service creates the device objects in `StartingAsync`, opens them in parallel in `StartAsync` (retrying failed opens), and closes them on shutdown.

!!! warning "Discovery runs during registration"
    Keyed services must be known when the container is built, so discovery happens **inside** the `AddXfsNet(...)` call. Configure everything that affects discovery (filters, classes, manual devices, mappings) in the `AddXfsNet` delegate — a later `services.Configure<XfsHostingOptions>(...)` is too late. `AddXfsNet` can only be called once.

!!! note "Development machines"
    If the XFS configuration cannot be read (no XFS installed), discovery logs the problem and the application still starts with zero devices.

## Hosting options

These are the properties of `XfsHostingOptions` (section `"Xfs"`):

| Option | Default | Description |
|---|---|---|
| `DiscoverFromXfsConfig` | `true` | Enumerate `LOGICAL_SERVICES`. Set to `false` to use only `Devices` entries with a `Class`. |
| `IncludeClasses` | `null` (all) | Only register these service classes. |
| `Filter` | `null` | `Func<XfsLogicalService, bool>` to accept or reject discovered services (code only; `XfsLogicalService` has `LogicalName`, `Class`, `Provider`, `Type`, `Values`). |
| `Devices` | empty | Per-logical-name overrides, or manual devices (see below). Case-insensitive. |
| `Defaults` | `new()` | `XfsDeviceOptions` applied to every device — see [Device Options](device-options.md). |
| `ConfigureDevice` | `null` | `Action<XfsDeviceDescriptor, XfsDeviceOptions>` for per-device code configuration. |
| `OpenOnStartup` | `true` | Open devices when the host starts. |
| `WaitForDevicesOnStartup` | `true` | Let host startup wait for the first open attempts. |
| `StartupTimeout` | `00:02:00` | Maximum time to wait for devices during startup. |
| `ThrowOnStartupFailure` | `false` | Fail host startup when a device cannot be opened. |
| `OpenRetryDelay` | `00:00:30` | Delay between open attempts for devices that failed to open. |
| `MaxOpenAttempts` | `0` (unlimited) | Stop retrying after this many attempts. |
| `ShutdownTimeout` | `00:00:30` | Maximum time to close devices on shutdown. |

### Per-device entries

`Devices` is keyed by **logical service name**. An entry either tweaks a discovered service or, with `Class`, adds a service that is not in `LOGICAL_SERVICES`:

| Property | Description |
|---|---|
| `Enabled` | `false` excludes the service entirely. |
| `Class` | Service class (`"CDM"`, `"PIN"`, …) for manually added devices. |
| `OpenOnStartup` | Override the global `OpenOnStartup`. |
| `AppId`, `TraceLevel` | Override `WFSOpen` application id and trace level. |
| `OpenTimeout`, `InfoTimeout`, `ExecuteTimeout`, `LockTimeout` | Override default timeouts (milliseconds). |

```json
{
  "Xfs": {
    "Defaults": { "AppId": "MyAtmApp", "OpenTimeout": 60000, "TraceLevel": "None" },
    "OpenRetryDelay": "00:00:30",
    "StartupTimeout": "00:02:00",
    "MaxOpenAttempts": 0,
    "Devices": {
      "cdm002":   { "ExecuteTimeout": 180000 },
      "PinPad2":  { "Enabled": false },
      "Coin1":    { "OpenOnStartup": false },
      "MyDevice": { "Class": "CDM" }
    }
  }
}
```

## Injecting devices

Each logical service is **one singleton**. Pick the injection style that fits:

<div class="code-tabs" data-tabs="By logical name|Single device|All devices|Registry" markdown="1">

```csharp
// Two dispenser towers on the same machine
public sealed class DispenseService(
    [FromKeyedServices("cdm001")] ICashDispenserDevice tower1,
    [FromKeyedServices("cdm002")] ICashDispenserDevice tower2) { }
```

```csharp
// Only one PIN pad configured: the plain interface resolves it.
// (With several devices of a class the last registered one wins – use keyed services.)
public sealed class PinService(IPinPadDevice pin) { }
```

```csharp
// Every dispenser (bills + coins), and every device of any class
public sealed class CashService(IEnumerable<ICashDispenserDevice> dispensers, IEnumerable<IXfsDevice> all) { }
```

```csharp
public sealed class DeviceLookup(IXfsDeviceRegistry xfs)
{
    public ICashDispenserDevice Tower(string name) => xfs.GetDevice<ICashDispenserDevice>(name);

    public IPinPadDevice Pin() => xfs.GetSingle<IPinPadDevice>();      // exactly one expected

    public bool TryCamera(string name, out ICameraDevice? cam) => xfs.TryGetDevice(name, out cam);

    public IReadOnlyList<IXfsDevice> Printers() => xfs.GetDevices(XfsServiceClass.PTR);
}
```

</div>

!!! warning "Do not dispose injected devices"
    Devices are shared singletons owned by the host. Short-lived objects that subscribe to device events must **unsubscribe** in their own `Dispose`, otherwise the device keeps them alive.

```csharp
public sealed class ReceiptWatcher : IDisposable
{
    private readonly IPrinterDevice _ptr;

    public ReceiptWatcher([FromKeyedServices("ReceiptPrinter1")] IPrinterDevice ptr)
    {
        _ptr = ptr;
        _ptr.MediaTaken += OnMediaTaken;
    }

    private void OnMediaTaken(object? sender, XfsEventArgs e) => Console.WriteLine("Receipt taken");

    public void Dispose() => _ptr.MediaTaken -= OnMediaTaken;
}
```

## Connection state and health

`IXfsDeviceRegistry` tracks the connection state of every device as an `XfsDeviceStatus` record (`Descriptor`, `State`, `OpenAttempts`, `LastError`, `ChangedAt`). `State` is an `XfsConnectionState`:

`NotCreated` → `Created` → `Opening` → `Open` · `Failed` · `Closing` → `Closed`

```csharp
// A health endpoint
app.MapGet("/health/devices", (IXfsDeviceRegistry xfs) =>
    xfs.GetStatuses().Select(s => new { s.LogicalName, s.State, s.OpenAttempts, s.LastError, s.ChangedAt }));

// React to state changes
registry.StatusChanged += (_, e) =>
    logger.LogInformation("{Device}: {Old} -> {New}", e.Current.LogicalName, e.Previous.State, e.Current.State);
```

When a device's message loop stops unexpectedly, its state becomes `Failed` (see [Threading & Logging](threading.md#message-loop-safety-net)).

!!! info "Liveness after startup"
    The hosted service opens devices and retries failed opens during startup. It does not reopen a session that is lost later — that recovery decision belongs to your application.

## Simulators and custom mappings

The mapping between a service class and an implementation is public. Replace a class with a simulator — useful for kiosks under development or for integration tests:

```csharp
builder.Services.AddXfsNet(o =>
{
    o.DiscoverFromXfsConfig = false;
    o.Devices["PinPad1"] = new XfsDeviceEntry { Class = XfsServiceClass.PIN };

    // SimulatedPinPad implements IPinPadDevice
    o.MapDevice<IPinPadDevice>(XfsServiceClass.PIN, (name, options) => new SimulatedPinPad(name, options));
});
```

`UnmapDevice(XfsServiceClass)` removes a mapping so that class is skipped during discovery.

### Testing your application

Because applications only see interfaces, the simplest seam for unit tests is your own HAL interface. Keep the device-facing code in a thin class and test the business logic against a fake:

```csharp
public interface ICardService
{
    Task<string?> ReadTrack2Async(CancellationToken ct);
    Task EjectAsync();
}

// Production implementation wraps ICardReaderDevice; tests use a fake.
public sealed class FakeCardService : ICardService
{
    public string? NextTrack2 { get; set; } = "4111111111111111=2812";
    public Task<string?> ReadTrack2Async(CancellationToken ct) => Task.FromResult(NextTrack2);
    public Task EjectAsync() => Task.CompletedTask;
}
```

For integration tests without hardware, map the device class to a simulator as shown above.

## Using XfsConfig directly

The configuration API is public if you need to inspect logical services yourself:

```csharp
foreach (var service in XfsConfig.GetLogicalServices())
    Console.WriteLine($"{service.LogicalName,-24} {service.Class,-5} {service.Provider}");
```
