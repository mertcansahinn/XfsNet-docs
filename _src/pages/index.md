---
description: XfsNet is a .NET native CEN/XFS 3.x library. Talk to ATM devices – PIN pads, dispensers, card readers, printers – through C# objects, async commands and typed events instead of pointers and window messages.
---

<section class="hero">
  <div class="pill"><b>●</b> .NET 10 · CEN/XFS 3.00 – 3.40 · 11 device classes</div>
  <h1>CEN/XFS for .NET, <em>without the pointers</em></h1>
  <p class="sub">XfsNet is a native .NET library for CEN/XFS. Open an ATM device, send commands and receive events using records, enums, <code>async</code>/<code>await</code> and C# events — the window messages, <code>WFSRESULT</code> buffers and struct layouts stay inside the library.</p>
  <div class="btns">
    <a class="btn primary" href="getting-started.html">Get started →</a>
    <a class="btn" href="introduction.html">Read the introduction</a>
  </div>
  <div class="install">builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"));</div>
</section>

<section class="section" markdown="1">
<div class="split" markdown="1">
<div markdown="1">

<h2>One command. One XFS request. One <code>await</code>.</h2>

Every device method maps one-to-one to an XFS `WFS_INF_*` or `WFS_CMD_*` request and returns an `XfsCommand<T>`. Await it to get the completion, or observe the acknowledgement and the request ID separately when your journal needs them.

- Typed models for status, capabilities and command data
- Ack and completion as two observable phases
- Cancellation with `CancellationToken` or per request
- Errors that tell you whether the command ever reached the service provider

</div>
<div markdown="1">

```csharp
using var cdm = ICashDispenserDevice.Create("CurrencyDispenser1");
cdm.ItemsTaken += (_, e) => Console.WriteLine($"Taken at {e.Position}");
await cdm.OpenAsync();

var cmd = cdm.DispenseAsync(new CdmDispenseRequest
{
    Denomination = new CdmDenomination { CurrencyId = "USD", Amount = 500 },
    Present = true,
});

uint requestId = await cmd.Accepted;   // ack: the SP accepted the request
journal.Write($"Dispense started, request {requestId}");

try
{
    var dispensed = await cmd;          // completion: the notes are out
}
catch (XfsException ex) when (ex.Phase == XfsRequestPhase.Completion)
{
    // The SP executed (part of) the command – never retry blindly.
}
```

</div>
</div>
</section>

<section class="section">
  <h2 class="section-title">Built for real ATM software</h2>
  <p class="section-sub">A thin, faithful wrapper around <code>msxfs.dll</code> — so the business logic above it can be clean, testable .NET.</p>
  <div class="features">
    <div class="feature"><div class="ic">⚙</div><h3>Pure XFS wrapper</h3><p>No hidden retries, caches or policies. A method sends exactly one XFS request; decisions belong to your application or hardware abstraction layer.</p></div>
    <div class="feature"><div class="ic">⇄</div><h3>Async all the way</h3><p>Every request is asynchronous. Completions and events are matched by request ID and surfaced as tasks and C# events — no UI thread required.</p></div>
    <div class="feature"><div class="ic">🧩</div><h3>Hosting & DI</h3><p><code>AddXfsNet()</code> discovers logical services from the XFS configuration, registers every device as a keyed singleton and opens them at startup.</p></div>
    <div class="feature"><div class="ic">⧉</div><h3>Version aware</h3><p>Service versions 3.00 – 3.40 are negotiated per device. Structures that grew between versions are read according to the negotiated version.</p></div>
    <div class="feature"><div class="ic">⚠</div><h3>Errors with context</h3><p><code>XfsException</code> carries the XFS error code, the device-specific error name, the phase, the request ID and the completion time.</p></div>
    <div class="feature"><div class="ic">🛠</div><h3>Hardware test tool</h3><p>A minimal REST API with Swagger and live SSE / WebSocket event streams lets you exercise every device on a real ATM.</p></div>
  </div>
</section>

