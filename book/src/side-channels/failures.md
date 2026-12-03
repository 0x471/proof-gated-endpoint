# Failures

## How the attack works

A compromised server can always make a response fail by sending a broken proof, sending nothing, or missing the deadline. To the endpoint, that looks identical to an honest fault.

The hidden message sits in **which** responses fail. Our test encoder fails one response in each block of 16, so its position (1 to 16) carries 4 bits:

```
request:   1  2  3  4  5  6  7  8  9 10 11 12 13 14 15 16
reply:     ok ok ok ok ok ok U  ok ok ok ok ok ok ok ok ok
```

Here request 7 failed, so the block decodes to position 7. The decoder reads only the pattern of `unavailable` replies (`U`) and needs no timing information. Without a failure defence, every planted bit came straight through on the Pi ([Measurements](../results.md#how-the-failure-code-scales)).

## How it scales

One failure among `B` responses gives `B` possible messages, or `log2(B)` bits. Larger blocks use fewer failures at the cost of more requests per bit ([Measurements](../results.md#how-the-failure-code-scales)).

## What a cap can do

The endpoint counts failures across admitted requests, including rejected proofs, errors, missed deadlines, and dropped connections. An optional **failure cap** limits how freely a server can place those failures. With the settings tested here:

1. One server-caused failure in the last 64 uncapped replies does not trigger a cooldown.
2. A second failure **trips** the cap, and that triggering reply also returns `unavailable`.
3. The next 64 replies all return `unavailable`, even if the server sends valid proofs.
4. After that cooldown finishes, counting starts fresh.

During a cooldown, every admitted reply has the same status, so the server has no choice in the status sequence (though timing and logs remain separate channels). Window size, failure threshold, and cooldown length are all configurable.

## Why that gives a real bound

The cap drastically shrinks the number of legal `ok`/`unavailable` sequences, and fewer legal patterns mean fewer bits. For example, 4 unconstrained replies have 16 possible patterns (4 bits), while allowing at most 1 failure leaves only 5 patterns (about 2.3 bits).

For a simple hard limit of `F` failures in `N` replies, the number of patterns is `C(N, 0) + ... + C(N, F)`, where `C(N, k)` is the number of ways to pick `k` failing positions. Because our cap uses a rolling window and cooldown, `observer/cap_bound.py` computes the exact count of legal sequences from an empty history and takes `log2` of that count to bound information in the status sequence for any encoding.

That bound covers admitted replies in release order within a single boot. It does not cover immediate refusals, dropped packets, cross-client interleaving, timing, or logs.

## Choosing the settings

A tighter cap lowers the bit bound, while also tripping more easily on honest faults. We modelled both trade-offs across candidate window, threshold, and cooldown settings ([Measurements](../results.md#choosing-the-caps-settings-a-model-3-nov)).

## Capping versus stopping

The stricter alternative is halting after the first failure: waiting replies keep their fixed-release targets, while all subsequent replies return `unavailable` immediately until restart. For `N` replies, the simplified status sequence has `N + 1` possibilities (no failure, or the position of the first failure), giving a one-time bound of `log2(N + 1)` bits per boot while handing the server a denial-of-service off-switch.

In our Pi comparison ([Measurements](../results.md#failure-cap-versus-stopping-2-nov-protocol-3)), the cap reduced recovered bits under the registered decoder, while an exploratory decoder aware of the cap's rule recovered twice as many (still inside the combinatorial bound) at a heavy availability cost during continued failures. An honest server lost no replies in its control run, though that does not prove honest faults could never trip a cooldown. Halting revealed the stop position and blocked all further successful replies.

Choosing between a cap and a halt is a policy call: whether losing service or leaking a small secret is worse. A cap recovers after cooldown and logs each trip (automated alerts are not built), whereas a halt stops successful responses until restart.

## Failures from valid answers

A server does not even need a broken proof to trigger selective failures. Under FlashProve's slower checks and a tight deadline, reply arrival order alone picks which valid request times out. The failure cap counts those timeouts like any other failure, slowing the channel without closing it ([Order](order.md#with-slower-checks-order-turned-into-failures)).

## Telling an attack from a fault

The endpoint cannot tell a deliberate failure from an honest fault, only count them. A proposed next step (not yet built) is an audit triggered when the failure rate crosses a threshold:

1. Measure the honest failure rate in testing and set an alert threshold above it.
2. When observed failures exceed that threshold, require the server to hand over failed requests and proofs for recomputation on trusted hardware.
3. Compute how many bits the allowed failure rate could carry per day and set the threshold accordingly.

That audit only works if honest outputs reproduce bit for bit. With FlashProve, which proves an integer-quantized model, standard floating-point vLLM outputs fail exact match while FlashProve's own integer vLLM plug-in passes ([Measurements](../results.md#what-flashprove-reports-about-honest-failures)). Honest failures stay rare only when the server runs the integer model itself.

## How a logging device treats failures

The FLI interlock prototype drops invalid packets silently with no drop counters or status frames, charging empty response slots instead ([security architecture](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/docs/security-architecture.md#3-timing-isolation-and-metadata-removal), [technical report](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/report/interlock-technical-report.md#74-what-a-challenged-slot-pays), §7.4). Because our gate answers every admitted request, it sends one uniform `unavailable` at release so the failure itself is visible while its cause is hidden. Earlier code accidentally leaked timeout vs. rejection in release timing, which is now fixed in software (not yet measured on the Pi).

## Restarts

Because the cap's counters live in memory, any restart resets the window. Nothing restarts a halted endpoint automatically, and no server-triggered crash path is known (though we cannot prove none exists). Starting every boot inside a cooldown would delay access to a fresh window, though it would not bound arbitrary restarts and is not built yet.
