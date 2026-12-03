# From channels to a budget

## Where each channel stands

| Channel | Status | Limit |
|---|---|---|
| Content (deterministic EZKL and exact-match FlashProve) | Output fixed under proof and binding assumptions | No alternative accepted output for the same encoded input |
| Choosing among valid answers | Not measured here | Depends on arithmetic, sampling, and decoding settings |
| Application reply size and format | Fixed by the endpoint | No direct choice of reply encoding |
| Network packets | Fresh connections block direct header forwarding | Uniform size, TTL, and window in two captured EZKL runs (indirect effects not analysed) |
| Reply order | Admitted replies leave in admission order | Under slow checks, reply order still picks which valid request times out (queue-sized deadline rule designed, not tested against a hostile server) |
| Queue admission | No server choice in fixed-release state model with halt off | Event-loop timing under heavy load remains partly tested |
| Timing | Basic timing encoder not detected under fixed release with an idle checker | No general bound on all timing attacks |
| Verifier load and check length | Core pinning planned, not yet run | Running a check near a release delayed it enough to decode, and reject time varies with fault location |
| Timeout vs. reject timing | Finalizing every reply before spin fixed in software (laptop-only) | Earlier binary on the Pi let timeout vs. reject show in release timing |
| Failures | Optional rolling-window failure cap | Exact combinatorial bound on admitted reply statuses per boot (a cap-aware decoder reads more bits while staying inside the bound) |
| Logs | Fixed reason words, no proof hashes | Event counts, timing traces, and input hashes still need access control |
| Model hiding messages itself | Out of scope | Approved outputs may already contain hidden encodings |

## Turning limits into time

A cryptographic key or credential takes only a few hundred bits, so even a slow channel matters. Translating a channel limit into time requires two numbers: how many replies are needed to carry `K` bits, and how fast those replies can arrive.

Write `B(n)` for the bit bound across `n` replies. Sending `K` fresh bits requires a window where `B(n)` reaches `K`, and dividing that reply count by the sustained reply rate gives a lower bound on exfiltration time (not a proof that an attacker can actually achieve that rate, especially once error correction is needed). Because our failure cap counts legal status sequences from an empty history rather than using a fixed per-reply average, you have to evaluate `B(n)` over the actual window rather than multiplying a short-window average.

For the failure channel, we can compute that reply count directly:

- Without a cap, choosing `ok` vs. `unavailable` gives up to 1 bit per reply in the status channel, so a few hundred bits fit in a few hundred replies.
- With a failure cap, we computed the minimum number of admitted replies needed for the combinatorial bound to reach 256 or 2,048 bits across candidate traffic rates ([Measurements](../results.md#from-a-per-reply-bound-to-time-a-model-3-nov)). Those are lower-bound reply counts rather than demonstrated encoding rates, and tripping cooldowns also drops successful replies.

For a sequential client waiting for each reply, fixed release enforces at least 4 s per admitted reply (concurrent requests raise throughput). We have no single combined time-to-key figure across all loads, clients, and channels.

Crucially, a rolling-window cap limits bits **per reply**, not in total. At real lab traffic volumes, even our tightest cap setting allows a key's worth of bits within seconds if an attacker can approach the bound. Hourly or daily limits cap the rate over that period rather than the lifetime total. Bounding the lifetime total requires a non-refilling budget or a halt, both of which trade off honest availability.

Timing has no guaranteed bound ([Why measurements cannot prove timing is safe](timing.md#why-measurements-cannot-prove-timing-is-safe)).

## A policy hook

[RAND's *Securing AI Model Weights*](https://www.rand.org/pubs/research_reports/RRA2849-1.html) recommends hardware-enforced output-rate limits at its highest security level. Raw traffic limits alone do not say how much covert data verified replies can carry, so per-channel bounds help bridge that gap.

Petrie, Muhlhauser, and Drotos (*Verifying AI Compute by Bounding Unexplained Information Exfiltration*, 2026) propose budgeting unexplained information at the exit gate. Their work is an architectural proposal rather than a complete measured budget for this prototype.

## The settings a lab chooses

| Setting | Less leakage | Cost |
|---|---|---|
| Fixed release instead of arrival order | Removes queue choice in the fixed-release state model with halt off, and decouples targets from response timing | Every admitted reply waits the full deadline |
| Longer deadline | Fewer honest replies time out | Higher latency |
| Spin before release | May reduce dependence on prior CPU sleep state (verdicts remain qualified) | Extra CPU work, still no latest-send guarantee |
| Tighter failure cap | Lower status-channel bit bound | More honest replies lost during an attack or fault burst |
| Halt after first failure | Only the first failure position leaks in the status model | Service stops until restart, and refusal timing sits outside the bound |
| Gate-supplied sampling randomness | Can close sampling choice if all other inputs and settings are pinned | Needs supporting proofs and retry controls |
| Verify every reply instead of spot checks | No unchecked content on the covered path | Much higher proving cost, still needs complete coverage |

Probabilistic spot checks can catch violations under the protocol's assumptions ([Rinberg et al. (2025)](https://arxiv.org/abs/2511.02620) require unpredictable, tamper-proof sampling), though spot checking does not verify every reply before it leaves.

## What is still open

- Isolating the root cause of the no-spin timing trace and testing whether dedicating a CPU core to the release loop closes the FlashProve load leak.
- Determining whether multi-client traffic opens a small timing channel (our two three-client runs were inconclusive).
- Measuring whether server behaviour indirectly changes packet-level timing or TCP fields on the wire.
- Quantifying how much output choice real sampling LLMs leave open and how an exit gate should supply randomness.
- Deciding whether a device reboot should start inside a failure cooldown, how to enforce lifetime failure budgets without breaking honest service, and when to prefer cooldowns over a hard halt.
