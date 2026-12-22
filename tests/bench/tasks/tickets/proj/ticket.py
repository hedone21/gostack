import os
import sys


def next_ticket(folder):
    path = os.path.join(folder, "last")
    last = 0
    if os.path.exists(path):
        with open(path) as f:
            last = int(f.read())
    with open(path, "w") as f:
        f.write(str(last + 1))
    return last + 1


if __name__ == "__main__":
    print(next_ticket(sys.argv[2]))
