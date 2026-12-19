---
title: EMV Overview
description: {{kernel}} is an EMV Level 2 contact kernel for .NET. It works with any card reader and ships with a ready-made XfsNet adapter.
lead: {{kernel}} is an EMV Level 2 contact kernel for .NET from the same product family as XfsNet. It processes chip card transactions; XfsNet moves the APDUs to the card reader.
---

## What {{kernel}} is

{{kernel}} implements the terminal side of an EMV contact transaction, following EMV 4.4 Books 1–4: application selection, reading application data, offline data authentication (SDA, DDA, CDA), processing restrictions, cardholder verification, terminal risk management, terminal action analysis, cryptogram generation, online completion and issuer scripts.

- **Hardware independent.** The kernel never talks to a card reader. It sends command APDUs through one small interface, `ICardTransceiver`, defined in `{{kernel}}.Abstractions`. Any card reader technology can be connected by implementing it.
- **XfsNet integration included.** `{{kernel}}.Adapters.XfsNet` implements `ICardTransceiver` on top of an XfsNet card reader (`ICardReaderDevice`). With XfsNet you get EMV on any CEN/XFS card reader without writing transport code.
- **Broad runtime support.** The kernel libraries target `netstandard2.0` with no NuGet dependencies, so the same binaries run on .NET Framework 4.8 and on modern .NET.
- **Step-driven.** Your application calls one method per EMV step and decides what happens between them: screens, PIN entry, the host message, timeouts.

!!! info "Project status"
    {{kernel}} is in active development and is delivered as a library, without an EMVCo Level 2 type approval of its own. The party that integrates {{kernel}} into its terminal is responsible for obtaining EMVCo Level 2 type approval for that product and its configurations. Card reader Level 1 approval and payment scheme certifications are separate.

{{kernel}} will get its own documentation site; this section covers the kernel only as far as it meets XfsNet. More detail will be on {{kernel_site}}. Questions about {{kernel}} can be sent to {{contact}}.

## How the pieces fit

<div class="diagram">
<svg viewBox="0 0 760 300" role="img" aria-label="{{kernel}} and XfsNet layers">
  <defs><marker id="ae" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="head-fill" d="M0 0L10 5L0 10z"/></marker></defs>
  <rect class="layer" x="20" y="10" width="720" height="50" rx="10"/>
  <text class="t-head" x="40" y="32">Your application (e.g. ATM middleware)</text>
  <text class="t-mute" x="40" y="50">transaction flow, screens, PIN entry, host messages, card eject / retain</text>

  <rect class="layer hl" x="20" y="80" width="350" height="70" rx="10"/>
  <text class="t-head" x="40" y="104">{{kernel}}</text>
  <text class="t-mute" x="40" y="123">EMV processing: selection, ODA, CVM,</text>
  <text class="t-mute" x="40" y="140">risk management, cryptograms</text>

  <rect class="layer hl" x="390" y="80" width="350" height="70" rx="10"/>
  <text class="t-head" x="410" y="104">XfsNet</text>
  <text class="t-mute" x="410" y="123">ICardReaderDevice, IPinPadDevice, …</text>
  <text class="t-mute" x="410" y="140">CEN/XFS device access</text>

  <rect class="layer" x="20" y="175" width="350" height="44" rx="10"/>
  <text class="t-mono" x="40" y="202">{{kernel}}.Abstractions · ICardTransceiver</text>

  <rect class="d-box2" x="200" y="240" width="360" height="50" rx="10"/>
  <text class="t-head" x="380" y="262" text-anchor="middle">{{kernel}}.Adapters.XfsNet</text>
  <text class="t-mute" x="380" y="280" text-anchor="middle">chip power, protocol, APDU transport</text>

  <path class="d-arrow ack" d="M195 150V171" marker-end="url(#ae)"/>
  <path class="d-arrow done" d="M300 238V223" marker-end="url(#ae)"/>
  <path class="d-arrow done" d="M470 238V154" marker-end="url(#ae)"/>
</svg>
</div>

The dependencies point one way. {{kernel}} does not reference XfsNet, and XfsNet does not reference {{kernel}}. The adapter is the only component that knows about both. Without XfsNet, implement `ICardTransceiver` for your own reader stack (PC/SC, a vendor SDK, a simulator).

| Package | Target | Role |
|---|---|---|
| `{{kernel}}.Abstractions` | `netstandard2.0` | `ICardTransceiver`, APDU models, configuration and transaction models, service contracts |
| `{{kernel}}.Contact` | `netstandard2.0` | `ContactKernel` and the contact transaction session |
| `{{kernel}}.Adapters.XfsNet` | `net10.0-windows` | `XfsCardTransceiver` over `ICardReaderDevice` |

## Who does what

| Task | Owner |
|---|---|
| Open the card reader, wait for the card | Your application (XfsNet) |
| Power the chip, read the ATR, choose T=0 / T=1, exchange APDUs | Adapter |
| EMV processing and decisions (TVR, TSI, cryptogram type) | {{kernel}} |
| Show screens, let the cardholder choose an application | Your application |
| PIN entry and PIN block (online PIN), offline PIN presentation | Your application with the PIN pad — the kernel never sees the PIN |
| Build and send the authorisation message (e.g. ISO 8583 field 55) | Your application |
| Eject or retain the card, guidance lights | Your application (XfsNet) |

## The transaction steps

A contact transaction is one session per card. Each step is one call and returns a result with an `Outcome`; EMV "terminate transaction" conditions come back as `Terminated` with a reason, not as exceptions.

| Step | Session method | EMV reference |
|---|---|---|
| Application selection | `SelectApplicationAsync` | Book 1 §12 |
| Initiate processing, read records | `InitiateApplicationProcessingAsync` | Book 3 §10.1–10.2 |
| Offline data authentication | `PerformOfflineDataAuthenticationAsync` | Book 3 §10.3, Book 2 |
| Processing restrictions | `ApplyProcessingRestrictionsAsync` | Book 3 §10.4 |
| Cardholder verification | `PerformCardholderVerificationAsync` | Book 3 §10.5 |
| Terminal risk management | `PerformTerminalRiskManagementAsync` | Book 3 §10.6 |
| Terminal action analysis | `PerformTerminalActionAnalysisAsync` | Book 3 §10.7 |
| First GENERATE AC, card action analysis | `GenerateFirstCryptogramAsync` | Book 3 §9, §10.8 |
| Online completion / unable to go online | `CompleteOnlineAsync` / `CompleteUnableToGoOnlineAsync` | Book 3 §10.9–10.11 |

The [Transaction Walkthrough](emv-transaction.md) puts these steps together with XfsNet devices.

<div class="cards">
  <a class="card" href="emv-adapter.html"><h4>XfsNet Adapter →</h4><p>Activation, APDU transport, options, errors and concurrency.</p></a>
  <a class="card" href="emv-transaction.html"><h4>Transaction Walkthrough →</h4><p>A complete ATM chip transaction with XfsNet and {{kernel}}.</p></a>
</div>
