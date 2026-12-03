# Limitations and open questions

## Not built yet

| Missing part | Why it matters |
|---|---|
| Two physical ports | Both sides currently share one Ethernet cable, so nothing physically forces traffic through the Pi. A second wired port is still needed. |
| Secure boot | Permanently burns a key hash into the board, so it needs a spare Pi. No secure-boot test has run yet. |
| TPM rollback counter | Stops an attacker from restoring a full older copy of the update store. Software rollback checks cannot prevent that on their own. |
| Power-loss test on the Pi | Update installation still needs real power-loss testing on the Pi's filesystem. |
| Hash-chained log and separate collector | Current logs stay on the device. |
| Real-size proof support | The EZKL wire format allows at most 64 KiB (sized for the toy model). The FlashProve backend accepts its stored proof, but only on the stock OS card for one small synthetic model. Full-size FlashProve verification exceeded the Pi's memory and was timed only in a VM ([Measurements](results.md#flashprove-at-full-size-check-times-in-a-vm-24-nov)), so real-model proofs and per-request memory on the device remain untested. |
| A maintained kernel | The hardened image uses the Raspberry Pi kernel pinned by Buildroot (6.6.28 from April 2024), so later stable fixes are missing. The image explicitly turns the kernel's speculative-execution protections back on, but Spectre v2 and v4 stay open on the Pi 4 regardless because its boot firmware offers no mitigation call. A real deployment needs a current kernel and a way to update it. |
| Dead server connections on the Pi image | Pulling and restoring the cable to the laptop mid-run left the old TCP connection half-open until the Pi was restarted, because nothing was sent and TCP keepalive was off. That is reproduced in a VM and fixed in software with TCP keepalive ([Attack catalogue](attacks.md#delivery-whether-when-and-how-often-an-answer-arrives)), but the fixed binary is not on a Pi image yet. |
| On-device update delivery | Because the hardened image has no login, updates require flashing a new image or writing to the SD card offline. The card's stored state still enforces the same replay and rollback rules offline. |
| FlashProve on the hardened image | All FlashProve runs used the stock Pi OS card and a dynamic build. In that setup the endpoint process itself is not confined, the checker has seccomp without Landlock (missing from the stock kernel), and model pins come from command-line flags rather than signed updates. |
| Software fixes not yet flashed to the Pi | Two fixes are tested in software and in a Linux VM, not yet on the Pi: finalizing every reply before the release spin so timeout timing matches rejects, and killing the verifier's whole process group when a check ends ([Attack catalogue](attacks.md)). |

The [failure cap](side-channels/failures.md#what-a-cap-can-do) also trades availability for less leakage, and its limit only covers failure patterns within a single boot. Restarting the device resets the in-memory count, and timing channels need separate accounting.

## Not settled by measurement

- **A general channel-capacity bound.** Planted-bit rates and a binned information statistic cannot bound every possible encoding or observer, even when calibrated against synthetic channels. Measurements alone shrink that upper bound very slowly as samples accumulate ([what the timing data can rule out](results.md#what-the-timing-data-can-rule-out-3-nov-analysis-of-earlier-runs)).
- **Load and multiple clients.** Under EZKL, one overlapping check per release went undetected in a test whose schedule was blind to shifts below about a millisecond. Under FlashProve, starting a check near a release delayed it enough for a client to decode. Two three-client runs were inconclusive, and stacked checks or traffic floods remain untested.
- **Queue pressure.** Under fixed release with halt off, a state-machine test shows the server cannot choose which requests get refused when the queue is full (logged as `busy`, sent as `unavailable`). Arrival-order mode is still open, and event-loop delays under heavy load are unresolved.
- **Other latency budgets.** Fixed release was tested at 4 s with EZKL and a ten-second deadline with FlashProve. Honest latency under those budgets is measured for one and three clients, while leakage under other deadlines is not.
- **Immediate error replies.** Bad requests, full-queue refusals, and post-halt errors are sent right away outside any release timer. Whether their timing reveals what the endpoint is busy doing has not been tested ([Attack catalogue](attacks.md#delivery-whether-when-and-how-often-an-answer-arrives)).
- **Variable check times.** Verification time depends on the proof. On the Pi, a rejected proof finished sooner than an accepted one (sometimes in about half the time) depending on where it broke ([Measurements](results.md#what-the-start-up-rule-allows-on-the-pi-a-model-24-nov)). That lets a compromised server choose when the checker is busy, because the endpoint does not enforce a fixed per-check time.
- **Root cause of the timing trace.** Candidates include waking from CPU idle and clock-speed scaling under load. Because the laptop ran both the server and the outside client, EZKL runs (which had no endpoint-side timing log) cannot separate a Pi-side trace from laptop scheduling noise, and keeping the laptop idle in future runs does not fully remove that. The hardened image also defaults to the lowest CPU clock speed, which may explain its quieter result, though that has not been isolated.

The redesigned busy-wait spin and the three-client runs both need more data to settle what remains. Read the [spin verdict](results.md#what-fixed-release-leaves) and [load results](results.md#load-and-several-clients-on-the-hardened-image-2-nov-protocols-4-and-5) alongside their test conditions.

## What must be trusted

Every network path from the inference server to the outside world has to cross the endpoint, and a single shared cable does not enforce that physically. Each backend pins one model: EZKL 23.0.5's toy circuit, or FlashProve's small synthetic model with one stored proof for one prompt (binding rules in `docs/FLASHPROVE_BINDING.md`).

The proof system also has to leave the server no choice of output. That holds for the deterministic test models here, but real LLMs sample, can differ slightly across GPU floating-point runs, and may be verified with tolerances. Whenever a proof admits multiple valid outputs and the server can pick among them, output content itself becomes a channel. Removing that choice requires fixed arithmetic, server-independent randomness, fixed decoding settings, and a proven stopping rule (or bounding what remains). All timing, ordering, and failure results here describe what is left after content is locked. See [Choosing among valid answers](side-channels/answer-choice.md).

The endpoint binary embeds EZKL's verifier. Running each check in its own subprocess contains crashes and hangs, though the endpoint cannot catch a verifier bug that wrongly returns ACCEPT. On the hardened image, the signed update store supplies the model, domain file, and release policy at startup, and bundle hashes are re-checked on every proof.

The binary trusts the read-only image (and in production would need secure boot). The Python reference additionally trusts its interpreter and the EZKL CLI binary. [Proof-system soundness](glossary.md) is assumed throughout and sits out of scope.

The hardware chips and closed boot firmware are trusted as well, since the firmware runs before any endpoint code. A backdoored board could leak anything, so a real deployment needs auditable hardware or two endpoints from different vendors in series.

Build machines must also be uncompromised. CI currently builds the Rust binary from pinned sources in the same job that installs and runs unpinned Python test packages, so a compromised test package could tamper with the build (the fix is splitting them into separate jobs). A local Linux VM builds the hardened image from hash-checked sources and verifies it afterwards, with independent build comparisons documented in [Measurements](results.md#attack-surface). Both paths still trust Buildroot, upstream sources, and published hashes (see the [build-machine reference](https://github.com/0x471/proof-gated-endpoint/blob/main/docs/ATTACK_SURFACE.md#build-machines-the-supply-chain)).

## Out of scope

Physical attacks (including power, electromagnetic, acoustic, and thermal channels), data extraction through ordinary correct answers, and proof-system soundness are all out of scope.

A model that steganographically hides messages inside its own valid outputs is also out of scope. A proof shows that an output matches the approved computation, not that the model is benign, so the endpoint has to release it. Language models can learn hidden encodings of this kind ([Karpov et al., 2025](https://arxiv.org/abs/2505.03439)), and catching them requires output or model monitoring as a separate defence. That is distinct from a compromised server picking among multiple valid sampled outputs, which deterministic decoding and fixed arithmetic can prevent (not measured here because the test models are deterministic).

## Open questions

1. After a failure, should an endpoint keep serving under a failure cap, or halt until reset (which reveals the stop position and allows denial of service)?
2. Should the protocol only prevent duplicate delivery, or prove fresh computation per request?
3. Should replies be ordered globally (letting one slow request delay every user) or per client (allowing cross-client ordering)?
4. Who should be allowed to read endpoint logs that record event counts and raw timing?
5. How much latency and lost availability is worth trading for lower side-channel leakage?
