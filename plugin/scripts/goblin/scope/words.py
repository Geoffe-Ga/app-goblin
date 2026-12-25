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
_SOMEONE = """
    admin admins anybody anyone child children client clients colleague colleagues
    customer customers everybody everyone family friend friends guest guests he her
    him his i leader leaders manager managers me member members my nobody our owner
    owners parent parents people person player players she somebody someone staff
    student students teacher teachers team teams their them they us user users
    visitor visitors volunteer volunteers we who you your
    ask asks book books buy buys cancel cancels choose chooses click clicks copies
    copy delete deletes download downloads edit edits export exports find finds
    follow follows get gets hear hears import imports join joins keep keeps leave
    leaves listen listens look looks lose loses make makes move moves open opens pay
    pays pick picks print prints read reads remove removes reply replies save saves
    search searches see sees send sends share shares show shows sign signs start
    starts stop stops survive survives tap taps tell tells undo upload uploads watch
    watches write writes
"""
TECHNOLOGY, SOMEONE = (frozenset(text.split()) for text in (_TECHNOLOGY, _SOMEONE))
WORD = re.compile(r"[a-z0-9]+(?:\.[a-z]+)*")


def names_only_technology(line: str) -> bool:
    """Say whether a line names technology, and nobody who uses it or what they do.

    A line without a word that's surely technology always passes, so "A table for
    two" does too.
    """
    words = set(WORD.findall(line.lower()))
    return bool(words & TECHNOLOGY) and not words & SOMEONE


def count(pieces: int) -> str:
    """Say how much work something takes."""
    return "1 piece of work" if pieces == 1 else f"{pieces} {UNIT}"
