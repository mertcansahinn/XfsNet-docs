---
title: Version Definition
description: How XfsNet negotiates CEN/XFS service versions, how to restrict them, and how version-dependent fields are read and written.
lead: XFS structures grew between 3.00 and 3.40. XfsNet negotiates a service version per device and reads every structure according to it — you decide the range, the service provider picks the version.
---

## Version types

```csharp
public readonly record struct XfsVersion(byte Major, byte Minor);          // 3.40, 3.30, …
public readonly record struct XfsVersionRange(XfsVersion Lowest, XfsVersion Highest);
public sealed record XfsVersionInfo(XfsVersion Version, XfsVersion LowVersion, XfsVersion HighVersion,
                                    string Description, string SystemStatus);  // WFSVERSION
```

| Member | Notes |
|---|---|
| `XfsVersion.V2_00`, `V3_00`, `V3_02`, `V3_10`, `V3_20`, `V3_30`, `V3_40` | Predefined versions. |
| `XfsVersion.Parse("3.30")` | Parses `major.minor`. `ToString()` returns `"3.30"`. |
| `XfsVersion.Value` / `FromWord(ushort)` | Native `WORD` encoding: low byte major, high byte minor (3.40 = `0x2803`). |
| `XfsVersionRange.Value` / `FromValue(uint)` | Native `dwVersionsRequired`: high word lowest, low word highest. |
| Comparison operators | `<`, `<=`, `>`, `>=` and `IComparable<XfsVersion>`. |

```csharp
var v = XfsVersion.Parse("3.30");
Console.WriteLine(v >= XfsVersion.V3_20);            // True
Console.WriteLine($"0x{XfsVersion.V3_40.Value:X4}");  // 0x2803

var range = new XfsVersionRange(XfsVersion.V3_00, XfsVersion.V3_40);
Console.WriteLine($"0x{range.Value:X8}");             // 0x00032803
```

## How negotiation works

<div class="diagram">
<svg viewBox="0 0 760 150" role="img" aria-label="Version negotiation">
  <text class="t-head" x="20" y="22">Offered by XfsNet (dwSrvcVersionsRequired)</text>
  <rect x="20" y="32" width="600" height="26" rx="6" class="layer hl"/>
  <text class="t-mono" x="30" y="50">3.00</text><text class="t-mono" x="580" y="50">3.40</text>
  <text class="t-head" x="20" y="86">Supported by the service provider</text>
  <rect x="200" y="96" width="540" height="26" rx="6" class="layer"/>
  <text class="t-mono" x="210" y="114">3.10</text><text class="t-mono" x="700" y="114">3.50</text>
  <line x1="600" y1="28" x2="600" y2="128" stroke="currentColor" class="d-arrow done" stroke-width="3"/>
  <text x="560" y="145" class="t-head">→ negotiated 3.40 (highest common)</text>
</svg>
</div>

1. On `OpenAsync`, XfsNet offers a **range** in `dwSrvcVersionsRequired` — the device class default or `XfsDeviceOptions.ServiceVersions`.
2. The service provider picks the **highest version in the intersection** and returns a `WFSVERSION`: the chosen version plus its own supported range.
3. If the ranges do not intersect, open fails with `ServiceVersionTooLow` / `ServiceVersionTooHigh` (`WFS_ERR_SRVC_VER_TOO_LOW/HIGH`).

**You set the ceiling; the SP decides the actual version.**

After a successful open:

```csharp
await cdm.OpenAsync();

Console.WriteLine($"Negotiated : {cdm.NegotiatedVersion}");             // 3.30
Console.WriteLine($"SP range   : {cdm.ServiceVersion!.LowVersion} - {cdm.ServiceVersion.HighVersion}");
Console.WriteLine($"SP         : {cdm.ServiceVersion.Description}");
Console.WriteLine($"SPI        : {cdm.SpiVersion?.Version}");
Console.WriteLine($"Default    : {cdm.DefaultServiceVersions}");         // 3.00 - 3.40
```

| Property | Meaning |
|---|---|
| `ServiceVersion` | `WFSVERSION` returned for the service (`lpSrvcVersion`): version, SP low/high, description, system status. |
| `SpiVersion` | `WFSVERSION` for the SPI (`lpSPIVersion`). |
| `NegotiatedVersion` | The negotiated service version. Before open: the upper bound of the offered range. |
| `DefaultServiceVersions` | The class default used when `ServiceVersions` is `null`. |

!!! tip "Is the SP newer than what we use?"
    `ServiceVersion.HighVersion` tells you the highest version the SP supports, even if the session was negotiated lower. It is a good value to collect from the field before raising the ceiling.

## Default ranges

| Device class | Default range | Why |
|---|---|---|
| PIN, CDM, CIM, IDC, SIU, PTR, TTU, VDM, CAM | 3.00 – 3.40 | Classes available since 3.00 |
| BCR | 3.10 – 3.40 | The barcode class was introduced in XFS 3.10 |
| BIO | 3.40 – 3.40 | The biometric class was introduced in XFS 3.40 |

