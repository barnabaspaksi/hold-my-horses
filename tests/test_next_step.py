from coach.next_step import closing_suffix, ends_with_next_step, next_step_line


class Plain:
    name = "plain"

    def __init__(self, text: str) -> None:
        self.text = text

    def stream(self, system, messages):
        yield self.text


def test_echo_reply_already_ends_with_a_next_step(coach):
    reply = "".join(coach.reply("How do I test this?"))
    assert ends_with_next_step(reply)
    assert reply.count("Next step:") == 1


def test_a_reply_without_a_next_step_gets_one(coach):
    coach.llm = Plain("Read the handler, then stop.")
    reply = "".join(coach.reply("What should I do?"))
    stored = coach.store.recent_messages()[-1].content
    assert reply == stored
    assert reply.startswith("Read the handler, then stop.")
    assert ends_with_next_step(reply)
    assert reply.strip().splitlines()[-1].startswith("Next step:")


def test_the_closing_step_follows_the_selected_coach(coach):
    coach.planner.refresh()
    ren = next_step_line(coach.persona, coach.planner.current(), [], [])
    coach.use_pack("philosopher")
    philosopher = next_step_line(coach.persona, coach.planner.current(), [], [])
    assert ren.startswith("Next step:")
    assert philosopher.startswith("Next step:")
    assert "Tell me" in ren and "Tell me" in philosopher
    assert "Look at" not in ren and "Look at" not in philosopher
    assert ren != philosopher


def test_a_finished_next_step_is_left_alone(coach):
    text = "Look at the retry test.\n\nNext step: Run the failing test once."
    assert closing_suffix(text, coach.persona, None, [], []) == ""
