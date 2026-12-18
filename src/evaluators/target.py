"""Adapter: configure RAG_TARGET in backend/.env to point to your existing synchronous RAG function."""
import os
from importlib import import_module
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / '.env')


def target(inputs: dict) -> dict:
    path = os.getenv('RAG_TARGET', '').strip() or 'RAG.rag_service:get_answer'
    if ':' not in path:
        raise RuntimeError('RAG_TARGET must use the format module:function.')
    module, function = path.split(':', 1)
    rag_pipeline = getattr(import_module(module), function)
    result = rag_pipeline(inputs['question'])
    if not isinstance(result, dict):
        raise TypeError('Adapt your RAG service to return a dictionary with answer, contexts, source_filenames and status.')
    output = {key: result[key] for key in ('answer', 'contexts', 'source_filenames', 'status')}
    if not isinstance(output['answer'], str) or not isinstance(output['status'], str):
        raise TypeError('answer and status must be strings')
    if output['status'] not in {'ANSWER', 'ABSTAIN'}:
        raise ValueError("status must be either 'ANSWER' or 'ABSTAIN'.")
    for key in ('contexts', 'source_filenames'):
        if not isinstance(output[key], list) or not all(isinstance(x, str) for x in output[key]):
            raise TypeError(f'{key} must be a list of strings')
    return output