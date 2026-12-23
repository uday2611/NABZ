from fastapi.testclient import TestClient

from nabz.config import Settings
from nabz.main import create_app


def test_deployed_host_is_accepted_and_unknown_host_rejected(tmp_path):  # type: ignore[no-untyped-def]
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'hosts.db').as_posix()}",
        allowed_hosts=["nabz-api.onrender.com"],
    )
    client = TestClient(create_app(settings))
    deployed = client.get("/health", headers={"host": "nabz-api.onrender.com"})
    assert deployed.status_code != 400
    unknown = client.get("/health", headers={"host": "evil.example.com"})
    assert unknown.status_code == 400
    local = client.get("/health", headers={"host": "127.0.0.1"})
    assert local.status_code != 400


def test_local_hosts_always_kept_and_wildcard_refused() -> None:
    hosts = Settings(allowed_hosts=["Example.onrender.com"]).allowed_hosts
    assert "example.onrender.com" in hosts and "localhost" in hosts
    try:
        Settings(allowed_hosts=["*"])
    except ValueError:
        return
    raise AssertionError("wildcard should be refused")
