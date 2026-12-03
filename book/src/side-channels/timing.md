# Timing

## How the attack works

A compromised server controls when it sends each response. It generates a valid proof, then waits briefly before sending whenever it wants to signal a `1`:

| Request | Secret bit | Server behaviour | Outside client sees |
|---|---|---|---|
| 1 | 1 | Waits before replying | Slow reply (1) |
| 2 | 0 | Replies immediately | Fast reply (0) |
| 3 | 1 | Waits before replying | Slow reply (1) |

The endpoint cannot tell a deliberate wait from an honest slow model. A patient attacker can also use much smaller delays hidden inside normal jitter and recover them statistically.

## The defence: fixed release

Under **fixed release**, the endpoint sets a release target the moment it admits a request: admission time plus a fixed budget (4 s in the EZKL runs).

| Request | Admitted | Proof verified | Earliest release |
|---|---|---|---|
| A | `t` | Soon after | `t + 4 s` |
| B | `t'` | Much later, still before `t' + 4 s` | `t' + 4 s` |
| C | `t''` | Not finished by `t'' + 4 s` | `t'' + 4 s`, as `unavailable` |

The server's response cannot move that target directly, because the target is set before the response exists. Earlier server activity can still delay when the event loop gets around to admitting a new request, which shifts the target indirectly. The endpoint never sends a reply early, though its own CPU work and the network can still delay delivery, so there is no latest-send guarantee.

If verification has not finished by the deadline (minus the spin window when spin is enabled), the reply becomes `unavailable`, feeding into the [failure channel](failures.md). An `ok` reply decided before the deadline stays `ok` even if delivery runs slightly late, unless a failure cap or halt overrides it.

