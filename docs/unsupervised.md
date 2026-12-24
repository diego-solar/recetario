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

- **Shuffled content.** Ingredients, techniques, or words are swapped between recipes. Each recipe keeps its length and each item keeps its frequency. For the text, whole steps and titles are swapped. It asks whether the combinations matter.
- **One blob.** The principal components are shuffled independently. The spread in each direction stays and the groups go. It asks whether there are clusters, or only a cloud that any method will cut into pieces.

The number of clusters is chosen again inside every shuffle, so the real data gets no advantage from that choice.
