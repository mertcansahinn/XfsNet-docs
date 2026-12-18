---
title: Transaction Walkthrough
description: A complete EMV contact transaction on an ATM with XfsNet devices and the {{kernel}} kernel – configuration, card activation, every kernel step, PIN, online authorisation and card handling.
lead: This page builds an ATM cash withdrawal end to end. XfsNet drives the card reader and the PIN pad, the adapter moves APDUs, {{kernel}} makes the EMV decisions and your code stays in charge of the flow.
---

## The flow at a glance

<div class="diagram">
<svg viewBox="0 0 760 210" role="img" aria-label="Transaction flow">
  <defs><marker id="aw" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill" d="M0 0L10 5L0 10z"/></marker></defs>
  <rect class="d-box" x="10" y="20" width="135" height="56" rx="10"/><text class="t-head" x="77" y="44" text-anchor="middle">Card in</text><text class="t-mute" x="77" y="62" text-anchor="middle">XfsNet IDC</text>
  <path class="d-arrow ack" d="M147 48H165" marker-end="url(#aw)"/>
  <rect class="d-box" x="167" y="20" width="135" height="56" rx="10"/><text class="t-head" x="234" y="44" text-anchor="middle">Activate</text><text class="t-mute" x="234" y="62" text-anchor="middle">adapter</text>
  <path class="d-arrow ack" d="M304 48H322" marker-end="url(#aw)"/>
  <rect class="d-box2" x="324" y="20" width="135" height="56" rx="10"/><text class="t-head" x="391" y="44" text-anchor="middle">Select app</text><text class="t-mute" x="391" y="62" text-anchor="middle">+ read data</text>
  <path class="d-arrow ack" d="M461 48H479" marker-end="url(#aw)"/>
  <rect class="d-box2" x="481" y="20" width="135" height="56" rx="10"/><text class="t-head" x="548" y="44" text-anchor="middle">ODA · PR</text><text class="t-mute" x="548" y="62" text-anchor="middle">CVM (PIN pad)</text>
  <path class="d-arrow ack" d="M618 48H636" marker-end="url(#aw)"/>
  <rect class="d-box2" x="638" y="20" width="112" height="56" rx="10"/><text class="t-head" x="694" y="44" text-anchor="middle">TRM · TAA</text><text class="t-mute" x="694" y="62" text-anchor="middle">decision</text>
  <path class="d-arrow ack" d="M694 78V108H630" marker-end="url(#aw)"/>
  <rect class="d-box2" x="481" y="112" width="147" height="56" rx="10"/><text class="t-head" x="554" y="136" text-anchor="middle">1st GENERATE AC</text><text class="t-mute" x="554" y="154" text-anchor="middle">TC / AAC / ARQC</text>
  <path class="d-arrow ack" d="M479 140H461" marker-end="url(#aw)"/>
  <rect class="d-box" x="314" y="112" width="145" height="56" rx="10"/><text class="t-head" x="386" y="136" text-anchor="middle">Host</text><text class="t-mute" x="386" y="154" text-anchor="middle">ARQC → online</text>
  <path class="d-arrow ack" d="M312 140H294" marker-end="url(#aw)"/>
  <rect class="d-box2" x="157" y="112" width="135" height="56" rx="10"/><text class="t-head" x="224" y="136" text-anchor="middle">Complete</text><text class="t-mute" x="224" y="154" text-anchor="middle">2nd GENERATE AC</text>
  <path class="d-arrow ack" d="M155 140H137" marker-end="url(#aw)"/>
  <rect class="d-box" x="10" y="112" width="125" height="56" rx="10"/><text class="t-head" x="72" y="136" text-anchor="middle">Card out</text><text class="t-mute" x="72" y="154" text-anchor="middle">eject / retain</text>
  <text class="t-mute" x="10" y="198">blue: your application with XfsNet · green: {{kernel}} session steps</text>
</svg>
</div>

## Configure the kernel once

`ContactKernel` is immutable and thread-safe: create it once per terminal configuration (a DI singleton works well) and create a session per card.

