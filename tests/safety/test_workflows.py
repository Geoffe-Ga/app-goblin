"""A stranger's pull request never runs with the owner's keys."""

from pathlib import Path

import pytest
import safety
from goblin.safety.workflows import Report, check_workflows

ROOT = Path(__file__).parent.parent.parent
HEAD = "${{ github.event.pull_request.head.sha }}"
RUN_HEAD = "${{ github.event.workflow_run.head_sha }}"
FROM_HERE = "github.event.pull_request.head.repo.full_name == github.repository"

# One workflow with a place for each part that decides the answer.
WORKFLOW = """\
on: {on}
{top}
jobs:
  build:
    runs-on: ubuntu-latest
    {job}
    steps:
      - uses: actions/checkout@v7
        with: {{ref: "{ref}"}}
      - run: make test
"""


def write(repo: Path, name: str, text: str) -> None:
    """Add one workflow to a repo."""
    folder = repo / ".github" / "workflows"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")


def checked(repo: Path, **parts: str) -> Report:
    """Check a repo whose one workflow has these parts."""
    usual = {"on": "pull_request_target", "top": "", "job": "", "ref": HEAD}
    write(repo, "ci.yml", WORKFLOW.format(**usual | parts))
    return check_workflows(repo)


def checked_step(repo: Path, step: str, on: str = "pull_request_target") -> Report:
    """Check a repo whose one workflow has this step in a job with keys."""
    write(repo, "ci.yml", f"on: {on}\njobs:\n  build:\n    steps:\n{step}")
    return check_workflows(repo)


def test_a_strangers_code_in_a_job_with_a_key_is_flagged(tmp_path: Path) -> None:
    """The answer names the file and the line, and what to do about it."""
    report = checked(tmp_path, job="env: {KEY: '${{ secrets.DEPLOY_KEY }}'}")

    assert report.text == (
        "Stop. A stranger's pull request could reach this repo's keys.\n"
        "- ci.yml, line 9: a job that has keys can get a pull request's code.\n"
        "Run checks on pull_request, where a stranger's code gets no keys. If the "
        "job needs them, let it start only for this repo's own pull requests, with "
        "if: github.event.pull_request.head.repo.full_name == github.repository"
    )


def test_this_repo_passes() -> None:
    """The goblin keeps its own rule.

    When this fails, a workflow here changed, and that's what needs the fix.
    """
    report = check_workflows(ROOT)

    assert not report.problems
    assert not report.unread
    assert "as far as these checks can tell" in report.text


@pytest.mark.parametrize(
    "on",
    [
        "pull_request_target",
        "[push, pull_request_target]",
        "{pull_request_target: {types: [opened]}}",
        "workflow_run",
        "issue_comment",
    ],
)
def test_every_start_that_brings_keys_counts(tmp_path: Path, on: str) -> None:
    """However the start is written."""
    assert checked(tmp_path, on=on).problems


@pytest.mark.parametrize("on", ["pull_request", "[push, pull_request]", "push"])
def test_a_start_without_keys_is_fine(tmp_path: Path, on: str) -> None:
    """This is where a stranger's code belongs."""
    assert not checked(tmp_path, on=on, job="env: {K: '${{ secrets.K }}'}").problems


@pytest.mark.parametrize(
    "ref",
    [
        HEAD,
        RUN_HEAD,
        "${{ github.head_ref }}",
        "refs/pull/${{ github.event.number }}/merge",
        "refs/pull/7/head",
        "${{ steps.find.outputs.ref }}",
        "${{ github.event.pull_request.head.sha || github.sha }}",
    ],
)
def test_a_checkout_of_anything_but_our_own_code_counts(
    tmp_path: Path, ref: str
) -> None:
    """A name that can't be judged counts as a stranger's."""
    assert checked(tmp_path, ref=ref).problems


