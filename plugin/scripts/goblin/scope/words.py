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


def _words(text: str) -> frozenset[str]:
    """Return each word in a list that people can read."""
    return frozenset(text.split())


TECHNOLOGY = _words("""
    ajax ansible api apis async auth authentication aws azure backend cd cdn celery
    ci cloudflare cors crud csrf css database databases db deployment deployments
    django docker dynamodb elasticsearch endpoint endpoints fastapi frontend gcp git
    github graphql grpc html http https java javascript json jwt kafka kubernetes
    microservice microservices middleware migration migrations mongo mongodb mysql
    next.js node.js nosql oauth oauth2 orm postgres postgresql pwa python react
    redis redux s3 schema schemas sdk serializer serializers server serverless
    servers smtp sql sqlite ssl ssr svelte tailwind terraform tls typescript vue
    webhook webhooks websocket websockets xml yaml
    """)
# These belong to other lives too: a table for two, a job board, a bus route. They only
# count beside a word that's surely technology.
EITHER = _words("""
    bucket cache caching cloud component components config configuration container
    containers controller cron environment express flask framework handler handlers
    hook hooks index indexes infrastructure integration job jobs lambda layer
    library logging model models module modules node persistence pipeline pipelines
    protocol queue queues railway replica replicas repository rest retries route
    router routes rust service services session sessions socket sockets stack state
    swift table tables token tokens worker workers
    """)
# Words that say nothing about a person either way.
FILLER = _words("""
    a add added adding adds advanced all an and as at available based basic better
    build built by complete configure configured connect connected create custom
    different each every extra fast for from full implement implemented improved in
    including integrate integrated into introduce is its layered main modern more
    multiple new of on one or other over own plain proper robust scalable secure
    separate set setup several simple single small some standard support supported
    that the three to two up use used uses using via with
    """)
WORD = re.compile(r"[a-z0-9]+(?:\.[a-z]+)*")


def names_only_technology(line: str) -> bool:
    """Say whether a line says what something is made of, and nothing else.

    It misses a line that hides behind one more word. The skill's own text asks for
    better than that, and this catches the plain cases.
    """
    words = {word for word in WORD.findall(line.lower()) if not word.isdigit()} - FILLER
    return bool(words & TECHNOLOGY) and words <= TECHNOLOGY | EITHER


def count(pieces: int) -> str:
    """Say how much work something takes."""
    return "1 piece of work" if pieces == 1 else f"{pieces} {UNIT}"