```csharp
using {{kernel}}.Configuration;
using {{kernel}}.Contact;
using {{kernel}}.Security;

// Terminal Type 14: financial institution, unattended, online only (an ATM).
// Values follow the ATM example of EMV Book 4 Annex E2 – replace them with your acquirer's configuration.
static TerminalConfiguration AtmConfiguration() => new TerminalConfiguration(
    terminalType: 14,
    terminalCapabilities: Convert.FromHexString("6040E8"),            // IC + magstripe, online PIN, SDA/DDA/CDA, capture
    additionalTerminalCapabilities: Convert.FromHexString("8E00B05005"),
    terminalCountryCode: 840,
    ifdSerialNumber: "ATM00001",
    supportedApplications: new[]
    {
        new SupportedApplication(Convert.FromHexString("A0000000031010"), ApplicationSelectionIndicator.PartialMatchAllowed,
            Convert.FromHexString("008C"), Convert.FromHexString("9F3704"), TerminalActionCodes.RecommendedOnlineAndDefault),
        new SupportedApplication(Convert.FromHexString("A0000000041010"), ApplicationSelectionIndicator.PartialMatchAllowed,
            Convert.FromHexString("0002"), Convert.FromHexString("9F3704"), TerminalActionCodes.RecommendedOnlineAndDefault),
    },
    supportsPse: true,
    supportsCardholderSelection: true);

var kernel = new ContactKernel(AtmConfiguration(), new ContactKernelOptions
{
    // CA public keys from your acquirer – needed for offline data authentication
    CertificationAuthorityPublicKeys = new CertificationAuthorityPublicKeyStore(LoadCaPublicKeys()),
});
```

```csharp
// Program.cs
builder.Services.AddXfsNet(builder.Configuration.GetSection("Xfs"));
builder.Services.AddSingleton(_ => new ContactKernel(AtmConfiguration(), kernelOptions));
builder.Services.AddScoped<ChipTransaction>();
```

## Wait for the card and activate the chip

Waiting for the card is plain XfsNet. Activation belongs to the adapter.

```csharp
public sealed class ChipTransaction(
    [FromKeyedServices("CardReader1")] ICardReaderDevice idc,
    [FromKeyedServices("PinPad1")] IPinPadDevice pin,
    ContactKernel kernel,
    IHostClient host,                       // your authorisation host
    ILogger<ChipTransaction> log)
{
    public async Task<TransactionResult?> RunAsync(long amountMinorUnits, CancellationToken ct)
    {
        await idc.ReadRawDataAsync(IdcDataSource.Chip, cancellationToken: ct);   // waits for the card

        XfsCardTransceiver card;
        try
        {
            card = await XfsCardTransceiver.ActivateAsync(idc, cancellationToken: ct);
        }
        catch (CardCommunicationException ex)
        {
            log.LogWarning(ex, "Chip could not be activated");
            await idc.EjectCardAsync();
            return null;                                                          // or fall back per scheme rules
        }

        try
        {
            using var session = kernel.CreateSession(card);
            return await ProcessAsync(session, amountMinorUnits, ct);
        }
        finally
        {
            await card.DeactivateAsync();      // chip power off – the card decision follows
        }
    }
}
```

## Application selection

Selection either picks the application on its own or asks the cardholder. Show the candidates and call `SelectApplicationAsync` again with the chosen one.

```csharp
var selection = await session.SelectApplicationAsync(ct);

while (selection.Outcome is ApplicationSelectionOutcome.CardholderSelectionRequired
                         or ApplicationSelectionOutcome.CardholderConfirmationRequired)
{
    ApplicationCandidate chosen = await screen.ChooseApplicationAsync(selection.Candidates, ct);
    selection = await session.SelectApplicationAsync(chosen, ct);
}

if (selection.Outcome == ApplicationSelectionOutcome.Terminated)
    return Fail(selection.Termination);
```

## Read the application data

```csharp
// USD 100.00 cash withdrawal: currency 840, exponent 2, transaction type 01 (cash)
var request = new TransactionRequest(
    amountAuthorised: 10_000, transactionCurrencyCode: 840, transactionCurrencyExponent: 2,
    transactionType: 1, transactionDateTime: DateTime.Now);

var processing = await session.InitiateApplicationProcessingAsync(request, ct);

if (processing.Outcome == ApplicationProcessingOutcome.SelectAnotherApplication)
{
    // GPO answered '6985': the application was removed from the candidate list – select again (step 3)
}
else if (processing.Outcome == ApplicationProcessingOutcome.Terminated)
{
    return Fail(processing.Termination);
}
```

## Offline data authentication and processing restrictions

A failed offline data authentication does **not** terminate the transaction — it is recorded in the TVR and influences the later decisions.

```csharp
var oda = await session.PerformOfflineDataAuthenticationAsync(ct);
if (oda.Outcome == OfflineDataAuthenticationOutcome.Terminated) return Fail(oda.Termination);

var restrictions = await session.ApplyProcessingRestrictionsAsync(ct);
if (restrictions.Outcome == StepOutcome.Terminated) return Fail(restrictions.Termination);
```

## Cardholder verification

The kernel decides **which** CVM applies; the PIN itself never enters the kernel. You provide an `ICardholderVerificationHandler` that drives the PIN pad.

