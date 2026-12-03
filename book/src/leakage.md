# What a compromised server can still leak

## The side-channel threat model

Think of a prisoner whose letters are checked word for word by a warden before leaving the prison. The warden stops any secret written in the text, so the prisoner and someone outside agree on a code in advance: a letter sent on Monday means `0`, a letter sent on Friday means `1`, or the prisoner skips a letter or changes the order two letters go out. Every word inside the letter is completely innocent, yet a hidden message still gets through.

A proof-gated endpoint faces the same problem. A valid proof locks output content under deterministic or exact-match decoding, not the metadata around it. A compromised inference server (or a deliberately misaligned model) still controls when responses arrive, in what order, which ones fail, and how busy it keeps the verifier. If an external client sends normal requests and shares an encoding with the server in advance, those choices become a covert channel. Even a low-bandwidth channel matters, because small secrets like keys and credentials take far fewer bits to steal than model weights ([From channels to a budget](side-channels/budget.md)).

Throughout this section, the endpoint and proof system are assumed to be trusted and all traffic is assumed to cross the endpoint ([Threat model](threat-model.md), [Limitations](limitations.md)).

## Why the endpoint rewrites every reply

The endpoint keeps two separate TCP connections: one between the client and the endpoint, and another between the endpoint and the inference server. After verifying a proof, the endpoint keeps only the verified output values and writes a brand-new, fixed-size reply on the client connection. The server's raw bytes and packet headers never pass directly to the client. Packet captures in two EZKL runs on the hardened image showed uniform replies, though indirect network effects were not analysed.

## Why hardening the OS does not close side channels

Stripping the OS down to a minimal read-only image with one open port, seccomp, and Landlock closes traditional software and network attack surfaces, not covert channels. In fact, running closer to bare metal cuts both ways for timing. Removing background services can eliminate sources of drift like CPU frequency scaling (our stripped image defaulted to a fixed low clock speed and was quieter in EZKL timing runs, though we did not isolate the cause). At the same time, lower background noise gives an attacker a cleaner signal-to-noise ratio for any timing coupling that remains, such as proof verification and reply release sharing the same CPU.

## The channels at a glance

| Channel | How the server signals | Defence | What we observed |
|---|---|---|---|
| [Order](side-channels/order.md) | Answers concurrent requests in a chosen order | Release admitted replies in admission order | Direct write-order choice was not observed. Under slow FlashProve checks, reply order still chose which valid request timed out (a queue-sized deadline rule is designed, not yet tested against a hostile server) |
| [Timing](side-channels/timing.md) | Delays replies to encode bits | Fixed release times with a short busy-wait | With an idle checker, the tested timing signal was not detected |
| [Verifier load and reject time](side-channels/timing.md#with-flashprove-an-idle-checker-and-a-busy-one) | Schedules checks near another reply's release, or varies check duration by where a proof fails | Pinning the release loop to its own core (planned, not yet run) | Running a check near a release delayed it enough for a client to decode, and reject time varied with fault location at full size too |
| [Failures](side-channels/failures.md) | Forces chosen requests to fail | Failure cap with cooldown, or halt on first failure | The cap reduced recovered bits at a high availability cost, while halting still revealed where it stopped |
| [Timeout vs. reject timing](side-channels/timing.md#the-cause-of-a-failure-in-its-release-time) | Fails via timeout instead of sending a bad proof | Finalize every reply before the release spin starts | Earlier code leaked failure cause in release lateness (fixed in software, laptop-tested only) |
| [Valid output choice](side-channels/answer-choice.md) | Picks among multiple valid outputs | Restrict or bound sampling | Not measured, since the test models have one valid output per input |
| [Size, packets, queue and logs](side-channels/other.md) | Varies formatting, packets, refusals, or log events | Fixed formats, fresh replies, and release rules | Direct choices are restricted, though the endpoint's own timing trace still records raw server timing |

Full bit-recovery tables, release-policy comparisons, and per-protocol numbers live in [Measurements](results.md).

## How to read this section

1. [How we test a channel](side-channels/testing.md): planted bits, pre-registered decoders, and sensitivity limits.
2. [Order](side-channels/order.md), [Timing](side-channels/timing.md), and [Failures](side-channels/failures.md): one chapter per channel.
3. [Choosing among valid answers](side-channels/answer-choice.md): why real sampling LLMs add a content-level channel.
4. [Size, packets, queue and logs](side-channels/other.md): remaining metadata surfaces.
5. [From channels to a budget](side-channels/budget.md) and [Common questions](side-channels/questions.md).
