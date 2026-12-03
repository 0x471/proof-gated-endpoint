# How hard the endpoint is to attack

## The layers

These layers describe the EZKL build on the hardened image. The FlashProve runs used the stock Pi OS card and a dynamic build, where the endpoint process confines only its checkers (with seccomp, plus Landlock where the kernel supports it) and model pins come from command-line flags rather than signed updates.

### 1. Change the answer or model

The endpoint encodes the request itself and pins the approved model's files by [hash](glossary.md). It enforces an exact proof length and reads outputs only from verified values ([How a proof is tied to the question](tour.md#how-a-proof-is-tied-to-the-question)).

### 2. Send a malformed message

Requests, forwarded requests, and replies each have one fixed binary layout for the approved model. Server replies carry a bounded proof checked against its exact pinned length. Wrong types, non-finite numbers, oversized frames, and truncated frames are refused, and fuzz tests exercise each parser with random and mutated inputs (exact wire limits and fuzz counts are in [How the endpoint works](tour.md#the-message-format)).

### 3. Take over the proof checker

Each verification runs in its own short-lived subprocess under strict OS [resource limits](tour.md#the-checker) covering memory, CPU time, file descriptors, file writes, crash dumps, and output size. Hitting any limit or deadline kills the process group and never counts as a pass.

On Linux, the Rust checker also installs a system-call allow-list so it cannot open files or sockets, run programs, spawn processes, or map executable memory. That contains a compromised checker, though it cannot detect a wrong verdict if a verifier bug wrongly accepts a bad proof.

### 4. Take over the endpoint itself

The main process reads every client request and server reply, making it the most exposed code path. Once its sockets, log, and model files are open, the hardened device build confines itself.

[Landlock](glossary.md) blocks opening any file and allows executing only its own binary (to spawn checkers). A system-call allow-list then blocks every syscall not traced during normal operation, including other socket families and executable memory. If either confinement layer fails to apply, the endpoint refuses to start.

Confinement limits what a compromised endpoint can reach on the OS, not what it can send to clients, since it is the gate itself. The static Rust binary also sits at a fixed address because this target does not build a position-independent static binary. CI checks its remaining binary protections: no dynamic loader, non-executable stack, read-only relocations, and no writable code ([Attack catalogue](attacks.md#the-client-side-and-the-device-itself)).

### 5. Write chosen text into replies or logs

Clients receive either verified output or one of two fixed errors: `bad_request` for an invalid client request, or `unavailable` for any server-side failure. Malformed client frames close the connection.

Logs record fixed status words and never arbitrary server text, though they still record sequence counters, request hashes, and elapsed times, so the server influences which events happen and when. Late, duplicate, and unsolicited server replies share a log allowance capped by the number of issued requests, and exceeding it drops the server connection ([Attack catalogue](attacks.md#the-devices-own-outputs)).

### 6. Reach the operating system

Stock Pi OS runs SSH, mDNS, and a full package set. The hardened image runs one static Rust binary as an unprivileged user on a read-only filesystem with one open port, no SSH, and no scheduled jobs.

The firewall is compiled into the kernel, and the endpoint refuses to start without its rules loaded. The hardened image removes login prompts and locks down the kernel:

- No kernel modules in the image, with module loading disabled at boot.
- Kernel lockdown enabled, with raw-memory, debugger, tracing, and performance-counter interfaces stripped out.
- No IPv6, audio, USB, raw packet sockets, `io_uring`, hypervisor, or 32-bit compatibility, and the wireless radio is disabled in boot configuration.
- Freed memory is wiped and kernel memory lists are checked.
- Kernel speculative-execution mitigations are explicitly enabled. Two hardware mitigations (Spectre v2 and v4) require boot firmware support that the Pi 4 lacks, so even stock Pi OS reports them open.
- The root filesystem is verified block by block with [dm-verity](glossary.md). Modifying a block needed at boot stops the Pi from booting (confirmed on the Pi by flipping one bit in BusyBox), while changes elsewhere fail when read. Without secure boot, anyone with physical write access to the SD card can still rewrite both the root filesystem and its root hash.
- Memory-backed directories have size limits and cannot execute binaries.
- The endpoint refuses to start unless every kernel setting in its two sysctl files reads back as written (though a missing or unreadable settings file is not caught on the frozen image).

On the Pi, the hardened dm-verity image booted with all start-up checks passing and only TCP port 8700 reachable, and failed to boot when a single bit was flipped in a root binary ([Measurements](results.md#does-the-root-check-stop-a-changed-card-3-nov-night), [Attack surface](results.md#attack-surface)).

### 7. Replace the model or policy

Signed updates supply model files and release policies, rejecting older or repeated updates, updates for another device, and unknown or revoked keys (with parsers and forward-only rules fuzzed).

Restoring an entire older copy of the update store is still possible. Adding a [TPM](glossary.md) monotonic counter to prevent that, along with secure boot, is left for future work ([Attack catalogue](attacks.md#updates)).

## Catalogued scenarios

We track every tested, partly addressed, and out-of-scope attack scenario (with exact counts, evidence, and caveats) in the [Attack catalogue](attacks.md).

## Bugs found by review

Independent code reviews caught several subtle bugs in the release path, checker, and update installer (including a power-loss window between two renames that left the update store unrepairable). Each fix below has a regression test that fails on the old code:

| Bug | Fix |
|---|---|
| A verified response could leave after a halt | Re-check halt state when releasing |
| In arrival order, a stalled event loop could release a verified response past its deadline | Re-check deadline when releasing |
| Held responses did not count toward queue capacity, allowing unbounded growth | Count held responses against capacity |
| Spin let a later reply overtake an earlier one near its deadline, restoring error-order choice | Use one ordered queue and spin only for the next reply |
| A disconnect or halt chained busy-waits across many replies, stalling the loop | Schedule the pump with at most one spin per tick |
| Unexpected server replies wrote unlimited logs, risking RAM exhaustion | Bound unexpected-reply logs by issued requests |
| Under fixed release, a timed-out check was decided after its release time and sent without spinning, leaving later than a rejected proof | Finalize every reply before the spin window starts |
| A compromised external verifier's child process could outlive a completed check | Kill the verifier's whole process group after every check and block signals to other processes |

See the [Attack catalogue](attacks.md#the-client-side-and-the-device-itself) for the corresponding test evidence.

## What remains

Both sides still share one Ethernet cable, so traffic is not physically forced through the endpoint. Secure boot, hardware whole-store rollback protection, and on-device update delivery remain future work.

The verifier's verdict remains trusted, the trimmed Linux kernel is still a large codebase, logs stay on the device, and a colluding client can still grow logs at its request rate ([Limitations](limitations.md)).
