| Pipeline | Faithfulness | Relevancy | Context Recall | Context Precision |
| --- | ---: | ---: | ---: | ---: |
| naive | 0.69 | 0.75 | 0.63 | 0.88 |
| hybrid | 0.72 | 0.75 | 0.58 | 0.89 |
| hybrid_rewrite | 0.73 | 0.74 | 0.64 | 0.86 |
| hybrid_rewrite_rerank | 0.69 | 0.74 | 0.56 | 0.82 |

## Key Observations

- `hybrid_rewrite` beats `hybrid_rewrite_rerank` on both faithfulness and context recall. On this small corpus, the reranker appears to be hurting more than helping.
- `false_positive_rate = 1.0` across all pipelines. Every off-topic query retrieved something, which means the system currently has no relevance threshold.
- Context recall is the weakest metric overall. `top_k=5` is likely too few chunks to reliably cover the reference answers.
- The reranker underperforming is worth investigating. With only about 600 corpus issues, there may not be enough diversity for the cross-encoder reranker to make meaningful distinctions.


## Classifier Golden Dataset Evaluation

| Model | Accuracy | Macro F1 | Latency Per Item (ms) | Cost |
| --- | ---: | ---: | ---: | ---: |
| classical_tfidf_logreg | 0.72 | 0.715152 | 0.000000 | 0.0 |
| distilbert_finetuned | 0.76 | 0.743723 | 0.000000 | 0.0 |
| azure_openai_baseline | 0.80 | 0.802778 | 787.713604 | 0.0 |
