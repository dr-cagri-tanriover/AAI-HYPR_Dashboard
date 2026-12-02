import pytest

from playback import (
    DEFAULT_SPEED,
    MAX_SPEED,
    MIN_SPEED,
    Status,
    clamp_speed,
    new_playback,
    pause,
    restart,
    seconds_per_row,
    start,
    tick,
    tick_due,
)


def play_to_end(n: int):
    state = start(new_playback(n))
    seen = [state.row]
    while state.status is Status.PLAYING:
        state = tick(state)
        seen.append(state.row)
    return state, seen


def test_new_playback_shows_nothing():
    state = new_playback(5)
    assert (state.row, state.status, state.progress) == (0, Status.IDLE, 0.0)


def test_new_playback_needs_rows():
    with pytest.raises(ValueError):
        new_playback(0)


def test_tick_does_nothing_before_start():
    state = new_playback(5)
    assert tick(state) == state


def test_start_shows_row_one_and_plays():
    state = start(new_playback(5))
    assert (state.row, state.status) == (1, Status.PLAYING)


def test_rows_play_one_through_n_in_order_without_skipping():
    state, seen = play_to_end(49)
    assert seen == list(range(1, 50))
    assert (state.row, state.status) == (49, Status.FINISHED)
    assert state.progress == 1.0


def test_stays_on_final_row_after_finish():
    state, _ = play_to_end(3)
    assert tick(tick(state)) == state


def test_single_row_file_finishes_on_start():
    state = start(new_playback(1))
    assert (state.row, state.status) == (1, Status.FINISHED)


def test_pause_holds_the_row_and_start_resumes():
    state = tick(start(new_playback(10)))
    paused = pause(state)
    assert paused.status is Status.PAUSED
    assert tick(paused).row == state.row  # frozen while paused
    resumed = start(paused)
    assert (resumed.row, resumed.status) == (state.row, Status.PLAYING)
    assert tick(resumed).row == state.row + 1


def test_pause_only_applies_while_playing():
    idle = new_playback(5)
    assert pause(idle) == idle


def test_start_while_playing_does_not_change_anything():
    state = tick(start(new_playback(5)))
    assert start(state) == state


def test_restart_midway_goes_back_to_row_one():
    state = tick(tick(tick(start(new_playback(10)))))
    assert state.row == 4
    again = restart(state)
    assert (again.row, again.status) == (1, Status.PLAYING)


def test_restart_when_paused_plays_from_row_one():
    paused = pause(tick(start(new_playback(10))))
    assert (restart(paused).row, restart(paused).status) == (1, Status.PLAYING)


def test_replay_after_finish_plays_all_rows_again():
    finished, _ = play_to_end(5)
    state = restart(finished)
    seen = [state.row]
    while state.status is Status.PLAYING:
        state = tick(state)
        seen.append(state.row)
    assert seen == [1, 2, 3, 4, 5]
    assert state.status is Status.FINISHED


def test_default_speed_is_one_row_per_second():
    assert DEFAULT_SPEED == 1.0
    assert seconds_per_row(1.0) == 1.0


def test_higher_speed_means_faster_updates():
    assert seconds_per_row(2.0) == 0.5  # two rows per second
    assert seconds_per_row(4.0) == 0.25


def test_lower_speed_means_slower_updates():
    assert seconds_per_row(0.5) == 2.0  # one row every two seconds
    assert seconds_per_row(0.25) == 4.0


def test_speed_is_clamped_so_it_cannot_exceed_the_limits():
    assert clamp_speed(100) == MAX_SPEED
    assert clamp_speed(0.0) == MIN_SPEED
    assert clamp_speed(1.0) == 1.0
    assert seconds_per_row(100) == 1.0 / MAX_SPEED  # never faster than the cap


def test_tick_due_waits_for_a_full_interval():
    assert not tick_due(last_tick=100.0, now=100.2, speed=1.0)
    assert tick_due(last_tick=100.0, now=101.0, speed=1.0)
    assert tick_due(last_tick=100.0, now=100.95, speed=1.0)  # jitter tolerance


def test_tick_due_follows_the_speed():
    assert tick_due(last_tick=0.0, now=0.5, speed=2.0)
    assert not tick_due(last_tick=0.0, now=1.0, speed=0.5)
    assert tick_due(last_tick=0.0, now=2.0, speed=0.5)


def test_tick_due_uses_the_clamped_speed():
    assert not tick_due(last_tick=0.0, now=0.1, speed=100)
    assert tick_due(last_tick=0.0, now=1.0 / MAX_SPEED, speed=100)
