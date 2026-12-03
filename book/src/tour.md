# How the endpoint works

The endpoint checks each proof against the request it received rather than trusting the server's account of it. It writes fresh fixed-size replies containing verified output or a fixed error, and controls when those replies leave. Network handling, request tracking, and proof verification sit in separate layers.

## The pieces

In our test setup, a laptop plays both the inference server and the outside client, while a Raspberry Pi 4 runs the endpoint. The endpoint listens only on the client-facing link and dials out to the server, with no server-facing listener.

![Laptop server and observer connected through the Pi endpoint](diagrams/architecture.svg)

The Pi runs one static Rust binary with no Python and no external EZKL CLI. The Python implementation serves as a reply-for-reply reference.

<details><summary>Code map</summary>

| Component | Device (Rust) | Reference (Python) | Job |
|---|---|---|---|
| Endpoint loop | `endpoint/endpoint` | `pge/service.py` | Admits requests, forwards them, verifies responses, decides when replies leave |
| Release rules and failure cap | `endpoint/core` | `pge/service.py`, `observer/cap_model.py` | Deterministic state machine for arrival release, fixed release, halt, and failure cap |
| Message format | `endpoint/wire` | `pge/protocol.py` | Fixed-size binary frames with strict single-form parsing |
| Binding and checker | `endpoint/verify` | `pge/binding.py`, `pge/bundle.py`, `pge/domain.py`, `pge/cli.py` | Encodes requests like EZKL, pins the model, verifies with EZKL's library, decodes verified outputs |
| Signed updates | `endpoint/update` | none | Accepts a new model and policy only when signed, newer, and bound to this device |
| Server | `prover/server.py` | | Generates EZKL proofs and can misbehave on purpose (tamper, replay, delay, encode side-channel bits) |
| Observer | `observer/client.py` | | Sends requests, records replies and arrival times, decodes planted bits |

</details>

Both links currently share one Ethernet cable, separated only by IP address. Adding a second wired port for physical separation (with no forwarding between interfaces) is future work.

## The life of one question

The endpoint receives a request, forwards it to the server, and accepts only the first response for that sequence number. It reconstructs the proof's public inputs from the request it received, and releases only verified outputs.

![A question moves through parsing, checking and release](diagrams/question.svg)

- A malformed client frame closes that connection. An out-of-domain request gets `bad_request` without ever reaching the server.
- A malformed server frame drops the server connection and fails every pending request, since the error cannot be attributed to one request.
- Deadlines are checked before verification starts and again when it finishes, so a late check cannot pass.
- Late, duplicate, and unknown server responses are counted and dropped. Every admitted request gets exactly one decision.

<details><summary>Steps and tests</summary>

