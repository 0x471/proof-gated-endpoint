# Common questions

## What is fuzzing for? Does it find side channels?

Our fuzz tests feed large numbers of random and corrupted messages into the endpoint's binary parsers, requiring every input to either fail parsing or re-encode byte-for-byte. That catches parser bugs and non-canonical encodings that could hide data, though it does not prove a format is bug-free. Fuzzing does not measure timing, ordering, or failure channels, which we test separately with planted-bit runs ([Size, packets, queue and logs](other.md#message-size-and-format), [How we test a channel](testing.md)).

## What does "stopped" mean in the attack catalogue?

It means the cited test or Pi run rejected that attack or prevented its planted message from decoding under the stated conditions. It does not mean every possible variant is impossible. Read each row's exact evidence and caveats in the [Attack catalogue](../attacks.md).

## Why not make every reply take exactly 4 s, verification included?

4 s is a minimum release target, not a hard upper bound. When the endpoint admits a request, it sets an absolute deadline on a monotonic clock. It never sends a reply early, though CPU work or network jitter can still delay delivery slightly ([Timing](timing.md#the-defence-fixed-release)).

## The target is t + 4 s. Can't the colluding client see that?

Mostly. The target is set when the endpoint admits the request rather than when the server answers, so the server's response cannot move its own target directly. Earlier server activity can still delay when the event loop admits a new request, and actual delivery can still jitter slightly, which is what our [timing tests](timing.md#the-leftover-trace) measure.

## What if an honest answer takes longer than 4 s?

If verification has not finished by the deadline, the client receives `unavailable` no earlier than `t + 4 s`. The deadline has to cover honest proving, network transfer, and verification, so slower provers require longer deadlines (and higher latency for everyone). Deliberate timeouts fall under the [failure channel](failures.md).

## Why not add a random delay instead?

Random waits blur a timing signal without eliminating it. Replies landing near the edges of the random window still reveal the bit ([Timing](timing.md#why-not-a-random-delay)).

## Where did the small timing difference without spin come from?

In our early EZKL fixed-release runs without spin, a trained decoder still recovered a small timing shift ([Measurements](../results.md#what-fixed-release-leaves)). Our leading hypothesis is CPU sleep state: a processor that just finished verifying a delayed proof behaves differently from one waking from a longer idle period, though that has not been proven. Spin keeps the endpoint awake and polling the clock just before release. With spin enabled, no average shift was detected, though two stock-OS decoder runs were inconclusive while one stripped-image run detected nothing ([Timing](timing.md#the-leftover-trace)).

## How do 4 failures carry 16 bits? And how does that scale?

In each block of 16 responses, the server fails exactly one. The 16 possible positions carry 4 bits, so four blocks carry 16 bits. In general, `B` positions carry `log2(B)` bits, with larger blocks needing fewer failures at the cost of more requests per bit ([Failures](failures.md#how-it-scales)).

## The server controls its packets. Can't it hide bits in TCP headers or packet sizes?

Not directly. The endpoint terminates the server's TCP connection, keeps only the verified output values, and writes a fresh fixed-size reply on a separate client connection so the endpoint's own OS generates the outgoing packets. Indirect packet timing effects have not been analysed yet ([Packets](other.md#packets-on-the-network)).

## What about nonces and protocols other than TCP?

Our proofs do not include a nonce, so reusing a valid proof for an identical encoded input is allowed. Client request IDs and internal sequence numbers are not server-chosen payloads, and raw proof bytes are discarded. Terminating connections and serialising fresh replies extends to other transports beyond TCP, though each protocol needs its own metadata and timing analysis ([Identifiers, nonces and other protocols](other.md#identifiers-nonces-and-other-protocols)).

## Is this tied to EZKL or to TCP?

The design ideas (fixed release, admission ordering, failure caps) apply broadly, while the implementation and measurements are specific to EZKL, FlashProve's exact-match check, and TCP. Another proof system needs its own request-binding rules, length checks, and deadline budget ([Request binding specification](../binding-spec.md)), and timing always has to be re-measured on the target hardware and OS.

## Real language models are not deterministic. Does any of this still apply?

Yes, once content choice is addressed. Sampling picks among candidate tokens, and if a proof admits multiple outputs that the server can choose between, output text itself becomes a channel. Closing or bounding that choice requires pinned randomness, fixed arithmetic, and fixed decoding settings, which our deterministic test models do not measure ([Choosing among valid answers](answer-choice.md)).

## Your FlashProve runs used a small model with made-up weights. Do the results hold for a real model?

The proofs and verifiers were real, while the models, weights, and traffic were synthetic. Endpoint-logic findings (order turning into timeouts, reject time varying with fault location, timeout vs. reject release timing, and failure-cap behaviour) carry over to similar proof-checking endpoint architectures, while exact millisecond and bit-rate sizes belong to this Pi 4 setup ([What the evidence covers](../evidence-scope.md)).

## Could the server put the model's weights in place of a reply?

No. The server sends plaintext output token IDs to the endpoint, and the endpoint builds the verification statement itself from the admitted request and those IDs. Under exact match, a valid proof guarantees each output token is the committed model's top choice, leaving no free bytes to fill. Every reply is verified, only verified token IDs leave, and the proof itself never leaves the device. The hash involved is the pre-published commitment to the weights, not a hash of the outputs. What remains is token choice under looser policies or sampling ([Choosing among valid answers](answer-choice.md)) plus the side channels covered here.

## What do timing and ordering attacks look like in practice?

For timing, the server generates a valid proof and simply waits before sending for a `1`-bit (no extra wait for a `0`-bit). For ordering, it holds a batch of valid responses and sends them in a chosen permutation ([Timing](timing.md#how-the-attack-works), [Order](order.md#how-the-attack-works)).

## How long would it take to leak a key?

There is no single measured time-to-key for this device. Our failure-channel bound gives a minimum number of replies per boot, which depends on traffic rate and does not prove an attacker can hit the bound, while timing and other excluded channels have no complete bound ([From channels to a budget](budget.md#turning-limits-into-time)).

## What about power, radio or sound?

Physical channels sit out of scope, since the endpoint is assumed to run inside a datacenter's physical security perimeter ([Size, packets, queue and logs](other.md#physical-channels)).

## Can measurements prove there is no timing channel?

No. Any finite experiment can miss a weaker signal or an untested encoding. Estimating what a run can rule out requires a statistical model ([Timing](timing.md#why-measurements-cannot-prove-timing-is-safe)).
