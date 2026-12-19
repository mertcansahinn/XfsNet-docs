---
title: Roadmap & Notes
description: Project notes and roadmap decisions for XfsNet – supported XFS versions, plans and the reasoning behind them.
lead: Decisions about where XfsNet is heading, and why. New notes are added at the top.
---

## A personal, non-commercial project

<span class="badge">2026-12-19</span> <span class="badge green">About</span>

XfsNet and {{kernel}} are developed as a personal project. They are not commercial products and are not offered for sale. The source code is not published for now; this documentation describes the public API so the design can be shared and discussed. Any change will be announced here.

## A netstandard version for .NET Framework projects is coming

<span class="badge">2026-12-19</span> <span class="badge green">Platforms</span>

XfsNet currently targets `net10.0-windows`. Many ATM applications still run on **.NET Framework**; for them, a version of XfsNet that targets **.NET Standard** will be released soon. It will let .NET Framework projects use the same device interfaces, commands and events without moving to modern .NET first.

## Use XfsNet from any language through a web API

<span class="badge">2026-12-19</span> <span class="badge green">Integration</span>

XfsNet is not only a library for .NET applications. Put a web API in front of it and the devices can be used from any programming language — Java, Python, Node.js, Go or a browser-based front end.

- The [Test Tool](test-tool.md) already shows this: every device command over REST, and every event live over SSE and WebSocket. It is mature enough for hardware testing, but it does **not** provide production security — there is no authentication, and it can dispense cash or import keys.
- For production use there is a dedicated version of the API.
- If you prefer to build your own, XfsNet makes it straightforward to create a custom API on .NET: hosting, dependency injection, typed commands and events are already there, so your API only adds the endpoints, security and business rules you need.

## XFS 3.50 and XFS4IoT are not planned for now

<span class="badge">2026-12-19</span> <span class="badge green">XFS versions</span>

XfsNet targets **CEN/XFS 3.40** and supports service versions 3.00 – 3.40. Support for **XFS 3.50** and **XFS4IoT** is not planned at the moment.

- **3.40 is what the industry runs on.** The service providers that ATM vendors ship and that are deployed in the field implement XFS 3.x up to 3.40.
- **3.50 and XFS4IoT are not implemented by the vendors yet.** We have not seen service providers for either in the ATM vendors' production software, so there is nothing to build against or test on real hardware.
- **Nothing breaks if an SP is newer.** XfsNet offers at most 3.40 during version negotiation, so a service provider that also supports 3.50 still opens the session as 3.40. See [Version Definition](versions.md).

We follow the ATM manufacturers' releases. When vendors start shipping XFS 3.50 or XFS4IoT service providers, we will know about it and revisit this decision — the update will be posted here.
