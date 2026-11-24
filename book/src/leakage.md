# What a hacked server can still leak

> **In short**
> - The proof fixes what an answer says: our models have one valid answer per question. It doesn't fix when answers leave, in what order, which ones fail, or how busy the server keeps the endpoint.
> - Each of those choices can carry hidden bits to an accomplice outside. We tested each of them on the Pi.
> - This section explains each channel from scratch, how we tested it and what is left. The five findings are on the [front page](introduction.md).

This section assumes no background in side channels. Read the pages in order, or jump to a channel from the map below. Measured numbers live on the [Measurements](results.md) page; these pages explain what they mean.

## The idea in one picture

Think of the endpoint as a customs officer checking each parcel against a list of permitted contents. Even if that check works, a smuggler can choose when parcels arrive, in what order, and which ones get rejected. An accomplice who knows the code reads those choices as a message.

That is a **side channel**: information carried by behaviour instead of content.

Here the paperwork is a cryptographic proof: evidence that an output matches the approved computation. The hidden message is made of bits, zeros and ones encoded in the server's choices.

## Who attacks, and what they want

The attacker controls the AI server. It may be a hacker who broke in, or the model itself acting against its owners. It can decide when to answer, in what order, and whether to send a valid proof at all.

Its partner is an accomplice outside, connecting as an ordinary user and sending normal questions. Both agreed on a code in advance, so the accomplice knows how to read the server's choices.

A **small secret**, such as a decryption key or cloud credential, can matter even when a channel is slow. Our measured codes do not establish the fastest possible rate for stealing weights. [From channels to a budget](side-channels/budget.md) explains what we can say about the time needed to leak a key.

We assume the endpoint and its proof checks are trustworthy, and that the traffic being assessed passes through it. A compromised endpoint or a route around it defeats that boundary. See the [threat model](threat-model.md) and [limitations](limitations.md) for assumptions not established by the prototype.

## Why the endpoint writes a fresh reply

The endpoint holds two separate connections. Users connect to the endpoint. The endpoint connects out to the server.

When an answer arrives, the endpoint reads it, checks the proof and keeps only the checked output numbers. It then writes a brand-new reply of a fixed size on the user's connection. The server's own bytes and packets never reach the user.

So the server cannot directly choose the reply's encoding or copy its own packet headers to the user. Its behaviour can still affect timing and failures; packets were captured only in protocols 6 and 7 (EZKL, hardened images), where every captured reply looked the same, and indirect effects weren't analysed.

## The channels at a glance

| Channel | How the server signals | Our defence | Status |
|---|---|---|---|
| [Order](side-channels/order.md) | answers open questions in a chosen order | write admitted replies in admission order | the chosen write order is gone. With slow checks, answer order still picks which request runs out of time; with a deadline that fitted both checks no request failed, and a rule sizing the deadline to the queue is designed, not tested |
| [Timing](side-channels/timing.md) | answers fast for a 0, slow for a 1 | fixed release times, with a short busy-wait | with no check timed to hit a release, no registered test showed a leak; four were inconclusive (two with one client on stock systems, two with three clients); no general bound |
| [Load and check length](side-channels/timing.md#with-flashprove-an-idle-checker-and-a-busy-one) | keeps the checker busy at chosen moments, and picks how long a check runs by where it breaks the proof | none yet; protocol 12 tests pinning the release step to its own core | a check near a release delayed it enough for a client to read; a check's length follows where the proof is broken, at full size too |
| [Failures](side-channels/failures.md) | makes chosen answers fail | an optional failure cap with forced cooldowns, or a halt | the cap bounds the rate, but a decoder that knows its rule still reads bits; a halt shows where it stopped |
| [Failure timing](side-channels/timing.md#the-cause-of-a-failure-in-its-release-time) | fails by staying silent or by sending a bad proof | every reply decided before the release step (since 23 Nov) | the old code let a failure's cause show in its release time; the code path is fixed in software, tested on the laptop only |
| [Choosing among valid answers](side-channels/answer-choice.md) | picks which of several accepted answers to send | fix or bound output choice | not measured: our test relations have one output per encoded input (EZKL's toy model; FlashProve under its pinned exact-match policy) |
| [Size, packets, queue and logs](side-channels/other.md) | varies format, packets, refusals or log events | fixed formats, fresh replies and release rules | direct choices restricted; packets captured in two protocols only; the log's timing trace records the server's answer timing |

The first comparison of release rules on the Pi (EZKL, 19 Oct) compared immediate forwarding, arrival-order release and fixed release, with one run per table cell. It used one client; the ordering test kept several questions open on that connection. The fixed-release budget was 4 s. Later experiments refine every row of it:

{{#include results.md:matrix}}

## How to read this section

1. [How we test for a leak](side-channels/testing.md): planted messages, decoders and what "not detected" means.
2. [Order](side-channels/order.md), [Timing](side-channels/timing.md) and [Failures](side-channels/failures.md): one channel each.
3. [Choosing among valid answers](side-channels/answer-choice.md): why real language models add a channel our test model cannot show.
4. [Size, packets, queue and logs](side-channels/other.md): other paths information could take.
5. [From channels to a budget](side-channels/budget.md): adding it up, the policy choices, and what is still open.
6. [Questions people ask](side-channels/questions.md): short answers to common reader questions.
