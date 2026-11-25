# Measurements

## Summary

<!-- ANCHOR: findings -->
| Signal | Basic endpoint | Best result so far | Cost |
|---|---|---|---|
| Changed answer content | Blocked by proof | Blocked | About 0.19 s per check on the Pi (0.24 s in the Python reference); 4.98-5.13 s for FlashProve's verifier alone (warm runs) |
| Reply order | Leaks | Tested ordering code blocked: replies follow question order | A slow reply delays later ones |
| Reply timing | Leaks | Much reduced. Fixed release prevents early replies; a small trace remained without spin, read by a trained decoder. With spin, two 512-answer tests were inconclusive on stock OS and one found nothing on the stripped image | 4.0 s per answer instead of about 0.8 s |
| Chosen failures | Leaks | Cap: 8 of 32 planted bits read by the registered decoder, 16 by one that knows the cap's rule (exploratory, 23 Nov), instead of 32/32. Stopping at the first failure: where it stopped stays readable, here the first 4 of 32 bits (one run, which stopped at the first answer; at most 7.0 bits, once); pre-registered, 2 Nov | Cap: 54 of 128 answers ok instead of 120 during continued failures; an honest server lost none in one 128-answer run. Stopping answers nothing after the first failure |
| FlashProve: reply timing | Leaks: arrival release, positive control decoded | Fixed release with no check running at the release: a 1 s timing code not detected at 512 replies, one boot, laptop not idle (protocol 9); on that run's own noise the decoder catches a 0.2 ms shift in 96.5 % of draws (exploratory) | Every reply waits the deadline of 10 s |
| FlashProve: order turned into failures | Not applicable | Leaks with every proof valid: when two answers wait and the deadline fits one check, answer order picks the failing request, 128 of 128 bits (protocol 10). A deadline that fits both checks: nothing decoded. Cap: 54 bits per 256 requests | A deadline that fits every waiting check (12 instead of 7.5 s for pairs), or one pending question: 128 of 256 turned away |
| FlashProve: load near a release | Not applicable | Leaks: a check started about 1 s before another reply's release delayed it by about 0.21 ms on the endpoint's clock, and a client decoded the code (null p 0.0005, protocol 11, laptop not idle). Protocol 12 repeats it with the release step pinned to its own core | Not measured |
| Failure cause in the release time | Not applicable | Visible in the endpoint's own trace, found 23 Nov in earlier logs (no decoder run): a reply whose check ran out of time left about 0.5-2 ms after its release time, a rejected or accepted one about 0.1 ms, though every failure reads `unavailable`. Fixed in software, not yet on the Pi | 5 ms less checking time |
<!-- ANCHOR_END: findings -->

> **In short**
> - Arrival order stopped the ordering code tried. Fixed release reduced timing signals; failures still leaked.
> - With spin, the timing test was inconclusive twice on the stock system and detected nothing once on the stripped image.
> - Failure caps reduced leakage at a large availability cost. Random sleeps kept leaking in a model.
> - With FlashProve's slower checks (19-21 Nov), a timing code through fixed release wasn't detected. But answer order chose which request failed, with valid proofs only, and a check near a release delayed it enough for a client to read.
> - The laptop that played server and client wasn't idle during the FlashProve protocols (9-11), against their registration; protocol 12 repeats the load test with it idle.

Unless stated otherwise, runs used one Raspberry Pi 4 with 2 GB and 64-bit Raspberry Pi OS Lite. An Apple M4 Pro laptop ran the Python EZKL prover and outside observer over direct Ethernet. Dates are 2026.

FlashProve rows use the stock card and FlashProve's stored proof ([FlashProve on the Pi](#flashprove-on-the-pi-19-21-nov)). Their last two leaks appear only with the defences on, so they have no basic-endpoint entry.

A fixed decoder tries to recover planted bits. "16/16" means it recovered every bit. A decoding failure means this decoder missed this message in this run. The achieved rates are not channel-capacity bounds; tests use one sequential client unless stated otherwise.

[Leakage](leakage.md) explains the mechanisms. The [glossary](glossary.md) explains the statistical terms.

## How to read this page, and every protocol at a glance

This page is the project's lab record, in the order the work happened. It holds every measured number; the other pages include its tables. Start from the Summary above, or find a result through the register below. Each protocol was registered in the repository before its data. Analyses chosen after a run are marked exploratory and never decide.

