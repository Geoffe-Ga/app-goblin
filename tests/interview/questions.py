"""What every message with a question in it has to be, on whichever page it stands."""

import re

# What a table says about the goblin's own recommendation.
PICKS = ("Give it", "Keep it back", "They know")
LONGEST_QUESTION = 30
LONGEST_MESSAGE = 200
FEWEST_OPTIONS, MOST_OPTIONS = 2, 4
# Words that a person who doesn't code would have to look up.
JARGON = re.compile(
    r"\b(?:admins?|api|auth\w*|back[- ]?end|crud|data(?:base)?|deploy\w*|endpoints?"
    r"|entit\w+|features?|front[- ]?end|host(?:ed|ing)|mvp|native|permissions?"
    r"|personas?|platforms?|requirements?|responsive|roles?|scal(?:e|able)|schemas?"
    r"|scope|stack|stakeholders?|storage|use[- ]cases?|users?|workflows?)\b",
    re.IGNORECASE,
)
ASKED = re.compile(r"^\*\*([^*\n]+\?)\*\*$", re.MULTILINE)
OPTION = re.compile(r"^- \*\*[A-D]\. [^*]+:\*\* .+$", re.MULTILINE)


def rows(part: str) -> list[list[str]]:
    """Return the cells of a table, without its heading."""
    lines = [line for line in part.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.split("|")[1:-1]] for line in lines[2:]]


def messages_in(example: str) -> list[str]:
    """Return what the person would see: each quoted block, without its marks."""
    blocks = re.findall(r"(?:^>.*(?:\n|\Z))+", example, re.MULTILINE)
    return [re.sub(r"^> ?", "", block, flags=re.MULTILINE) for block in blocks]


def options_in(message: str) -> list[str]:
    """Return the lettered options of a message."""
    return OPTION.findall(message)


def what_is_wrong_with(message: str) -> list[str]:
    """Name what keeps a message from being one question that's easy to weigh."""
    asked = ASKED.findall(message)
    number = len(options_in(message))
    faults = {
        "It has to ask one thing.": len(asked) != 1 or message.count("?") != 1,
        "It doesn't say where they are.": not re.search(
            r"^Question \d+ of about \d+\.", message, re.MULTILINE
        ),
        "It doesn't say what the answer decides.": " decides " not in message,
        "Its options are in the wrong order.": [line[4] for line in options_in(message)]
        != [*"ABCD"[:number]],
        "A question needs two to four options, or none.": number != 0
        and not FEWEST_OPTIONS <= number <= MOST_OPTIONS,
        "It's too long for a phone.": len(message.split()) > LONGEST_MESSAGE,
        "The question is too long.": any(
            len(text.split()) > LONGEST_QUESTION for text in asked
        ),
        "It has a word to look up.": bool(JARGON.search(message)),
    }
    return [fault for fault, found in faults.items() if found]
