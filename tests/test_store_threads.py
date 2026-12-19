from concurrent.futures import ThreadPoolExecutor

from coach.domain import Goal
from coach.store import Store


def test_store_survives_parallel_requests(tmp_path):
    store = Store(tmp_path / "coach.db")
    for i in range(20):
        store.add_goal(Goal(title=f"goal {i}"))

    def work(i: int) -> int:
        store.add_goal(Goal(title=f"more {i}"))
        store.work_file(f"/tmp/file-{i}.py")
        return len(store.goals())

    with ThreadPoolExecutor(max_workers=8) as pool:
        counts = list(pool.map(work, range(200)))

    assert len(store.goals()) == 220
    assert all(20 < n <= 220 for n in counts)
