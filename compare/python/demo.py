"""Same scenario as src/demo.blood, on the sqlite adapter. Usage: python3 demo.py [DB_PATH]"""
import os
import sys
import tempfile

from board_core import replay
from sqlite_board import MemoryBoard, SqliteBoard
from test_board import page, post, take


def main(path):
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(path + suffix):
            os.remove(path + suffix)
    b = SqliteBoard(path)
    print(f"send a1 alice->bob        {post(b, 'alice', 'a1', 'bob', 'hello', 100)}")
    print(f"log events after send     {len(b.events())}")
    print(f"retry a1 (lost response)  {post(b, 'alice', 'a1', 'bob', 'hello', 101)}")
    print(f"log events after retry    {len(b.events())}")
    print(f"conflict a1 (new body)    {post(b, 'alice', 'a1', 'bob', 'bye', 102)}")
    print(f"log events after conflict {len(b.events())}")
    print(f"bob reads from cursor 0   {page(b, 'bob', 0, 10)}")
    print(f"bob reads from cursor 1   {page(b, 'bob', 1, 10)}")
    print(f"recipient bob acks 1      {take(b, 1, 'bob', 'seen', 103)}")
    print(f"log events after ack      {len(b.events())}")
    b.close()
    b = SqliteBoard(path)
    print("restart: reload log file")
    restarted = b
    replayed = MemoryBoard(replay(b.events()))
    print(f"bob pending view          {page(restarted, 'bob', 0, 10)}")
    print(f"bob history (include)     {page(restarted, 'bob', 0, 10, True)}")
    same = page(restarted, 'bob', 0, 10, True) == page(replayed, 'bob', 0, 10, True)
    print(f"restart equals replay     {str(same).lower()}")
    b.close()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        with tempfile.TemporaryDirectory() as d:
            main(os.path.join(d, "board.db"))
