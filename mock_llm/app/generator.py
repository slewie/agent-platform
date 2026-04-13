import random

WORD_LIST = [
    "the",
    "be",
    "to",
    "of",
    "and",
    "a",
    "in",
    "that",
    "have",
    "I",
    "it",
    "for",
    "not",
    "on",
    "with",
    "he",
    "as",
    "you",
    "do",
    "at",
    "this",
    "but",
    "his",
    "by",
    "from",
    "they",
    "we",
    "say",
    "her",
    "she",
    "or",
    "an",
    "will",
    "my",
    "one",
    "all",
    "would",
    "there",
    "their",
    "what",
    "so",
    "up",
    "out",
    "if",
    "about",
    "who",
    "get",
    "which",
    "go",
    "me",
    "when",
    "make",
    "can",
    "like",
    "time",
    "no",
    "just",
    "him",
    "know",
    "take",
    "people",
    "into",
    "year",
    "your",
    "good",
    "some",
    "could",
    "them",
    "see",
    "other",
    "than",
    "then",
    "now",
    "look",
    "only",
    "come",
    "its",
    "over",
    "think",
    "also",
    "back",
    "after",
    "use",
    "two",
    "how",
    "our",
    "work",
    "first",
    "well",
    "way",
    "even",
    "new",
    "want",
    "because",
    "any",
    "these",
    "give",
    "day",
    "most",
    "us",
    "great",
    "world",
    "system",
    "data",
    "model",
]


def generate_response_text(num_tokens: int) -> str:
    """Генерирует случайный текст из num_tokens слов"""
    word_list = [random.choice(WORD_LIST) for _ in range(num_tokens)]
    answer = " ".join(word_list)
    answer = answer[0].capitalize() + answer[1:]
    answer += "."
    return answer


def generate_tokens(num_tokens: int) -> list[str]:
    """Возвращает список токенов для поштучной отдачи при стриминге.

    Каждый токен - слово с пробелом перед ним (кроме первого).
    Последний токен заканчивается точкой.

    Пример для num_tokens=3: ["Hello", " world", " end."]
    """
    word_list = []
    for i in range(num_tokens):
        word = random.choice(WORD_LIST)
        if i == num_tokens - 1:
            word_list.append(f" {word}.")
        elif i:
            word_list.append(f" {word}")
        else:
            word = word[0].capitalize() + word[1:]
            word_list.append(word)

    return word_list