@pytest.mark.parametrize(
    "ref",
    [
        "main",
        "${{ github.sha }}",
        "${{ github.event.pull_request.base.sha }}",
        "${{ github.event.repository.default_branch }}",
        "refs/heads/${{github.base_ref}}",
    ],
)
def test_a_checkout_of_our_own_code_is_fine(tmp_path: Path, ref: str) -> None:
    """The owner wrote it."""
    assert not checked(tmp_path, ref=ref).problems


@pytest.mark.parametrize(
    "top, job, flagged",
    [
        ("", "", True),
        ("permissions: read-all", "", False),
        ("permissions: {}", "", False),
        ("permissions: write-all", "", True),
        ("permissions: {contents: read}", "", False),
        ("permissions: {contents: read}", "permissions: {issues: write}", True),
        ("permissions: write-all", "permissions: {contents: read}", False),
        ("permissions: {}", "env: {K: '${{ secrets.K }}'}", True),
        ("permissions: {}", "env: {K: \"${{ secrets['K'] }}\"}", True),
        ("permissions: {}", "env: {K: '${{ Secrets.K }}'}", True),
        ("permissions: {}", "env: {K: '${{ toJSON(secrets) }}'}", True),
        ("permissions: {}", "env: {K: '${{ secrets.GITHUB_TOKEN }}'}", False),
        ("permissions: {}", "env: {K: no secrets here}", False),
        ("permissions: {}\nenv: {K: '${{ secrets.K }}'}", "", True),
    ],
)
def test_what_counts_as_a_key(
    tmp_path: Path, top: str, job: str, *, flagged: bool
) -> None:
    """A secret does, and so does a token that can change something."""
    assert bool(checked(tmp_path, top=top, job=job).problems) is flagged


@pytest.mark.parametrize(
    "condition, flagged",
    [
        (FROM_HERE, False),
        (f"always() && {FROM_HERE}", False),
        ("github.event.pull_request.head.repo.fork == false", False),
        ("github.event.workflow_run.event == 'push'", False),
        (f"{FROM_HERE} || github.actor == 'me'", True),
        (f"${{{{ !({FROM_HERE}) }}}}", True),
        ("github.event.workflow_run.head_branch == 'main'", True),
        ("github.event.action == 'opened'", True),
    ],
)
def test_a_condition_can_keep_strangers_out(
    tmp_path: Path, condition: str, *, flagged: bool
) -> None:
    """Only one that really does, on the job or on the step."""
    step = f'      - if: "{condition}"\n        run: gh pr checkout 7\n'

    assert bool(checked(tmp_path, job=f'if: "{condition}"').problems) is flagged
    assert bool(checked_step(tmp_path, step).problems) is flagged


@pytest.mark.parametrize(
    "command",
    [
        "gh pr checkout ${{ github.event.issue.number }}",
        "git fetch origin refs/pull/7/head",
        "git fetch origin pull/$NUMBER/head:theirs",
        "git checkout ${{ github.event.pull_request.head.sha }}",
        "git checkout ${{ github.event['pull_request'].head.sha }}",
        'git switch --detach "$THEIRS"',
        "git -C app reset --hard ${THEIRS}",
    ],
)
def test_commands_that_fetch_their_code_count(tmp_path: Path, command: str) -> None:
    """A checkout doesn't need the checkout action."""
    step = (
        f"      - env:\n          THEIRS: {HEAD}\n        run: |\n          {command}\n"
    )

    report = checked_step(tmp_path, step, on="issue_comment")

    assert "line 8: a job that has keys can get a pull request's code." in report.text


@pytest.mark.parametrize(
    "command",
    [
        "git fetch origin main",
        'echo "$THEIRS"',
        'gh pr comment "$NUMBER" --body thanks',
        'git checkout "$OURS"',
    ],
)
def test_commands_that_only_name_their_code_are_fine(
    tmp_path: Path, command: str
) -> None:
    """Reading a number or a commit's name runs nothing."""
    step = (
        f"      - env:\n          THEIRS: {HEAD}\n          OURS: main\n"
        f"        run: |\n          {command}\n"
    )

    assert not checked_step(tmp_path, step).problems


