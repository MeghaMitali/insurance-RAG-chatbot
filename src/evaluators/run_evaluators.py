from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / '.env')

from langsmith import Client
from .target import target
from .evaluators import ALL_EVALUATORS
from .create_dataset import DATASET_NAME


def run_evaluation():
    results = Client().evaluate(
        target, data=DATASET_NAME, evaluators=ALL_EVALUATORS,
        experiment_prefix='insurance-rag-baseline', max_concurrency=2,
        metadata={'dataset_version': 'v1'},
    )
    print(results)


if __name__ == '__main__':
    run_evaluation()