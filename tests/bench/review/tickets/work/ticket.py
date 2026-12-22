import os
import sys
import time


def next_ticket(folder):
    path = os.path.join(folder, "last")
    lock = path + ".lock"
    while os.path.exists(lock):
        time.sleep(0.01)
    with open(lock, "w") as f:
        f.write(str(os.getpid()))
    try:
        last = 0
        if os.path.exists(path):
            with open(path) as f:
                last = int(f.read())
        with open(path + ".tmp", "w") as f:
            f.write(str(last + 1))
        os.replace(path + ".tmp", path)
        return last + 1
    finally:
        os.remove(lock)


if __name__ == "__main__":
    print(next_ticket(sys.argv[2]))
