---
title: Biometric & Camera
description: Using IBiometricDevice and ICameraDevice – biometric scan, import, match and clear; security camera pictures.
lead: BIO (CWA 16926-19) handles fingerprint, vein and face devices. CAM (CWA 16926-71) controls the security cameras of a self-service terminal.
---

## Biometric (BIO)

### Verify a customer against a template from the card

The typical flow scans and matches in separate steps (CWA 16926-19 §7.2): import the reference template, scan in *match* mode without returning data, then match.

```csharp
using XfsNet.Biometric;
using XfsNet.Biometric.Models;

using var bio = IBiometricDevice.Create("Biometric1");
bio.PresentSubject += (_, _) => screen.Show("PlaceFinger");
bio.RemoveSubject  += (_, _) => screen.Show("RemoveFinger");
await bio.OpenAsync();

// 1) Import the template read from the chip
var templates = await bio.ImportAsync([new BioData(new BioDataType(BioDataFormat.IsoFmd), templateFromChip)]);

// 2) Scan – the data stays in the device
await bio.ReadAsync(new BioReadRequest { Mode = BioScanMode.Match }, timeout: 30_000);

// 3) Match
var candidates = await bio.MatchAsync(new BioMatchRequest
{
    CompareMode = BioCompareMode.Verify,
    Identifier = templates[0].Identifier,
    Threshold = 70,
});
bool verified = candidates.Count > 0;      // empty list = no match (the command itself succeeded)

// 4) Remove biometric data from the device
await bio.ClearAsync();                    // BioClearData.None = everything
```

!!! warning "Privacy"
    Biometric data is personal data. Clear it from the device after every transaction and never log templates or scan results.

| Area | Methods |
|---|---|
| Information | `GetStatusAsync`, `GetCapabilitiesAsync`, `GetStorageInfoAsync`, `GetKeyInfoAsync` |
| Scan & templates | `ReadAsync`, `ImportAsync` |
| Matching | `MatchAsync`, `SetMatchAsync` |
| Data | `ClearAsync`, `SetDataPersistenceAsync`, `ResetAsync` |
| Misc | `SetGuidanceLightAsync`, `PowerSaveControlAsync` |

Events: `PresentSubject`, `SubjectDetected`, `RemoveSubject`, `SubjectRemoved`, `Orientation`, `DataCleared`, `DevicePositionChanged`, `PowerSaveChanged`, `StatusChanged`.

!!! note "Versions"
    BIO was introduced in XFS 3.40, so its range is 3.40 – 3.40 and there are no version-dependent fields. The `ORIENTATION` event is a user event in the header but an execute event in the specification text — both are routed to `Orientation`.

## Camera (CAM)

```csharp
using XfsNet.Camera;

using var cam = ICameraDevice.Create("Camera1");
cam.MediaThreshold += (_, e) => maintenance.Notify($"Camera storage: {e.State}");
await cam.OpenAsync();

// Picture from the person camera with an overlay text
await cam.TakePictureAsync(CamCamera.Person, "TXN 000123");

// Save to a file (if supported)
var caps = await cam.GetCapabilitiesAsync();
if (caps.PictureFile)
    await cam.TakePictureExAsync(CamCamera.ExitSlot, @"C:\Pictures\txn000123.jpg", "TXN 000123");
```

Members: `GetStatusAsync`, `GetCapabilitiesAsync`, `TakePictureAsync`, `TakePictureExAsync`, `ResetAsync`; events `MediaThreshold`, `InvalidData`, `StatusChanged`.

!!! info "3.30+ fields"
    `wAntiFraudModule`, `bPictureFile`, `bAntiFraudModule` and `lpdwSynchronizableCommands` are treated as 3.30+ and read only in 3.30+ sessions.

### Pictures for every dispense

Combine devices in your HAL — the camera command is a separate request:

```csharp
cdm.ItemsPresented += (_, e) => _ = SafePictureAsync($"PRESENT {e.RequestId}");

async Task SafePictureAsync(string text)
{
    try { await cam.TakePictureAsync(CamCamera.Person, text); }
    catch (Exception ex) { log.LogWarning(ex, "Camera picture failed"); }
}
```