@pytest.mark.parametrize(
    "words",
    [
        "github.event.issue.title",
        "github.event.comment.body",
        "github.head_ref",
        "github.event.pull_request.head.ref",
        "github.event.workflow_run.head_branch",
        "GitHub.Event.Issue.Title",
        "github['event']['issue'].title",
        "toJSON(github.event)",
        "toJSON( github.event.issue )",
        "toJSON(github)",
        "github . event . issue . title",
        "github.event.workflow_run.pull_requests[0].head.ref",
        "github.event.workflow_run.head_commit.message",
        "github.event.commits.*.message",
        "github.event.issue.labels.*.name",
        "github.event.discussion.title",
        "contains(github.event.issue.title, 'x') && github.event.issue.title",
    ],
)
def test_their_words_in_a_script_are_flagged(tmp_path: Path, words: str) -> None:
    """A title can hold a command, and a script would run it."""
    step = f"      - run: |\n          echo hi\n          echo ${{{{ {words} }}}}\n"

    report = checked_step(tmp_path, step, on="issues")

    assert report.text == (
        "Stop. A stranger's pull request could reach this repo's keys.\n"
        "- ci.yml, line 7: a job that has keys puts a stranger's words into a "
        "script.\n"
        "Put the words in an env setting and use that in the script, in quotes. "
        "Then they stay words and can't become a command."
    )


@pytest.mark.parametrize(
    "words",
    [
        "github.event.issue.number",
        "github.event.comment.user.login",
        "github.event.workflow_run.pull_requests[0].number",
        "github.event.pull_request.base.ref",
        "github.event.repository.name",
        "contains(github.event.issue.labels.*.name, 'bug')",
        "github.actor",
        "toJSON(matrix)",
    ],
)
def test_words_that_no_stranger_picks_are_fine(tmp_path: Path, words: str) -> None:
    """A number can't hold a command, and neither can a yes or a no."""
    step = f"      - run: echo ${{{{ {words} }}}}\n"

    assert not checked_step(tmp_path, step, on="issues").problems


def test_words_split_over_lines_are_still_found(tmp_path: Path) -> None:
    """GitHub reads the whole of it, however it's laid out."""
    step = (
        "      - run: |\n          echo hi\n          echo ${{\n"
        "            github.event.issue.title }}\n"
    )

    report = checked_step(tmp_path, step, on="issues")

    assert [problem.line for problem in report.problems] == [7]


@pytest.mark.parametrize("mark", ["|", ">", ">-"])
def test_the_line_is_the_one_that_holds_the_words(tmp_path: Path, mark: str) -> None:
    """In a folded text too, where the lines become one."""
    step = (
        f"      - run: {mark}\n          echo hi\n\n"
        "          echo ${{ github.event.issue.title }}\n"
    )

    report = checked_step(tmp_path, step, on="issues")

    assert [problem.line for problem in report.problems] == [8]


@pytest.mark.parametrize(
    "command",
    [
        'git fetch origin \\\n            "$THEIRS"',
        'git \\\n            -C app \\\n            checkout "$THEIRS"',
        "gh pr \\\n            checkout 7",
    ],
)
@pytest.mark.parametrize("ending", ["\n", "\r\n"])
def test_a_command_goes_on_after_a_backslash(
    tmp_path: Path, command: str, ending: str
) -> None:
    """The shell reads both lines as one command, and so does the check."""
    step = f"      - env: {{THEIRS: '{HEAD}'}}\n        run: |\n          {command}\n"
    text = f"on: issue_comment\njobs:\n  build:\n    steps:\n{step}"
    write(tmp_path, "ci.yml", "")
    file = tmp_path / ".github" / "workflows" / "ci.yml"
    file.write_bytes(text.replace("\n", ending).encode())

    assert check_workflows(tmp_path).problems