| Step | Code | Evidence |
|---|---|---|
| Read and parse the request | `serve_client` and `parse_request` | `test_client_violation_closes_the_connection` |
| Encode, check, admit or refuse | `submit` | `test_bad_requests_never_reach_the_server` |
| Accept the first response only | `on_answer` | `test_duplicate_answer_gives_one_reply`, `test_late_answer_is_dropped_and_answered_once` |
| Build instances, verify, decide | `_check` | `test_proof_for_another_request_is_blocked` |
| Decide when the reply leaves | `_release` and `_pump` | [When answers leave](#when-answers-leave) |

</details>

## How a proof is tied to the question

A zero-knowledge proof only certifies that a circuit mapped some inputs to some outputs. [Binding](glossary.md) ties that claim to this specific request, the approved model, and the decoded output.

![The endpoint builds the proof inputs and checks outputs against its pinned model](diagrams/binding.svg)

1. Pin one [bundle](glossary.md) (`settings.json`, `vk.key`, and `kzg.srs`) by SHA-256 and re-check the hashes before verification so the server cannot swap models or keys.
2. Encode the request on the endpoint using EZKL's exact quantization rules, so a proof for a differently encoded request fails.
3. Read only verified output values, never a server-supplied answer or unbound fields like `pretty_*`, `timestamp`, or `hex_proof`.
4. Require exactly 3,072 bytes for the proof, since EZKL otherwise ignores trailing bytes that could smuggle data.
5. Reject out-of-domain requests before forwarding so nobody can force predictable server failures. The input-domain file is trusted configuration outside the bundle hashes.

The [binding reference](binding-spec.md) documents the main pitfalls (unpinned output scales, Python rounding mismatches, server-supplied answers, padded proofs, and impossible inputs) along with a [worked numerical example](binding-spec.md#7-test-vectors).

Binding covers the encoded input rather than raw request identity, so two raw inputs that quantize identically share the same encoding. Proofs have no nonce: duplicate delivery is rejected, while reusing a valid proof for a new identically encoded request is allowed. For our deterministic model, replay gives the server no output choice, though it does not prove fresh computation.

The EZKL toy model is `y = ReLU(xW + b)` with 4 inputs and 3 outputs. It is deliberately small and deterministic so we can focus on the endpoint rather than the prover. Our EZKL binding rules cover EZKL 23.0.5 and these test models only.

## The checker

EZKL's verifier is compiled directly into the Rust binary as a library. Each check spawns a fresh child process (`--verify-child`) so a crash, memory spike, or hang stays isolated from the main loop.

![A short-lived checker receives files and a proof through a pipe under resource and system-call limits](diagrams/checker.svg)

The child runs with an empty environment, reads model files and the proof over a pipe, re-checks their hashes, lowers its OS resource limits, and installs a Linux system-call allow-list.

<details><summary>Every checker limit</summary>

| Limit | Value | Why |
|---|---|---|
| Address space (Linux only) | 256 MiB | Stops a crafted proof from allocating memory without bound |
| CPU time | up to the deadline | Secondary stop for a busy loop alongside the wall-clock deadline |
| File size | 0 | The checker writes no files |
| Open files | 64 | Prevents file-descriptor exhaustion |
| Core dumps | off | Prevents memory dumps on disk |
| System calls (Linux) | Allow-list of calls traced during normal verification | Blocks file access, sockets, exec, new processes, and executable memory |
| Threads | Rayon set to 1 (software setting) | Lower memory footprint and steadier timing |
| Output | 64 KiB, then SIGKILL | Stops a noisy child from flooding the endpoint |
| Wall time | Time remaining until deadline | Kills the entire process group with SIGKILL |

</details>

An `ACCEPT` verdict requires exit code 0 and the exact string `accept`. `REJECT` requires exit code 1 and `reject`. Anything else (including a killed child) counts as `ERROR` and is treated as a server failure. Only `ACCEPT` releases output.

These controls isolate a compromised or crashing checker, though they cannot catch a cryptographic verifier bug that wrongly returns `ACCEPT`. [Measurements](results.md#checking-one-proof) records the memory-limit sweep and cost breakdown for both the Python reference and the Rust endpoint ([Rust timings](results.md#the-rust-endpoint-on-the-pi-29-oct)).

## The message format

Every frame starts with a 4-byte length followed by its payload. Client requests and client replies each have a single fixed size for the pinned model, while server responses carry a proof of the exact pinned length.

<details><summary>Wire layout for the test model</summary>

| Message | Direction | Payload (test model) | Contents |
|---|---|---|---|
| Question | client to endpoint | 41 bytes (45 with length) | type 1, id (8 bytes), 4 float64 inputs |
| Forwarded question | endpoint to server | 41 bytes | type 2, seq (8 bytes), the same inputs |
| Answer | server to endpoint | 105 bytes + proof | type 3, seq, 3 output field elements of 32 bytes, then the proof (up to 64 KiB on the wire, must be exactly 3,072 bytes) |
| Reply | endpoint to client | 34 bytes (38 with length), success or error alike | type 4, id, status (0 ok, 1 bad_request, 2 unavailable), 3 float64 outputs (all zero unless ok) |

</details>

The parser rejects wrong lengths, unknown types, non-finite floats, and IDs or sequence numbers at or above `2^53`. Frames must arrive within the deadline, and IDs must strictly increase per connection.

Fuzz tests run 10,500 random and mutated messages through each parser, requiring every accepted frame to re-encode byte-for-byte. Split-stream tests also check the exact wire boundary (65,536 bytes accepted, 65,537 rejected). See the [Service specification](service-spec.md) for the full wire rules.

## When answers leave

Every request moves through pending, checking, and decided states, with release policies controlling when decided replies leave.

![One question's states and release rules](diagrams/lifecycle.svg)

| Rule | Release behaviour | Cost or limit |
|---|---|---|
| Immediate | As soon as decided | Stops none of the timing or ordering channels |
| Arrival (Rust binary default) | After every earlier request's reply | A slow reply holds up every reply behind it until its deadline |
| Fixed | Arrival order, never before admission + deadline (4 s in EZKL tests) | Every reply waits the full deadline, and unfinished checks become `unavailable` |
| Fixed with 5 ms spin | Wakes 5 ms early and busy-waits until release (reply must be decided before spin starts) | Extra CPU work, at most one spin per event-loop tick, and 5 ms less checking time |

Admission order removed direct reply-order signalling, and fixed release stopped simple timing decoders when the checker was idle, though verifier load under FlashProve still delayed releases enough to decode ([What a compromised server can still leak](leakage.md)).

At most `max_pending` (default 32) requests can wait at once, including held replies, with excess requests getting `unavailable` immediately. Optional halting (`--halt-after N`, off by default) turns pending and future replies into `unavailable` after `N` server-caused failures, giving the server an off-switch while leaking the stop position.

Independent code reviews caught several subtle release bugs (late successes after halt or deadline, uncounted held replies, spin reordering, chained busy-waits, and timed-out replies bypassing the spin), all fixed with regression tests ([Bugs found by review](hardening.md#bugs-found-by-review)).

## The FlashProve backend (experimental)

The endpoint also supports Anthropic's FlashProve (`--backend flashprove`) at a pinned commit for its small synthetic model. Admission, ordering, fixed release, and the failure cap work the same way, while the message framing and verifier swap out (`docs/FLASHPROVE_BINDING.md`).

- **Token framing.** Requests carry a fixed number of prompt token IDs, server responses carry reply token IDs plus the proof, and client replies carry verified token IDs or a fixed error. Distinct message types prevent cross-parsing with EZKL frames.
- **Endpoint-built statement.** The endpoint builds the statement from the admitted prompt and reply token IDs rather than trusting any server-supplied request file, model ID, or config. The model commitment, config, key files, and verifier binary are all pinned by hash.
- **Confined verifier.** Each check runs FlashProve's unmodified `cp_verify` in a child process with its own process group, empty environment, lowered resource limits, seccomp filter, and Landlock where supported, killing the whole process group when the check finishes or hits its deadline.
- **Single checker queue.** Waiting responses are verified in arrival order. Because FlashProve checks take a large fraction of the deadline, reply arrival order can choose which valid request times out ([Order](side-channels/order.md#with-slower-checks-order-turned-into-failures)).
- **Replayed genuine proof.** Our Pi experiments replay one stored genuine proof while running the real verifier on every request, testing endpoint checks and timing rather than fresh GPU proving.

FlashProve runs on the Pi's stock OS card rather than the hardened image. Because the stock kernel lacks Landlock, Pi runs use `--confine seccomp-only` and the main endpoint process is not self-confined.

## The hardened image and remaining gaps

The EZKL endpoint runs as a static Rust binary on a minimal, read-only Linux image. Compared to stock Raspberry Pi OS, it removes login shells, background services, and unused network ports, leaving secure boot, dual physical ports, and hardware rollback protection for future work.

<details><summary>Current system vs. future work</summary>

| Component | Current hardened image (measured) | Future work |
|---|---|---|
| Operating system | Buildroot 2025.02.18 LTS (kernel 6.6, BusyBox init, read-only root checked with dm-verity, single static binary) | Same image inside a signed boot chain |
| Endpoint | Rust, EZKL verifier as a library, unprivileged user, sandboxed checker (FlashProve backend runs on stock Pi OS with seccomp confinement) | FlashProve backend on the hardened image |
| Network | One open port behind an in-kernel firewall (the endpoint refuses to start without its rules) | Two physical ports with no forwarding |
| Updates | Signed model and policy store on a data partition (installed via a new image or offline SD-card access) | Hardware monotonic counter preventing full-store rollback |
| Login | None (no SSH, no console login) | None |

</details>

### Building the hardened image

`image/build.sh` runs inside a Linux VM (Buildroot does not build on macOS) and performs six steps:

- Downloads Buildroot and verifies its SHA-256 hash.
- Starts from `raspberrypi4_64_defconfig`.
- Adds the static endpoint, firewall rules, and static network config through `image/v1.fragment`.
- Applies the signed update to the store just as the device would.
- Builds a dm-verity hash tree for the root filesystem and writes the matching kernel command line.
- Verifies that every hardened kernel and userspace option survived the build.

The hardened build boots with no login prompts, a [locked-down kernel](hardening.md#6-reach-the-operating-system), all start-up checks passing, and only TCP port 8700 reachable. With `mkfs` filesystem IDs pinned, the dm-verity build reproduces byte-for-byte on the local VM (not yet compared against CI, see [Measurements](results.md#attack-surface)). It still lacks a second physical port and on-device update delivery.

### Secure boot (future work)

![A permanent chip key hash authorises signed boot images](diagrams/secure-boot.svg)

Because burning the key hash into the Pi is permanent, secure boot requires a spare board rather than our development Pi. Under this design, the boot ROM and EEPROM bootloader verify a signed image containing the kernel, root filesystem, and endpoint so unsigned or modified images refuse to boot. Versioned packages would use separate boot, update, and model-approval keys with crash-safe forward-only updates. Because the Pi has no battery-backed clock, it cannot tell how old its version is after reboot, meaning an attacker who blocks updates can keep it on an older version. No secure-boot test has run yet.

## Who attacks it

The main threat is a compromised AI server (or a misaligned model) colluding with an outside client, alongside network attackers and compromised signing-key holders.

![Server, outside accomplice, network attacker and signing-key holder around the trusted endpoint](diagrams/threats.svg)

We protect the model weights and the endpoint's own controls (model bundle, code, settings, release rules, and logs). All outside traffic is assumed to cross the endpoint, though our single-cable prototype does not enforce that physically. Proof soundness is assumed and physical attacks sit out of scope.

The [Threat model](threat-model.md) lists each threat and assumption, [Hardening and attack surface](hardening.md) covers OS and process controls, [What a compromised server can still leak](leakage.md) covers side channels, and the [Attack catalogue](attacks.md) tracks every scenario and its test evidence.

## Measuring what still leaks

We plant known bits in server behaviour and compare them against an outside client's decoder, alongside honest controls. Failing to decode a signal does not rule out a smarter decoder.

![Planted bits pass through a server encoder, endpoint policy and outside decoder, with an honest control](diagrams/leakage.svg)

| Encoder in `prover/server.py` | Method |
|---|---|
| `timing_bits` | Delays a response by 1 s for each `1` bit |
| `order_bits` | Orders 3 concurrent responses so the permutation carries 2 bits |
| `fail_position` | Fails one output per block of 16 so its position carries 4 bits |

The [Glossary](glossary.md) defines the statistical terms, and [Measurements](results.md) holds the full lab record.
