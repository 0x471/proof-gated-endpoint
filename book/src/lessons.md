# What a lab should take from this

> **In short**
> - Nine rules for anyone building a gate that checks proofs before releasing AI output.
> - Each says whether this project tested it or only proposes it.

1. **Build the statement yourself.** Check the proof against the question you admitted, never against a statement the server wrote. *Tested:* changed answers and proofs for other questions were refused ([What a hacked server can still leak](leakage.md), [the brief's two questions](brief.md)).
2. **Fix sizes and times.** Write fresh fixed-size replies, and send each at admission plus a fixed deadline, not when it's ready. *Tested:* the simple timing code wasn't detected through fixed release ([Timing](side-channels/timing.md)).
3. **Decide every reply before the release step starts.** Otherwise a failure decided late leaves later than one decided early, and the failure's cause shows in its timing (K58). *Fixed in software, tested on the laptop only* ([Timing](side-channels/timing.md#the-cause-of-a-failure-in-its-release-time)).
4. **Size the deadline to the queue, and enforce a time limit per check.** Pending questions times the check limit, plus the time allowed for an answer to arrive, must fit inside the deadline. *A design:* the endpoint doesn't enforce a per-check limit yet ([Order](side-channels/order.md#the-start-up-rule)).
5. **Count failures over the device's life, not only per hour.** A limit per hour bounds a rate, not what a patient attacker can take. *A design* ([From channels to a budget](side-channels/budget.md)).
6. **Expect a check's own running time to depend on the proof.** A broken proof is refused sooner the earlier it is broken, so the server chooses how long the checker is busy. Keep checking away from the release step (its own core, or separate hardware) and measure what's left. *Measured:* the lever and the load leak; *untested:* the separation ([Timing](side-channels/timing.md#with-flashprove-an-idle-checker-and-a-busy-one)).
7. **Keep proofs inside the boundary.** A valid proof's random masks are the prover's choice (FlashProve's verifier does not check for masks, `docs/protocol.md` section 7), so a forwarded proof could carry hidden data. A gate that releases only the checked answer never forwards it. *By design* ([Service specification](service-spec.md)).
8. **Know what your logs record.** This endpoint's own timing trace records the server's answer timing, which fixed release hides from clients. *By design;* who reads the log matters ([Size, packets, queue and logs](side-channels/other.md)).
9. **Measure your own residue.** Use planted codes with known bits, honest controls and decoders registered in advance, and say what a test could have seen. One run isn't a result, and "not detected" isn't "absent" ([How we test a channel](side-channels/testing.md)).
