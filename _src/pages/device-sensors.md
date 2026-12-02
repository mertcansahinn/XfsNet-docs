---
title: Sensors & Indicators (SIU)
description: Using ISensorsIndicatorsDevice – door and safe sensors, operator switch, UPS, indicators and guidance lights.
lead: ISensorsIndicatorsDevice wraps the SIU service class (CWA 16926-10): cabinet and safe doors, the operator switch, proximity and tamper sensors, UPS, audio, indicators and the guidance lights next to every slot.
---

## Enabling port events

SIU port events are **off by default** in XFS: the application must enable the ports it wants to hear about. `SiuEnableEventsRequest.ForAll(capabilities)` enables everything the device supports.

```csharp
using XfsNet.SensorsIndicators;
using XfsNet.SensorsIndicators.Models;

using var siu = ISensorsIndicatorsDevice.Create("SIU1");

siu.PortStatusChanged += (_, e) =>
{
    if (e.Door is { } door)
        log.LogInformation("Door {Door}: {State}", door, e.DoorState);
    else if (e.Sensor is { } sensor)
        log.LogInformation("Sensor {Sensor}: 0x{Status:X}", sensor, e.PortStatus);
};
siu.PortError += (_, e) => log.LogWarning("SIU port error");

await siu.OpenAsync();

var caps = await siu.GetCapabilitiesAsync();
await siu.EnableEventsAsync(SiuEnableEventsRequest.ForAll(caps));
```

`SiuPortEventArgs` gives you the raw `PortType`, `PortIndex` and `PortStatus`, plus typed helpers: `Door` / `DoorState`, `Sensor`, `Indicator`, `Auxiliary`, `GuidLight`.

## Reading status

```csharp
SiuStatus status = await siu.GetStatusAsync();
var ports = status.Ports;   // Safe, OperatorSwitch, Ups, … as typed properties
```

## Guidance lights

Guidance lights show the customer where to act. Light the slot of the next step and switch it off afterwards:

```csharp
await siu.SetGuidLightAsync(SiuGuidLight.CardUnit, SiuGuidanceLight.MediumFlash);
var card = await idc.ReadRawDataAsync(IdcDataSource.Track2);
await siu.SetGuidLightAsync(SiuGuidLight.CardUnit, SiuGuidanceLight.Off);

await siu.SetGuidLightAsync(SiuGuidLight.NotesDispenser, SiuGuidanceLight.QuickFlash);
```

From XFS 3.40, `SetGuidLightExAsync` supports colours and direction flags. It throws `NotSupportedException` in sessions below 3.40:

```csharp
if (siu.NegotiatedVersion >= XfsVersion.V3_40)
    await siu.SetGuidLightExAsync(SiuGuidLight.CardUnit, SiuGuidanceLight.MediumFlash | SiuGuidanceLight.Green);
else
    await siu.SetGuidLightAsync(SiuGuidLight.CardUnit, SiuGuidanceLight.MediumFlash);
```

!!! note "Command code of SET_GUIDLIGHT_EX"
    The `xfssiu.h` printed in the specification has no `#define` for `WFS_CMD_SIU_SET_GUIDLIGHT_EX`; XfsNet uses `SIU_SERVICE_OFFSET + 11`. Verify it against your SP's header.

## Doors, indicators and the rest

```csharp
await siu.SetDoorAsync(SiuDoor.VandalShield, SiuDoorCommand.Unbolt);
await siu.SetIndicatorAsync(SiuIndicator.OpenClose, SiuSwitchState.On);
await siu.SetVolumeAsync(500);
await siu.SetUpsAsync(SiuUpsCommand.Engage);
```

| Method | Purpose |
|---|---|
| `EnableEventsAsync` | Choose which ports raise events |
| `SetPortsAsync` | Set several output ports at once |
| `SetDoorAsync` | Bolt / unbolt doors |
| `SetIndicatorAsync` | Indicators (open/close, fascia light, audio, heating…) |
| `SetAuxiliaryAsync` | Auxiliary ports |
| `SetGuidLightAsync`, `SetGuidLightExAsync` | Guidance lights |
| `SetAudioAsync`, `SetVolumeAsync` | Audio indicator and volume |
| `SetUpsAsync` | UPS control |
| `GetAutoStartupTimeAsync`, `SetAutoStartupTimeAsync` | Automatic start-up time |
| `PowerSaveControlAsync`, `ResetAsync` | |

## Example: alarm on safe door

```csharp
siu.PortStatusChanged += (_, e) =>
{
    if (e.Door == SiuDoor.Safe && e.DoorState == SiuDoorState.Open && !maintenance.IsActive)
        alarms.Raise("Safe door opened outside maintenance");
};
```
