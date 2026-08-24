"""RAGAS evaluation over the extended golden set (Session 11).

Runs the real retrieval -> generation -> citation-verification pipeline for
each golden query, then scores the result with RAGAS's four core metrics:

    faithfulness       -> is the answer grounded in the retrieved context?
    answer_relevancy   -> does the answer actually address the question?
    context_precision  -> are the retrieved chunks relevant and well-ranked?
    context_recall     -> did retrieval bring back what the reference needs?

The judge is a chat model and the embedder is `text-embedding-3-small`,
both against the project's own OPENAI_API_KEY (see app.config.Settings).
This is a batch, offline evaluation -- it makes several LLM calls per query
and is meant to run before a deploy, not on the request path.

Usage (stack up, corpus ingested, .env with OPENAI_API_KEY):

    uv run python scripts/eval_ragas.py
"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ragas import EvaluationDataset, SingleTurnSample, evaluate  # noqa: E402
from ragas.embeddings import LangchainEmbeddingsWrapper  # noqa: E402
from ragas.llms import LangchainLLMWrapper  # noqa: E402
from ragas.metrics import (  # noqa: E402
    answer_relevancy,
    context_precision,
    context_recall,
    faithfulness,
)

from app.config import get_settings  # noqa: E402
from app.database import AsyncSessionLocal  # noqa: E402
from app.generation.pipeline import run_generation_pipeline  # noqa: E402
from app.generation.rendering import render_estimate_as_text  # noqa: E402
from app.observability import log_event  # noqa: E402

GOLDEN_PATH = Path(__file__).parent.parent / "evals" / "golden_retrieval.json"
JUDGE_MODEL = "gpt-4o-mini"
METRICS = [faithfulness, answer_relevancy, context_precision, context_recall]
METRIC_NAMES = [metric.name for metric in METRICS]


async def build_dataset(queries: list[dict]) -> EvaluationDataset:
    """Run the real pipeline once per golden query and collect RAGAS's four inputs."""
    samples = []
    async with AsyncSessionLocal() as session:
        for query in queries:
            result = await run_generation_pipeline(session, query["query"], top_k=8)
            log_event(
                "ragas_case_generated",
                query_id=query["id"],
                request_id=result.request_id,
                dangling=result.citation_report.dangling_components,
                insufficient=result.citation_report.insufficient_components,
            )
            samples.append(
                SingleTurnSample(
                    user_input=query["query"],
                    response=render_estimate_as_text(result.estimate),
                    retrieved_contexts=[chunk.content for chunk in result.retrieved],
                    reference=query["ground_truth"],
                )
            )
    return EvaluationDataset(samples=samples), [q["id"] for q in queries]


def build_judge_and_embeddings():
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("Missing OPENAI_API_KEY in the environment (.env).")

    from langchain_openai import ChatOpenAI, OpenAIEmbeddings

    judge = ChatOpenAI(model=JUDGE_MODEL, api_key=settings.openai_api_key, temperature=0)
    embedder = OpenAIEmbeddings(
        model="text-embedding-3-small", api_key=settings.openai_api_key
    )
    return LangchainLLMWrapper(judge), LangchainEmbeddingsWrapper(embedder)


def print_report(scores_df, query_ids: list[str]) -> None:
    print(f"\n## RAGAS -- faithfulness, answer_relevancy, context_precision, context_recall\n")
    header = "| Query | " + " | ".join(METRIC_NAMES) + " |"
    print(header)
    print("| --- | " + " | ".join("---" for _ in METRIC_NAMES) + " |")
    for query_id, (_, row) in zip(query_ids, scores_df.iterrows()):
        values = " | ".join(f"{row[name]:.2f}" for name in METRIC_NAMES)
        print(f"| {query_id} | {values} |")

    means = " | ".join(f"{scores_df[name].mean():.2f}" for name in METRIC_NAMES)
    print(f"| **Average** | {means} |")


async def main() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    queries = golden["queries"]

    print(f"Running the retrieval + generation pipeline for {len(queries)} golden queries...")
    dataset, query_ids = await build_dataset(queries)

    print("Configuring the RAGAS judge (gpt-4o-mini) and embeddings (text-embedding-3-small)...")
    llm, embeddings = build_judge_and_embeddings()

    print("Scoring with RAGAS (this makes several judge calls per query)...")
    result = evaluate(dataset, metrics=METRICS, llm=llm, embeddings=embeddings)

    scores_df = result.to_pandas()
    print_report(scores_df, query_ids)


if __name__ == "__main__":
    asyncio.run(main())
