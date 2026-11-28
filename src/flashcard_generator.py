from src.models import FlashcardResponse
from src.study_items import study_items


def generate_flashcards(topic):
    return study_items(
        topic,
        None,
        "Create ten distinct flashcards with front and back string fields.",
        FlashcardResponse,
        10,
        "front",
    )
