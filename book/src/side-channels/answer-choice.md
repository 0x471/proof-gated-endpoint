# Choosing among valid answers

## Why our test model has no such channel

Our test models are deterministic, so each encoded input has only one valid output. Under FlashProve, the endpoint pins the exact-match policy file, meaning each accepted token must be the model's top-scoring token rather than a tolerated alternative (`docs/FLASHPROVE_BINDING.md`). Under our proof and binding assumptions, the server cannot substitute another output. That removes the server's choice of output content (though not information already encoded in the approved model itself). All measurements in this book cover that deterministic setting.

## Why real language models are different

A language model assigns probabilities to candidate next tokens. After "The weather today is", it might rank "nice", then "sunny", then "lovely". Sampling draws randomly from that distribution, while greedy decoding always takes the top token.

A compromised server could emit the most likely token for a `0` and the second most likely for a `1`. Simple schemes like that distort the distribution, while smarter encodings can look indistinguishable from normal sampling. Any verification check that accepts multiple outputs leaves room for this channel. Closing it requires proving exact sampling from fixed, server-independent randomness.

## Every source of freedom must be pinned

To close this channel, **the proof must fix the exact output** for the given input and settings. Every source of freedom needs to be handled separately:

| Source of freedom | How to remove it |
|---|---|
| Random token choice | Use trusted randomness bound to the request with fixed decoding settings and retry controls, or enforce greedy decoding with explicit tie-breaking |
| Small GPU floating-point differences | Specify exact arithmetic (an integer-quantized model is one route, though it changes the computation being approved) |
| Verification tolerances | Check whether multiple distinguishable outputs can pass and be chosen by an attacker (tolerance alone does not automatically create a usable channel) |
| Where generation stops | Include the stopping rule inside the proof |
| Which valid proof is sent | Discard proof bytes and hashes at the boundary, since randomised proofs can vary even for the same output |

## What exists today

Zero-knowledge machine learning (zkML) systems make very different claims about output choice. The table below summarises each project's own documentation. Aside from running FlashProve's pinned verifier under exact match, we have not audited or run these systems.

| System | Output rule described | Weight privacy claimed | Limit of that claim |
|---|---|---|---|
| [FlashProve][flashprove] | Top token under exact match (a separate tolerance policy accepts alternatives) | Yes, with declared disclosures | Covers only the checked token range, does not cover sampling, and leaves reply-end checks external |
| [DeepProve][deepprove] | Computation through next-token argmax | Yes | README does not establish externally fixed sampling |
| [zkLLM][zkllm] (Sun et al., 2024) | Model computation (sampling is described, not proved from fixed randomness) | Yes | Does not demonstrate closing sampling choice |
| [Sable][sable] | Greedy or sampled, fixed by statement inputs | No | Caller must fix all inputs, including nonce and policy |
| [VerInf][verinf] | Bounds unexplained information in observed output | Yes | Bounds residual information rather than enforcing one exact output |

- [Rinberg et al. (2025)](https://arxiv.org/abs/2511.02620) require trusted randomness bound to the request with no attacker control over seeds, settings, or retries. [Token-DiFR](https://arxiv.org/abs/2511.20621) checks outputs against a same-seed reference despite numerical drift, which is a statistical check rather than a cryptographic proof.
- Sable derives its seed from a client nonce, model commitment, prompt, and settings. Fixing those inputs removes later seed choice, though it does not make a colluding client trustworthy. Its integer model differs from floating-point serving, proofs are large, and accumulated proofs can leak weights.
- FlashProve's [limits][flashlimits] separate exact match from its weaker tolerance policy, distinguish protocol theorems from implementation, and leave coverage and stopping-rule checks to the caller. DeepProve's README describes next-token argmax, which alone does not guarantee every serving choice is pinned.
- VerInf reports a per-token bound on unexplained information rather than a per-word bound. Its README notes it is an unaudited prototype and warns that deployments must account for repeated attempts to get favourable proof challenges.

None of these descriptions establishes a deployed, weight-private system that closes every sampling choice against our threat model (though that is a limit of this survey, not proof that none exists).

Petrie, Muhlhauser, and Drotos (2026) require fixed intermediate computations when proving predicted output probabilities so a prover cannot distort probabilities to understate unexplained information. Their phrase "zero prover freedom" refers to that calculation rather than requiring every permitted output to be deterministic.

## A different problem: the model hides messages itself

Sometimes the hidden message comes from the model itself rather than the server's serving choices. [Karpov et al. (2025)](https://arxiv.org/abs/2505.03439) observed basic steganographic capabilities in tested models that improved sharply with explicit guidance.

In that case, the secret is already part of an approved output. Because the output matches the pinned computation, the proof verifies and the endpoint must release it. Catching a misaligned model hiding secrets in its own outputs requires model evaluation or output monitoring, which sits outside this endpoint's scope ([Limitations](../limitations.md)).

## Where this leaves our results

Our timing, ordering, and failure results assume deterministic models and sound request binding. Extending them to real sampling LLMs also requires pinning or bounding output choice, which this prototype does not test.

[flashprove]: https://github.com/anthropics/FlashProve/blob/9e2bdd8ff5bf9c62f18263d7dac189b0400b260c/README.md
[flashlimits]: https://github.com/anthropics/FlashProve/blob/9e2bdd8ff5bf9c62f18263d7dac189b0400b260c/docs/limits.md
[deepprove]: https://github.com/Lagrange-Labs/deep-prove/blob/9d1a53e2ef49ffa2c902b8689cd3c58057a4e662/README.md
[zkllm]: https://arxiv.org/abs/2404.16109
[sable]: https://github.com/moonmath-ai/Sable/blob/0bc6b549afef2f8eb9b8bc4c2f24d6e554dbaacb/README.md
[verinf]: https://github.com/JamesPetrie/VerInf/blob/7947bb9a6c7ec86ea97927c76370b3920b6269f6/README.md
