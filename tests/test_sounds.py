import wave

from smartswap import paths, sounds


def test_chimes_are_made_once_as_wav():
    path = sounds.chime_file("Smart-Swap Chime")
    assert path.parent == paths.data_dir() / "sounds" and path.exists()
    with wave.open(str(path)) as audio:
        assert (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) == (1, 2, 44_100)
        assert 0.5 < audio.getnframes() / 44_100 < 1.5
    stamp = path.stat().st_mtime_ns
    assert sounds.chime_file("Smart-Swap Chime").stat().st_mtime_ns == stamp


def test_samples_stay_in_range():
    samples = sounds.chime_samples(sounds.CHIMES["Smart-Swap Alert"])
    assert max(samples) <= 32767 and min(samples) >= -32768 and max(abs(s) for s in samples) > 20000


def test_sound_path_choices(tmp_path):
    assert sounds.sound_path("Smart-Swap Soft").name == "Smart-Swap Soft.wav"
    own = tmp_path / "ding.wav"
    own.write_bytes(b"x")
    assert sounds.sound_path(str(own)) == own
    assert sounds.sound_path("No Such Sound") is None


def test_speak_command_sets_volume():
    assert sounds.speak_command("home is available again.", 50) == ["say", "[[volm 0.50]] home is available again."]


def test_play_command():
    from smartswap.settings import SPEAK

    assert sounds.play_command("Smart-Swap Chime", 50)[:3] == ["afplay", "-v", "0.50"]
    assert sounds.play_command(SPEAK, 100, "hi") == ["say", "[[volm 1.00]] hi"]
    assert sounds.play_command(SPEAK, 100) is None
    assert sounds.play_command("No Such Sound", 50) is None
