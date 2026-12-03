# Overview

This site documents a two-month research and engineering project (October-December 2026) by Deniz Bas during ERA's [Frontier AI Security Residency](https://securefrontier.ai) (run in partnership with Heron and the Oxford Hardware AI Governance Lab).

Over the residency, we built a hardened proof-checking inference boundary in Rust on a Raspberry Pi 4, integrated two real zero-knowledge verifiers ([EZKL](https://github.com/zkonduit/ezkl) and Anthropic's [FlashProve](https://github.com/anthropics/FlashProve), introduced in [Progress on provable inference for large language models](https://www.anthropic.com/research/provable-inference)), and ran pre-registered adversarial experiments to measure what a compromised inference server can still leak even when every released output carries a valid proof. All code, image build scripts, attack scenarios, and measurement records live in [github.com/0x471/proof-gated-endpoint](https://github.com/0x471/proof-gated-endpoint).

## The problem and setup

The project tackles two questions in order:

1. **Can a hardened proof-checking endpoint stop model-weight exfiltration?** A compromised inference server (or a misaligned model) can try to smuggle stolen weights out inside ordinary responses. To block arbitrary data from leaving, we put a small proof-checking [endpoint](glossary.md) on a Raspberry Pi 4 between the inference server and the outside world. Before releasing any response, the endpoint verifies a cryptographic proof that the approved model produced that exact output from the request the endpoint admitted. No valid proof, no release.
2. **What can a compromised server still leak through side channels?** Even when every released output carries a valid proof, the server still chooses when responses arrive, in what order, which requests fail, and how busy it keeps the verifier. To test each channel, the server hides a known random bitstring in its timing, order, or failures, and an outside client tries to decode it using a script committed to the repo before the run (alongside an honest control). We then test concrete defences (admission-order release, fixed-time release, failure caps) and measure what still gets through and what each defence costs.

Throughout, the endpoint and proof system are assumed to be trusted and all inference traffic is assumed to cross the endpoint. Proof-system soundness, physical attacks (including power and EM channels), and secure boot sit out of scope ([Threat model](threat-model.md)).

![Request flow through the proof-gated endpoint](diagrams/overview.svg)

## What we found

**1. Locking content and hardening the box worked.**
The endpoint builds the verification statement itself from the request it received, so tampered outputs, proofs from another request or model, and malformed proofs all get rejected. We also stripped the Pi down to a minimal read-only dm-verity Linux image with one open TCP port, no login, sandboxed per-check verifier runs, and signed updates that reject replay, rollback, key confusion, and unauthorised changes ([The brief's two questions](brief.md)).

**2. Basic side-channel defences helped, but every one has a catch.**
Even when every output has a valid proof, a compromised server can still pass bits through reply order, timing, or deliberate failures. Releasing replies in admission order stopped direct reordering. Holding every reply until a fixed deadline (with a short busy-wait spin) hid a simple timing signal when the checker was idle. A failure cap slowed failure leaks down, but hurt availability whenever the server kept triggering errors. Stopping completely on the first failure still leaked where it stopped and let the server kill the service on demand.

**3. Switching to FlashProve mid-project broke those defences in new ways.**
We started the residency working with EZKL on a small toy model, where checks are fast and those defences looked solid. Halfway through the project, Anthropic released [FlashProve](https://www.anthropic.com/research/provable-inference) ([GitHub](https://github.com/anthropics/FlashProve)), so we integrated it as a second backend to test a verifier built for real LLMs. Because each FlashProve check takes seconds on the Pi instead of fractions of a second, two new leaks showed up even when every proof was valid:
- *Order turned into timeouts:* with one checker handling a queue of replies and a tight deadline, the server's reply order decided which valid request timed out. Making the deadline long enough to fit waiting checks stopped the failures in that run, which gives a queue-sizing rule (designed, not yet tested against a hostile server).
- *Verifier load leaked into release timing:* starting a check right before another reply's fixed release delayed that reply enough for an outside client to read. Most likely the checker and release loop are fighting over the same CPU (pinning the release loop to its own core is the next planned test). On top of that, verifier reject time depends on where a proof is broken, so the server can pick how long the checker stays busy.

**4. Real-model deployments hit bigger practical limits.**
First, full-size FlashProve proofs do not fit in a Pi 4's memory (we timed full-size verification only in a VM, where checks took longer than our Pi deadlines and reject time still varied with fault location), so a production boundary needs dedicated verifier hardware or isolated release hardware rather than a single shared board. Second, FlashProve proves an exact integer-quantized model rather than standard floating-point serving (where standard float outputs diverge), and generating proofs on the server side still carries heavy GPU overhead. Third, proof verification only locks output content when there is one valid output per prompt (exact-match decoding). Real LLMs that sample with non-zero temperature let a compromised server choose among valid outputs, a channel that proofs alone do not close ([Choosing among valid answers](side-channels/answer-choice.md)).

## Summary of findings

| Channel | What we observed | Trade-off |
|---|---|---|
| **Output tampering** | Rejected in all tested cases | Every reply waits for proof verification |
| **Reply order** | Direct reordering not observed under admission-order release | Slow replies delay later ones |
| **Reply timing** | Tested signal not detected under fixed release (idle checker) | Every reply waits the full deadline |
| **Deliberate failures** | Cap reduced recovered bits, while halt still showed stop position | Cap hurts availability, and halt allows DoS |
| **Order → timeouts** *(FlashProve)* | Signal recovered under tight deadline, none when deadline fit queue | Longer deadlines or rejecting concurrent requests |
| **Verifier load** *(FlashProve)* | Check near release delayed reply enough to decode | Needs CPU or hardware isolation (untested) |
| **Timeout vs. reject timing** | Timed-out checks left later in logs (fixed in software, laptop-only) | Slightly less time for verification |

Exact timings, bit rates, and pre-registered protocols live in [Measurements](results.md).

## What these numbers cover

The proofs and verifiers are real. The models are small with synthetic weights, and the traffic is synthetic. The endpoint-logic findings (order-to-failure, release-loop timing bugs, and the failure cap) should carry over to similar proof-checking endpoint architectures. The exact millisecond and bit-rate sizes belong to this Pi 4 setup. [What the evidence covers](evidence-scope.md) draws the boundary in full.

## Where to read next
- **Scope & limits:** [What the evidence covers](evidence-scope.md) and [Limitations](limitations.md).
- **Side-channel deep dive:** [What a compromised server can still leak](leakage.md).
- **System design & hardening:** [How the endpoint works](tour.md), [Hardening and attack surface](hardening.md), and [The brief's two questions](brief.md).
- **Full evidence & reproduction:** [Measurements](results.md), [Attack catalogue](attacks.md), and [Reproduce](reproduce.md).

Code: [github.com/0x471/proof-gated-endpoint](https://github.com/0x471/proof-gated-endpoint).
