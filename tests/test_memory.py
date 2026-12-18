from coach.coach import build_system_prompt
from coach.domain import Message
from coach.memory import RECENT_MESSAGES, refresh_memory


class Capture:
    name = "echo"

    def __init__(self) -> None:
        self.system = ""
        self.messages: list[Message] = []

    def stream(self, system: str, messages: list[Message]):
        self.system = system
        self.messages = list(messages)
        yield "Remembered."


def test_memory_keeps_a_fact_after_it_leaves_the_recent_window(settings, coach):
    coach.store.add_message(Message(role="user", content="I decided to learn retries before the release."))
    coach.store.add_message(Message(role="assistant", content="Start with the client."))
    for index in range(RECENT_MESSAGES):
        coach.store.add_message(Message(role="user", content=f"Later question {index}"))
        coach.store.add_message(Message(role="assistant", content=f"Later answer {index}"))

    memory = refresh_memory(coach.store, coach.llm)
    assert "I decided to learn retries before the release." in memory.facts
    assert memory.covered_through > 0
    recent = [message.content for _, message in coach.store.messages_after(memory.covered_through)]
    assert "I decided to learn retries before the release." not in recent
    assert len(recent) == RECENT_MESSAGES

    prompt = build_system_prompt(coach.persona, [], [], "Mira", memory=memory)
    assert "I decided to learn retries before the release." in prompt


def test_reply_sends_memory_and_only_recent_turns(settings, coach):
    coach.store.add_message(Message(role="user", content="I prefer short explanations of backoff."))
    coach.store.add_message(Message(role="assistant", content="Noted."))
    for index in range(RECENT_MESSAGES):
        coach.store.add_message(Message(role="user", content=f"Filler {index}"))
        coach.store.add_message(Message(role="assistant", content=f"Reply {index}"))
    refresh_memory(coach.store, coach.llm)

    capture = Capture()
    coach.llm = capture
    reply = "".join(coach.reply("What should I study?"))
    assert reply.startswith("Remembered.")
    assert reply.strip().splitlines()[-1].startswith("Next step:")
    assert "I prefer short explanations of backoff." in capture.system
    sent = [message.content for message in capture.messages]
    assert "I prefer short explanations of backoff." not in sent
    assert sent[-1] == "What should I study?"
    assert coach.store.usage_summary()["turns"] == 1
