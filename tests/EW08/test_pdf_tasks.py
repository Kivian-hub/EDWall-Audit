from threading import Event

import pytest

from tectum.audit.pdf_tasks import ReviewTasks


def test_review_stays_private_and_rejects_repeated_writes():
    started, release = Event(), Event()
    tasks = ReviewTasks()

    def finish():
        started.set()
        assert release.wait(5)
        return {"state": "checked", "version": 2}

    try:
        submission = tasks.start("document", "first", finish)
        assert started.wait(2)
        ticket = submission["ticket"]
        assert tasks.status("document", "first", ticket) == submission
        assert tasks.status("elsewhere", "first", ticket) is None
        assert tasks.status("document", "second", ticket) is None
        with pytest.raises(ValueError, match="STALE_PDF_REVIEW"):
            tasks.start("document", "second", finish)
        with pytest.raises(ValueError, match="STALE_PDF_REVIEW"):
            with tasks.writing("document"):
                pytest.fail("concurrent write")
        with tasks.writing("other"):
            with pytest.raises(ValueError, match="STALE_PDF_REVIEW"):
                tasks.start("other", "second", finish)
    finally:
        release.set()
        tasks.close()
    assert tasks.status("document", "first", ticket) == {"state": "checked", "version": 2}
    assert tasks.status("document", "second", ticket) is None


def test_bounded_review_workers_and_failure_receipts():
    started, release = Event(), Event()
    tasks = ReviewTasks(capacity=1)

    def fail():
        started.set()
        assert release.wait(5)
        raise ValueError("private data")

    try:
        ticket = tasks.start("one", "owner", fail)["ticket"]
        assert started.wait(2)
        with pytest.raises(ValueError, match="WORKER_ACTIVE"):
            tasks.start("two", "owner", fail)
    finally:
        release.set()
        tasks.close()
    assert tasks.status("one", "owner", ticket) == {"error": "INVALID_PDF_REVIEW"}
    with tasks.writing("one"):
        pass
