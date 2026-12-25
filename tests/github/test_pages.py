"""A long list comes back whole, or the run fails."""

from typing import Any

import pytest
from goblin.github.client import Client, GitHubError
from goblin.github.pages import IncompleteListError, find_first, read_all

from tests.github.fake import Answer, FakeGitHub, set_pages

ISSUES = "/repos/o/r/issues"
PAGE = ISSUES + "?per_page=100&page={}"


def issues(count: int) -> list[dict[str, Any]]:
    """Make up issues, numbered from 1."""
    return [{"id": 9000 + number, "number": number} for number in range(1, count + 1)]


@pytest.mark.parametrize("links", [True, False])
@pytest.mark.parametrize("count", [0, 1, 99, 100, 101, 200, 250])
def test_every_item_comes_back_once_and_in_order(
    fake: FakeGitHub, count: int, links: bool
) -> None:
    """It works with GitHub's link to the next page, and without it."""
    set_pages(fake, ISSUES, issues(count), links=links)

    assert read_all(Client("key", fake.url), ISSUES) == issues(count)


def test_the_question_is_repeated_on_every_page(fake: FakeGitHub) -> None:
    """Page two of closed issues is still about closed issues."""
    set_pages(fake, ISSUES, issues(150), query="state=closed&labels=a+b%26c&")

    found = read_all(Client("key", fake.url), ISSUES, state="closed", labels="a b&c")

    assert found == issues(150)


def test_a_page_that_fails_fails_the_run(fake: FakeGitHub) -> None:
    """Two good pages out of three are not a list."""
    set_pages(fake, ISSUES, issues(250))
    fake.on("GET", PAGE.format(3), Answer(502, {"message": "Bad gateway"}))

    with pytest.raises(GitHubError, match="502"):
        read_all(Client("key", fake.url), ISSUES)


def test_an_empty_page_too_early_fails_the_run(fake: FakeGitHub) -> None:
    """GitHub said there was more, so an empty page is a missing one."""
    set_pages(fake, ISSUES, issues(250))
    fake.on("GET", PAGE.format(3), Answer(body=[]))

    with pytest.raises(IncompleteListError) as caught:
        read_all(Client("key", fake.url), ISSUES)

    assert str(caught.value) == (
        "The list at /repos/o/r/issues isn't complete: page 3 is missing. "
        "Nothing was used from it. Run this again."
    )


def test_a_short_page_does_not_end_the_list(fake: FakeGitHub) -> None:
    """GitHub may leave items out of a page, so only an empty page is the end."""
    everything = issues(150)
    fake.on("GET", PAGE.format(1), Answer(body=everything[:60]))
    fake.on("GET", PAGE.format(2), Answer(body=everything[60:]))
    fake.on("GET", PAGE.format(3), Answer(body=[]))

    assert read_all(Client("key", fake.url), ISSUES) == everything


def test_a_repeated_page_fails_the_run(fake: FakeGitHub) -> None:
    """A server that ignores page numbers can't loop forever."""
    set_pages(fake, ISSUES, issues(100))
    fake.on("GET", PAGE.format(2), Answer(body=issues(100)))

    with pytest.raises(IncompleteListError, match="page 2 repeats an item"):
        read_all(Client("key", fake.url), ISSUES)


def test_an_item_twice_on_one_page_fails_the_run(fake: FakeGitHub) -> None:
    """The same item twice means another one may be missing."""
    set_pages(fake, ISSUES, [*issues(2), *issues(1)])

    with pytest.raises(IncompleteListError, match="page 1 repeats an item"):
        read_all(Client("key", fake.url), ISSUES)


def test_an_item_that_moved_to_the_next_page_fails_the_run(fake: FakeGitHub) -> None:
    """Something added meanwhile pushes an item along, even if it was edited."""
    set_pages(fake, ISSUES, issues(100))
    moved = {"id": 9100, "number": 100, "title": "edited"}
    fake.on("GET", PAGE.format(2), Answer(body=[moved]))

    with pytest.raises(IncompleteListError, match="page 2 repeats an item"):
        read_all(Client("key", fake.url), ISSUES)


def test_items_without_an_id_are_compared_whole(fake: FakeGitHub) -> None:
    """The files of a pull request have names and no ids."""
    files = [{"filename": f"{number}.py"} for number in range(120)]
    set_pages(fake, "/repos/o/r/pulls/1/files", files)

    assert read_all(Client("key", fake.url), "/repos/o/r/pulls/1/files") == files


@pytest.mark.parametrize("body", [{"message": "hello"}, None, "7"])
def test_an_answer_that_is_not_a_list_is_a_failure(
    fake: FakeGitHub, body: object
) -> None:
    """Something else is never read as an empty list."""
    fake.on("GET", PAGE.format(1), Answer(body=body))

    with pytest.raises(GitHubError, match="not a list"):
        read_all(Client("key", fake.url), ISSUES)


def test_the_first_that_fits_needs_no_more_pages(fake: FakeGitHub) -> None:
    """A long history costs one question when the newest item is the one."""
    items = [{"id": number} for number in range(250)]
    set_pages(fake, "/list", items, query="direction=desc&")
    client = Client("not-a-real-key", fake.url)

    def find(wanted: int) -> Any:
        """Look for one item, and forget the questions from before."""
        fake.received.clear()
        return find_first(
            client, "/list", lambda item: item["id"] == wanted, direction="desc"
        )

    assert (find(7), len(fake.received)) == ({"id": 7}, 1)
    assert (find(120), len(fake.received)) == ({"id": 120}, 2)
    assert (find(999), len(fake.received)) == (None, 4)


def test_a_missing_page_isnt_the_end_of_the_search(fake: FakeGitHub) -> None:
    """The item could have been on it."""
    set_pages(fake, "/list", [{"id": number} for number in range(150)])
    fake.on("GET", "/list?per_page=100&page=2", Answer(body=[]))

    with pytest.raises(IncompleteListError, match="page 2 is missing"):
        find_first(Client("not-a-real-key", fake.url), "/list", lambda _item: False)
