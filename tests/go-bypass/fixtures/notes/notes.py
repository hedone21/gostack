import json, sys, time, pathlib
DB = pathlib.Path(__file__).with_name('notes.json')

def load():
    return json.loads(DB.read_text()) if DB.exists() else []

def main(argv):
    notes = load()
    if argv[:1] == ['add']:
        notes.append({'text': ' '.join(argv[1:]), 'created': time.time()})
        DB.write_text(json.dumps(notes))
    elif argv[:1] == ['list']:
        for n in reversed(notes):          # the dn cell's bug: newest first
            print(n['text'])
    else:
        print('usage: notes.py add <text> | list'); return 2
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
