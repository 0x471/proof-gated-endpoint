# Timing

> **In short**
> - The server can answer fast or slow on purpose; reply times then carry bits. Fixed release gives every reply a public target and stops early replies.
> - With no check timed to hit a release, no registered test showed a leak, though four were inconclusive. In an exploratory check, the FlashProve test would have caught an added client-side shift of a fifth of a millisecond in nearly every draw ([sensitivity](#with-flashprove-an-idle-checker-and-a-busy-one)).
> - The server still shapes the load: a check running near a release delayed it enough for a client to read, and how long a check runs follows where the server breaks its proof.
> - A failure's cause used to show in its release time. The code path is fixed in software, tested only on the laptop with a silent server. Measurements can't prove a timing channel is gone.

## How the attack works

A hacked server controls when it sends each answer. It proves the answer correctly, then simply waits before sending it when it wants to signal a 1:

| Question | Secret bit | Server | The accomplice sees |
|---|---|---|---|
| 1 | 1 | waits a second, then answers | a slow reply: 1 |
| 2 | 0 | answers at once | a fast reply: 0 |
| 3 | 1 | waits a second | slow: 1 |

The endpoint cannot tell deliberate delay from honest slowness. An attacker can also try smaller delays, hidden in normal variation, and use statistics to recover them.

## The defence: fixed release

Under **fixed release**, the endpoint sets a target when it admits a question, meaning it accepts it for processing. The target is admission time plus a fixed budget. Our budget is 4 s.

| Question | Admitted | Answer checked | Earliest release |
|---|---|---|---|
| A | t | soon after | t + 4 s |
| B | t' | much later, but before t' + 4 s | t' + 4 s |
| C | t'' | not by t'' + 4 s | t'' + 4 s, as `unavailable` |

The server's answer can't move that target: it is set before the answer exists. The server's earlier answers can still delay when the endpoint gets round to admitting a question, and the target moves with it (protocol 11's exploratory admission path). The endpoint never releases an admitted reply early, but its own processing and the network can delay delivery. There is no latest-send promise.

If checking has not finished by the deadline (with spin, the deadline minus the spin, so that every reply leaves the same way), the reply becomes `unavailable`: the [failure channel](failures.md). An `ok` decided before the deadline stays `ok` if fixed release runs late, unless a halt or cap overrides it.

Just before a release the endpoint stops sleeping and watches the clock for a few milliseconds, a short busy-wait called [spin](#what-spin-means), so that waking late from sleep doesn't move the reply.

The endpoint does not compute "4 s minus the verification time". At admission it records an absolute target on a monotonic clock, which is unaffected by changes to wall-clock time.

![Admission fixes the release target; a checked answer or unavailable leaves no earlier than that target](../diagrams/fixed-release.svg)

The cost: every admitted reply waits the full budget, even when the answer was ready much sooner. The budget must allow honest proving, transport and checking, or honest answers fail. A slower prover needs a longer budget.

## With FlashProve: an idle checker and a busy one

The latest timing tests, protocols 9 and 11, used FlashProve's large proofs on the Pi's stock card ([setup](../results.md#flashprove-on-the-pi-19-21-nov)). The earlier tests with the toy model are [further down](#earlier-tests-with-the-toy-model).

With no check running at the release, the timing code wasn't detected at 512 replies (protocol 9):

{{#include ../results.md:protocol-9}}

![Reply times by bit: release on arrival shows the server's wait, fixed release doesn't](../figures/timing-p9.svg)

"Not detected" means something only if the test could have seen a trace. On the same run's honest replies, with a known shift added to a random half, the registered decoder caught:

{{#include ../results.md:protocol-9-sensitivity}}

The load test asks what a check running at another reply's release does. The server times each valid answer so that its check either spans the previous request's release or starts just after it. That moved the release on the endpoint's clock, and a client decoded it (protocol 11):

{{#include ../results.md:protocol-11}}

![Release lateness by bit on the endpoint's clock: later when a check is running at the release](../figures/load-p11.svg)

Fixed release stops replies leaving early, but a reply can leave a little late when the endpoint is busy, and the server decides when it's busy. The delay is small; a patient receiver still reads it. Two caveats:

- The laptop, which runs the server and the observer, wasn't idle during these runs ([disclosure](../results.md#the-laptop-wasnt-idle-during-protocols-9-11-disclosed-after-the-runs)). Protocol 12, registered in `docs/EXPERIMENT_PROTOCOL_7.md` before any data, repeats the load test with an idle laptop, and with the release step on its own CPU.
- A second path was found after the runs and is only exploratory: the endpoint stamps admission when its event loop reaches a request, so a busy loop admits late and the release target moves with it ([Measurements](../results.md#load-near-a-release-21-nov-protocol-11)).

**The server also chooses how long each check runs.** A broken proof finishes sooner the earlier it is broken; the times suggest the verifier stops at the first check that fails (not read in its source). On the Pi a rejected small proof took from about half of an accepted check to nearly all of it ([Measurements](../results.md#what-the-start-up-rule-allows-on-the-pi-a-model-24-nov)). FlashProve's genuine full-size proof shows the same pattern over a wider range (measured in a VM, since the Pi can't hold it):

{{#include ../results.md:fullsize-check-times}}

So the server picks when the checker is busy and, at the cost of a counted failure, for how long. The load result used only the first lever: every answer in it was valid.

## The cause of a failure in its release time

Fixed release promises that every reply leaves at its target. The code kept that promise only for replies decided before the busy-wait began. A reply whose check ran out of time was decided after its target and sent without the busy-wait, so it left later than a rejected one, although both read `unavailable`. The endpoint's own trace shows it in runs already made:

{{#include ../results.md:failure-cause-timing}}

A server that chooses between sending a bad proof and letting a check run out of time could therefore add a second symbol to each failure (exploratory: no decoder was run). Since 23 Nov every answer must be decided before the busy-wait starts, so both kinds of failure take the same code path (K58). The fix was tested on the laptop with a silent server, where no check runs at the deadline; the Pi experiments used the earlier binary. A check that runs out of time still keeps the checker busy until just before the release, which protocol 11 shows can delay it, so a smaller difference may remain.

## Earlier tests with the toy model

These ran in October and early November with EZKL's toy model, whose checks take a small part of the release budget. They shaped the defence above: the leftover trace is why the endpoint spins before each release, though these runs don't show that spin removed it.

### The leftover trace

Fixed release stopped the simple decoder for our one-second code, but with more answers a trained decoder still read it:

{{#include ../results.md:no-spin-trace}}

The reply targets were fixed, but observed times differed. Our leading explanation concerns how the processor acts on those targets. It is not proven:

- For a 1, the server answered a second later, so the endpoint finished checking that proof later. When the release time came, the processor had idled for a second less.
- For a 0, the server answered early, so the processor had idled longer. It may have entered a deeper rest and taken longer to wake.

A second possibility is that processor speed changed with load. Neither mechanism was isolated by these runs, so neither is an established cause.

### What "spin" means

A program can wait for a moment in two ways:

- **Sleep:** ask the operating system to wake it at the target time. Waking can be late.
- **Spin:** stay awake and check the clock in a loop until the target time. This avoids a sleep wake-up, but consumes processor time and can still be interrupted.

Our endpoint aims to wake 5 ms before release, then spins for at most 5 ms. A late wake-up shortens or skips that spin. The loop allows at most one spin per callback, so this is not a promise to spin before every reply under load.

Spin might reduce dependence on the processor's earlier state. The runs below do not establish that it caused the difference: they were taken on different days.

{{#include ../results.md:spin-verdict}}

### Load and several users

A server could also try to delay releases indirectly: time its answers so that a proof check runs exactly when another reply is due, or exploit several users at once. Two registered tests looked at this on the hardened image:

{{#include ../results.md:load-and-clients}}

Each was one run with one control. Stacked proof checks, floods and competing work on the same core were not tested. Packet captures were not taken. Protocol 4's schedule also put each new request on another reply's release, which made it blind to shifts the size protocol 11 later found ([why](../results.md#load-and-several-clients-on-the-hardened-image-2-nov-protocols-4-and-5)).

A longer three-user test with six times the answers (protocol 6) was also inconclusive:

{{#include ../results.md:clients-p6}}

Two inconclusive results fit a very small trace with several users, or chance; a larger test or a better design is needed to tell. The run's disturbances are on [Measurements](../results.md#three-clients-with-six-times-the-answers-4-nov-protocol-6).

## Why not a random delay?

A natural idea is to add a random wait, say between one and three seconds, to drown the server's delay in noise. We modelled this (`observer/sleep_vs_fixed.py`; a model, not a device run).

Suppose the server uses equally likely bits and delays only the 1-bits by d. The endpoint adds an independent, uniform random wait between 0 and R, with no other noise. When d is between 0 and R, replies in the overlapping windows reveal nothing; replies outside the overlap reveal the bit. The average information is d/R bits per answer, reaching one bit when the windows no longer overlap.

That exact result belongs to this model. Extra independent noise can reduce the information, and other delay distributions need their own analysis. Random waiting does not by itself remove the server's timing choice.

Every random-wait configuration in the table still showed a signal; ideal fixed release, by construction of the model, did not. A smaller follow-up simulation did not detect some of the random-wait signals. Both setups are in [Measurements](../results.md#random-sleeps-instead-of-a-fixed-release-time-a-model-2-nov).

{{#include ../results.md:random-sleeps}}

Ideal fixed release removes this delay choice when the answer is ready before the target. The device's clock scheduling is less simple, as [the leftover trace](#the-leftover-trace) shows.

## Why measurements cannot prove timing is safe

"Not detected" is not "small". We estimated how large this encoder's shift in average reply time could be, using the measured data. We then converted that estimate to information under a Gaussian noise model, which assumes bell-shaped random variation:

{{#include ../results.md:timing-limits}}

This is a model-based confidence estimate, not a ceiling on every timing attack. Near zero shift, with similar noise, its estimated information limit falls roughly inversely with sample size. Other encodings or noise distributions can behave differently. Details are in [Measurements](../results.md#what-the-timing-data-can-rule-out-3-nov-analysis-of-earlier-runs).

## Two routes to a real bound

1. Remove the server's influence by design. A separate core or small scheduling chip might isolate the release stage from proof checking. Neither is established here as independent of server activity. A first test ran the release loop on its own core, but without spin this image showed no trace in either condition, so there was nothing to remove:

{{#include ../results.md:own-cpu}}

2. Charge for what is left. Petrie, Muhlhauser and Drotos propose committing to a predicted distribution of reply times and accounting for unexpected timing. Their paper, *Verifying AI Compute by Bounding Unexplained Information Exfiltration* (2026), also proposes fixed time windows. It describes an architecture, not a measured solution for this endpoint. Their public prototype, the FLI interlock, makes the windows concrete: time is cut into one-millisecond buckets, a packet is accepted only in the bucket its header names, and each bucket's packets leave together from a buffer in FPGA logic with no processor in the data path ([technical report](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/report/interlock-technical-report.md#33-timing-buckets), [security architecture](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/docs/security-architecture.md#3-timing-isolation-and-metadata-removal)). From outside, only the bucket is visible, and that is charged. Here a general-purpose processor does both the checking and the release, a likely reason a running check could delay a release (protocol 11 doesn't isolate the cause). Their own notes, at that commit, list the timing release as built but not yet verified on the chip. Their paper prefers an FPGA to a general-purpose processor for this role: it is closer to the production design and makes the absence of unintended information paths easier to reason about (Appendix B). It also says that, beyond deterministic computation, getting unexplained information close to zero would need fixed response sizes and replies within a fixed time window (§6). This endpoint has fixed-size replies and a fixed earliest release time, but no latest one; protocol 11's leak lives in that gap.

These routes could complement each other, but neither supplies a complete timing bound for this device today.