def test_the_next_command_is_another_one(tmp_path: Path) -> None:
    """Naming a stranger's commit after a fetch gets no code."""
    step = (
        f"      - env: {{THEIRS: '{HEAD}'}}\n        run: |\n"
        "          git fetch origin main\n"
        '          echo "$THEIRS"\n'
    )

    assert not checked_step(tmp_path, step).problems


def test_a_script_for_the_github_action_counts_too(tmp_path: Path) -> None:
    """Its script runs with the same keys."""
    step = (
        "      - uses: actions/github-script@v9\n        with:\n"
        "          script: console.log('${{ github.event.issue.title }}')\n"
    )

    assert [problem.line for problem in checked_step(tmp_path, step).problems] == [7]


def test_a_workflow_called_by_another_is_checked(tmp_path: Path) -> None:
    """The keys come along to the workflow that's called."""
    call = "    uses: ./.github/workflows/{}\n    secrets: inherit\n"
    first = "on: pull_request_target\njobs:\n  go:\n" + call.format("middle.yml")
    write(tmp_path, "first.yml", first)
    middle = "on: workflow_call\njobs:\n  go:\n" + call.format("ci.yml")
    middle += "  again:\n" + call.format("middle.yml") + "  gone:\n"
    middle += call.format("missing.yml")
    write(tmp_path, "middle.yml", middle)

    report = checked(tmp_path, on="workflow_call")

    assert [(problem.file, problem.line) for problem in report.problems] == [
        ("ci.yml", 9)
    ]


def test_a_call_that_keeps_strangers_out_brings_nothing(tmp_path: Path) -> None:
    """The condition on the caller protects what it calls."""
    write(
        tmp_path,
        "first.yml",
        f"on: pull_request_target\njobs:\n  go:\n    if: {FROM_HERE}\n"
        "    uses: ./.github/workflows/ci.yml\n",
    )

    assert not checked(tmp_path, on="workflow_call").problems


def call(repo: Path, name: str, on: str, uses: str, given: str) -> None:
    """Add a workflow that calls another one and hands it something."""
    write(
        repo,
        name,
        f"on: {on}\njobs:\n  go:\n    uses: ./.github/workflows/{uses}\n"
        f"    with:\n      Given: {given}\n",
    )


def called_with(repo: Path, given: str, command: str) -> list[tuple[str, int]]:
    """Check a workflow that runs a command, called with something."""
    call(repo, "first.yml", "issues", "ci.yml", given)
    step = f"      - run: |\n          echo hi\n          {command}\n"
    report = checked_step(repo, step, on="workflow_call")
    return [(problem.file, problem.line) for problem in report.problems]


@pytest.mark.parametrize(
    "used",
    [
        "inputs.given",
        "Inputs . Given",
        "inputs['given']",
        "format('{0}', inputs.given)",
        "toJSON(inputs)",
        "inputs.*",
    ],
)
def test_their_words_are_followed_into_a_called_workflow(
    tmp_path: Path, used: str
) -> None:
    """The call hands them on, and the script there would run them."""
    given = "about ${{ github.event.issue.title }}"

    problems = called_with(tmp_path, given, f"echo ${{{{ {used} }}}}")

    assert problems == [("ci.yml", 7)]


@pytest.mark.parametrize(
    "given, used",
    [
        ("a fixed word", "inputs.given"),
        ("${{ github.event.issue.number }}", "inputs.given"),
        ("${{ github.event.issue.title }}", "inputs.other"),
        ("${{ github.event.issue.title }}", "inputs['other']"),
        ("${{ github.event.issue.title }}", "contains(inputs.given, 'bug')"),
        ("${{ github.event.issue.title }}", "steps.inputs.given"),
    ],
)
def test_a_call_that_hands_on_no_strangers_words_is_fine(
    tmp_path: Path, given: str, used: str
) -> None:
    """A number, a fixed word and a yes or a no can't hold a command."""
    assert not called_with(tmp_path, given, f"echo ${{{{ {used} }}}}")


