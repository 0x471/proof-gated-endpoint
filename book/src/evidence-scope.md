# What the evidence covers

> **In short**
> - The proofs are real: every check ran a real verifier on a genuine proof. What's synthetic is the models, their size and the traffic.
> - Findings about the endpoint's own logic (order turned into failures, the failure cause in the release time, the cap) don't depend on that, and should hold for a real model. The start-up rule is a design, not yet a finding.
> - Sizes (how many milliseconds, how many bits an hour) belong to this device, these small models and this setup. Measure them again before relying on them.

## What was real and what wasn't

| Part | What we used | Real or synthetic |
|---|---|---|
| EZKL proofs | A fresh proof for every question, made by EZKL on the laptop | Real proofs of a toy model with a few numbers in and out |
| FlashProve proofs | One genuine proof from FlashProve's examples, for its small model with made-up weights, sent again for every question | A real proof; the model is synthetic, and there's one prompt |
| The verifiers | EZKL's and FlashProve's pinned `cp_verify`, run on every request | Real |
| The device | A Raspberry Pi 4 with 2 GB | Real, and small |
| The network | One cable to a laptop that played both the AI server and the outside client | Real, but simplified |
| The traffic | Planted codes with known bits, honest controls with the same labels, one client in most runs | Synthetic by design: that's how a channel is measured |

## Which findings carry over to a real model

| Finding | What it rests on | For a real model |
|---|---|---|
| Content is locked; the update rules hold | The endpoint builds the statement itself; the proof system is sound | Yes, for exact-match decoding. A model that samples gives the server a choice of answer, which we didn't measure ([Choosing among valid answers](side-channels/answer-choice.md)) |
| Order turns into failures | One checker; a check's time against the deadline | Yes: it depends only on check time against the deadline and the queue. Full-size check times were measured for the verifier alone, in a VM |
| The start-up rule (pending questions × check limit + arrival time within the deadline) | Arithmetic on the queue; a design, not implemented (the endpoint has no per-check limit) and not tested against a hostile server | Would apply with the real check limit, once enforced |
| The failure cause showed in the release time (K58) | The endpoint's release code | The code path, yes; it doesn't depend on the proof. Fixed in software, tested on the laptop only |
| A check's length depends on what's wrong with the proof | Where the verifier first finds the fault | Yes, and more widely: on FlashProve's genuine full-size proof (in a VM, since the Pi can't hold it), a rejection took anything from a small fraction of an accepted check to about as long as one, depending on where the proof was broken ([Measurements](results.md#flashprove-at-full-size-check-times-in-a-vm-24-nov)) |
| Load near a release reached the client | The answer schedule, on one boot; the cause isn't isolated (the checker and the release sharing the processor is the leading explanation, tested by protocol 12) | Untested. The size certainly not: a full-size check needs more memory than this Pi has, and would load it differently |
| Timing through fixed release | This device's release loop and noise | Device-specific; measure again on any other device |
| The failure cap and halt | The cap's rule and counting | Yes; independent of the proof and the device |

## What we couldn't test

- **A real model on the device.** A full-size FlashProve check needs more memory than a two-gigabyte Pi 4, and far more than the endpoint's per-check memory limit allows. The endpoint needs a bigger board or separate verifier hardware, and a higher limit. No full-size check ran through the endpoint.
- **Fresh proofs for many prompts.** Making FlashProve proofs needs a datacenter GPU. Every FlashProve request here carried the same stored proof, so the endpoint never checked a second genuine prompt.
- **A model that samples.** FlashProve proves greedy decoding under exact match. Its other policy, and any sampling model, leaves the server a choice of answer.
- **Realistic load.** One client at a time in most runs, three in a few (protocols 5 and 6 and short smoke runs); no flooding, no real users.
- **The hardened image with FlashProve.** FlashProve ran on the stock card, with only the checker confined.

These limits narrow what the numbers say, not what the mechanisms show. A real deployment should run the same tests on its own hardware, with its own model and traffic.
