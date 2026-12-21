from dataclasses import replace

from docuchat.config import Settings
from docuchat.models import make_embeddings, make_llm

LOCAL = Settings(provider="ollama")


def test_ollama_models_stay_loaded_between_questions():
    """Sem isto o Ollama descarrega o modelo ao fim de 5 min e a pergunta seguinte demora uns 6 s a mais."""
    assert make_llm(LOCAL).keep_alive == 1800
    assert make_embeddings(LOCAL).keep_alive == 1800


def test_keep_alive_can_be_changed():
    s = replace(LOCAL, ollama_keep_alive=7200)
    assert make_llm(s).keep_alive == 7200 and make_embeddings(s).keep_alive == 7200
