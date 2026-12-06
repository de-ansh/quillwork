from datetime import UTC, datetime

from app.services.schedule import check_schedule, upcoming_slots
from app.services.writing import PLACEHOLDER, page_text, parse_ideas, pick_topic, to_little_text, voice_examples


def test_slots_are_local_wall_clock_times_in_utc():
    now = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)  # Monday
    slots = upcoming_slots(["Tue", "Fri"], ["10:30"], "Asia/Kolkata", now, horizon_days=7)
    assert slots[:2] == [datetime(2026, 12, 1, 5, 0, tzinfo=UTC), datetime(2026, 12, 4, 5, 0, tzinfo=UTC)]  # 10:30 IST = 05:00 UTC


def test_slots_keep_local_time_across_dst():
    # New York: 10:30 is 14:30 UTC in summer (EDT) and 15:30 UTC after 1 Nov 2026 (EST)
    before = upcoming_slots(["Fri"], ["10:30"], "America/New_York", datetime(2026, 10, 26, tzinfo=UTC), 7)[0]
    after = upcoming_slots(["Fri"], ["10:30"], "America/New_York", datetime(2026, 11, 2, tzinfo=UTC), 7)[0]
    assert (before.hour, after.hour) == (14, 15)


def test_past_slots_today_are_skipped():
    now = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)  # Tue 11:30 IST
    assert upcoming_slots(["Tue"], ["10:30"], "Asia/Kolkata", now, 7)[0].date().isoformat() == "2026-12-08"


def test_check_schedule():
    assert check_schedule(["Tue"], ["10:30"], 24) is None
    assert "posting day" in check_schedule([], ["10:30"], 24) and "posting day" in check_schedule(["Tuesday"], ["10:30"], 24)
    assert "09:00" in check_schedule(["Tue"], ["25:99"], 24) and "168" in check_schedule(["Tue"], ["10:30"], 0)


def test_writing_rules_carried_over():
    assert to_little_text("Hi (there) #ai_ops @me") == "Hi \\(there\\) {hashtag|\\#|ai\\_ops} \\@me"
    assert voice_examples([("a", "a"), ("b edited", "b"), ("c", None)]) == ["b edited", "a", "c"]
    assert pick_topic(["x", "y"], {"x": "2026-01-01"}) == "y" and pick_topic([], {}) is None
    assert parse_ideas("1. One\n- Two\n\n* One\n2) Three") == ["One", "Two", "Three"]
    assert PLACEHOLDER.search("saved [X ms] today") and not PLACEHOLDER.search("no brackets")
    assert page_text("<title>T</title><script>x</script><nav>menu</nav><p>Body  text</p>") == "T\nBody text"


def test_prompts_use_real_figures_and_never_ask_for_placeholders():
    from app.services.writing import build_prompt, resume_prompt
    system, _ = build_prompt({"about": "Cut build times by 93%", "topics": ["Tooling"]}, idea="Webpack to Rspack")
    assert "Cut build times by 93%" in system and "Use the real figures" in system
    assert "Never write placeholders" in system and "[X ms]" not in system  # the old instruction invited them
    assert "Keep every concrete figure" in resume_prompt("resume text")[0]
