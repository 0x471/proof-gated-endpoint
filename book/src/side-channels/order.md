# Order

## How the attack works

A colluding client sends three requests at the same moment: A, B, and C. The server can answer them in six possible orders, and both sides agree on a table using four of them:

| Order the replies arrive | Bits |
|---|---|
| A, B, C | 00 |
| A, C, B | 01 |
| B, A, C | 10 |
| B, C, A | 11 |

To send `10`, the server holds all three responses and sends B first, then A, then C. Every response carries a valid proof. Only the order is chosen.

With `k` concurrent requests there are `k!` possible orderings, giving `floor(log2(k!))` bits per batch (2 bits for 3 requests, 4 bits for 4).

## The defence: arrival order

Under arrival-order or fixed release, the endpoint does not forward a response as soon as its proof verifies. Instead it numbers admitted requests and holds verified responses until they are the oldest one still waiting. If the oldest request has no response yet, nothing behind it leaves.

So if the server replies B, then A, then C, the endpoint still sends A, then B, then C. The same rule applies to failures: an `unavailable` reply for a rejected proof also waits its turn, otherwise its position would reveal the server's ordering choice.

Other designs remove the server's ordering choice differently. Petrie, Muhlhauser, and Drotos (2026) shuffle replies randomly within each time bucket (§5.2 and Appendix A), and their prototype enforces strictly increasing packet IDs so order is fixed by content ([security architecture](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/docs/security-architecture.md#10-threat-table)). Random order, ID order, and admission order all take the choice away from the server.

Requests rejected before admission do not wait. That includes `bad_request` for malformed inputs, `unavailable` when the queue is full, and immediate `unavailable` replies after a halt ([Failures](failures.md#capping-versus-stopping)).

## What we found

Without admission-order release, the server's ordering encoder got every planted bit through. Under arrival-order release and fixed-time release, the decoded bits stayed constant regardless of what the server tried to send ([Measurements](../results.md)). A short run across separate client connections showed the same result.

## What it costs, and what is left

- **Head-of-line delay.** A slow or silent response holds up every reply behind it until its deadline expires and produces `unavailable`.
- **Multiple connections** were only checked in one short run. The endpoint controls its own write order, though separate connections and client-side scheduling can still shift what an observer sees outside.
- **One shared queue** means one slow request delays every user. Ordering per user would avoid that, at the cost of letting the server choose ordering across users. That trade-off is still open.

State-machine tests exercise admission and release rules under different response orders. They verify the endpoint's own decisions, not every possible network observation.

## With slower checks: order turned into failures

Admission order controls when replies *leave*, not when incoming proofs are *checked*. The endpoint runs one checker that processes server responses as they arrive. Under EZKL's fast toy checks, every waiting response in our small test batches finished well before the 4 s deadline (though a full default queue of 32 would not fit a 4 s budget). Under FlashProve, each check takes a large fraction of the deadline ([Measurements](../results.md#does-the-endpoint-work-with-a-large-proof-verifier)), which opens a new channel.

Suppose the colluding client sends two requests together, and the deadline only fits one verification check. The server sends back two completely valid responses, placing the one it wants to succeed first. The checker verifies that first response while the second waits, misses its deadline, and turns into `unavailable`. Which request timed out encodes one bit, even though every proof is valid and replies still leave in admission order.

In our FlashProve Pi runs, that tight-deadline setup leaked every planted bit through valid proofs, while extending the deadline to fit both checks removed the failures completely (full per-arm numbers and p-values live in [Measurements](../results.md#reply-order-and-order-to-failure-21-nov-protocol-10)):

![Two real request pairs with a tight deadline: the server's answer order picks which request runs out of time; with a longer deadline both checks fit](../figures/order-to-failure.svg)

![What happened to every reply in each test arm](../figures/protocol10-arms.svg)

So the reply-order invariant held on its own, yet ordering fed directly into selective timeouts. The possible mitigations each come with a cost:

- **Size the deadline to fit every waiting check.** Giving the deadline enough room for both checks eliminated failures in our control run. The general version is the start-up rule below.
- **Limit concurrency to one pending request (`--max-pending 1`).** That removes the server's choice completely, at the cost of immediately refusing the second of any simultaneous pair with `unavailable` (logged as `busy`).
- **Use a failure cap.** A cap slows the channel down without closing it, and the client can still tell which pairs were erased.
- **Verify strictly in admission order.** A server can still withhold the oldest response so both requests time out, though that removes the free lever because the server now has to drop or delay responses that count against the failure cap.

### The start-up rule

Refuse to start unless `max_pending * C + A <= D - spin`, where `C` is a per-check time limit, `A` is the time allowed for a response to arrive, `D` is the fixed release deadline, and `spin` is the release busy-wait window. Any response that arrives on time then waits behind at most `max_pending - 1` checks of length at most `C`, regardless of what the server does with other requests. On the Pi's FlashProve timings, this rule predicts both the tight-deadline failure and the longer-deadline control (see [Measurements](../results.md#what-the-start-up-rule-allows-on-the-pi-a-model-24-nov) for the full deadline-vs-concurrency table).

This rule is a design rather than a tested defence. The endpoint does not enforce a per-check time limit yet, and we have not tested the rule against a server that withholds, delays, or corrupts responses. At full LLM scale `C` is much larger: in our Linux VM, a single full-size FlashProve check alone took longer than the Pi deadlines ([Measurements](../results.md#flashprove-at-full-size-check-times-in-a-vm-24-nov)), and full-size verification exceeds the Pi's memory limit.

### Pricing instead of blocking

A logging-based alternative prices this choice rather than blocking it. In the FLI interlock prototype, the prover's frontend announces which request each response slot belongs to and the probability that the response will be ready. Both filled and empty slots are charged based on that probability, and withheld or missing responses are charged at the worst case so withholding never lowers the cost ([technical report](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/report/interlock-technical-report.md#62-response-schedules), §6.2 and §7.3). That probability plays the same role as our deadline: scheduling conservatively lowers leakage while raising latency.
