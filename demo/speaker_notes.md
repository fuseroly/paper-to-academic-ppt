# Speaker notes — Attention Is All You Need

## Slide 1 (s01, title) — Attention Is All You Need: the Transformer

Open with the bold claim of the title: attention alone, no recurrence or convolutions. Roadmap for the next twelve minutes: why recurrence is a bottleneck, the architecture, the translation evidence, then what is and is not established. Keep this under forty seconds.

## Slide 2 (s02, problem) — Recurrent models are sequential, blocking parallelization

Transition from the title: the question is whether we can drop recurrence. Emphasize the mechanism — each hidden state waits on the previous one, so long sequences cannot be parallelized. If asked why this matters now, longer sequences make the sequential bottleneck the dominant cost.

## Slide 3 (s03, method) — Transformer replaces recurrence with multi-head self-attention

Walk the two panels: single attention on the left, several heads in parallel on the right. The point is that attention connects all positions directly, so computation parallelizes. If asked why eight heads, it lets the model attend to different representation subspaces; the ablation later shows head count matters.

## Slide 4 (s04, method) — The full architecture stacks attention and feed-forward blocks

Point at the encoder stack on the left and the decoder on the right. Stress the masking in the decoder — it preserves the autoregressive property so generation stays causal. This is a schematic of the architecture, not a measurement; the evidence comes next.

## Slide 5 (s05, evidence) — 28.4 BLEU on WMT14 EN-DE, beating ensembles by over 2.0

Point at the bottom row of the table — the big Transformer. The takeaway is both quality and cost: it beats even ensembles while training in three and a half days. If asked about EN-FR, the table reports 41.8; note the body text quotes 41.0, a small inconsistency in the paper worth flagging honestly.

## Slide 6 (s06, evidence) — Attention lowers per-layer complexity and sequential ops

This table explains why the speedup happens: self-attention needs a constant number of sequential operations regardless of sequence length, while recurrence needs n. The trade-off is the n-squared term, which is manageable for the sentence lengths here. If asked about very long sequences, that is exactly the limitation the authors flag for future work.

## Slide 7 (s07, evidence) — Ablations confirm attention heads and components matter

Walk a couple of rows: reducing heads hurts, and removing components degrades quality. The point is that the design choices are empirically justified, not arbitrary. Be precise that these are dev-set perplexities, not the final test BLEU — do not conflate the two.

## Slide 8 (s08, evidence) — The Transformer generalizes to constituency parsing

Transition: beyond translation, the same architecture parses sentences. The takeaway is generality. If asked how it compares to task-specific parsers, point to the table rows; keep the claim to what the table actually shows.

## Slide 9 (s09, conclusion) — First attention-only transduction model, new state of the art

Land the single message: attention alone is sufficient, and it is faster and better on these translation tasks. Keep the paper's scope — these are translation and parsing results, not a claim about every task. Transition to limits before Q&A.

## Slide 10 (s10, limits) — Boundaries: tuned hyperparameters, qualitative attention views

Be upfront about the boundaries: the numbers depend on dev-set tuning and decoding choices, and the attention pictures are illustrative examples rather than quantitative evidence. The authors themselves point to non-text modalities and long inputs as future work. Offer these as honest limits rather than over-claiming.

