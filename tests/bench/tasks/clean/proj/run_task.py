import os
import sys


def work_folder(task):
    path = os.path.join(".work", task)
    os.makedirs(path, exist_ok=True)
    return path


if __name__ == "__main__":
    print(work_folder(sys.argv[1]))
