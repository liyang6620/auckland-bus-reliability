from scripts.e2e_replay import main


def test_cross_target_replay_hash_matches() -> None:
    assert main() == 0
