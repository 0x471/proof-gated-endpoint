# The brief's two questions

The residency brief asked for a hardened proof-checking endpoint and two specific answers: what its attack surface is, and how the endpoint and its verified models can be updated. Both have concrete answers, along with a few open gaps.

## Attack surface

On stock Pi OS, the device exposes SSH, mDNS, and a full package set ([Measurements](results.md#what-could-a-network-attacker-reach)). The hardened image cuts that down to one open TCP port (with all other TCP ports and ping dropped), no SSH or login, a dm-verity read-only root, no module loading, an unprivileged endpoint user, and a confined per-check subprocess ([Hardening and attack surface](hardening.md)).

What stays exposed is the endpoint binary and kernel network stack on that port, the confined proof checker parsing server-supplied proofs, the shared Ethernet cable (nothing physically forces traffic through the Pi), and the boot partition since the Pi has no secure boot. Pi 4 firmware also ships without Spectre v2 and v4 mitigations.

All FlashProve runs used the stock Pi OS card, so those runs had the stock OS attack surface rather than the hardened image's.

## Updates against the project commitments

"In tests" refers to automated tests against the endpoint's update code and binary. Individual test rows and scenario IDs live in [Updates](attacks.md#updates).

| Commitment | Status |
|---|---|
| Accept valid proof only for authorised model, key, and policy | Met: model files and key are pinned by hash from the signed manifest, and every proof is checked against the endpoint's own statement |
| Replay | Met: responses bind to their admitted request (identical requests may receive identical responses by design), and a different manifest at the same version is rejected |
| Rollback | Rejected for lower versions, older key lists, and edited state. **Open:** restoring a full older copy of the update store, or deleting it and applying an old update (needs a hardware monotonic counter) |
| Model substitution | Rejected |
| Key or device confusion | Rejected for another device and for unlisted or removed keys |
| Malformed proofs and fields | Rejected through strict parsing and single canonical encoding (fuzzed) |
| Stale policy and revocation | Policy comes only from the signed manifest, older key lists cannot return, and revocations take effect |
| Unauthorised updates | Rejected because the root key signs the key list and a listed key signs the manifest |
| Concurrent updates | Rejected |
| Freshness | Partial: responses bind to admitted requests and updates cannot go backwards, though nothing expires (a device never shown a newer key list keeps trusting a revoked key) |

The inference server cannot push updates. The operator installs signed bundles while the endpoint is stopped, and with no login on the hardened image that requires flashing a new image or offline SD-card access ([Limitations](limitations.md)).

The FlashProve backend has no signed-update path yet. It reads a static pins file (commitment ID, file hashes, verifier hash, settings) fixed at startup and refuses to run alongside the update store. Carrying FlashProve pins inside signed manifests is the clear next step.