@pytest.mark.parametrize("mark", ["|", ">"])
def test_an_input_over_two_lines_moves_no_line(tmp_path: Path, mark: str) -> None:
    """What's put in its place is as many lines long."""
    call(tmp_path, "first.yml", "issues", "ci.yml", "${{ github.event.issue.title }}")
    step = (
        f"      - run: {mark}\n          echo ${{{{ inputs\n            .given }}}}\n"
        "          echo ${{ inputs.given }}\n"
    )

    report = checked_step(tmp_path, step, on="workflow_call")

    assert [problem.line for problem in report.problems] == [6, 8]


def test_their_code_is_followed_too(tmp_path: Path) -> None:
    """A commit's name is no command, but checking it out gets their code."""
    command = "git checkout ${{ inputs.given }}"

    assert called_with(tmp_path, HEAD, command) == [("ci.yml", 6)]
    assert not called_with(tmp_path, "main", command)


def test_words_are_followed_through_every_call(tmp_path: Path) -> None:
    """Also when a workflow comes back to itself, or two of them call one."""
    title = "${{ github.event.issue.title }}"
    again = "${{ inputs.given }}"
    call(tmp_path, "first.yml", "issues", "b.yml", title)
    call(tmp_path, "z.yml", "issues", "b.yml", "a fixed word")
    call(tmp_path, "b.yml", "workflow_call", "c.yml", again)
    call(tmp_path, "c.yml", "workflow_call", "b.yml", again)
    with (tmp_path / ".github/workflows/c.yml").open("a", encoding="utf-8") as file:
        file.write(f"  run:\n    steps:\n      - run: echo {again}\n")

    problems = check_workflows(tmp_path).problems

    assert [(problem.file, problem.line) for problem in problems] == [("c.yml", 9)]


def test_a_value_that_is_used_when_none_is_given_counts(tmp_path: Path) -> None:
    """The called workflow can pick a stranger's words by itself."""
    call(tmp_path, "first.yml", "issues", "ci.yml", "a fixed word")
    title = "${{ github.event.issue.title }}"
    step = "      - run: echo ${{ inputs.about }}\n"
    on = f"{{workflow_call: {{inputs: {{about: {{default: '{title}'}}}}}}}}"

    assert checked_step(tmp_path, step, on=on).problems


def test_a_file_that_cannot_be_read_is_not_a_yes(tmp_path: Path) -> None:
    """The others are still checked, and the person hears which one wasn't."""
    write(tmp_path, "a.yaml", "on: &start push\n")
    write(tmp_path, "b.yml", "")
    (tmp_path / ".github/workflows/b.yml").write_bytes(b"\xff")

    report = checked(tmp_path, on="push")

    assert report.text == (
        "Not checked, so read these yourself:\n"
        "- a.yaml, line 1 has an anchor, a tag or another rare mark.\n"
        "- b.yml isn't readable text."
    )


@pytest.mark.parametrize("text", ["", "on: push", "jobs: {a: b}", "on: issues\njobs:"])
def test_a_workflow_with_parts_missing_is_no_trouble(tmp_path: Path, text: str) -> None:
    """GitHub won't run it, and the check doesn't fall over it."""
    write(tmp_path, "ci.yml", text)

    assert not check_workflows(tmp_path).problems


@pytest.mark.parametrize(
    "text, code, answer",
    [
        ("on: push", 0, "Checked 1 workflow."),
        ("on: &a push", 3, "Not checked"),
        (WORKFLOW.format(on="issue_comment", top="", job="", ref=HEAD), 1, "Stop."),
        (None, 0, "There are no workflows here."),
    ],
    ids=["fine", "unread", "problem", "none"],
)
def test_the_command_answers_with_its_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    text: str | None,
    code: int,
    answer: str,
) -> None:
    """A script can stop on the answer."""
    if text is not None:
        write(tmp_path, "ci.yml", text)

    assert safety.main(["workflows", "--repo", str(tmp_path)]) == code
    assert answer in capsys.readouterr().out