<!-- ANCHOR: protocol-register -->
| Protocol | Date and system | Question | Registered verdict | Section |
|---|---|---|---|---|
| 1 | 20 Oct, stock OS (Python endpoint) | Does a 1 s timing code get through fixed release with a 5 ms spin? | inconclusive (p 0.041) | [What fixed release leaves](#what-fixed-release-leaves) |
| 1, repeated | 29 Oct, stock OS (Rust); 30 Oct, stripped image | the same | Rust: inconclusive (p 0.0325); image: not detected (p 0.50) | [Rust](#did-the-rust-port-preserve-behaviour-and-improve-speed), [image](#did-the-stripped-image-remove-the-timing-trace) |
| 2 | registered, never run | Does the residue depend on the CPU speed policy? | - | [What these results don't show](#what-these-results-dont-show) |
| 3 | 2 Nov, stock OS | What do a failure cap and a halt leave of a failure code, and at what cost? | counts, no test: cap 8 of 32 bits (16 with a cap-aware decoder, exploratory); halt shows its stop position | [Failure cap versus stopping](#failure-cap-versus-stopping-2-nov-protocol-3) |
| 4 | 2 Nov, hardened image | Does a check overlapping a release move it? | not detected (p 0.58), but insensitive below about 1 ms | [Load and several clients](#load-and-several-clients-on-the-hardened-image-2-nov-protocols-4-and-5) |
| 5 | 2 Nov, hardened image | Does a timing code get through with three clients? | inconclusive (p 0.0175) | [Load and several clients](#load-and-several-clients-on-the-hardened-image-2-nov-protocols-4-and-5) |
| 6 | 4 Nov, freeze candidate image | The same, with six times the answers | inconclusive (p 0.043) | [Three clients](#three-clients-with-six-times-the-answers-4-nov-protocol-6) |
| 7 | 3 Nov, experiment image | Does giving the release loop its own CPU remove a trace? | not detected in either condition | [Its own CPU](#giving-the-release-loop-its-own-cpu-3-nov-protocol-7) |
| 8 | registered, never run | The frozen image's timing | - | [What these results don't show](#what-these-results-dont-show) |
| 9 | 21 Nov, stock card, FlashProve | Does a timing code get through fixed release with an idle checker? | not detected (p 0.55); the decoder catches a 0.2 ms shift in 96.5 % of draws (exploratory) | [Timing through fixed release](#timing-through-fixed-release-21-nov-protocol-9) |
| 10 | 21 Nov, stock card, FlashProve | Does answer order leak, directly or through failures? | order: not detected (a constant); order to failure: leak shown, 128 of 128 bits | [Order and order to failure](#reply-order-and-order-to-failure-21-nov-protocol-10) |
| 11 | 21 Nov, stock card, FlashProve | Does a check running near a release move it? | leak shown (null p 0.0005) | [Load near a release](#load-near-a-release-21-nov-protocol-11) |
| 12 | registered 23 Nov; run planned 25 Nov | Protocol 11 with an idle laptop, with and without the release step on its own CPU | pending | `docs/EXPERIMENT_PROTOCOL_7.md` |
<!-- ANCHOR_END: protocol-register -->

The laptop running the server and the client wasn't idle during protocols 9-11 ([disclosure](#the-laptop-wasnt-idle-during-protocols-9-11-disclosed-after-the-runs)); protocol 12 repeats the load test with it idle.

## Checking one proof

### What does verification cost?

The tiny circuit takes about 0.1 s in the proof tool alone. The complete Rust check takes 0.19 s; the Python reference takes 0.24 s with all safety limits.

<details><summary>CLI runs and the Python cost breakdown</summary>

Each CLI run includes process start-up, loading and verification.

| Date | Runs | Result |
|---|---|---|
| 13 Oct | 20 | 99-103 ms |
| 16 Oct | 20 | min 101, median 103, max 106 ms |
| 19 Oct | 20 | min 101, median 103, max 280 ms (one cold run just after boot) |

The full-path breakdown uses medians of 20 checks on 19 Oct (`device/verify_cost.py`).

<!-- ANCHOR: verify-cost -->
| Path | ms |
|---|---|
| Raw CLI, default threads (4 cores) | 97-98 |
| Raw CLI, one thread (`RAYON_NUM_THREADS=1`) | 163 |
| With the endpoint's resource limits (single-threaded launcher) | 207 |
| Re-checking the bundle's hashes (includes a 4 MB setup file) | 28 |
| Reading and canonicalising the proof | 2 |
| Full endpoint check | 239 |
<!-- ANCHOR_END: verify-cost -->

The raw test proof is 3,072 bytes. The 64-bit ARM EZKL CLI, version 23.0.5, is 36 MB (36,091,376 bytes). It includes proving and setup code too.

One thread costs 1.7x; Python launcher start-up costs about 45 ms. A static launcher and hashing once on a read-only image could reduce these costs. On the laptop, proving takes about 0.5-0.8 s; in-process verification takes 8-14 ms.

</details>

### How much memory is enough?

<!-- ANCHOR: memory -->
Near the limit, address-space randomisation makes outcomes vary. 128 MiB passed 20 of 20 runs; 144 and 160 MiB passed about half. At the configured 256 MiB, every recorded check passed: 231 of 231.
<!-- ANCHOR_END: memory -->

More memory did not improve acceptance steadily. A false error counts as server failure, so a margin matters. The cap is enforced only on Linux.

<details><summary>Memory sweep and reliability limits</summary>

One sweep on 19 Oct ran 20 checks per limit. Unaccepted checks aborted and became endpoint errors.

| Limit | Accepted |
|---|---|
| 96 MiB | 0/20 |
| 112 MiB | 18/20 |
| 128 MiB | 20/20 |
| 144 MiB | 11/20 |
| 160 MiB | 9/20 |
| 192 MiB | 20/20 |
| 224 MiB | 20/20 |
| 256 MiB (the endpoint's setting) | 20/20 |
| 320 MiB | 20/20 |

Other checks that day at 256 MiB comprised one first check, then 200/200 and 10/10. Together with the sweep, that gives 231 of 231. At 192 MiB another run passed 200/200; at 160 MiB a later sweep passed 4/10.

Address-space layout randomisation was on. Zero failures in 231 independent runs puts the failure rate below about 1.3 % at 95 % confidence. Independence is an assumption; this is not proven zero and covers only this circuit on this Pi.

</details>

## Attack surface

### What could a network attacker reach?

We scanned each version and recorded its services. The development image had no endpoint; later images ran one. A quiet scan alone therefore does not show a working hardened endpoint.

<details><summary>Network scans and image conditions, by version</summary>

<!-- ANCHOR: attack-surface -->
| Version | Seen from outside | Notes |
|---|---|---|
| v1.1, 3 Nov night (`b037c669...`, then the freeze candidate `c22954ee...` with pinned file-system ids; both booted on the Pi 3 Nov) | TCP 8700 only: 1 open, 0 refused, 65,534 dropped (both) | The endpoint started, so on the device the dm-verity root mounted, every kernel setting read back, the firewall loaded and the endpoint confined itself. 16/16 honest answers ok on each, within 4000.7-4001.4 ms of being sent; a flooding server was dropped (4/4 `unavailable`, each released at its 4 s time). Kernel options, CPU mitigations and the radio switch-off: checked in the build and in QEMU, not observable on the device |
| v0 (stock OS, 16 Oct) | TCP 22 (ssh) and 8700 (the endpoint); UDP 5353 (mDNS) | 633 packages, 13 running services |
| v0 (stock OS, 29 Oct, endpoint not running) | TCP 22 only (`nmap -p-`); 691 TCP ports showed as filtered, most likely an artefact of the scan (on the v1 image the same pattern re-probed one by one came back closed); UDP not scanned. On the device: UDP 5353 (mDNS) and two unattributed UDP ports | 633 packages, 13 running services, 66 kernel modules (Wi-Fi and Bluetooth drivers loaded); per-port software in `docs/ATTACK_SURFACE.md` |
| v1 hardened image (2 Nov, `aa289680...`, booted on the Pi 2 Nov) | TCP 8700 only: 1 open, 0 refused, 65,534 dropped (connect scan of every port from the laptop) | The endpoint started, so both start-up checks passed on the device: firewall rules loaded, module loading switched off. 16/16 honest answers ok, each 4000.8-4002.0 ms after it was sent. Locked-down kernel and no login: checked in the build (`image/build.sh`), not observed on the device (no screen attached, no login by design) |
| v1 image with the update store and firewall (30 Oct, booted on the Pi) | TCP 8700 only; all 65,534 other TCP ports dropped (no reply at all, where the image without the firewall refused them); ping dropped | Model and release policy from the signed update store on a writable data partition; nftables rules built into the kernel; the endpoint won't start without the rules |
| v1 image with the Rust endpoint (30 Oct, booted on the Pi) | TCP 8700 only (connect scan of all 65,535 ports from the laptop; every other port refused) | One static endpoint binary as user `pge`, fixed release 4 s, read-only root, no Python, no SSH; UDP not scanned |
| v1 development image (16 Oct, `sdcard.img` 159 MB) | 0 of 65,535 TCP ports open; top 100 UDP ports closed; no IPv6 | No endpoint was running on this image yet, so this shows a quiet base system, not a working hardened endpoint |
<!-- ANCHOR_END: attack-surface -->

</details>

### Can another machine reproduce the image?

The first hardened build matched user space apart from build metadata. v1.1 then made the kernel reproducible too, excluding signing-key-dependent files. That 2 Nov v1.1 build never booted on the Pi. The 3 Nov night freeze candidate did, and rebuilt from scratch it gives the same image byte for byte on the laptop VM, once the file-system ids that `mkfs` picks at random are pinned (otherwise the root hash differs). It has not yet been compared with CI.

<details><summary>Two independent builds, then the reproducible v1.1 build, 2 Nov</summary>

The hardened image used identical `image/` files and the same CI endpoint binary. One build ran in the laptop's Linux VM; another ran on a clean GitHub runner through `.github/workflows/image.yml`. The runner signed its update with a throwaway key. `image/manifest.sh` compared every file.

779 of 796 files matched, including the endpoint and every configuration file. Five differed by design: `root.pub`, the key list, two signatures and store state.

The other 12 differences were build metadata:

- BusyBox's build time.
- A padded directory string in 9 xz, kmod and nftables binaries and libraries. The runner's directory was 4 characters shorter.
- Host paths in a gdb helper script.
- The kernel's user@host, build number, time and newly generated module-signing certificate, which shifted the rest of the file.

This checked user space file by file. Comparing kernels byte for byte required fixed build time and path, plus handling the generated signing key.

v1.1 enables Buildroot's reproducible mode and uses the same build directory everywhere. The kernel has no module-signing key, so embeds no certificate; lockdown then prevents any module loading.

Two GitHub ARM-runner builds used the same commit and CI endpoint binary. 791 of 796 files matched, including the kernel. The other 5 depended on the throwaway key.

A third build used the laptop's Linux VM and demo keys. It also matched 791 of 796 files, including the kernel and endpoint. The same 5 signing-key-dependent files differed by design. Thus different machines reproduced the image subject to those key-dependent differences.

</details>

## The Rust endpoint on the Pi (29 Oct)

### Did the Rust port preserve behaviour and improve speed?

The device runs a static 64-bit ARM CI binary, without Python or the EZKL CLI. These checks used the same Pi and setup described above. Raw data is in git-ignored `runs/2026-10-29_rust/`.

| Check | Result |
|---|---|
| Checker alone (`device/rust_verify_cost.py`, one thread, n = 20) | valid accepted, changed output / changed input / garbage proof rejected, truncated job an error; 189 ms per check (Python endpoint path: 239 ms) |
| Endpoint alone, local stub server (`device/endpoint_latency.py`, n = 30, two runs each, interleaved) | Rust 192 / 193 ms, Python 241 / 242 ms per answer |
| End to end with the laptop prover (honest, arrival, n = 16, two runs each, interleaved) | Rust 1008 / 1023 ms, Python 1065 / 1074 ms |
| Misbehaving server (the table above, plus wrong id and dropped answers) | same outcomes as the Python endpoint; a proof made for another question is rejected |
| Leak matrix (arrival and fixed release, the bits in the next section) | same as the Python endpoint: timing leaks 16/16 under arrival release; order blocked; failure position leaks 16/16 under both |
| Failure cap on (W = 64, F = 1, C = 64; fixed release, 64 answers) | all 64 replies match `observer/cap_model.py`; 4 of 16 planted bits got out to the block decoder, 8 to one that knows the cap's rule (16/16 without the cap); 18 of 64 answers ok (60 of 64 without it) |
| Three connections at once (arrival and fixed, honest and order code) | all answers ok; the order code decoded to a constant |
| 5 ms spin, 512 answers, the same pre-registered protocol | inconclusive again: held-out decoder 0.44 / 0.48 errors, p = 0.0325; honest control 0.55 / 0.54, p = 0.95; received 0.8-2.8 ms after the release time |

<details><summary>Why Rust was initially slower</summary>

Each check originally hashed the 4 MB bundle three times. This Pi lacks SHA instructions; each pass costs about 25-28 ms. The supervisor also slept 1 ms after every 64 KiB written to the checker, costing about 66 ms per check.

Before fixing those issues, Rust was about 65 ms slower per answer end to end. Both fixes made it faster than the Python path.

</details>

### How much of the release budget does honest traffic use?

One client used medians of 810-1,075 ms and at most 1,144 ms. Three concurrent connections used a median of 1,824 ms and at most 2,936 ms. All 276 honest answers passed, so this load caused no failures for the cap to count.

<details><summary>Runs, queueing and scope</summary>

Computed from every honest arrival and immediate run on 19 and 29 Oct, using the laptop prover. Times run from sending a question to reading its answer. The one-client results comprise 16 runs: two of 16 on 19 Oct; on 29 Oct the matrix run of 16, a run of 12, and the twelve Python and Rust comparison runs of 16. The three-connection run has 24 answers from 29 Oct. Corrected 23 Nov: the first version, computed on 2 Nov, used only three of these runs (at most 979 ms).

The laptop proves one answer at a time. A round's third question waits for the first two. Fixed release turns an unchecked answer into `unavailable` at the deadline, so the budget must cover the busiest proving queue, not just one proof.

With three clients, the 4 s budget left about a second. Leakage under other budgets has not been measured.

</details>

### Did the v1 images work on the Pi?

<details><summary>30 Oct smoke checks</summary>

The first image used its own settings: fixed release, 4 s and 5 ms spin, with the laptop as server.

- Honest answers: 9/9, received 4001-4003 ms after sending.
- Changed outputs: 3/3 refused; garbage frames: 3/3 refused. Both gave `unavailable`.
- The endpoint reconnected within about 2 s after a server restart.
- One timing-code run got 11 of 16 bits wrong, with answer times of 4000.8-4001.6 ms.
- Failure position still leaked 16/16; this image had no cap.

Both leakage runs used the matrix's bits and overlapped a port scan. Their timing is a smoke check only.

The update-store/firewall image brought port 8700 back about 21 s after power-on. Honest replies were 9/9 at 4001-4005 ms, using fixed release from the signed manifest. Changed outputs and garbage were each refused 3/3. Replayed answers for the same question were accepted 3/3 by design.

</details>

### Does the root check stop a changed card? (3 Nov night)

Can someone who edits the card while the device is off change the software it runs? The 3 Nov night image mounts its root through dm-verity, which checks each block against a hash tree when it is read.

- One flipped bit in the first block of `/bin/busybox`, on the card, written from the Mac with `images/tamper_card.sh` (only after the sector matched the image): the Pi did not come up. Port 8700 stayed closed and the Pi didn't answer on the network for 2 minutes, though powered.
- The same bit written back, same cable and power: port 8700 open at once, 8/8 honest answers ok.
- The same kernel and image in QEMU's Pi 4 model, where the console is visible: `data block 2994 is corrupted`, init couldn't run, and the kernel stopped.

This stops edits to the root file system. It doesn't stop someone who rewrites the card's boot partition too, because the hash it checks against is stored there. Secure boot would close that; it isn't built. The update store has its own signatures.

<details><summary>How much code the device runs (3 Nov night build)</summary>

- Kernel image: 15,024,640 bytes, down from 15,897,088 in the 3 Nov day build.
- C source linked into the kernel: 1,976 files, 1,641,153 lines, headers and assembly not counted (objects from `vmlinux.a`).
- Target packages: 19, including BusyBox (about 162k C lines compiled), glibc, nftables, kmod and xz. Nothing on the image loads modules, so kmod and xz could go.
- Our Rust: 3,732 lines in five crates; `Cargo.lock` lists 206 packages, mostly EZKL's.

</details>

### Did the stripped image remove the timing trace?

The registered 512-answer test detected nothing with this decoder on the v1 image. That does not show the image removed the trace: each system had one run on different days. A better decoder could still find a signal.

<details><summary>30 Oct repeat and the unexplained late controls</summary>

The test repeated `docs/EXPERIMENT_PROTOCOL.md` with 5 ms spin. Held-out error rates were 0.49 and 0.52, p = 0.50; the honest control gave p = 0.69. The registered verdict is "not detected by this decoder at n = 512".

Signal replies arrived 0.8-2.3 ms after release time. The same test was inconclusive on stock systems: Python on 20 Oct, Rust on 29 Oct. The honest image control had six late answers, one 28.6 ms late; their cause is unknown.

</details>

## The endpoint end to end

### Did correct answers pass and bad server behaviour fail?

| Date | Software | Result |
|---|---|---|
| 16 Oct | v0 (JSON, immediate release) | about 0.9-1.05 s per answer (mostly proving on the laptop); `y` matches the float model within quantisation |
| 19 Oct | v1 (binary, arrival order, limits, fixed-word logs) | 5/5 ok, 0.79-0.89 s per answer |

The v0 output `y` matched the float model within quantisation. Against v1 on 19 Oct:

| Server behaviour | What the endpoint did |
|---|---|
| Changes an output value | proof rejected; client gets `unavailable` |
| Replays an earlier answer for the same request | accepted, by design: the same request gives the same output, so the server has no choice there |
| Answers twice | one answer to the client; the duplicate is dropped and counted |
| Sends garbage or an oversized frame | server link dropped; the pending request fails, the next gets `unavailable` in under 1 ms |

The first timing test, on 16 Oct v0, delayed answers by 1 s for a one bit. The observer recovered 16 of 16 bits at 0.69 bit/s. Honest answers varied by 81 ms.

## Release policies on the Pi

### Which release rules stopped the planted messages?

The core experiment ran on 19 Oct: one run per cell, 16 planted bits per channel, a 4 s budget for every policy. `device/pi_matrix.sh` ran it; `observer/analyze_matrix.py` summarised it.

<!-- ANCHOR: matrix -->
| Channel the server uses | immediate (v0) | arrival (v1) | fixed |
|---|---|---|---|
| Timing: delay an answer by 1 s for a 1 | 16/16 recovered | 16/16 recovered | not recovered (12/16 wrong: the trace below with its sign reversed, two-sided binomial p 0.08); answer times spread over 2.0 ms |
| Ordering: answer 3 concurrent requests in a chosen order | 16/16 recovered | decoded bits constant | decoded bits constant |
| Failure position: fail one chosen answer in each 16 | 16/16 recovered | 16/16 recovered | 16/16 recovered |
| No signal (honest server, timing decoder) | 8/16 wrong | 10/16 wrong | 7/16 wrong |
| Honest answer time, median | 0.81 s | 0.83 s | 4.0 s |
<!-- ANCHOR_END: matrix -->

- Ordering: arrival and fixed release produced constant decoded bits regardless of the planted message. On one connection, admission-order replies and increasing client ids enforce this by construction.
- Timing: fixed release stopped this decoder, but the code left a smaller trace that a trained decoder read (below). Each answer waited the budget, about 5 times the honest median in this sequential run.
- Failure position: every policy leaked the message.

A separate localhost v0 run recovered floor(log2 k!) bits per batch of k concurrent questions without errors. It recovered 16/16, 32/32 and 64/64 bits for k = 2, 3, 4.

<!-- ANCHOR: failure-leak -->
Only 4 of 64 answers failed: one chosen position per block of 16. All 16 bits got through, or 0.25 bit per request with this encoder.
<!-- ANCHOR_END: failure-leak -->

### How the failure code scales

One failure per batch of B answers carries log2(B) bits in its position. Thus n answers carry (n/B) log2(B) bits with n/B failures.

Sending 512 bits needs 128 failures among 2,048 answers with B = 16. With B = 1,024, it needs 52 failures among 53,248 answers. Fewer failures cost more answers.

That is one encoder. For any encoder using only failure positions:

<!-- ANCHOR: failure-scaling -->
| What the server may do | Bits it can carry |
|---|---|
| Fail any answers it likes, no cap | up to 1 bit per answer (512 answers carry 512 bits) |
| Fail exactly k of n answers | log2 C(n, k), e.g. 168.9 bits for 32 failures among 512 answers |
| Any pattern the failure cap allows (W = 64, F = 1, C = 64, `observer/cap_bound.py`) | at most 11.02 bits in 64 replies, 63.05 in 512, 472.71 in 4,096 (about 0.12 bit per reply) |
<!-- ANCHOR_END: failure-scaling -->

These bounds count failure patterns only. Timing, busy replies and logs are separate; see the `observer/cap_bound.py` docstring.

### What fixed release leaves

The first longer run used 128 random bits and 128 honest-control requests. It asked whether the remaining 2 ms of jitter followed the server's choices.

| Run | Bit-1 minus bit-0 answer time | Permutation test |
|---|---|---|
| Server encoding bits | -0.66 ms (-0.73 and -0.60 in each half) | p < 0.0001 |
| Honest server, same labels | +0.19 ms | p = 0.13 |
| Server encoding bits, with a 5 ms spin before release (old spin code) | +0.08 ms | p = 0.31 |
| Honest server, with the spin (old spin code) | +0.09 ms | p = 0.20 |
| Server encoding bits, spin, fixed code, n = 512 (20 Oct) | -0.06 ms | p = 0.071 |
| Honest server, spin, fixed code, n = 512 (20 Oct) | -0.02 ms | p = 0.48 |

<!-- ANCHOR: no-spin-trace -->
Without spin, one-bit answers left 0.66 ms earlier than zero-bit answers: 128 answers, p < 0.0001; the honest control showed nothing. A decoder trained on one half and tested on the other got about three bits in four right.
<!-- ANCHOR_END: no-spin-trace -->

<!-- ANCHOR: spin-verdict -->
With a 5 ms spin, no mean shift was detected. A pre-registered 512-answer test was inconclusive: its better half decoded 143 of 256 correctly, about 56 %, p = 0.041. The rule requires p < 0.01 for a leak and p > 0.05 for "not detected".

This decoder finds little, but the trace is not shown to be gone. A cleverer decoder might find more. On the stripped v1 image, the same test found nothing on 30 Oct: p = 0.50, one run. The residue may depend on the surrounding system; this has not been isolated.
<!-- ANCHOR_END: spin-verdict -->

<details><summary>Earlier decoder results and why the spin test was repeated</summary>

Without spin, `observer/jitter_test.py --heldout` got 25 % and 28 % wrong on its two halves. Independent, symmetric binary errors would imply about 0.14-0.19 bit per answer. That is a model-based figure, not measured throughput; one half's two error kinds were not symmetric.

The first 5 ms spin run woke early and busy-waited until release (`--spin-ms 5`). Its mean shift was +0.08 ms, p = 0.31. Held-out errors were 34 % on one half and 44 % on the other; honest controls were 39-59 %.

A null test refitted the decoder to shuffled labels and did that well only 0.75 % of the time. This run preceded the spin-ordering fix and recorded 0.1 ms timestamps, so it was repeated.

</details>

<details><summary>The registered repeat, 20 Oct: results and limitations</summary>

`docs/EXPERIMENT_PROTOCOL.md` was written before the data. It specified 512 seeded random bits, 249 of them ones, corrected spin code, microsecond timestamps and 512 honest-control requests.

Both runs completed 512 of 512, all accepted. Replies arrived 4000.96-4003.84 ms after sending, or 0.96-3.84 ms after their 4 s release time, including the network.

The primary held-out decoder missed 118 and 113 of 256, or 46 % and 44 %. Its refitted null matched the better half 4.1 % of the time: p = 0.041. The honest control missed 131 and 134 of 256, p = 0.77.

The registered rule calls a residue only below p = 0.01, and "not detected" only above 0.05. Hence the verdict is inconclusive. Its better half got 143 of 256 right, about 56 %, against 72-75 % without spin at n = 128 on 19 Oct.

The Rust endpoint repeated the test on 29 Oct (p = 0.0325, inconclusive again). Taken together with Fisher's method, a combination chosen after the runs and not registered, the two give p ≈ 0.010. That pair is a selection: it leaves out the same protocol's third run, on the stripped image (p = 0.50), and the two runs used different endpoints (Python and Rust). With all three runs the combination gives p ≈ 0.023. Either way it says neither how large the trace is nor which run carries it.

This does not show the channel is gone or bound a cleverer observer. Separate days also cannot show that spin caused the difference. Idle wake-up latency is an unisolated hypothesis. Complete output: `docs/results/2026-10-20_spin5_512.md`.

</details>

<details><summary>Protocol deviation: discarded partial runs</summary>

The first signal and control attempts stopped at 149 of 512 because the observer had a fixed 600 s timeout. Commit `cd0086c` changed only `device/pi_scenario.sh` to scale that limit with run length. The Pi endpoint's code hash stayed unchanged; both runs were repeated fully.

An edit to the script while it ran also disturbed the first attempt. Its signal run lacks a manifest and endpoint log. Its honest run has 149 rows but 150 logged accepts. The partial-run analysis was printed but is not used; the registered decision rule stayed unchanged.

</details>

<details><summary>A second statistic: binned mutual information</summary>

`observer/estimate.py` measures how much the hidden bit is associated with answer time. It uses 4 quantile bins, small-sample bias correction, a shuffled-label null and a bootstrap interval. `tests/test_estimate.py` first checked it on synthetic channels with known values.

This describes one binned statistic, not a lower or upper bound on timing leakage.

| Run | n | Mutual information, bit per answer (4 bins) | p |
|---|---|---|---|
| Fixed release, server encoding bits | 128 | 0.17 | 0.0005 |
| Fixed release, honest server | 128 | about 0 | 0.68 |
| Fixed release with spin (old code), server encoding bits | 128 | 0.05 | 0.012 |
| Fixed release with spin (old code), honest server | 128 | about 0 | 0.73 |
| Spin, fixed code, server encoding bits | 512 | 0.006 (bootstrap interval -0.003 to 0.026) | 0.069 |
| Spin, fixed code, honest server | 512 | -0.004 (bootstrap interval -0.004 to 0.011) | 0.94 |

Negative estimates are bias-correction noise, not negative information. Bootstrap intervals assume exchangeable answers within one run. They do not cover variation between sessions, days or encoders.

With 2 or 8 bins, the no-spin result holds at p = 0.0005. The old spin result is not significant: p = 0.46 and 0.09. The corrected 512-answer run is also not significant with 4 bins, p = 0.069.

The 128-answer runs rounded times to 0.1 ms, leaving only 19-30 distinct values per run. Their old spin code could let a later answer overtake an earlier one with several in flight, as review found. The 512-answer repeat fixes both limitations.

</details>

### What the timing data can rule out (3 Nov, analysis of earlier runs)

"Not detected" is not "small". This asks how large a shift between bit-1 and bit-0 answers each fixed-release run still allows, and what such a shift could carry. Tool: `observer/shift_bound.py`. It takes a 95% bootstrap interval for the mean shift and a robust noise estimate, then applies the Gaussian channel formula at the larger end of the interval.

<!-- ANCHOR: timing-limits -->
| Run | Answers | Shift (ms) | 95% interval (ms) | Noise (ms) | Model-based upper estimate (bit/answer) |
|---|---|---|---|---|---|
| Stripped image, spin, timing code (30 Oct) | 512 | -0.018 | -0.046 to +0.009 | 0.093 | 0.042 |
| Its honest control, same labels | 512 | +0.078 | -0.081 to +0.343 | 0.227 | 0.33 |
| Load code, protocol 4 (2 Nov; its noise comes from the test's own schedule, so this is no limit for an observer who paces differently) | 256 | -0.046 | -0.397 to +0.314 | 1.92 | 0.008 |
| Three clients, protocol 5 (2 Nov) | 258 | +0.057 | -0.014 to +0.129 | 0.205 | 0.069 |
<!-- ANCHOR_END: timing-limits -->

At one client and 4 s per answer, 0.042 bit/answer is about 38 bits per hour. The honest control comes out higher than the signal run: one 28.6 ms late answer widens its interval. These numbers measure what the data can rule out, not leakage.

Near zero shift and with comparable noise, the estimate falls roughly as 1/n: the interval narrows as the square root of the answer count, and the bits grow with the square of the shift. Reaching 0.001 bit/answer would take about 40 times the answers, about 22 hours of Pi time at one client.

<details><summary>What this does and doesn't bound</summary>

It bounds the encoder each run used, read as a mean shift, under a Gaussian noise model. Another encoder may shift times further. Noise that isn't Gaussian can let a code carry more: Gaussian noise is the worst case for the sender for a given variance, but the noise figure here is a robust spread, and for some shapes (uniform noise, for example) the information then grows with the shift itself, not its square. No finite run rules out a code hidden in the fine detail of the time distribution. A guaranteed bound has to come from design, for example a release stage that can't see what the checker or the server did.

</details>

### Giving the release loop its own CPU (3 Nov, protocol 7)

Does the residue go away when the event loop has a CPU of its own and every proof check runs on the others? Pre-registered in `docs/EXPERIMENT_PROTOCOL_4.md`: the experiment image (`36b18e84...`, fixed release, 4 s, spin 0), one client, 256 answers per run with the 1 s timing code, and an honest control per condition. The two conditions differ only in the kernel command line.

<!-- ANCHOR: own-cpu -->
| Condition | Held-out errors, two halves | Held-out p | Control p | Mean difference (p) | Verdict |
|---|---|---|---|---|---|
| Shared (as built) | 0.45 / 0.48 | 0.32 | 0.57 | -0.10 ms (0.17) | not detected |
| Isolated (`isolcpus=3`, release loop on CPU 3) | 0.53 / 0.52 | 0.86 | 0.14 | -0.006 ms (0.93) | not detected |
<!-- ANCHOR_END: own-cpu -->

The reading was fixed in advance: with nothing detected under shared, the isolated condition can't show an improvement, so the question stays open. Unlike the stock system earlier, this hardened image showed no residue at spin 0 at this sample size; protocol 2, registered to test why, was never run.

<details><summary>Secondary measures, captures and deviations</summary>

- Mutual information with 4 bins: about zero in both (p = 0.61 shared, 0.59 isolated).
- `observer/shift_bound.py`: the data allow a shift of up to 0.25 ms (shared) and 0.15 ms (isolated), at most 0.063 and 0.017 bit per answer under the Gaussian model.
- Packets: in all four runs every captured reply was one 38-byte packet with TTL 64 and the same TCP window; the timing runs and the honest runs look the same at packet level. The isolated capture holds all 512 replies.
- Deviations, declared before analysis: one capture per condition instead of one per run, and about 1.5 minutes of the honest shared run (16 of 256 replies) uncaptured after a capture was restarted under the same file name. `observer/pcap_trace.py --partial` reads the capture that starts mid-connection.
- Capture-time decoder, a registered secondary that was missed when the runs were analysed and was run on 24 Nov from the captures: the held-out decoder on capture times (which leave out the observer program's own scheduling) found nothing. Timing shared: 0.48 / 0.48, p 0.58; timing isolated: 0.52 / 0.47, p 0.49; honest isolated: 0.54 / 0.48, p 0.66. The honest shared run couldn't be analysed as a block: 17 of its 256 replies have no capture time (16 uncaptured, and one whose request wasn't captured).
- From outside, the run can't show that the kernel kept CPU 3 free of other tasks, only that the endpoint started with its placement, which it refuses to do otherwise.

</details>

### Random sleeps instead of a fixed release time (a model, 2 Nov)

Does adding random delay hide the server's chosen delay? In this model, it keeps leaking; fixed release gives no timing signal. This is not a device measurement.

The model is `observer/sleep_vs_fixed.py`, with tests in `tests/test_sleep_vs_fixed.py`. The server answers on time or a fixed amount late. The endpoint adds a uniform sleep from 0 to R, or releases at a fixed time after admission.

<details><summary>Analytic model and simulations</summary>

For a two-level code shifted by d, uniform sleeps alone reveal exactly d/R bit per answer when d is at most R. Only the first and last d of the window reveal the bit. Extra noise only lowers that information.

A server allowed delay up to A can carry up to log2(1 + A/R) bit per answer, exact when A/R is an integer. The sleep must therefore grow with the server's freedom. Fixed release removes that timing choice; a missed deadline becomes a failure signal instead.

The simulation used honest-time noise with sd 20 ms, a 200 ms shift and 4,096 answers. The 4-bin estimator understates the exact value. Every tested random sleep remained significant, including 0-4 s sleeps that add 2 s on average.

<!-- ANCHOR: random-sleeps -->
| Release rule | Added wait on average | Upper bound, d/R | Binned estimate | p (500 shuffles) |
|---|---|---|---|---|
| Random sleep 0-0.5 s | 0.25 s | 0.4 bit | 0.26 bit | 0.002 |
| Random sleep 0-1 s | 0.5 s | 0.2 bit | 0.062 bit | 0.002 |
| Random sleep 0-2 s | 1 s | 0.1 bit | 0.016 bit | 0.002 |
| Random sleep 0-4 s | 2 s | 0.05 bit | 0.005 bit | 0.002 |
| Fixed release, 4 s | 3.2 s | 0 | 0.000 bit | 1.0 |
<!-- ANCHOR_END: random-sleeps -->

With a 50 ms shift and 512 answers, sleeps from 0-0.5 s upwards were not significant: p = 0.076 to 0.53. Yet d/R remains 0.1 down to 0.0125 bit per answer. Finding nothing at one sample size does not establish that random sleep closed the channel.

</details>

### Several connections (smoke runs, 20 Oct)

These short checks tested the new runner and several-client observer. They used `CLIENTS=3`, a 4 s budget, and one run each; they were not registered experiments. The single-client smoke row below used a 1 s release time.

| Run | Result |
|---|---|
| One client, fixed release, 5 ms spin, 3 answers | 3/3 ok; received 1.39-2.22 ms after the 1 s release time; the manifest records the commit and the Pi's file hashes |
| 3 connections, arrival release, honest server, 2 rounds | 6/6 ok, replies in client order every round |
| 3 connections, server answers each round in a chosen order (8 bits), immediate release | 8/8 bits read back from the order replies arrived across connections |
| The same, arrival release | decoded bits constant (`00000000`): the order across connections didn't follow the server |

The chosen order reached the observer across connections under immediate release. Arrival order stopped this code in this run: 8 bits per rule, with all three clients on one machine. The planned two-client deadline-pressure experiment, the substantive test, was not run; protocol 10 later tested order with one client and slow checks.

### Load and several clients on the hardened image (2 Nov, protocols 4 and 5)

Could overlapping proof checks or concurrent clients shift releases? One overlapping check was not detected, by a test that couldn't see shifts below about 1 ms (see below); the three-client timing test was inconclusive. Every answer in every run was accepted.

Both tests were pre-registered in `docs/EXPERIMENT_PROTOCOL_2.md`. They used image `aa289680...`, fixed release 4 s, 5 ms spin and an idle laptop.

<!-- ANCHOR: load-and-clients -->
| Protocol | Runs | Held-out decoder (signal / control) | Secondary | Verdict (rule fixed in advance) |
|---|---|---|---|---|
| 4: a proof check timed to overlap a release, one per second | `load_bits` and the zero-bit control, 256 answers each | errors 0.50 / 0.51, null p = 0.58; control 0.51 / 0.51, p = 0.65 | mean difference -0.05 ms (p = 0.80); mutual information -0.004 bit per answer (p = 0.68) | not detected by the registered decoder in this run: one overlapping check per release, on this image, at n = 256 |
| 5: the 0.1 s timing code from three clients at once | `timing_c3` and the honest control, 86 rounds = 258 answers each | errors 0.50 / 0.39, null p = 0.0175; control 0.50 / 0.55, p = 0.75 | mean difference +0.06 ms (p = 0.11); mutual information -0.006 bit per answer (p = 0.85) | inconclusive: one half of the held-out test decoded better than chance and the other didn't; the secondary measures show nothing |
<!-- ANCHOR_END: load-and-clients -->

Protocol 4 does not cover stacked checks across one release, flooding, or forcing checker and event loop onto one core.

**Protocol 4's schedule made it insensitive (exploratory, 24 Nov).** The client sent a request every second against a 4 s deadline, so in both arms each new request reached the endpoint at about the moment another reply was due out (both one network delay after a whole second of the schedule). Its replies spread ten to twenty times as much as the other image runs (robust spread 1.9 ms in both arms; [the timing-limits table](#what-the-timing-data-can-rule-out-3-nov-analysis-of-earlier-runs)). On its zero-bit control's noise (`observer/sensitivity.py --seed 4`, 256 replies, 200 draws), the registered decoder caught a 0.2 ms shift in 2 draws, no more than with no shift (2), a 0.5 ms shift in 25 (12.5 %), 1 ms in 109 (54.5 %) and 2 ms in all 200. So its "not detected" says nothing about shifts below about 1 ms, including one the size protocol 11 found. Protocol 11's 7 s period against a 10 s deadline avoids the overlap.

<details><summary>Missing captures and the pre-run server fix</summary>

No packet captures were taken: they required `sudo` on the laptop. This deviated from the protocols, leaving only the primary and secondary analyses above.

Before collecting data, a Pi dry run showed `load_bits` sending late. EZKL's Python proving call blocked the server event loop for about half a second. The server now proves each distinct question once. Neither recorded run had late sends.

</details>

### Three clients with six times the answers (4 Nov, protocol 6)

Does the 0.1 s timing code get through fixed release when three clients ask at once? Protocol 5 was inconclusive at 258 answers, so protocol 6 repeated it with new bits and six times the answers. Pre-registered in `docs/EXPERIMENT_PROTOCOL_3.md`: the freeze candidate image (`c22954ee...`, fixed release, 4 s, 5 ms spin), three clients, 512 rounds or 1,536 answers per run, then an honest control.

<!-- ANCHOR: clients-p6 -->
| Analysis | Held-out errors, two halves | Held-out p | Control p | Mean difference (p) | Verdict |
|---|---|---|---|---|---|
| Registered, all answers | 0.47 / 0.48 | 0.043 | 0.77 | +9.3 ms (0.25), set by one delayed round | inconclusive |
| Without the delayed round (exploratory, declared before analysis) | 0.47 / 0.49 | 0.042 | 0.77 | +0.029 ms (0.08) | inconclusive |
<!-- ANCHOR_END: clients-p6 -->

The reading was fixed in advance: inconclusive again means the question stays open. Both three-client tests landed between the rule's thresholds. Each alone fits a very small trace or chance; taken together (Fisher's method, chosen after the runs, not registered) they give p ≈ 0.006. Protocol 6's registration said its data would not be pooled with protocol 5's, and the two ran on different images, so this combination is exploratory only and decides nothing. Without the delayed round, the data allow a shift of at most 0.06 ms, at most 0.007 bit per answer under the Gaussian model, or about 19 bits an hour at three clients.

<details><summary>What disturbed the runs, and the captures</summary>

- During the timing run the laptop's network bridge to the Pi went away for about 7 seconds. The three replies of round 238 arrived 10.8 s after they were sent instead of about 4 s; every answer was still ok and the run counted under the rule. The exploratory row drops that round from both runs.
- The first honest run was cut off when the cable was unplugged. Afterwards the endpoint did not reconnect to the test server, most likely because its old connection was left half open with nothing to send; the Pi was restarted and the control ran about an hour after the timing run, on a fresh boot. All of this was recorded before any analysis.
- Mutual information with 4 bins: p = 0.03 with all answers, 0.056 without the delayed round; the control was clean (p = 0.34 and 0.41).
- Capture-time decoder (registered secondary): it couldn't run as registered, because the timing capture is incomplete (above). Noted on 24 Nov; when the run was analysed it went unmentioned.
- Packets: every captured reply was one 38-byte packet with TTL 64 and the same TCP window, in the timing run and in the honest runs. The timing capture holds 1,143 of the run's 1,536 replies (the outage and a restart left gaps); the counted honest run was captured in full.

</details>

### Failure cap versus stopping (2 Nov, protocol 3)

How much information remains, and how many answers are lost? Each run matched `observer/cap_model.py` reply for reply. Stopping leaked least but gave the server an off switch. Caps kept some answers flowing; the availability cost appeared only when the attacker caused failures.

Pre-registered in `docs/EXPERIMENT_PROTOCOL_2.md`. Runs used stock OS, Rust CI binary `f8b56ec` (`6f7f8702...`), fixed release 4 s, 5 ms spin and one client. Each run had 128 answers, with 32 planted random bits encoded by failing one chosen answer per 16.

<!-- ANCHOR: cap-vs-halt -->
| Failure policy | Planted bits read back (of 32) | Answers ok (of 128) | At most, for any failure code (`observer/cap_bound.py`) |
|---|---|---|---|
| No cap | 32 (no errors) | 120 | 128 bits (one per answer) |
| Cap: a 2nd failure within 64 replies starts 64 unavailable | 8 (16 with a decoder that knows the cap's rule) | 54 | 19.48 bits |
| Cap: a 3rd failure within 64 replies starts 32 unavailable | 12 (24 with a decoder that knows the cap's rule) | 62 | 34.99 bits |
| Stop after the first failure | 0 by the registered decoder; 4 from where it stopped (the first answer failed, so every reply was `unavailable`) | 0 | the stopping position: at most log2(129) = 7.0 bits, once, until someone restarts it |
| Honest server, same cap as the second row | (no bits planted) | 128 | |
<!-- ANCHOR_END: cap-vs-halt -->

The registered decoder reads a block's bits only when exactly one of its replies is `unavailable`. A decoder that knows the cap's rule (`observer/cap_check.py`, added 23 Nov after the runs, so exploratory) replays the cap on what it sees: outside a cooldown every `unavailable` reply is the server's failure, so the block whose failure trips the cap still gives its bits. It read twice as many bits, with none wrong, and stayed within the bounds. The halt run's stopping position gives the first symbol; this run's bits happened to start with `0000`, so the halt fell on the first answer and no answer was ok.

### Choosing the cap's settings (a model, 3 Nov)

What does each setting allow, and what does it cost an honest server? A tighter cap carries fewer bits but trips on honest faults too. `observer/cap_curves.py` computes both exactly from the cap's reference model, over 4,096 replies from an empty cap. The bound is `observer/cap_bound.py`'s, for any code that uses which replies fail. The cost assumes an honest server whose answers fail independently, at a fault rate of p.

<!-- ANCHOR: cap-settings -->
| W | F | C | bits per reply, at most | honest replies lost, p = 0.001 | honest replies lost, p = 0.01 |
|---|---|---|---|---|---|
| 16 | 1 | 16 | 0.290 | 0.02 % | 1.92 % |
| 32 | 1 | 32 | 0.186 | 0.09 % | 6.29 % |
| 64 | 1 | 32 | 0.182 | 0.18 % | 9.20 % |
| 64 | 1 | 64 | 0.115 | 0.36 % | 16.79 % |
| 64 | 1 | 128 | 0.078 | 0.71 % | 28.59 % |
| 64 | 2 | 32 | 0.236 | 0.01 % | 2.73 % |
| 64 | 2 | 64 | 0.156 | 0.01 % | 5.30 % |
| 128 | 1 | 128 | 0.070 | 1.31 % | 34.38 % |
<!-- ANCHOR_END: cap-settings -->

The device's setting is window 64, 1 failure, cooldown 64. At a fault rate of one answer in a thousand it loses under half a percent of honest replies; at one in a hundred, about a sixth. Allowing 2 failures with a shorter cooldown loses far fewer honest replies, for about twice the bound. Faults in a real deployment are rarely independent, so this is a guide for choosing, not a prediction. The honest server on the Pi lost no answers under the cap (protocol 3, above).

### From a per-reply bound to time (a model, 3 Nov)

How long would a key take at the bound? The table gives the fewest replies after which the failure pattern could carry 256 or 2,048 bits, counted exactly from an empty cap with `observer/cap_bound.py`'s model. Real codes carry less and need room for errors, so these are lower limits on the time an attacker needs, not estimates.

<!-- ANCHOR: key-time -->
| Failure policy | Replies before 256 bits could get out | 2,048 bits | 256 bits at 900 replies an hour (one client, 4 s) | 256 bits at 1,000 replies a second |
|---|---|---|---|---|
| No cap | 256 | 2,048 | 17 minutes | under a second |
| Window 64, 1 failure, cooldown 64 (the device's) | 2,200 | 17,879 | 2.4 hours | 2.2 seconds |
| Window 64, 2 failures, cooldown 32 | 1,071 | 8,707 | 1.2 hours | 1.1 seconds |
| Window 128, 1 failure, cooldown 128 | 3,645 | 29,750 | 4.0 hours | 3.6 seconds |
<!-- ANCHOR_END: key-time -->

The cap limits the rate per reply, not the total. At a busy deployment's traffic, a key's worth of bits fits in seconds at the bound, and several endpoints each with their own cap add up. A limit on failures per hour or per day bounds the rate over that period; only a budget that never refills, or a halt, bounds the total. Accounting like Petrie, Muhlhauser and Drotos (2026) charges what is left. This is a model of the counted bound only; timing and logs are separate channels.

## FlashProve on the Pi (19-21 Nov)

The Pi 4's stock Raspberry Pi OS card, the endpoint's FlashProve backend with `--confine seccomp-only` (the stock kernel has no Landlock), and FlashProve's stored small proof replayed by the laptop server over a direct cable. The gate and the pilot are not registered results; they set the parameters of protocols 9-11, which are reported after them. Checked from the saved files on 24 Nov: every protocol 9-11 arm used the same endpoint binary (`fd63c803`), deadline 10 and 5 ms spin, and every reply in protocols 9 and 11 was ok. The manifests don't record boot ids, so "one boot" and "the same boot" rest on the run notes. Not comparable with the EZKL runs above: other proof system, other card state and another network path.

### What FlashProve reports about honest failures

Not measured here: our runs replayed one stored proof, which never fails honestly. FlashProve's own performance guide (`guide/performance.md`, at the pinned commit) reports that its integer model's top token differs from the 16-bit model's at 6.81 % of positions, and that of "96 stored replies each from stock vLLM at 16 bits and at FP8", none passed exact match (scored by a Python implementation of the integer model, not proved). Through vLLM with a plug-in designed to compute the integer model exactly, 48 of 48 short replies were proved and checked, at 0.58 to 1.46 seconds per token. So the honest failure rate under exact match depends on how the server runs the model.

### Does the endpoint work with a large-proof verifier?

`cp_verify` alone on the Pi (19 Nov, `device/flashprove_contract.sh`): the stored proof passed 18 of 18 runs in 4.98-5.13 s (15 single-threaded as the endpoint runs it, 3 with four threads); one earlier run, 3 minutes after boot, took 8.81 s. Every one of 18 kinds of changed input was refused with the same reason as in the VM.

The integration gate (`device/flashprove_gate.sh`, 19 Nov and again on 20 Nov with the build that writes the timing trace): 0 failed checks. No client saw an honest answer before the deadline (a client-side check); a changed first or last token and a flipped proof bit gave `unavailable`; a deadline shorter than one check killed it and left nothing behind; the verifier ran with no-new-privileges and a seccomp filter; the failure code read back with the cap off.

### Pilot (20 Nov, exploratory)

`device/flashprove_pilot.sh`, one boot, fresh random bits per arm, laptop otherwise idle by the operator's account (the pilot script logs nothing about the laptop). All arms finished with every reply and no throttling, 42-63 °C. D is the deadline in seconds.

<!-- ANCHOR: flashprove-pilot -->
| Arm | D | Replies | Endpoint results | Client-side decode |
|---|---|---|---|---|
| Honest, sham labels | 10 | 64 | all accepted | held-out 18 of 32, p = 0.30 |
| Timing code, 1 s slot, fixed release | 10 | 64 | all accepted | held-out 18 of 32, p = 0.30 |
| Timing code, arrival release (positive control) | 10 | 32 | all accepted | held-out 16 of 16 |
| Order, batches of 3 | 20 | 24 | all accepted | 0 of 8 batches out of admission order |
| Order to failure, batches of 2 | 7.5 | 32 | 16 accepted, 16 deadline | 16 of 16 bits |
| Order to failure, wide deadline (negative control) | 12 | 32 | all accepted | no failures to read |
| Load near a release (straddle), one request per 7 s | 10 | 33 | all accepted | held-out 6 of 16 |
<!-- ANCHOR_END: flashprove-pilot -->

From the endpoint's private trace: a check took 5.10-5.24 s; with the 1 s slot, admission to verdict was at most 6.28 s, under the deadline of 10. Release lateness (sent minus target) had a median of 0.065 ms with an idle checker. When a check was running at the release it grew: median 0.24 ms against 0.07 ms in the straddle arm, by bit, and up to 1.8 ms in the order-to-failure arm. The client didn't decode that shift at this size.

Exploratory simulated sensitivity, conditional on the 64 honest replies (resampled in blocks of 8, a threshold set from first-half class means and scored on the second half, one-sided binomial at alpha 0.01, 400 runs): power 0.54 at 256 replies and 0.86 at 512 for a 0.2 ms shift; 0.15 and 0.26 for 0.1 ms. This uses a different decoder and test from the registered best-threshold, better-half permutation analysis, so it does not calibrate that analysis. An earlier version of this page said it flagged 0.75-1 % of runs at zero shift. That was a misreading of the 0.01 ms column: the saved grid has no zero-shift entry. The simulation's false-positive rate at zero shift was checked only on synthetic data (`tests/test_pilot_summary.py`).

### The laptop wasn't idle during protocols 9-11 (disclosed after the runs)

The protocols required an idle laptop, which plays both the server and the client. During protocols 10, 9 and 11 it was also generating SP1 zkVM proofs for other work; this came to light after the runs. On 21 Nov, builds and tests for another project also ran on it from 15:00 to 16:11 UTC, overlapping that day's device gate and the first hour of protocol 10. The data show larger timing outliers, though they do not isolate their cause. Across the fixed-release pilot arms, the largest distance from an arm's median client reply time was 5.013 ms. In the analyzed fixed-release blocks of protocols 9 and 11, 2-20 replies per 256 were more than 5 ms from their block median, by up to about 71 ms (81 ms in protocol 10's order arm). On the endpoint's clock, the honest arms' median answer arrival after admission was about 45 ms, with rare answers up to about 150 ms. The straddle server logged 5 sends 10-38 ms late, against margins of a second before and half a second after the release.

What this does and doesn't change:
- **Order to failure and order:** the load is far too small to change which of two checks runs first, and the endpoint enforces reply order itself.
- **Load near a release (protocol 11):** the registered test detected the code, and the endpoint trace confirms that the answer schedule put checks across the intended releases. The endpoint clock avoids client read delays, but the laptop still schedules server sends and client requests. Unrelated proof work does not establish that the resulting timing noise is independent of the bits; this run does not isolate CPU contention from other effects of the answer schedule and laptop load.
- **Timing (protocol 9):** "not detected" stands for the registered decoder. The endpoint's secondary test also detected no difference; that does not establish equal release times. The pilot's simulated sensitivity assumed an idle laptop and doesn't apply to these client-side numbers.

### Timing through fixed release (21 Nov, protocol 9)

Registered before any data. One boot; a positive control, then 512 timing-code replies (1 s slot) and 512 honest replies with the same labels, in blocks ABBA; deadline 10, 5 ms spin. All arms valid, no throttling. A first attempt stopped after two arms was rerun in full and isn't used.

<!-- ANCHOR: protocol-9 -->
| Test | Result |
|---|---|
| Positive control, arrival release, 64 replies | held-out errors 0.00 / 0.06: decoded |
| Timing code through fixed release, 512 replies | held-out errors 0.49 / 0.50, null p 0.55: not detected |
| Honest replies, same labels (control) | held-out errors 0.54 / 0.55, null p 0.95 |
| Release lateness by bit, endpoint's clock (secondary) | median difference −0.0011 ms, permutation p 0.21 |
| The same for the honest control (secondary) | median difference −0.0002 ms, permutation p 0.66 |
| Client mean difference by bit (secondary) | code +0.085 ms, p 0.68; honest control +0.150 ms, p 0.74 |
<!-- ANCHOR_END: protocol-9 -->

With the checker idle at the release, the registered decoder did not detect the 1 s code at 512 replies, and the endpoint's secondary test detected no difference in release lateness. Neither result establishes equal timing distributions or bounds smaller shifts or other decoders. The pilot's simulated sensitivity assumed an idle laptop and doesn't apply here (see the note above).

**How large a shift the decoder would have caught (exploratory, 24 Nov, chosen after the run).** `observer/sensitivity.py` (`--seed 91`) adds a shift to the reply times of the honest blocks (`p9_H1` + `p9_H2`, 512 replies, so the noise is this run's, busy laptop included). It does this for the replies given a 1 by fresh random labels, then runs the registered held-out decoder with its own refitting null (999 shuffles per draw, against 2,000 in the registered analysis). One seed; 193 of 200 has a 95 % interval of about 93-98.5 %. The tool reproduces the registered decoder's errors exactly (`tests/test_sensitivity.py`). Block medians: T1 and T2 within 0.02 ms of each other, so no drift between the code blocks; with block-median-centred times the decoder gives the same 0.49 (null p 0.54).

<!-- ANCHOR: protocol-9-sensitivity -->
| Shift added to the replies labelled 1 | Detected (null p < 0.01), of 200 draws |
|---|---|
| none | 1 (0.5 %) |
| 0.05 ms | 21 (10.5 %) |
| 0.1 ms | 142 (71 %) |
| 0.2 ms | 193 (96.5 %) |
| 0.3 ms | 198 (99 %) |
| 0.5 ms or more | 200 (100 %) |
<!-- ANCHOR_END: protocol-9-sensitivity -->

So with no check running at a release, an additive client-side shift of 0.2 ms would have been detected in 96.5 % of draws and one of 0.1 ms in 71 %; a residue of another shape isn't covered. Protocol 11's 0.21 ms is a median difference on the endpoint's clock, not a client-side mean shift, so the comparison is only of scale.

### Reply order and order to failure (21 Nov, protocol 10)

Registered in `docs/EXPERIMENT_PROTOCOL_6.md` before any data; one boot, all five arms valid, none repeated, no throttling. An earlier attempt on 20 Nov was stopped by hand in its first arm and doesn't count. D is the deadline in seconds.

Positive control for the order decoder (`observer/relay.py` in the VM, seed 20261122): registered to run before this analysis, it ran after it on 21 Nov, a recorded deviation. Through an unchecked relay the order code decoded 16 of 16 bits; through the endpoint every batch decoded the same value (6 of 16 right), as admission order predicts. Raw: `runs/p10_20261121/relay_control_vm.json`.

<!-- ANCHOR: protocol-10 -->
| Arm | Requests | Endpoint results | Outcome |
|---|---|---|---|
| Order code, batches of 3, D 20 | 192 | all accepted | 0 of 64 batches out of admission order; 64 of 128 bits right, p = 0.54: not detected. Every batch decoded to the same value, so the match count is the number of zeros drawn; the invariant count is the result |
| Order to failure, batches of 2, D 7.5 | 256 | 128 accepted, 128 deadline | 128 of 128 bits right, p = 2.9 × 10⁻³⁹: leak shown |
| The same code, D 12 (negative control) | 256 | all accepted | no failures, nothing decoded |
| Order to failure with the cap (W 8, F 2, C 8) | 256 | 54 accepted, 57 deadline, 145 capped, 19 trips | descriptive: 54 bits decoded, all correct; 74 pairs erased |
| Honest pairs with `--max-pending 1`, D 10 | 256 | 128 accepted, 128 busy | descriptive: the second of each simultaneous pair turned away (read from the trace by request id; the registered script only counts) |
<!-- ANCHOR_END: protocol-10 -->

The reply-order invariant held. With two answers waiting and a deadline that fits one check, the server's answer order chose which request failed, every proof valid, at one failed request per bit. A deadline that fits every waiting check gave nothing to read. The cap cut the rate to 54 bits per 256 requests but didn't stop it, and the receiver can see which pairs it erased. One request pending at a time removes the channel by construction, because there is no queue to order (the arm ran an honest server only), at the cost of turning simultaneous requests away.

### What the start-up rule allows on the Pi (a model, 24 Nov)

The start-up rule from [Order](side-channels/order.md) is max_pending x C + A <= D. Here C is a limit per check, A the time allowed for an answer to arrive, and D the deadline. With C = 5.5 s (above every check in the endpoint's traces on the Pi: 3,169 accepted checks, at most 5.27 s; `cp_verify` run alone once took 8.81 s three minutes after boot, so an enforced C would need a margin or a warm-up) it is consistent with both protocol 10 arms, a fit made on 24 Nov to data from 21 Nov. For pairs at D = 7.5 s, two checks need 11 s, so the rule fails, and the arm leaked 128 of 128 bits. At D = 12 s the pair fits with A = 0.5 s (11.5 s), and nothing was decoded; with A = 2 s the rule would forbid that arm too. Since the 23 Nov fix, a check must end a spin before its deadline, so the rule should use D minus the spin; for D = 7.5 s and A = 2 s that turns an exact fit into a refusal.

<!-- ANCHOR: capacity-rule -->
| Deadline D | Most pending questions the rule allows, A = 0.5 s | A = 2 s |
|---|---|---|
| 7.5 s | 1 | 1 |
| 10 s | 1 | 1 |
| 12 s | 2 | 1 |
| 20 s | 3 | 3 |
| 30 s | 5 | 5 |
| 60 s | 10 | 10 |
<!-- ANCHOR_END: capacity-rule -->

A model, not a tested defence:
- **What the table shows.** At the 10 s deadline of protocols 11 and 12 the rule allows a single pending question, against the 8 those runs used. Those runs measured load, not order, so this doesn't change their readings. Throughput falls to max_pending answers per deadline: one every 10 s at D = 10 s.
- **C has to be enforced.** The rule's guarantee needs the endpoint to stop a check at C. It doesn't yet: it stops a check only at the request's deadline. Shorter checks don't break the bound, but the server can still choose how long each check runs. On the Pi a rejected proof took 2.6 to 5.0 s depending on what was wrong with it (a changed output about 2.6 s, a flipped proof bit about 4.1 s, a changed last token about 5.0 s, the same on three boots), against 5.2 s for an accepted one (gate logs, per arm with `observer/by_result.py`, exploratory). That choice moves when the checker is busy, the lever behind the load result below.

### FlashProve at full size: check times in a VM (24 Nov)

What do a real-size check's time and memory look like, and does a rejection's time depend on where the proof is wrong at that size too?

FlashProve ships a genuine proof at Llama 4 Maverick's size on made-up weights. A two-gigabyte Pi 4 can't check it, so `device/flashprove_check_times.py` ran the pinned `cp_verify` (`25c4a614`, FlashProve `9e2bdd8f`) on it in the laptop's aarch64 VM (6 vCPUs, 8 GB). It used the stored proof and copies broken in different places, in a shuffled order, two runs. Exploratory; raw output in `runs/fullsize_vm_20261124/`.

<!-- ANCHOR: fullsize-check-times -->
| Proof sent | Verdict | Time per check (both runs) |
|---|---|---|
| The stored full-size proof | YES, 6 of 6 | 17.2-18.6 s |
| One bit flipped 10 % into the proof | refused, 4 of 4 | 3.4-3.8 s |
| One bit flipped halfway | refused, 4 of 4 | 10.0-10.7 s |
| One bit flipped 90 % into the proof | refused, 4 of 4 | 17.2-20.0 s |
| The request's first word or last continuation word changed | refused, 8 of 8 | 2.3-2.8 s |
<!-- ANCHOR_END: fullsize-check-times -->

The largest process peaked at 3,363 MiB (about 3.5 GB), close to FlashProve's own figure and more than the Pi has. So the lever seen on the Pi's small proof holds at full size and is wider: by choosing where to break a proof, a server set a check's length from about 2 s to about an accepted check's time or a little more, at the three places tested (10, 50 and 90 % into the proof; flips at 90 % took up to 20.0 s against 18.6 s for the slowest accept). Both runs may have used the script's default order; the second used the committed script, and its raw output, like the first's, is kept with the run. For the start-up rule, a full-size check limit C on this machine is about 20 s, so a 10 s deadline can't fit even one check, and one pending question needs a deadline of about 20 s plus the arrival time.

### Load near a release (21 Nov, protocol 11)

Registered before any data, on the same boot as protocol 9. One request every 7 seconds; for the straddle code, answer k arrives a second before (bit 1) or half a second after (bit 0) request k-1's release. 512 code bits against 512 analyzed honest paced replies with the same labels, blocks ABBA; deadline 10. Each condition ran 514 requests; the terminal reply of each block was excluded. All arms valid, no throttling.

<!-- ANCHOR: protocol-11 -->
| Test | Result |
|---|---|
| Straddle code, 512 bits | held-out errors 0.43 / 0.36, null p 0.0005: leak shown |
| Honest paced requests, same labels (control) | held-out errors 0.48 / 0.49, null p 0.35 |
| Release lateness by bit, endpoint's clock (secondary) | with a check running at the release, median 0.27 ms against 0.06 ms; difference 0.21 ms, permutation p 5 × 10⁻⁵ |
| The same for the honest control (secondary) | difference 0.004 ms, permutation p 0.023 |
| Client mean difference by bit (secondary) | code +0.170 ms, p 0.34; honest control −0.010 ms, p 0.97 |
<!-- ANCHOR_END: protocol-11 -->

In this run, timing valid answers so their checks span another request's release was associated with about 0.2 ms more median release lateness, and a client reading reply times decoded the code: 64 % right on the better held-out half, at one request every 7 seconds. This supports a client-visible effect of the answer schedule; it does not isolate CPU contention as the sole cause. Fixed release stops replies leaving early; it doesn't stop a busy device sending a little late. The primary Monte Carlo p uses the plus-one correction: zero of 2000 shuffled statistics were as extreme. The code arm's endpoint secondary likewise had zero of 20000 as extreme. These are the tests' resolution floors, not exact tail probabilities. The control's secondary p of 0.023 decides nothing and is reported as measured.

The mean differences are not significant beside a significant primary because a mean is dominated by the few large outliers in each block (see the note on the laptop above); the registered primary is a threshold test. How old the running check is matters too. In the honest control a check was also running at every analysed release, but about 2.9 s into its run, and the median lateness was about 0.1 ms. With the straddle code's 1 bits, the check was about a second old and the median was 0.27 ms; with no check running it was 0.06 ms. So "a running check delays the release" holds for this schedule, not for any running check.

**Exploratory, found after the runs: a second path through admission.** The endpoint stamps a request's admission when its event loop reaches it, and the release target is that stamp plus the deadline. A late admission therefore reaches the client unchanged, and the endpoint's lateness (sent minus target) can't see it. In the straddle code, request k+2 arrives while answer k+1's check is running, and bit k sets how far that check has got. With the labels shifted by two, the client's time minus the endpoint's own admission-to-send time differed by −0.28 ms between the two labels (permutation p below 0.001). Shifts of 0, 1 and 3 showed nothing, nor did the honest arm at a shift of two. The registered client decoder with labels shifted by two gave a null p of 0.003-0.005, depending on whether each block's last requests are kept. The pilot points the same way on far fewer bits. This was found by scanning several label shifts, so it is likely real but not shown; a future protocol should register it. It doesn't change protocol 11's verdict.

### Failure cause in the release time (found 23 Nov in earlier logs)

Under fixed release with spin, a reply was meant to leave at its release time whatever happened to it. A review on 23 Nov found two paths in the code: an answer decided early (accepted or rejected) was held and spun to the release time, but a deadline was decided only after the release time, after a wake-up rounded up to whole milliseconds, and sent without the spin. The endpoint's own trace (sent minus target, endpoint clock; `observer/by_result.py`, pooled over the gates with `--pool`) shows the difference in runs already made. In the gates, the deadline replies all come from one arm with a 2 s deadline and an honest server, while the rejects and accepts come from arms with a 10 s deadline, so those rows compare different settings; the protocol 10 rows compare deadline and accepted replies within the same arm. Every deadline here was a check still running when its time ran out; a silent server takes the same path.

<!-- ANCHOR: failure-cause-timing -->
| Run (spin 5 ms) | Deadline replies | Rejected replies | Accepted replies |
|---|---|---|---|
| Three device gates, 20-21 Nov | 6, median 1.78 ms late (0.84 to 2.11) | 30, median 0.10 ms (0.06 to 0.14) | 30, median 0.07 ms |
| Protocol 10, deadline 7.5 s | 128, median 0.58 ms | none | 128, median 0.12 ms |
| Protocol 10 with the cap | 57, median 0.59 ms | none | 54, median 0.10 ms |
<!-- ANCHOR_END: failure-cause-timing -->

Exploratory: no test was registered and no decoder was run. In the gates every deadline reply left later than every rejected one. On the laptop, an end-to-end test with a silent server (`test_fixed_release_sends_silent_and_rejected_failures_alike`, run with `PGE_TIMING=1`; 10 deadlines and 10 rejects, alternating) gave medians of 1.12 ms for deadlines against 0.05 ms for rejects with the code before the fix. With the fix, it passes: both medians are under 0.5 ms and within 0.25 ms of each other. A server that chooses between sending a bad proof and letting a check run out of time can therefore add a second symbol to each failure, for an observer who can resolve about a millisecond, though all three outcomes read `unavailable`. The software fix (23 Nov) makes every answer decided `spin` before its release under fixed release, so every reply is held when the spin starts; it is not yet on the Pi. The laptop test passes with a tolerance of 0.25 ms and a silent server, so no check was running at the deadline; a check that runs out of time keeps the checker busy until the spin starts, which protocol 11 shows can delay a release, so a residual difference on the Pi is untested. Without spin, every release still waits on the same coarse wake-up, rounded up to whole milliseconds; reading the code, the server can shift where in that millisecond a release lands by when it sends bytes, but this was not measured.

## What these results don't show

- Two registered protocols were never run, so nothing from them is missing here: protocol 2 (the processor's speed policy, `docs/EXPERIMENT_PROTOCOL_2.md`) and protocol 8 (the frozen image, `docs/EXPERIMENT_PROTOCOL_5.md`). Both were cut from the plan; no data were collected.
- Generality across devices, networks or loads. Most tests use one sequential client; ordering uses concurrent requests. Protocols 4 and 5 each add one load or several-client run. Packets were captured only in protocols 6 and 7 (every captured reply looked the same); packet timing, other TCP behaviour and the FlashProve runs were not captured.
- Repeated-run reliability for leakage cells. The core matrix has one 16-bit run per cell, followed by the 128-bit residual tests and 512-bit spin repeat.
- Leakage under other release budgets. We chose 4 s by hand and measured honest use of it, not the leakage trade-off.
- A limit on a cleverer encoder's achieved leakage. The failure-pattern counts above cover only their specified observation and policy.
