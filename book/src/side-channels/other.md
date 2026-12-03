# Size, packets, queue and logs

## Message size and format

**The attack.** Flexible formats like JSON allow multiple ways to encode the same value (`1` vs `1.0`, whitespace, key order), letting a server hide bits in formatting or message length.

**The defence.** Each message type uses a fixed binary layout for the pinned model. Server responses carry a bounded proof, and verification accepts only the pinned proof length so trailing bytes are rejected. Every reply sent to a client has the exact same byte length whether it is an output or an error. Parsed frames must re-encode to identical bytes, and raw proof bytes never reach the client.

**Fuzzing** checks these parsers by throwing large numbers of random and mutated messages at each reader, requiring every input to either fail parsing or re-encode byte-for-byte. Fuzzing tests parser determinism rather than timing ([Hardening and attack surface](../hardening.md)).

## Packets on the network

Network packets carry headers (lengths, sequence numbers, TCP flags) that a sender could manipulate. Our endpoint never forwards server packets. It keeps two separate TCP connections (one to the client, one out to the server), verifies the proof, keeps only the output values, and writes a fresh fixed-size reply on the client connection so the endpoint's own OS generates new packets.

That removes direct header forwarding without closing every possible indirect network effect. The FLI interlock prototype applies a similar rule at the Ethernet frame layer, rebuilding every frame and accounting for residual frame-length bits ([frame sanitization rules](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/docs/ethernet-frame-sanitization.md), [security architecture](https://github.com/JamesPetrie/interlock/blob/a0481f8822afc4839d1603593c802da8b632823d/docs/security-architecture.md#3-timing-isolation-and-metadata-removal)). Our fixed-size replies leave no reply-length choice. Packet captures in two hardened-image EZKL runs showed uniform reply size, TTL, and TCP window across captured packets, though FlashProve runs skipped captures and packet-level timing was not analysed.

## Identifiers, nonces and other protocols

Our prototype proofs do not include a per-request nonce, so reusing a valid proof for an identical encoded input is allowed as long as it binds to the same output. Clients supply their own request ID, the endpoint assigns a separate sequence number for the server, and the endpoint restores the client ID on reply without copying any server-chosen identifier.

Terminating connections and serialising fresh replies works beyond TCP, though other transport protocols would need their own framing, metadata, and timing analysis.

## The queue

The endpoint holds only a bounded number of concurrent requests. When the queue is full, new requests immediately receive `unavailable` (logged internally as `busy`). Under fixed release with halt disabled, our state-machine tests (`endpoint/core/tests/busy_channel.rs`) show that timely and slow server responses occupy queue slots until the same release targets, so queue admission depends on client arrival times and capacity rather than server timing.

Under arrival-order release, fast responses free slots earlier, so queue availability depends on server speed. After a halt ([Failures](failures.md)), refusals follow the server's failure. Event-loop delays under heavy load are only partly tested. Clients cannot tell a full queue from honest overload ([Attack catalogue](../attacks.md#delivery-whether-when-and-how-often-an-answer-arrives)).

## The endpoint's logs

The endpoint logs fixed status and reason words, never arbitrary server text or proof hashes (hashing a randomised proof would give the server a free value to vary). Records include sequence numbers, elapsed times, input hashes, and halt failure counts. The Rust endpoint's optional per-reply `trace` mode (added for our FlashProve timing runs) also logs admission time, server arrival time, check start/end, release target, send time, and client request ID on the endpoint's clock. That trace exposes the raw server timing that fixed release hides from clients, and input hashes can link requests, so log access control remains an open operational question.

Log event counts and timestamps still follow server behaviour. Excessive stale, duplicate, or unsolicited responses trigger a server disconnect to limit log flooding, though new client requests and reconnects can still generate log entries.

## Verification time

A server can send proofs that take long to check or try to crash the verifier. Each verification runs in a separate confined subprocess with resource limits and a deadline. Under fixed release, a slow check can still affect release timing, and a missed deadline becomes a failure.

## Physical channels

Power, electromagnetic, acoustic, and thermal channels sit outside this project's scope. The endpoint is assumed to run inside a datacenter's physical security perimeter. Secure boot and a hardware TPM rollback counter remain future work and would not by themselves close physical side channels.
