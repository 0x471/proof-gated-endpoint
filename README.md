# Proof-gated endpoint

A Raspberry Pi checks cryptographic proofs before releasing an AI server's answers. The repository contains its software, threat model, attack catalogue and measurements.

A hacked server or rogue model could hide stolen model weights in answers. The endpoint requires proof that the approved model produced each answer from the user's question. Proofs fix content; timing, order and deliberate failures can still carry data.

```mermaid
flowchart LR
    U[User] -->|question| G[Endpoint: Raspberry Pi]
    G -->|question| S[AI server, may be hacked]
    S -->|answer + proof| G
    G -->|proven answer, or one fixed error| U
```

Work in progress, supported by ERA's Frontier AI Security Residency, October to December 2026. This is not production security. Claims extend only as far as their named tests or measurements.

## Findings

<!-- BEGIN findings: copied from book/src/results.md; tests/test_docs.py fails if they differ -->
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
<!-- END findings -->

These rates cover two small models, an EZKL toy model and FlashProve's stored small proof, on a Pi 4 and the hiding methods tried, one client at a time. They do not bound a better attacker.

## Status

<details><summary>Built, measured and planned versions</summary>

<!-- ANCHOR: status -->
| Version | What it is | Status |
|---|---|---|
| v0 | The checking software on the Pi's standard operating system | Done and measured |
| v1 | Stricter software in Rust (fixed message format, release in arrival order or at a fixed time, a failure cap, a sandboxed checker, fixed-word logs, signed updates) on a stripped-down, read-only system with one open port | Done and measured on the Pi, including the locked-down image with no login (2 Nov). The v1.1 image (3 Nov: the endpoint confines itself, the root is checked with dm-verity, the kernel's speculative-execution protections are on, the kernel is trimmed further) booted on the Pi on 3 Nov (only port 8700 open, honest answers ok, a changed program on the card stops the boot) |
| v1 with FlashProve | The v1 endpoint with a FlashProve backend (the pinned `cp_verify`, its stored small proof replayed) on the Pi's stock card, with seccomp-only confinement | Done and measured on the Pi, 19-21 Nov (protocols 9-11); not yet on the hardened image |
| v2 | Secure boot, two physical ports, a counter against restoring an old update store, signed images | Planned |
<!-- ANCHOR_END: status -->

</details>

## Read and run

Start with [What we found](book/src/introduction.md) and [What the evidence covers](book/src/evidence-scope.md), then [How it works](book/src/tour.md). The book links [leakage](book/src/leakage.md), [hardening](book/src/hardening.md), [measurements](book/src/results.md), [limitations](book/src/limitations.md), specifications and evidence.

Build with [mdBook](https://github.com/rust-lang/mdBook) 0.5.4: `mdbook serve book`, then open http://localhost:3000.

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python "ezkl==23.0.5" onnx numpy pytest
.venv/bin/python -m pytest -q
```

Tests download and check the pinned setup file if `prover/artifacts/kzg.srs` is absent. Commands and requirements: [Reproduce](book/src/reproduce.md). Navigation: [repository map](book/src/repo-map.md), [glossary](book/src/glossary.md) and [attack catalogue](docs/ATTACKS.md).

## Scope

We harden and measure the endpoint, request binding, updates and server-controlled signals, including packet sizes and headers. Secure boot is planned for v2, not built. Proof-system soundness, physical attacks and what ordinary correct outputs reveal are outside scope. Physical exclusions include power and electromagnetic channels.
