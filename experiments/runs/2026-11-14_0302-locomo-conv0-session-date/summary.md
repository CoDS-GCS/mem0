{
  "manifest": {
    "run_name": "session-date",
    "benchmark": "locomo",
    "conversations": "0",
    "mem0_ref": "code/session-date",
    "mem0_commit": "46c6add7633cc4a4a04f9120b675c00cc1114a74",
    "experiments_commit": "971aff77d72986f6af3a9aeb9be1fd46e2080f11",
    "benchmarks_upstream_commit": "4b61c5d31b9c668a12b4f5e78064248a02c82d2b",
    "extraction_llm": "gpt-4o-mini",
    "embedder": "text-embedding-3-small",
    "answerer_model": "gpt-5",
    "judge_model": "gpt-5",
    "forward_timestamp": "1",
    "trace_enabled": "1",
    "extra_args": "",
    "started_utc": "2026-11-14T03:02:35Z",
    "trace": {
      "enabled": "1",
      "mem0_trace": {
        "present": true,
        "file": "mem0_trace.jsonl.gz",
        "events": 10091,
        "recorder_errors": 0,
        "raw_bytes": 80805123,
        "gz_bytes": 25482830
      },
      "eval_trace": {
        "present": true,
        "file": "eval_trace.jsonl.gz",
        "events": 1788,
        "recorder_errors": 0,
        "raw_bytes": 14763792,
        "gz_bytes": 2678906
      }
    },
    "docker_images": {
      "mem0": "loubna-mem0-mem0:latest (id 4f1aac11840a)",
      "qdrant": "qdrant/qdrant:latest (id 8a80c5500151)"
    },
    "docker_images_note": "image names/tags/ids captured from docker_images.txt (no longer tracked)"
  },
  "results_file": "locomo_results_20261114_060432_repaired.json",
  "results_file_mtime_utc": "2026-12-03T16:52:05Z",
  "metadata": {
    "benchmark": "locomo",
    "project_name": "locomo-conv0-session-date",
    "run_id": "3e48fbac",
    "timestamp": "20261114_060432",
    "answerer_model": "gpt-5",
    "judge_model": "gpt-5",
    "provider": "openai",
    "top_k": 200,
    "top_k_cutoffs": [
      "top_10",
      "top_20",
      "top_50",
      "top_200"
    ],
    "total_questions": 152,
    "categories": [
      1,
      2,
      3,
      4
    ],
    "repair_note": {
      "repaired_question_ids": [
        "conv0_q140",
        "conv0_q141",
        "conv0_q142",
        "conv0_q143",
        "conv0_q144",
        "conv0_q145",
        "conv0_q146",
        "conv0_q147",
        "conv0_q148",
        "conv0_q149",
        "conv0_q150",
        "conv0_q151"
      ],
      "reason": "OpenAI credits ran out mid-run: for conv0_q140 the answer/judge step failed; for conv0_q141..conv0_q151 the search embedding call also failed (returned 0 results), so answer+judge ran over empty context.",
      "method": "re-search on the UNCHANGED store (same Qdrant 'memories' collection, 771 memories under user_id=locomo_0_3e48fbac, verified identical to store_snapshot) for conv0_q141..conv0_q151 via a Mem0 server serving exactly Run C's config (mem0 commit 46c6add7, text-embedding-3-small 1536d, BM25 on); captured top-200 retrieval reused for conv0_q140 (no re-search). answer+judge regenerated at top_200/50/20/10 with Run C's prompts and gpt-5 answerer+judge, no evidence passed to the judge (matching Run C). No re-ingestion; conv0_q32 and all other questions untouched.",
      "date": "2026-12-03",
      "original_file": "locomo_results_20261114_060432.json"
    }
  },
  "metrics_by_cutoff": {
    "top_10": {
      "overall": {
        "total": 152,
        "correct": 133,
        "accuracy": 87.5,
        "avg_score": 87.5
      },
      "by_category": {
        "multi-hop": {
          "total": 32,
          "correct": 24,
          "accuracy": 75.0,
          "avg_score": 75.0
        },
        "open-domain": {
          "total": 13,
          "correct": 12,
          "accuracy": 92.3076923076923,
          "avg_score": 92.3076923076923
        },
        "single-hop": {
          "total": 70,
          "correct": 62,
          "accuracy": 88.57142857142857,
          "avg_score": 88.57142857142857
        },
        "temporal": {
          "total": 37,
          "correct": 35,
          "accuracy": 94.5945945945946,
          "avg_score": 94.5945945945946
        }
      }
    },
    "top_20": {
      "overall": {
        "total": 152,
        "correct": 131,
        "accuracy": 86.18421052631578,
        "avg_score": 86.18421052631578
      },
      "by_category": {
        "multi-hop": {
          "total": 32,
          "correct": 24,
          "accuracy": 75.0,
          "avg_score": 75.0
        },
        "open-domain": {
          "total": 13,
          "correct": 12,
          "accuracy": 92.3076923076923,
          "avg_score": 92.3076923076923
        },
        "single-hop": {
          "total": 70,
          "correct": 60,
          "accuracy": 85.71428571428571,
          "avg_score": 85.71428571428571
        },
        "temporal": {
          "total": 37,
          "correct": 35,
          "accuracy": 94.5945945945946,
          "avg_score": 94.5945945945946
        }
      }
    },
    "top_50": {
      "overall": {
        "total": 152,
        "correct": 136,
        "accuracy": 89.47368421052632,
        "avg_score": 89.47368421052632
      },
      "by_category": {
        "multi-hop": {
          "total": 32,
          "correct": 25,
          "accuracy": 78.125,
          "avg_score": 78.125
        },
        "open-domain": {
          "total": 13,
          "correct": 13,
          "accuracy": 100.0,
          "avg_score": 100.0
        },
        "single-hop": {
          "total": 70,
          "correct": 62,
          "accuracy": 88.57142857142857,
          "avg_score": 88.57142857142857
        },
        "temporal": {
          "total": 37,
          "correct": 36,
          "accuracy": 97.2972972972973,
          "avg_score": 97.2972972972973
        }
      }
    },
    "top_200": {
      "overall": {
        "total": 152,
        "correct": 141,
        "accuracy": 92.76315789473685,
        "avg_score": 92.76315789473685
      },
      "by_category": {
        "multi-hop": {
          "total": 32,
          "correct": 27,
          "accuracy": 84.375,
          "avg_score": 84.375
        },
        "open-domain": {
          "total": 13,
          "correct": 13,
          "accuracy": 100.0,
          "avg_score": 100.0
        },
        "single-hop": {
          "total": 70,
          "correct": 65,
          "accuracy": 92.85714285714286,
          "avg_score": 92.85714285714286
        },
        "temporal": {
          "total": 37,
          "correct": 36,
          "accuracy": 97.2972972972973,
          "avg_score": 97.2972972972973
        }
      }
    }
  },
  "n_questions": 152,
  "ingestion": {
    "chunks_processed": 419,
    "chunks_failed": 0
  },
  "search_latency_ms": {
    "mean": 4778.395394736842,
    "median": 580.45
  },
  "calls_by_design": {
    "answer_calls": 608,
    "judge_calls": 608,
    "mem0_add_requests": 419
  },
  "retrieved_memory_tokens_o200k_base": {
    "top_10": {
      "mean": 281.1842105263158,
      "median": 280.0
    },
    "top_20": {
      "mean": 557.4276315789474,
      "median": 566.0
    },
    "top_50": {
      "mean": 1376.4013157894738,
      "median": 1394.5
    },
    "top_200": {
      "mean": 5316.223684210527,
      "median": 5287.0
    }
  }
}
