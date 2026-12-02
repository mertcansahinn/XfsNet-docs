---
title: Quick Start
description: Reference XfsNet, configure a .NET host and open your first XFS device.
lead: From an empty project to a running device in a few minutes — with dependency injection, or with a plain console app.
---

## Prerequisites

- **.NET 10 SDK** on a Windows machine.
- An XFS 3.x runtime: `msxfs.dll` and `xfs_conf.dll` installed by the ATM vendor, plus configured **logical services** (`HKEY_LOCAL_MACHINE\SOFTWARE\XFS\LOGICAL_SERVICES`).
- The **bitness** of your process must match `msxfs.dll`. On most ATMs the XFS Manager is 32-bit, so build the host as x86.

!!! note "No ATM at hand?"
    On a development machine without XFS installed, the library still loads: discovery finds no logical services, the host starts and the device list is empty.

## 1. Reference the libraries

XfsNet is split into small assemblies: `XfsNet.Core`, `XfsNet.Hosting` and one library per device class. Reference `XfsNet.Hosting` to get all device classes with DI support, or only the device libraries you need.

!!! info "Packages"
    NuGet packages are not published yet. Until then, add the XfsNet repository to your solution (or as a git submodule) and use project references.

```xml
<Project Sdk="Microsoft.NET.Sdk.Web">

  <PropertyGroup>
    <TargetFramework>net10.0-windows</TargetFramework>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
    <!-- msxfs.dll on ATMs is usually 32-bit -->
    <PlatformTarget>x86</PlatformTarget>
  </PropertyGroup>

  <ItemGroup>
    <ProjectReference Include="..\XfsNet\XfsNet.Hosting\XfsNet.Hosting.csproj" />
  </ItemGroup>

</Project>
```

The device libraries target `net10.0-windows` with Windows Forms enabled (each device owns a message-only `NativeWindow`), so your host must target `net10.0-windows` as well. If your SDK does not bring the Windows Desktop runtime in transitively, add it explicitly:

```xml
<ItemGroup>
  <FrameworkReference Include="Microsoft.WindowsDesktop.App.WindowsForms" />
</ItemGroup>
```

## 2. Register XfsNet in the host

```csharp
// Program.cs  (AddXfsNet lives in the Microsoft.Extensions.DependencyInjection namespace)
var builder = WebApplication.CreateBuilder(args);   // or Host.CreateApplicationBuilder(args)

builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"));

var app = builder.Build();
app.Run();
```

`AddXfsNet` reads `LOGICAL_SERVICES`, creates one singleton per logical service, registers it under its interface (keyed by logical name) and opens every device when the host starts.

## 3. Configure

```json
{
  "Xfs": {
    "Defaults": {
      "AppId": "MyAtmApp",
      "OpenTimeout": 60000,
      "TraceLevel": "None"
    },
    "OpenRetryDelay": "00:00:30",
    "StartupTimeout": "00:02:00",
    "Devices": {
      "PinPad2": { "Enabled": false }
    }
  },
  "Logging": {
    "LogLevel": { "XfsNet": "Information" }
  }
}
```

Every option is described in [Hosting & Dependency Injection](configuration.md) and [Device Options](device-options.md).

## 4. Use a device

Inject the device interface. With a single device of a class, the plain interface works; with several, use the logical name as the key.

```csharp
using XfsNet.CardReader;
using XfsNet.CardReader.Models;

public sealed class CardService([FromKeyedServices("CardReader1")] ICardReaderDevice idc, ILogger<CardService> log)
{
    public async Task<string?> ReadTrack2Async(CancellationToken ct)
    {
        // Waits until a card is inserted (or the token is canceled)
        var data = await idc.ReadRawDataAsync(IdcDataSource.Track2, cancellationToken: ct);

        var track2 = data.FirstOrDefault(d => d.DataSource == IdcDataSource.Track2 && d.Status == IdcDataStatus.Ok);
        log.LogInformation("Card read, track 2 {Result}", track2 is null ? "missing" : "ok");
        return track2?.Text;
    }

    public async Task EjectAsync() => await idc.EjectCardAsync();
}
```

Expose it from a minimal API endpoint, a background service, or your application's workflow engine:

```csharp
app.MapPost("/card/read", async (CardService cards, CancellationToken ct)
    => Results.Ok(new { track2Present = await cards.ReadTrack2Async(ct) is not null }));
```

## Without dependency injection

Console tools, diagnostics and tests can create devices directly through the static factory on every device interface. The device opens its own message thread; just remember to `Dispose` it.

```csharp
using XfsNet.Core;
using XfsNet.SensorsIndicators;

using var siu = ISensorsIndicatorsDevice.Create("SIU1", new XfsDeviceOptions
{
    AppId = "SiuMonitor",
    EventClasses = XfsEventClass.All,
});

siu.PortStatusChanged += (_, e) => Console.WriteLine($"Door {e.Door}: {e.DoorState}");

await siu.OpenAsync();
await siu.EnableEventsAsync(SiuEnableEventsRequest.ForAll(await siu.GetCapabilitiesAsync()));

Console.WriteLine("Watching sensors – press Enter to quit");
Console.ReadLine();
await siu.CloseAsync();
```

!!! warning "Manually created devices are yours"
    Devices created with `Create(...)` are not tracked by hosting: you open, close and dispose them. Devices registered by `AddXfsNet()` are shared singletons owned by the host — never dispose them yourself.

## Next steps

<div class="cards">
  <a class="card" href="commands.html"><h4>XFS commands</h4><p>Awaiting, request IDs, completion time and composing commands.</p></a>
  <a class="card" href="events.html"><h4>Events</h4><p>Execute, service, user and system events as C# events.</p></a>
  <a class="card" href="exceptions.html"><h4>Exception handling</h4><p>Phases, error codes and safe retry rules.</p></a>
  <a class="card" href="devices.html"><h4>Device guides</h4><p>Examples for every supported device class.</p></a>
</div>
