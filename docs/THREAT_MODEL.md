# Threat model

This threat model covers the proof-gated endpoint on the hardened read-only image and the FlashProve backend on stock Pi OS. Measured numbers live in `book/src/results.md`, and individual scenarios live in `docs/ATTACKS.md`.

## 1. What the device protects

| Asset | Why it matters |
|---|---|
| Model weights (and other secrets) on the AI server | The primary target an attacker wants to exfiltrate. The endpoint cannot see them directly, only limit what leaves |
| The pinned bundle on the device (settings, verification key, SRS) and domain file | Swapping any of these changes what counts as a valid output |
| The endpoint's code and configuration | Whoever controls them controls what gets released |
| The release decision and its timing | Once content is locked by a proof, when, whether, and in what order replies leave is the remaining channel |
| The endpoint's own outputs (logs, errors, alerts) | A secondary exfiltration path if they carry server-chosen data |

## 2. Attackers

| Attacker | Controls | Goal |
|---|---|---|
| A1: Compromised AI server | Everything on the server side of the endpoint (outputs, proofs, timing, failures, TCP connection) | Smuggle secret bits to an outside client through replies that still pass verification |
| A2: Rogue served model | Same capabilities as A1 from inside the inference stack (see Gigurtsis's loss-of-control matrix, technique 5.4.1, on weight exfiltration). In scope: compromising the serving stack or controlling timing and failures. Out of scope: secrets baked into valid outputs of the approved model itself (section 4.1) | Exfiltrate its own weights a few bits at a time |
| A3: Colluding outside client | One or more ordinary client connections | Decode what A1 or A2 hides, or probe the endpoint with invalid requests and timing measurements |
| A4: Network attacker | Either network link if not physically isolated | Inject, drop, or reorder frames, or impersonate the server or a client |
| A5: Compromised signing-key holder | An update, boot, or model-approval signing key | Install a modified image, model, or policy that releases more |

The primary threat is A1 (or A2) working together with A3: the server encodes bits in its behaviour, and the colluding client decodes them.

## 3. Trust boundaries

```
outside clients (A3)  |  endpoint  |  AI server (A1, A2)
        ----- link 1 -----   ----- link 2 -----
```

- The endpoint trusts nothing received on either link.
- The endpoint listens only on link 1 and opens link 2 outbound to the server.
- On stock Pi OS (used for the Python reference and FlashProve runs), the surrounding OS is trusted without being minimal. On the hardened image, the OS is stripped to one static binary and a read-only dm-verity root (section 5).

## 4. Assumptions

- The proof system is sound and the verifier implements it correctly (assumed, not audited here).
- The pinned setup file (SRS) matches the published ceremony artifact (a hash pin checks byte identity only).
- The pinned verification key and model settings were generated honestly from the claimed model on an uncompromised build machine.
- Verifier binaries match their pinned digests, trusting the upstream release process.
- **Complete mediation:** every network path from the inference server to the outside world crosses the endpoint. On stock Pi OS this is not enforced, and on the hardened image both links still share one physical Ethernet port, so a second wired port is needed in future work.
- **Logs:** log collection and access control are not yet defined. Anyone who can read endpoint logs can observe event counts and raw timing (section 6).
- **Request binding:** proofs bind the encoded request and outputs (`docs/BINDING_SPEC.md` and `docs/FLASHPROVE_BINDING.md`) for one pinned model and fixed parameters.
- **Physical security:** physical access, tampering, and power, electromagnetic, acoustic, or thermal channels sit out of scope.
- **Model extraction through valid outputs:** learning a model from ordinary verified answers sits out of scope (section 4.1).

### 4.1 Extraction through correct answers (out of scope)

A proof shows that output `y` came from the pinned model on input `x`. It does not stop an attacker who extracts model weights by querying many valid inputs (for our tiny affine + ReLU toy model, a handful of chosen queries can recover the quantized weights by linear algebra while every proof verifies). Query-rate limiting and extraction monitoring are separate defences outside this prototype's scope.

For real LLMs, any serving freedom the proof does not pin (sampling seed, temperature, unproven layers) also creates a valid-proof channel. Our test models are deterministic, so closing or bounding sampling choice remains open work.

## 5. Stock OS vs. hardened image attack surface

On stock Raspberry Pi OS Lite, the baseline system carries hundreds of packages, over a dozen running services, SSH on TCP 22, and mDNS on UDP 5353, with updates copied over SSH. `device/measure.sh` captures local host snapshots (packages, services, processes, listening sockets, config hashes) and fails closed if any inspection tool fails.

The hardened Buildroot image strips this down to one static Rust binary, one open TCP port (8700), no SSH or console login, a read-only dm-verity root filesystem, and signed offline updates. External port scans and local snapshots for both setups live on the book's Measurements page.

## 6. Side channels a compromised server controls

Current status of every channel is tracked in `docs/ATTACKS.md` and measured in `book/src/results.md`.

| Channel | How A1/A2 uses it | Defence | Current status |
|---|---|---|---|
| Timing | Delays each response by a chosen amount | Fixed release deadline with 5 ms busy-wait spin (`--release fixed`) | Reduced, not closed: simple 1 s timing signal was not detected under fixed release with an idle checker, while running a FlashProve check near another reply's release delayed it enough to decode. Costs every reply the full deadline (4 s in EZKL runs) |
| Ordering | Answers concurrent requests in a chosen order | Admission-order release (`SERVICE_SPEC.md` section 4) | Direct reply-order choice is removed for admitted replies (failures included). Under slow FlashProve checks and a tight deadline, reply order still chooses which valid request times out. Immediate refusals (`busy`, post-halt) and log timing sit outside this rule |
| Deliberate failures | Fails chosen requests via bad proofs, drops, or missed deadlines | Uniform `unavailable` error, rolling-window failure cap, or optional `halt_after` | Open: failure patterns carry bits under every release policy. The cap gives a combinatorial bound per boot at high availability cost, while halting leaks stop position and creates a DoS off-switch |
| Sizes and packet metadata | Varies response length, framing, or TCP headers | Endpoint terminates connections and writes fresh fixed-size binary replies | Partially addressed: clients see one fixed reply size and fresh OS-generated packets, while indirect TCP/timing effects are not fully analysed |
| Output content | Picks among valid outputs or alternative encodings | Pinned model, endpoint-built inputs, canonical binary framing, verified outputs only, proof bytes discarded | Closed for deterministic test models under our binding assumptions. Real sampling LLMs remain open |
| Verification time | Sends proofs that are slow to check or crash the verifier | Exact pinned proof length, confined child subprocess, resource limits, and deadline | Partially addressed: reject time still varies with where a proof breaks, letting the server choose how long the checker stays busy |
| Endpoint logs and errors | Smuggles data into logs or error strings | Two fixed client error strings, fixed-word logs, no server text or proof hashes | Partially addressed: event counts, timing traces, and input hashes remain sensitive, and log access control is undefined |
| Queue saturation (`busy`) | Holds requests open to fill `max_pending` so other clients get `unavailable` | Fixed-release slot accounting (future work: fixed per-client slots) | State-machine tested for fixed release with halt off, while arrival-order mode and event-loop load remain open |

## 7. Other attacks and coverage

| Attack | Target | Current coverage |
|---|---|---|
| Replay an old server response | Pending table | One response per sequence number, tested (`test_late_answer_is_dropped_and_answered_once`, `test_replayed_answer_only_passes_for_the_same_request`) |
| Proof for another request or model | Request binding | Tested across different requests, circuits, and tampered outputs, plus EZKL instance-layout enforcement (`test_instance_layout_is_enforced_by_ezkl`) |
| Trailing bytes appended to a valid proof | Proof format | EZKL accepts trailing bytes (`test_trailing_proof_bytes_still_verify`), so the endpoint pins exact proof length (`Policy.proof_bytes`) |
| Inject, replay, or reorder frames on either link | Network links (A4) | No transport encryption on links yet, with replay limited to one response per sequence number |
| Substituted verifier binary | Supply chain | Digest-pinned downloads, and the hardened image bakes the static binary into the read-only root |
| Compromised build machine | Build supply chain | Hash-checked sources and post-build checks (`docs/ATTACK_SURFACE.md`). The hardened dm-verity image reproduces on the local VM once `mkfs` IDs are pinned, while still trusting Buildroot and upstream sources |
| Backdoored hardware or closed boot firmware | Hardware supply chain | Out of scope (trusted). Real deployments need auditable hardware or two independent endpoints in series |
| Make the endpoint unreliable until operators bypass it | Availability | Failures are logged and counted, though automated bypass alerts are not built |
| Malformed or oversized frames | Wire parser | Fixed-size binary frames with strict round-trip re-encoding, fuzzed including split TCP streams (`tests/test_protocol.py`) |
| Exploit the verifier or network stack | Endpoint software | Single-threaded verifier (`RAYON_NUM_THREADS=1`), per-process memory/CPU/FD limits, seccomp syscall allow-list, and Landlock on the hardened image (a separate OS user for the checker is not built) |
| Swap the model bundle on disk | Model store | Hashes checked at startup and before every verification (same-user swap between check and use remains possible on non-read-only setups) |
| Modify device software | Boot chain | Read-only dm-verity root checks blocks at runtime, while secure boot remains future work |
| Social-engineer a bad update or model (Gigurtsis 5.2.2, 5.6.8) | Update process | Signed manifests with separate root and update keys (multi-party 2-of-3 signing remains future work) |
| Probe the device to learn its policy (Gigurtsis 5.1.4) | Policy | Uniform error responses, with automated failure alerts planned |

## 8. Mapping to MITRE ATLAS

Using MITRE ATLAS release 2026.09 (`mitre-atlas/atlas-data`, `dist/v6/ATLAS-2026.09.yaml`), most techniques model external attackers or supply-chain compromise. Our main attacker is the inference host itself (A1, A2) smuggling data past a proof-checking exit gate. **We found no dedicated ATLAS technique for leaking data through the timing, ordering, or failure patterns of valid outputs from a compromised inference host.** The closest matches are the generic *Exfiltration via Cyber Means* and the *AI Intellectual Property Theft* impact, while Gigurtsis's loss-of-control matrix (technique 5.4.1) fits more closely.

| ATLAS ID | Name | Relation to this project |
|---|---|---|
| AML.T0048.004 | AI Intellectual Property Theft (Impact) | Primary goal of A1/A2 (stealing model weights) |
| AML.T0025 | Exfiltration via Cyber Means | Closest generic bucket for our timing, ordering, and failure side channels (a taxonomy gap in ATLAS) |
| AML.T0024.002 | Extract AI Model | Query-based model extraction (out of scope, section 4.1) |
| AML.T0018 | Manipulate AI Model | Swapping models or keys is rejected by pinned verification keys |
| AML.T0010.001 / .003 | AI Supply Chain Compromise: Software / Model | Digest-pinned binaries and bundles baked into the hardened read-only image |
| AML.T0029 | Denial of AI Service | Partly an inherent trade-off of `halt_after` and full-queue `busy` refusals |
| AML.T0034.001 | Resource-Intensive Queries | Analogous to crafted slow proofs sent to the verifier |

No dedicated ATLAS technique in this release covers request-binding attacks on proof verifiers, release timing, reply ordering, failure-position encoding, or packet metadata.

ATLAS mitigations applied here include AML.M0014 (Verify AI Artifacts via bundle pins), AML.M0013 (Code Signing via signed updates and planned secure boot), AML.M0036 (Limit AI Workload Resource Consumption via verifier limits and deadlines), AML.M0004 (Limit AI Service Query Volume and Rate via `max_pending` and `max_clients`), AML.M0024 (AI Telemetry Logging via fixed-word logs, noting that logs themselves are a channel), and AML.M0035 (AI Red Team via adversarial testing).

## 9. References

- Gigurtsis, *From Discovery to Persistence: A Loss-of-Control Threat Matrix for Agentic AI* (2026), https://github.com/bgigurtsis/AgenticLoCThreatMatrix
- Rinberg et al., *Verifying LLM Inference to Detect Model Weight Exfiltration* (2025), https://arxiv.org/abs/2511.02620
- Lampson, *A Note on the Confinement Problem* (1973), and Murdoch and Lewis, *Embedding Covert Channels into TCP/IP* (2005)
- MITRE ATLAS, release 2026.09, https://atlas.mitre.org/ (data: https://github.com/mitre-atlas/atlas-data)
