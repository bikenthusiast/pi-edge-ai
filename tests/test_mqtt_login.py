"""Where the broker login comes from, and what happens when it is refused."""

from __future__ import annotations

import pytest

from edge.config import ConfigError
from edge.events import publisher
from edge.events.publisher import MqttPublisher, NullPublisher, load_login
from edge.gesture import run

SECRET = "s3cret-value"


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "mqtt.env"
    path.write_text(f"MQTT_USERNAME=edge-pi5\nMQTT_PASSWORD={SECRET}\n", "utf-8")
    path.chmod(0o600)
    return tmp_path


def test_login_from_the_file(config):
    assert load_login(env={}, config_dir=config) == ("edge-pi5", SECRET)


def test_environment_wins_as_a_pair(config):
    env = {"MQTT_USERNAME": "other", "MQTT_PASSWORD": "pw"}
    assert load_login(env=env, config_dir=config) == ("other", "pw")
    # Not "other" with the password from the file.
    with pytest.raises(ConfigError, match="MQTT_PASSWORD missing in the environment"):
        load_login(env={"MQTT_USERNAME": "other"}, config_dir=config)


def test_without_a_login_the_connection_is_anonymous(tmp_path):
    assert load_login(env={}, config_dir=tmp_path) == (None, None)


def test_open_or_incomplete_files_are_refused_without_showing_the_password(config):
    path = config / "mqtt.env"
    path.chmod(0o644)
    with pytest.raises(ConfigError, match="chmod 600") as error:
        load_login(env={}, config_dir=config)
    assert SECRET not in str(error.value)
    path.chmod(0o600)
    path.write_text(f"MQTT_PASSWORD={SECRET}\n", "utf-8")
    with pytest.raises(ConfigError, match="MQTT_USERNAME missing") as error:
        load_login(env={}, config_dir=config)
    assert SECRET not in str(error.value)


def test_no_host_needs_no_login(monkeypatch):
    monkeypatch.setattr(publisher, "load_login", lambda: pytest.fail("not needed"))
    assert isinstance(publisher.open_publisher(None, 1883, device="d"), NullPublisher)


def test_command_uses_the_file_and_explains_a_bad_one(config, monkeypatch, capsys):
    seen = {}
    monkeypatch.delenv("MQTT_USERNAME", raising=False)
    monkeypatch.delenv("MQTT_PASSWORD", raising=False)
    monkeypatch.setattr(publisher, "CONFIG_DIR", config)
    monkeypatch.setattr(publisher, "MqttPublisher",
                        lambda *_, **fields: seen.update(fields) or NullPublisher())
    command = ["--mqtt-host", "localhost", "--db", str(config / "e.db")]
    assert run.main(command) == 0
    assert (seen["username"], seen["password"]) == ("edge-pi5", SECRET)
    assert SECRET not in "".join(capsys.readouterr())

    (config / "mqtt.env").chmod(0o644)
    assert run.main(command) == 1
    assert "chmod 600" in capsys.readouterr().err


class _Client:
    def __getattr__(self, _name):
        return lambda *_, **__: self

    def wait_for_publish(self, timeout):
        raise RuntimeError("not connected")


class _Refused:
    is_failure = True

    def __str__(self):
        return "Not authorized"


class _Accepted:
    is_failure = False


def test_refused_login_is_said_once(capsys):
    client = _Client()
    pub = MqttPublisher("broker", device="d", username="u", password=SECRET,
                        client=client)
    for _ in range(3):
        pub._on_connect(client, None, None, _Refused())
    error = capsys.readouterr().err
    assert error.count("Not authorized") == 1
    pub.close()
    assert "never connected" in capsys.readouterr().err
    assert SECRET not in error


def test_no_warning_after_a_successful_connection(capsys):
    client = _Client()
    pub = MqttPublisher("broker", device="d", client=client)
    pub._on_connect(client, None, None, _Accepted())
    pub.close()
    assert capsys.readouterr().err == ""
