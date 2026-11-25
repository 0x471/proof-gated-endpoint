# Failures

> **In short**
> - The server can make chosen answers fail; which ones fail spells the message.
> - Release timing alone does not hide which answers fail.
> - A failure cap limits the channel with a counted bound, at a cost in availability. A receiver that knows the cap's rule still reads bits within that bound, so the cap slows the channel; it doesn't close it.
> - Halting at the first failure stops successful service and still shows where it stopped.
> - With slow checks, the server can also choose failures with valid proofs only, through the order of its answers ([Order](order.md#with-slower-checks-order-turned-into-failures)).

## How the attack works

The server can always make an answer fail: send a broken proof, send nothing, or miss the deadline. To the endpoint, that looks exactly like an honest fault.

The message is in **which** answers fail. Our test code fails exactly one answer in each block of 16. Its position, from 1 to 16, carries 4 bits:

```
question:  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15 16
reply:     ok ok ok ok ok ok U  ok ok ok ok ok ok ok ok ok
```

Here question 7 failed, so this block says "position 7". The decoder reads only the pattern of `unavailable` replies (U). It needs no timing information.

{{#include ../results.md:failure-leak}}

## How it scales

One failure among B answers gives B possible messages, or log2(B) bits. Our code uses power-of-two block sizes, so that number is whole. Larger blocks need fewer failures but more answers per bit:

{{#include ../results.md:failure-scaling}}

The worked scaling example is in [Measurements](../results.md#how-the-failure-code-scales).

## What a cap can do

The endpoint counts failures of admitted questions: those accepted for processing. These include rejected proofs, errors, missed deadlines and dropped connections. An optional **cap** limits how freely those failures can be placed. With the settings used here:

1. One server-caused failure in the last 64 uncapped replies does not trigger a cooldown.
2. Another failure **trips** the cap; that triggering reply is also `unavailable`.
3. The next 64 replies are all `unavailable`, even if the server sends perfectly valid proofs.
4. After that cooldown, counting starts fresh.

During a cooldown every admitted reply has the same status. The server has no choice in that status sequence, but timing and logs remain separate channels, and inside a cooldown they cost the server nothing. The window, the failure threshold and the cooldown length are all settings.

## Why that gives a real bound

The cap leaves the server far fewer possible fail-or-ok patterns, and fewer patterns mean fewer bits. A tiny example: four replies with no rule can show any of 16 patterns, which is 4 bits. If at most one of the four may fail, only 5 patterns are possible, about 2.3 bits.

For a hard limit of F failures in N answers, the count is:

```text
C(N,0) + ... + C(N,F)
```

Here C(N,k) counts the ways to pick k failing answers. This illustrates the counting method; our cooldown rule needs a different count.

`observer/cap_bound.py` counts every `ok`/`unavailable` sequence our cap allows, starting with an empty history. It follows the cap's state after each possible choice. The base-two logarithm of the count bounds information in those statuses, for any encoding.

The bound covers admitted replies in release order, per boot. It excludes immediate refusals, missing replies, request identifiers, interleaving across clients, timing and logs. It is not a bound on everything a user can observe.

## Choosing the settings

A tighter cap carries fewer bits, but it also trips on honest faults. A model of both, from the cap's reference rules:

{{#include ../results.md:cap-settings}}

What the model assumes is on [Measurements](../results.md#choosing-the-caps-settings-a-model-3-nov).

## Capping versus stopping

The alternative is a halt after the first failure. It stops successful answers until restart, but still sends `unavailable` replies. Waiting replies keep their fixed-release targets; new questions are refused immediately.

For N replies, the simplified status sequence has N + 1 possibilities: no failure, or the position of the first failure. Its bound is log2(N + 1) bits, once until restart. This excludes the timing of refusals, and gives the attacker an off switch for successful service.

A registered test on the Pi compared both:

{{#include ../results.md:cap-vs-halt}}

Each capped run matched the reference model reply for reply. The registered decoder reads a block only when exactly one of its replies failed. A decoder that knows the cap's rule (exploratory, written after the runs) also reads the block whose failure tripped the cap: twice as many bits, none wrong, and still within the bound. No answers were lost in the single honest control run. That does not show that honest faults could never trigger a cooldown. Full conditions are in [Measurements](../results.md#failure-cap-versus-stopping-2-nov-protocol-3).

Which to choose is a policy decision. A cap resumes successful service after a cooldown and records a trip in the log; alerts are not built. A halt prevents successful replies until restart. The choice depends on whether losing service or losing a secret is worse.

## Failures from valid answers

The server doesn't need a broken proof to make a chosen request fail. With FlashProve's slower checks and a tight deadline, sending its valid answers in a chosen order makes a chosen request run out of time. The cap counts these failures like any other: it slowed the channel but didn't stop it. The mechanism, the measurements and the defences are in [Order](order.md#with-slower-checks-order-turned-into-failures).

## Telling an attack from a fault

The endpoint can't tell a deliberate failure from an honest one; it can only count them. A proposed next step, not built or tested here, is to audit when the count gets too high:

1. Measure the honest failure rate in testing, and set a threshold above it.
2. When the observed rate goes above the threshold, require the server to hand over some of the failed requests with their proofs, and recompute them on a trusted machine.
3. For each threshold, compute how many bits the allowed failures could carry per day, and choose what is acceptable. The counted bound above does this for a cap.

The audit only works if an honest result can be recomputed bit for bit, and with FlashProve that depends on how the server runs the model. FlashProve proves an integer copy of the model, and reports that none of the replies it tested from a standard floating-point vLLM server passed exact match; its own vLLM plug-in, which computes the integer model, passed every short reply it tried ([Measurements](../results.md#what-flashprove-reports-about-honest-failures)). So honest failures are rare only when the server runs the integer model itself. Otherwise most honest replies fail, and deliberate failures hide among them.

## How a logging device treats failures

The FLI interlock prototype drops invalid packets silently, with no drop counters or status frames, so a dropped packet never leaves the node; an empty response slot is visible and charged instead ([security architecture](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/docs/security-architecture.md#3-timing-isolation-and-metadata-removal); [technical report](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/report/interlock-technical-report.md#74-what-a-challenged-slot-pays), §7.4). That suits a device that records and certifies traffic. The same lever appears in their paper's threat table on the other side of the protocol: a recomputation server that fails certificates selectively can encode one bit per challenge (Petrie, Muhlhauser and Drotos 2026, Appendix A). A gate that answers every admitted question has to send something, so this endpoint sends one uniform `unavailable` at the release time: the failure shows, its cause doesn't. Its timing didn't either until a review on 23 Nov found that a check that ran out of time left about a millisecond later than a rejected answer. The code path is fixed in software (K58) but not yet measured on the Pi.

## Restarts

The cap's count lives in memory, so any restart starts a fresh window. Nothing automatically restarts a stopped endpoint, and no server-triggered crash path is known. That is not proof that such a path cannot exist.

One proposed option is to start every boot in a cooldown, losing the first replies after each reboot. That would delay access to a fresh window, not establish a bound across arbitrary restarts. It is not built yet.
