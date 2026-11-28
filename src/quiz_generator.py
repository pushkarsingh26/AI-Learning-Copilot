from src.models import QuizOption
from src.study_items import study_items


def generate_quiz(topic, context=None):
    return study_items(
        topic,
        context,
        "Create five distinct MCQs. Each object has question, options (four distinct strings), and answer (exact option text).",
        QuizOption,
        5,
        "question",
    )
