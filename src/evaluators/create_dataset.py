import json
from pathlib import Path
from dotenv import load_dotenv
from langsmith import Client

load_dotenv(Path(__file__).resolve().parents[1] / '.env')
DATASET_NAME = 'insurance-rag-golden-v1'


def create_dataset():
    client = Client()
    examples = json.loads(Path(__file__).with_name('dataset.json').read_text(encoding='utf-8'))
    if client.has_dataset(dataset_name=DATASET_NAME):
        print('Dataset already exists; local edits are not automatically synchronized.')
        return
    dataset = client.create_dataset(dataset_name=DATASET_NAME, description='Insurance RAG golden evaluation dataset')
    client.create_examples(dataset_id=dataset.id, examples=examples)
    print(f'Uploaded {len(examples)} examples to {DATASET_NAME}')


if __name__ == '__main__':
    create_dataset()