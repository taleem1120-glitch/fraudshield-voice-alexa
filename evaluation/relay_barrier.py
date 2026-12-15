"""Fail-closed checks and synchronization for synthetic relay workloads."""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


async def wait_for_ready(tasks, ready):
    """Fail promptly if a client terminates before the common release barrier."""
    def finished(_task):
        ready.put_nowait(None)

    for task in tasks:
        task.add_done_callback(finished)
    try:
        seen = set()
        for _ in tasks:
            index = await ready.get()
            require(index is not None, "client ended before release barrier")
            require(type(index) is int and 0 <= index < len(tasks), "invalid readiness index")
            require(index not in seen, "duplicate readiness index")
            seen.add(index)
        require(not any(task.done() for task in tasks), "client ended before release barrier")
    finally:
        for task in tasks:
            task.remove_done_callback(finished)
