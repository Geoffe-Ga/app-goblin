"""Keep the slider in words that someone who has never built an app can use.

A size says what a person could do or see. "Redis and a job queue" says only what
it's made of, so nobody can choose it with their app in mind.
"""

import re

# What the slider counts in, and what that means.
UNIT = "pieces of work"
UNIT_MEANS = (
    "A piece of work is one small change that's built, checked and added to the app by "
    "itself."
)
# The slider opens on this many features, in the order of the spec.
MATTER_MOST = 5
_TECHNOLOGY = """
    ajax ansible api apis async auth authentication aws azure backend cd cdn celery
    ci cloudflare cors crud csrf css database databases db deployment deployments
    django docker dynamodb elasticsearch endpoint endpoints fastapi frontend gcp git
    github graphql grpc html http https java javascript js json jwt kafka kubernetes
    microservice microservices middleware migration migrations mongo mongodb mysql
    next.js node.js nosql oauth oauth2 orm postgres postgresql pwa python react
    redis redux s3 schema schemas sdk serializer serializers server serverless
    servers smtp sql sqlite ssl ssr svelte tailwind terraform tls typescript vue
    webhook webhooks websocket websockets xml yaml
"""
# Someone who does it, or what they do. One of these beside the technology is enough.
# Words that a list of setup work uses too, like "start", "show" and "for you", aren't.
_SOMEONE = """
    admin admins anybody anyone child children client clients colleague colleagues
    customer customers everybody everyone family friend friends guest guests he her
    him his leader leaders manager managers member members nobody owner owners
    parent parents people person player players she somebody someone staff student
    students teacher teachers team teams their them they user users visitor visitors
    volunteer volunteers who
    ask asks book books buy buys cancel cancels choose chooses click clicks copies
    copy delete deletes download downloads edit edits export exports hear hears
    import imports join joins listen listens lose loses open opens pay pays pick
    picks print prints read reads remove removes reply replies search searches see
    sees send sends share shares sign signs survive survives tap taps tell tells
    undo upload uploads watch watches write writes
"""
TECHNOLOGY, SOMEONE = (frozenset(text.split()) for text in (_TECHNOLOGY, _SOMEONE))
# Whoever something is for doesn't say what they could do with it.
FOR_SOMEONE = re.compile(r"\bfor (?:(?:all|any|each|every|our|the|your) )?\w+")
WORD = re.compile(r"[a-z0-9]+(?:\.[a-z]+)*")


def names_only_technology(line: str) -> bool:
    """Say whether a line names technology, and nobody who uses it or what they do.

    A line without a word that's surely technology always passes, so "A table for
    two" does too. It can be wrong both ways: "A Docker image that the team runs"
    passes, and "A database of plants" doesn't.
    """
    words = set(WORD.findall(FOR_SOMEONE.sub("", line.lower())))
    return bool(words & TECHNOLOGY) and not words & SOMEONE


def count(pieces: int) -> str:
    """Say how much work something takes."""
    return "1 piece of work" if pieces == 1 else f"{pieces} {UNIT}"