Just before a release target, the endpoint wakes early and watches a monotonic clock for a few milliseconds (a short busy-wait called [spin](#what-spin-means)) so OS sleep wake-up jitter does not shift the reply. The target itself is stored as an absolute timestamp on a monotonic clock, unaffected by wall-clock adjustments.

![Admission fixes the release target; a checked answer or unavailable leaves no earlier than that target](../diagrams/fixed-release.svg)

The cost is latency: every reply waits the full deadline even when it was ready much sooner. The budget has to cover honest proving, network transfer, and verification, or honest requests time out.

## With FlashProve: an idle checker and a busy one

Our latest timing runs used FlashProve's proofs on the Pi's stock OS card ([Measurements](../results.md#flashprove-on-the-pi-19-21-nov)). Earlier runs with the EZKL toy model are covered [further down](#earlier-tests-with-the-toy-model).

When no other proof check was running at the release target, our timing encoder was not detected under fixed release, even though exploratory sensitivity checks showed the decoder would catch sub-millisecond shifts on that run's noise ([Measurements](../results.md#timing-through-fixed-release-21-nov-protocol-9)):

![Reply times by bit: release on arrival shows the server's wait, fixed release doesn't](../figures/timing-p9.svg)

Next we tested what happens when the server times a valid proof check so that it overlaps another reply's release target. That delayed the release on the endpoint's own clock, and the outside client decoded the signal ([Measurements](../results.md#load-near-a-release-21-nov-protocol-11)):

![Release lateness by bit on the endpoint's clock: later when a check is running at the release](../figures/load-p11.svg)

Fixed release prevents replies from leaving early, yet a reply can still leave slightly late when the endpoint is busy, and the server controls when the endpoint is busy. Two caveats apply:

- The laptop running both server and client was not idle during these runs ([disclosure](../results.md#the-laptop-wasnt-idle-during-protocols-9-11-disclosed-after-the-runs)). A follow-up test is registered to repeat the load run with an idle laptop and the release loop pinned to its own CPU core.
- A second, exploratory path showed up in the logs: because the endpoint stamps admission when its event loop reads a request, a busy loop admits late and shifts the release target with it.

**The server also controls how long each check runs.** A broken proof fails sooner the earlier it is corrupted, suggesting the verifier stops at the first failing check. On the Pi a rejected small proof took anywhere from about half an accepted check to nearly all of it, and FlashProve's genuine full-size proof showed the same pattern across a wider range in a Linux VM ([Measurements](../results.md#flashprove-at-full-size-check-times-in-a-vm-24-nov)). That gives a compromised server control over both *when* the checker is busy and (at the cost of a counted failure) *for how long*. Our load leak only needed the first lever, using completely valid proofs.

## The cause of a failure in its release time

Fixed release aims to send every reply through the exact same release path. Earlier code kept that promise only for replies decided before the busy-wait spin began. A reply whose check timed out was decided after its target and sent without the spin, so it left noticeably later than a rejected proof even though both returned `unavailable` ([Measurements](../results.md#failure-cause-in-the-release-time-found-23-nov-in-earlier-logs)).

A server choosing between a bad proof and a timeout could therefore encode extra information in each failure (exploratory, no decoder run). We fixed the code path in software so every reply is finalized before the spin starts, tested on the laptop with a silent server (not yet flashed to the Pi). A check that runs right up to the deadline still keeps the checker busy just before release, so a smaller load-driven difference may remain.

## Earlier tests with the toy model

Earlier runs used EZKL's toy model, where checks use only a small slice of the 4 s budget. Those runs motivated adding the busy-wait spin before release.

### The leftover trace

Under EZKL without spin, fixed release broke a naive decoder, yet a trained decoder still recovered a small trace across more replies ([Measurements](../results.md#what-fixed-release-leaves)). Even with fixed targets, observed arrival times shifted slightly. Our leading hypothesis is processor sleep state: for a `1`, the server replied later so the CPU had idled less before release, whereas for a `0` the CPU idled longer and may have woken more slowly from a deeper rest state. CPU clock-speed scaling under load is another candidate. Neither cause was isolated.

### What "spin" means

A program can wait for a deadline in two ways:

- **Sleep:** ask the OS to wake it at the target time, which can wake slightly late.
- **Spin:** stay awake and poll the clock in a tight loop until the target time, avoiding sleep wake-up jitter at the cost of CPU usage (and still subject to OS interrupts).

Our endpoint wakes 5 ms before release and spins for at most 5 ms. A late wake-up shortens or skips the spin, and the event loop allows at most one spin per tick, so it is not a hard guarantee under heavy load. Across our EZKL runs with spin, two stock-OS runs were inconclusive and one stripped-image run detected nothing, though they were taken on different days ([Measurements](../results.md#did-the-stripped-image-remove-the-timing-trace)).

### Load and several users

We also tested overlapping EZKL checks and three concurrent clients on the hardened image ([Measurements](../results.md#load-and-several-clients-on-the-hardened-image-2-nov-protocols-4-and-5)). The EZKL overlap run did not detect a leak, though its schedule was later shown to be blind to shifts of the size FlashProve produced. Two three-client runs were inconclusive, fitting either a tiny multi-client trace or chance ([Measurements](../results.md#three-clients-with-six-times-the-answers-4-nov-protocol-6)). Stacked checks and traffic floods remain untested.

## Why not a random delay?

A common idea is adding a random wait to drown out the server's timing signal. We modelled this in `observer/sleep_vs_fixed.py` (a simulation, not a Pi run). If the server delays `1`-bits by `d` and the endpoint adds an independent uniform random wait in `[0, R]` with `0 < d < R`, replies inside the overlap reveal nothing while replies outside it reveal the bit directly, leaving `d/R` bits per reply (reaching 1 bit when the windows no longer overlap). Every random-wait setup in the simulation still showed a signal, whereas ideal fixed release did not ([Measurements](../results.md#random-sleeps-instead-of-a-fixed-release-time-a-model-2-nov)).

## Why measurements cannot prove timing is safe

"Not detected" does not prove zero leakage. Using our measured data and a Gaussian noise model, we estimated how large a shift could hide undetected and converted it into an information estimate ([Measurements](../results.md#what-the-timing-data-can-rule-out-3-nov-analysis-of-earlier-runs)). That estimate shrinks only slowly as sample size grows, and it is a model-based check rather than a ceiling on arbitrary encodings or noise distributions.

## Two routes to a real bound

1. **Remove the server's influence by design.** A dedicated core or separate scheduling hardware might isolate release timing from proof verification. A first EZKL run with the release loop on its own core saw no trace in either condition, so there was nothing to remove ([Measurements](../results.md#giving-the-release-loop-its-own-cpu-3-nov-protocol-7)).
2. **Account for what remains.** Petrie, Muhlhauser, and Drotos (*Verifying AI Compute by Bounding Unexplained Information Exfiltration*, 2026) propose committing to predicted reply-time distributions and fixed time windows. Their FLI interlock prototype slices time into millisecond buckets and releases buffered packets from FPGA logic with no general-purpose processor in the data path ([technical report](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/report/interlock-technical-report.md#33-timing-buckets), [security architecture](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/docs/security-architecture.md#3-timing-isolation-and-metadata-removal)). On our Pi, one general-purpose CPU runs both verification and release, and fixed release gives a fixed earliest send time with no latest bound, leaving the gap where our load leak lives.

Both approaches complement each other, though neither gives a complete timing bound on this Pi today.
