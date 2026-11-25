# The brief's two questions

> **In short**
> - The brief asked for a hardened endpoint that verifies integrity proofs, and asked two questions: what is its attack surface, and how can the endpoint and the models it verifies be updated?
> - Attack surface: on the hardened image, one open port, no login, a read-only root checked at boot, and a confined process for every proof check. What remains is the endpoint itself, the kernel's network stack, the verifier, the shared cable and an unprotected boot path.
> - Updates: signed updates refuse replay, rollback, model and key substitution and unauthorised changes, in automated tests. Restoring a whole older copy of the store still works, nothing expires, and the FlashProve backend has no signed-update path yet.

## The attack surface

On the Pi's stock operating system the endpoint shared the device with an SSH server, network discovery and a full package set. The hardened image cuts that down ([Measurements](results.md#what-could-a-network-attacker-reach)):

- one open TCP port, the endpoint's; every other port and ping are dropped;
- no SSH and no login;
- a read-only root file system, checked by dm-verity at boot, and no module loading;
- the endpoint running as its own unprivileged user, and each proof checked in a fresh, confined process.

What an attacker can still reach:

- the endpoint process and the kernel's network stack, which parse whatever arrives on that port;
- the proof checker, which parses a file written by the AI server, confined per check ([How hard it is to attack](hardening.md));
- the shared cable: nothing physically forces traffic through the endpoint;
- the boot partition, which without secure boot can be rewritten together with the root hash (K55, partly);
- the Pi 4 itself, whose firmware has no mitigation for Spectre v2 and v4 (K54, partly).

The FlashProve runs used the stock card, so they had the stock system's surface, not the hardened one's.

## Updates, against what the work test committed

"In tests" means automated tests against the endpoint's update code and binary, re-run on 24 Nov. The catalogue entries are in [Updates](attacks.md#updates).

| Committed | Status | Entries |
|---|---|---|
| Accept a valid proof only for the authorised model, key and policy | Met: the model files and key are pinned by hash from the signed manifest, and every proof is checked against the endpoint's own statement | K1-K3, K5 |
| Replay | Met. An answer passes only for its own request; the same question may get the same answer back, by design (K4). An update: a different manifest with the same version is refused | K37 |
| Rollback | Refused for a lower version, an older key list and an edited state. **Not stopped:** restoring a whole older copy of the store, or deleting it and applying an old update; this needs a hardware counter | K36, K38, K48; K43 open |
| Model substitution | Refused | K3, K40 |
| Key or device confusion | Refused for another device and for an unlisted or removed key | K39 |
| Malformed proofs and fields | Refused: strict parsing and one canonical encoding, fuzzed | K5, K7 |
| Stale policy and revocation | The policy comes only from the signed manifest; an older key list can't come back, and a revocation takes effect | K44, K38, K47 |
| Unauthorised updates | Refused: the root key signs the key list, and a listed key signs the manifest | K39, K41 |
| Two updates at once | Refused | K45, K46 |
| Freshness | Partly. Each answer is bound to an admitted request, and an update can't be older than the last one applied. Nothing expires, though: a device never shown a newer key list keeps trusting a revoked key | |

The AI server can't send updates at all: they are installed by the operator, from a signed bundle, while the endpoint is stopped. With no login, delivery needs a new image or offline access to the card ([Limitations](limitations.md)).

**The FlashProve backend has no signed-update path.** It reads a pins file (commitment ID, file hashes, verifier hash and settings) fixed when the endpoint starts, and refuses to start together with the update store. Carrying FlashProve's pins in a signed manifest is the obvious next step; it is not built.