```csharp
using {{kernel}}.Cardholder;

// pan: the card's PAN, e.g. from session.GetTransactionData() after the application data was read
public sealed class PinPadVerification(IPinPadDevice pin, string pan) : ICardholderVerificationHandler
{
    public byte[]? PinBlock { get; private set; }   // goes into the authorisation request

    // Online PIN: the PIN pad collects and encrypts the PIN; the kernel only learns the outcome
    public async Task<PinEntryOutcome> EnterOnlinePinAsync(OnlinePinRequest request, CancellationToken ct)
    {
        try
        {
            var entry = await pin.GetPinAsync(new PinEntryRequest { MinLength = 4, MaxLength = 12, AutoEnd = false },
                                              cancellationToken: ct);
            if (entry.Completion is PinCompletion.Cancel)
                return PinEntryOutcome.Bypassed;

            PinBlock = await pin.GetPinBlockAsync(new PinBlockRequest
            {
                Key = "PINKEY",
                CustomerData = pan.Substring(pan.Length - 13, 12),
                Format = PinFormat.Iso0,
            }, ct);
            return PinEntryOutcome.Entered;
        }
        catch (XfsException)
        {
            return PinEntryOutcome.PinPadNotWorking;
        }
    }

    // Offline plaintext PIN: the secure PIN device builds VERIFY and presents it to the chip
    // (e.g. IPinPadDevice.PresentIdcAsync); the kernel only interprets the card's status word.
    // An online-only ATM (Terminal Capabilities 6040E8) does not support offline PIN:
    public Task<OfflinePinResult> VerifyOfflinePinAsync(OfflinePinRequest request, CancellationToken ct)
        => Task.FromResult(OfflinePinResult.PinPadNotWorking);
}
```

```csharp
var cvm = new PinPadVerification(pin, pan);
var verification = await session.PerformCardholderVerificationAsync(cvm, ct);
if (verification.Outcome == StepOutcome.Terminated) return Fail(verification.Termination);
```

!!! warning "PIN pad and card reader at the same time"
    During cardholder verification the PIN pad runs while the chip session is open. Only the kernel may talk to the card reader in that window — do not send other IDC commands until the session is finished.

## Risk management and action analysis

```csharp
var risk = await session.PerformTerminalRiskManagementAsync(ct);
if (risk.Outcome == StepOutcome.Terminated) return Fail(risk.Termination);

var analysis = await session.PerformTerminalActionAnalysisAsync(ct);
if (analysis.Outcome == StepOutcome.Terminated) return Fail(analysis.Termination);
// analysis.RequestedCryptogram: Aac / Tc / Arqc – an online-only ATM normally asks for ARQC
```

## First GENERATE AC and online authorisation

```csharp
TransactionResult first = await session.GenerateFirstCryptogramAsync(ct);

if (first.Outcome != TransactionOutcome.OnlineAuthorisationRequired)
    return first;                                     // Approved offline, Declined, or Terminated

// Build the authorisation request: ICC data for field 55, plus the PIN block from the PIN pad
TransactionDataSnapshot data = session.GetTransactionData();

HostResponse? reply = await host.AuthoriseAsync(data, cvm.PinBlock, ct);

TransactionResult final = reply is null
    ? await session.CompleteUnableToGoOnlineAsync(ct)          // no answer from the host
    : await session.CompleteOnlineAsync(new OnlineAuthorisationResponse(
          reply.ResponseCode,                                   // '8A', e.g. "00"
          reply.Approved ? OnlineAuthorisationDecision.Approve : OnlineAuthorisationDecision.Decline,
          reply.IssuerAuthenticationData,                       // '91', optional
          reply.IssuerScripts), ct);                            // '71' / '72' templates, optional

if (final.CardDeclinedAfterOnlineApproval)
{
    // The host approved but the card declined in the second GENERATE AC: send a reversal
}
return final;
```

The kernel reports what the scheme rules need — `Outcome`, the cryptogram type, `AdviceRequired`, issuer authentication and script results — but advices, reversals and the host protocol stay in your application.

## Hand the card back

The kernel does not move the card. After `DeactivateAsync`, decide with XfsNet:

```csharp
var result = await transaction.RunAsync(10_000, ct);

if (result?.Outcome == TransactionOutcome.Approved)
{
    await idc.EjectCardAsync();
    // ... dispense: see the Cash Dispenser guide ...
}
else
{
    await idc.EjectCardAsync();          // or RetainCardAsync() when your rules say so
}
```

## Terminations

Every step can end the transaction with `Outcome == Terminated`. `Termination.Reason` tells you why (for example `CardRemoved`, `CardCommunicationFailure`, `CardDataFormatError`, `ServiceNotAllowed`), `Termination.StatusWord` carries the card's status word when there is one. A small helper keeps the flow readable:

```csharp
TransactionResult? Fail(TransactionTermination? termination)
{
    log.LogWarning("Chip transaction terminated: {Termination}", termination);   // no card data in the text
    return null;
}
```
