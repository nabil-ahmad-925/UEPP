"""LangSmith evaluation of one AI step against a dataset in tests/datasets/<step>.jsonl.

This sends the dataset and model outputs to LangSmith. Whether UEPP data may leave their
environment is an open item, so the upload has to be confirmed explicitly.

    uv run python -m tests.chains.evaluate classify_node_role --confirm-upload
"""
import argparse
import importlib
import json
from pathlib import Path

from langsmith import Client

from uepp.config.settings import get_config
from uepp.core.tracing import configure_tracing
from uepp.ingestion.chains.base import ask_model
from uepp.llm.factory import ConfigLLMFactory

DATASETS = Path(__file__).resolve().parents[1] / "datasets"


def fields_match(outputs: dict, reference_outputs: dict) -> dict:
    wrong = [k for k, v in reference_outputs.items() if outputs.get(k) != v]
    return {"key": "fields_match", "score": float(not wrong), "comment": ", ".join(wrong)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step")
    parser.add_argument("--confirm-upload", action="store_true", required=True)
    step_name = parser.parse_args().step
    configure_tracing()
    step = importlib.import_module(f"uepp.ingestion.chains.{step_name}").STEP
    model = ConfigLLMFactory(get_config().models).structured(step.name, step.schema)
    examples = [json.loads(line) for line in (DATASETS / f"{step_name}.jsonl").read_text().splitlines() if line]

    client, dataset = Client(), f"uepp-{step_name}"
    if not client.has_dataset(dataset_name=dataset):
        created = client.create_dataset(dataset)
        client.create_examples(dataset_id=created.id, examples=examples)

    def target(inputs: dict) -> dict:
        result = ask_model(step, model, inputs)
        return result.output.model_dump() if result.output else {"error": result.error}

    client.evaluate(target, data=dataset, evaluators=[fields_match], experiment_prefix=step_name)


if __name__ == "__main__":
    main()