<section class="section">
  <h2 class="section-title">Supported device classes</h2>
  <p class="section-sub">Each XFS service class is its own library, exposed through a single public interface.</p>
  <div class="devices-grid">
    <a class="dev" href="device-pinpad.html"><b>PIN</b><span>PIN pad / EPP</span></a>
    <a class="dev" href="device-cash.html"><b>CDM</b><span>Cash dispenser</span></a>
    <a class="dev" href="device-cash.html#cash-in-cim"><b>CIM</b><span>Cash-in / recycler</span></a>
    <a class="dev" href="device-card-reader.html"><b>IDC</b><span>Card reader, EMV</span></a>
    <a class="dev" href="device-sensors.html"><b>SIU</b><span>Sensors & indicators</span></a>
    <a class="dev" href="device-printer.html"><b>PTR</b><span>Printers & scanners</span></a>
    <a class="dev" href="device-barcode-text.html"><b>BCR</b><span>Barcode reader</span></a>
    <a class="dev" href="device-barcode-text.html#text-terminal-ttu"><b>TTU</b><span>Text terminal</span></a>
    <a class="dev" href="device-vdm.html"><b>VDM</b><span>Vendor dependent mode</span></a>
    <a class="dev" href="device-biometric-camera.html"><b>BIO</b><span>Biometrics</span></a>
    <a class="dev" href="device-biometric-camera.html#camera-cam"><b>CAM</b><span>Security camera</span></a>
  </div>
</section>

<section class="section" markdown="1">
<div class="split" markdown="1">
<div markdown="1">

```csharp
// Program.cs
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"));

// Anywhere in your application
public sealed class PinService([FromKeyedServices("PinPad1")] IPinPadDevice pin)
{
    public async Task<byte[]?> ReadPinBlockAsync(string pan12, CancellationToken ct)
    {
        var entry = await pin.GetPinAsync(
            new PinEntryRequest { MinLength = 4, MaxLength = 6, AutoEnd = true }, cancellationToken: ct);

        if (entry.Completion is not (PinCompletion.Enter or PinCompletion.Auto))
            return null;

        return await pin.GetPinBlockAsync(new PinBlockRequest
        {
            Key = "PINKEY", CustomerData = pan12, Format = PinFormat.Iso0,
        }, ct);
    }
}
```

</div>
<div markdown="1">

<h2>Plays well with the .NET ecosystem</h2>

XfsNet uses the standard building blocks you already know: `Microsoft.Extensions.Hosting`, dependency injection, `IConfiguration` and `ILogger`.

- Keyed services by logical name, or `IEnumerable<T>` for every device of a class
- `IXfsDeviceRegistry` for connection state and health checks
- Structured logs with `[LoggerMessage]` — PIN blocks, keys and card data are never logged

<p><a class="btn" href="configuration.html">Hosting & DI guide →</a></p>

</div>
</div>
</section>

<section class="section" markdown="1">
<div class="split" markdown="1">
<div markdown="1">

<h2>EMV chip transactions, ready for XfsNet</h2>

**{{kernel}}** is an EMV Level 2 contact kernel for .NET from the same product family. It works with any card reader through a single `ICardTransceiver` interface — and `{{kernel}}.Adapters.XfsNet` connects it to every XfsNet card reader out of the box.

- Application selection, ODA (SDA/DDA/CDA), CVM, risk management, cryptograms
- `netstandard2.0`, no dependencies — .NET Framework 4.8 and modern .NET
- Step-driven API: your application keeps control of screens, PIN and host

<p><a class="btn" href="emv.html">EMV overview →</a></p>

</div>
<div markdown="1">

```csharp
await idc.ReadRawDataAsync(IdcDataSource.Chip);          // XfsNet: wait for the card

var card = await XfsCardTransceiver.ActivateAsync(idc);  // adapter: ATR, T=0 / T=1
using var session = kernel.CreateSession(card);          // {{kernel}}

await session.SelectApplicationAsync();
await session.InitiateApplicationProcessingAsync(request);
// … ODA, CVM, risk management, action analysis …
var result = await session.GenerateFirstCryptogramAsync();

await card.DeactivateAsync();
await idc.EjectCardAsync();
```

</div>
</div>
</section>

<section class="cta">
  <h2>Ready to talk to your ATM in C#?</h2>
  <p>Start with the quick start, then dive into commands, events and error handling.</p>
  <div class="btns"><a class="btn primary" href="getting-started.html">Quick start</a><a class="btn" href="commands.html">XFS commands</a></div>
</section>
