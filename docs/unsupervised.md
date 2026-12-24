# Unsupervised exploration

Do the recipes fall into natural groups that the app could use? Earlier tests on the private collection said "barely". This is a second attempt with representations that had not been tried, and with pass marks written before running anything.

## Pass marks

They live in [`marks.toml`](../src/recetario/explore/marks.toml), committed before the code that computes the scores. A candidate passes only if it meets every mark.

| Mark | Clusters | Topics | Why this value |
| --- | --- | --- | --- |
| Better than shuffled data | p < 0.05 after Holm, against two baselines | the same, one baseline | 11 candidates are tried, so one would look good by luck |
| By a useful margin | silhouette ≥ 0.10 over the shuffled median | held-out NPMI ≥ 0.10 over it | The earlier k-means beat shuffled data by about 0.02 to 0.05, which was real but useless |
| Repeats across halves | median ARI ≥ 0.70 | half of the top 10 words shared | The earlier best was 0.61 |
| Repeats more than noise does | above the 95th percentile of shuffled data | the same | Few, large clusters can look stable by chance |
| Leaves few dishes out | ≥ 80% assigned | ≥ 80% have a clear first topic | The earlier density method left out 46% |
| Useful shape | ≥ 4 clusters, none over 40% | the same | "One big group and leftovers" is not a way to browse |
| Says something new | AMI with `kind` ≤ 0.60 | the same | The app already filters by type of dish |

Passing earns a blind test with a person, not a feature. The earlier "similar dishes" list reached that stage and tied with random (7 of 20 each).

## Baselines

- **Shuffled content.** Ingredients or techniques are swapped between recipes. Each recipe keeps its length and each item keeps its frequency. For the text and the topics, whole steps are swapped, and for the text also the titles. It asks whether the combinations matter.
- **One blob.** The principal components are shuffled independently. The spread in each direction stays and the groups go. It asks whether there are clusters, or only a cloud that any method will cut into pieces.

A candidate has to beat both. Topics only have the first. The number of clusters is chosen again inside every shuffle, so the real data gets no advantage from that choice.

**One change after the marks were committed.** The plan was to swap single words for the topics. The noise control then beat that baseline by more than the required margin, because the words of one step always appear together. A set phrase such as "fuego bajo" would have looked like a theme. The topics now swap whole steps, which is harder to beat. No mark changed, and no real recipe had been read.

## Candidates

Eleven, and Holm counts them all.

| Representation | What it is | Methods |
| --- | --- | --- |
| Text | Title and steps in a multilingual sentence model (`paraphrase-multilingual-MiniLM-L12-v2`). Each step is embedded alone, because the model cuts texts at 128 tokens | k-means, Ward, HDBSCAN |
| Techniques | Which of the techniques in [`tecnicas.toml`](../src/recetario/explore/tecnicas.toml) appear in the steps, weighted by rarity | the same |
| Ingredient vectors | The names in the same model, averaged by rarity, so that similar ingredients can count as similar. Water, salt, and oil are left out | the same |
| Step words | The words of the steps without the ingredient names, whose themes were already tested | NMF, LDA |

Only the most complete recipe of each dish enters. Otherwise the versions of a dish would form easy clusters of their own and sit in both halves of the split. The other versions are used as an outside check: the report says how often they fall in the cluster of their dish, next to chance. That number has no mark.

## Run it on the real collection

On the computer that has `private/`:

```
pip install -e .[explore]
python -m recetario.explore private
```

The first run downloads the model (about 0.2 GB) from Hugging Face. After that it needs no network, no key, and no GPU. The recipes never leave the computer. It writes three files to `private/explore/`, which git ignores:

| File | Content |
| --- | --- |
| `report.md` | The table with the verdicts. Only numbers, so it can be shared |
| `results.json` | The same numbers with the protocol that produced them |
| `groups.md` | The titles in each group, and the steps where no technique was recognized. **Private** |

Read them in this order:

1. If the techniques are "not testable", fewer than 90% of the dishes have two recognized techniques. Extend `tecnicas.toml` from the list at the end of `groups.md`, before looking at the scores, and run it again.
2. Read the verdicts in `report.md`. "fails" names the marks that were not met.
3. If nothing passes, that is the answer. Changing a mark or adding methods until one passes would only find luck.
4. If something passes, the next step is the blind test with a person.

`--shuffles 20` gives a quick look, without a verdict. `--jobs` limits the processes.

## Controls

`python -m recetario.explore control --strength 0.8` runs the same test on 150 artificial recipes mixed from six invented families. Each part comes from the recipe's own family with that probability, and otherwise from any. They check that the marks can be met and that noise does not meet them.

| Strength | Beat shuffled data (p) | Meet every mark | Best split-half ARI of the clusters |
| --- | --- | --- | --- |
| 0, only noise | 0 of 11 | 0 of 11 | 0.49 |
| 0.5 | 3 of 11 | 0 of 11 | 0.49 |
| 0.8 | 11 of 11 | 1 of 11 (NMF) | 0.67 |
| 1, obvious | 11 of 11 | 8 of 11 | 0.98 |

Two lessons for reading the real result:

- **The marks are strict.** At 0.8 every candidate notices the families, and all but NMF fail on stability. So "fails: stable" means that the groups are too loose to show in an app. It does not mean that there is no structure. The column `p (Holm)` answers that other question.
- **Noise alone reaches a split-half ARI of 0.49** when its parts repeat, as they do here. That is inside the 0.34 to 0.61 of the earlier k-means, although the setups differ.

These are single runs, one per strength. The controls have one `kind`, so they do not test that mark.

## Demo run: a check of the pipeline only

`python -m recetario.explore demo` runs the whole protocol on the 20 invented recipes (15 dishes and 5 other versions). All 11 candidates ran and the three files were written. The report gives no verdict, by design: the recipes are invented, and halves of 7 dishes cannot show anything. Even so, no candidate beat its shuffled baseline (every adjusted p is 1.00). **This says nothing about the real collection.**

A full run took 2 to 5 minutes on 4 cores. Expect longer on the 2-core desktop, where it has not been run.

## Limits

- The technique list was written without seeing the real steps. Captions in other languages do not matter, because the extracted steps are in Spanish, but unusual verbs will be missed.
- The sentence model is small and general. Its idea of similar ingredients is about words and not flavor.
- The text contains the ingredients too, so its clusters may follow them.
- With about 150 dishes, each half has about 75. Groups of fewer than 8 or so are hard to repeat, even if they are real.
