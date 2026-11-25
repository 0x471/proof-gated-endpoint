# What we found

> **In short**
> - We built a checkpoint on a Raspberry Pi, the endpoint, that lets an AI server's answer out only when a zero-knowledge proof shows the approved model produced it for that exact question.
> - That stops a hacked server from changing what an answer says, as long as the proof system is sound and the model has one valid answer per question. It doesn't stop the server signalling through when answers leave, in what order, which ones fail, and how busy it keeps the endpoint.
> - Every defence we measured cuts those signals at a price in speed or availability, and none closes timing on its own.

## The problem

An AI lab's most valuable asset is its model's weights. A hacked inference server, or a model acting against its owners, could hide those weights in ordinary answers and send them out a little at a time.

We put a small checkpoint, the [endpoint](glossary.md), between the server and the outside world. It checks a cryptographic proof that the approved model produced each answer from the exact question it received, and releases only proven answers.

```text
user -- question --> endpoint (Pi) -- question --> AI server
user <-- reply ----- endpoint (Pi) <-- answer + proof --+
         proven answer or "unavailable"
```

## The outcome

1. **Content is locked.** The endpoint checks each proof against the question it admitted, not the server's account of it. Changed answers, proofs made for other questions or models, and malformed proofs are refused. Signed updates refuse rollback, replay, key confusion and unauthorised changes in tests ([the brief's two questions](brief.md)).
2. **Order turns into failures.** One checker takes answers as they arrive. When more answers wait than the deadline can check, the server's choice of order decides which request runs out of time, with every proof valid. With a longer deadline that fitted both checks, no request failed, so the failure code had nothing to carry (one run, read for failures only). As a general rule, sizing the deadline to the queue should close it, at the price of fewer questions in flight; that rule is a design, not yet tested against a server that withholds or delays answers.
3. **Load reaches the release.** A check running just before another reply's release delayed that reply enough for an outside client to read a hidden code. The cause isn't isolated: the checker and the release sharing the processor is the leading explanation. Protocol 12, the last experiment, tests whether pinning the release step to its own core reduces it.
4. **Small timing differences remain.** How long a check takes depends on what's wrong with the proof, so the server chooses when the checker is busy. A reply decided at its deadline used to leave later than one decided early. The code path that caused this is fixed in software and tested on the laptop with a silent server; not yet on the Pi, nor with a check still running at the deadline. With fixed release and no check timed to hit a release, no registered test showed a leak, though four were inconclusive.
5. **Failures carry bits.** A failure cap slows that channel but doesn't stop it. Stopping at the first failure gives the server an off switch.

In the table below, the first four rows come from the EZKL toy model (the first also gives FlashProve's check time); the rest come from FlashProve.

{{#include results.md:findings}}

## How far this reaches

The proofs are real: every check ran the real verifier on a genuine proof. What's synthetic is the models, which are small and have made-up weights, and the traffic. Findings about the endpoint's own logic should hold for real models; the sizes of the timing effects belong to this device and setup. [What the evidence covers](evidence-scope.md) goes through each finding.

## Read next

- **In five minutes:** this page.
- **In fifteen minutes:** add [What the evidence covers](evidence-scope.md) and [What a hacked server can still leak](leakage.md).
- **How it's built:** [How the endpoint works](tour.md) and [How hard it is to attack](hardening.md).
- **The evidence:** [Measurements](results.md), the [attack catalogue](attacks.md) and [Limitations](limitations.md).
- **To reproduce it:** [Reproduce](reproduce.md), the [repository map](repo-map.md) and the [glossary](glossary.md).

## Status

This work was supported by ERA's Frontier AI Security Residency. It is work in progress as of November 2026.

{{#include ../../README.md:status}}

Code: [proof-gated-endpoint](https://github.com/0x471/proof-gated-endpoint).