The API version range passed to `WFSStartUp` is separate: `XfsDeviceOptions.ApiVersions` (`XfsManager.DefaultApiVersions` by default).

## Defining the version range

Restrict the range when a site must run with a certified version, or when you want to pin a known behaviour:

<div class="code-tabs" data-tabs="All devices|One class|Single device" markdown="1">

```csharp
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"), o =>
{
    o.Defaults.ServiceVersions = new XfsVersionRange(XfsVersion.V3_00, XfsVersion.V3_30);
});
```

```csharp
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"), o =>
{
    o.ConfigureDevice = (d, options) =>
    {
        if (d.ServiceClass == XfsServiceClass.CIM)
            options.ServiceVersions = new XfsVersionRange(XfsVersion.V3_20, XfsVersion.V3_30);
    };
});
```

```csharp
using var pin = IPinPadDevice.Create("PinPad1", new XfsDeviceOptions
{
    ServiceVersions = new XfsVersionRange(XfsVersion.V3_10, XfsVersion.V3_40),
});
```

</div>

!!! warning "Stay inside what the library knows"
    Do not offer a version above 3.40: the library reads structures in their 3.40 layout at most. If a 3.50 SP is offered 3.00–3.40, it behaves as a 3.40 SP — nothing breaks.

## Reading vs. writing

Version handling is deliberately **asymmetric**:

### Reading — the SP allocates memory

Status, capabilities, cash unit and other output structures are allocated by the SP **in the size of its version**. Fields added in later versions are only read when the negotiated version allows it; otherwise the library would read past the end of the SP's structure.

- The version is captured **when the call is made** and passed to the parser.
- Fields that the session's version does not have keep their **default values** in the model. Model properties document this with notes such as `(3.30+)`.

!!! danger "Default value ≠ “not supported”"
    In a 3.20 session a `(3.30+)` boolean capability is simply `false` because the SP never sent it. Check `NegotiatedVersion` before interpreting such fields.

```csharp
var caps = await ttu.GetCapabilitiesAsync();

if (ttu.NegotiatedVersion >= XfsVersion.V3_30)
{
    // LED colours (SetLedExAsync) are defined from 3.30
    await ttu.SetLedExAsync(0, TtuLed.Continuous | TtuLed.Green);
}
else
{
    await ttu.SetLedAsync(0, TtuLed.Continuous);   // flash rate only
}
```

### Writing — XfsNet allocates memory

Input structures are always filled in the **newest known (3.40) layout**. Older SPs simply do not read the trailing fields (the 3.30 structures are prefixes of the 3.40 ones).

Where the version matters for input, it is a **behavioural** difference, handled explicitly:

| Case | Example |
|---|---|
| Older versions take no input | IDC `EjectCardAsync` sends a `NULL` input below 3.20 |
| Command does not exist yet | SIU `SetGuidLightExAsync` throws `NotSupportedException` below 3.40 |
| Choosing between EX / non-EX commands | Your code (or the test tool) decides; the library does not switch silently |

Sending a 3.30-only *value* in a 3.20 session is not blocked: the SP answers with `InvalidData` / `UnsupportedData`. XfsNet stays a literal wrapper.

## Writing version-aware code

A small helper in your HAL keeps version checks readable:

```csharp
public static class XfsDeviceExtensions
{
    public static bool Supports(this IXfsDevice device, XfsVersion version)
        => device.IsOpen && device.NegotiatedVersion >= version;
}

// …
if (siu.Supports(XfsVersion.V3_40))
    await siu.SetGuidLightExAsync(SiuGuidLight.CardUnit, SiuGuidanceLight.MediumFlash);
else
    await siu.SetGuidLightAsync(SiuGuidLight.CardUnit, SiuGuidanceLight.MediumFlash);
```

Handle version problems reported by the XFS Manager with the `VersionError` system event and the open failure codes:

```csharp
device.VersionError += (_, e) =>
    log.LogError("Version error on {Device}: {Version}", device.LogicalName, e.Version?.Version);

try
{
    await device.OpenAsync();
}
catch (XfsException ex) when (ex.GenericError is XfsErrorCode.ServiceVersionTooLow or XfsErrorCode.ServiceVersionTooHigh)
{
    log.LogCritical("No common service version with {Device}: {Error}", device.LogicalName, ex.ErrorName);
}
```

## Looking ahead: 3.50 and XFS4IoT

XFS 3.50 adds end-to-end security (command nonces, secure operations) and per-class migration changes; 3.51 is mainly CIM end-to-end security. XFS4IoT replaces the Windows XFS Manager with a message-based protocol. Because XfsNet offers at most 3.40, a service provider that also supports 3.50 negotiates 3.40 and behaves accordingly.

Neither 3.50 nor XFS4IoT is planned at the moment: ATM vendors' service providers in the field implement up to 3.40. The reasoning and any change to this plan are tracked in [Roadmap & Notes](notes.md).
