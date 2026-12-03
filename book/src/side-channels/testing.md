# How we test for a leak

## Plant a known message

We cannot wait for a real attacker, so we play one. A test server (`prover/server.py`) hides a known string of bits in its behaviour, using valid proofs except when deliberately causing failures. Because we know the planted message, we can check whether an outside client can recover it.

The test server has one mode per channel:

| Mode | How it hides the next bits |
|---|---|
| `timing_bits` | Waits a little longer before replying for a 1 |
| `order_bits` | Answers a batch of concurrent requests in a chosen order |
| `fail_position` | Fails one response per block so its position carries the bits |
| `load_bits` | Times responses so a proof check runs right when another reply is due |
| `straddle_bits` | Times each response so its check either spans the previous request's release or starts just after it |

These modes change server behaviour, not the verified output values.

## Read it back from outside

An observer program (`observer/client.py`) plays the outside client. It records each reply and when it arrived, saving a trace of application-level timestamps (not raw packet-capture times). A decoder then translates those observations back into bits.

Recovering the message shows that the tested encoding worked in that run. Recovering roughly half of a random bitstring matches chance, though it does not rule out a weaker signal or a stronger decoder.

## Separate signal from noise

Small timing effects require statistics, and three tools do most of the work:

- **Permutation test.** We shuffle the bit labels and repeat the analysis to see how often shuffled data looks at least as strong. The p-value estimates that fraction, corrected for the finite number of shuffles.
- **Held-out decoder.** It learns a threshold and bit polarity on half the replies, then scores the other half. We swap halves and keep the better score, repeating that full procedure inside every shuffle so the test accounts for picking the better half.
- **Honest control.** We run the exact same analysis on a run where the server hid nothing. A signal there warns of chance, analysis bugs, or environmental noise rather than a real channel.

We also bin reply times and estimate mutual information with the planted bit. That describes the measured run, not an upper bound on what a better attacker could do.

## Decide the rules before the data

For registered timing runs, we write down the question, setup, decoder, and decision rule in the repo before collecting data (`docs/EXPERIMENT_PROTOCOL.md` and the files that follow it). That separates confirmatory tests from exploratory follow-ups.

The decision rule we reuse:

- **Leak shown** if the held-out test gives p < 0.01 and the honest control passes its separate clean-control check.
- **Not detected** if the signal test meets the pre-registered not-detected threshold.
- **Inconclusive** for anything in between.

The two thresholds are distinct, so missing "leak shown" does not automatically mean "not detected" ([Measurements](../results.md#what-fixed-release-leaves)).

## Three numbers people mix up

1. **Achieved rate:** what one specific encoder got through in one run. It shows what is possible under those conditions, not a limit on another setup.
2. **Capacity:** the maximum information rate a channel supports under a specified model (usually unknown here).
3. **Bound:** a proven ceiling on what a channel can carry under stated assumptions.

"Not detected" only applies to the first: one decoder, one sample size, one run. We have an exact combinatorial bound only for the [failure channel](failures.md). For [timing](timing.md), measurements alone cannot provide one.

## Models and measurements

The random-delay comparison is a simulation, and the timing-shift estimates combine device data with noise assumptions. Neither is a universal bound on the device.
