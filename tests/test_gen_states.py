from aio import gen_states


def test_generated_states_ts_is_fresh():
    assert gen_states.TARGET.read_text() == gen_states.render(), "run: python -m aio.gen_states"


def test_check_flag():
    assert gen_states.main(["--check"]) == 0
