import pytest

from app.services import agent, lab

VULNERABLE = {
    "/ftp": "<title>listing directory /ftp</title>",
    "/rest/admin/application-configuration": '{"config": {"server": {"port": 3000}}}',
    "/rest/user/login": '{"authentication": {"token": "abc", "umail": "admin@juice-sh.op"}}',
}


@pytest.fixture
def play(client, alice, engagement, monkeypatch):
    """Runs the demo to the end, approving everything, against a lab that gives these answers."""

    def play(answers, status=200):
        def answer(path, job):
            page = job.get("url", "").removeprefix("http://juice-shop:3000")
            return {"found": [], "tried": 1} if path == "/paths" else {"status": status, "body": answers.get(page, "")}

        monkeypatch.setattr(agent, "launch", agent.work)
        monkeypatch.setattr(lab, "call", answer)
        url = f"/api/engagements/{engagement['id']}"
        client.post(url + "/runs", headers=alice)
        run = client.get(url + "/runs", headers=alice).json()[0]
        assert (run["status"], run["demo"]) == ("waiting", True)
        client.post(f"/api/runs/{run['id']}/decision", json={"step": run["steps"], "approve": True}, headers=alice)
        run = client.get(url + "/runs", headers=alice).json()[0]
        assert run["status"] == "done", run["summary"]
        return run["summary"], client.get(url + "/findings", headers=alice).json()

    return play


def test_the_demo_reports_what_it_saw(play):
    summary, findings = play(VULNERABLE)
    assert {f["severity"] for f in findings} == {"critical", "medium", "low"}
    assert "3" in summary
    login = next(f for f in findings if f["severity"] == "critical")
    assert "admin@juice-sh.op" in login["evidence"]


def test_the_demo_makes_nothing_up(play):
    summary, findings = play({})
    assert findings == []
    assert "0" in summary


def test_a_very_long_proof_is_cut_and_not_lost(play):
    # The report takes 4,000 characters at most. The summary must not count a problem that was never saved.
    summary, findings = play({"/ftp": "listing directory " + "x" * 5000})
    assert (len(findings), "1 of its 3" in summary) == (1, True)


def test_an_error_page_is_no_proof(play):
    assert play(VULNERABLE, status=500)[1] == []
