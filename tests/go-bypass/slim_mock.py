"""A scripted stand-in for POST /v1/messages, so that `claude -p` runs with no model and no cost.

A script is a dict {'main': [turn, ...], 'sub': [turn, ...] or f(system+first message)}; a turn is a list of blocks:
('text', str) or ('tool', name, input). Main requests take the main turns in order, then 'done'.
A request is from a subagent if its system text holds SUB_MARK or its first message holds SUB_MARK
(the dry T3 arm and the H1 prompts put it there); its turn number is the number of assistant messages
it already holds. Every request is logged, so a caller can check what the model would have seen.
"""
import http.server, itertools, json, threading

SUB_MARK = 'SLIM-SUBAGENT'


def _events(i, model, blocks):
    out = []
    def ev(t, **d): out.append(f'event: {t}\ndata: {json.dumps(dict(type=t, **d))}\n\n')
    ev('message_start', message=dict(id=f'msg_{i}', type='message', role='assistant', model=model, content=[],
                                     stop_reason=None, usage=dict(input_tokens=10, output_tokens=1)))
    for k, b in enumerate(blocks):
        if b[0] == 'text':
            ev('content_block_start', index=k, content_block=dict(type='text', text=''))
            ev('content_block_delta', index=k, delta=dict(type='text_delta', text=b[1]))
        else:
            ev('content_block_start', index=k, content_block=dict(type='tool_use', id=f'toolu_{i}_{k}', name=b[1], input={}))
            ev('content_block_delta', index=k, delta=dict(type='input_json_delta', partial_json=json.dumps(b[2])))
        ev('content_block_stop', index=k)
    stop = 'tool_use' if any(b[0] == 'tool' for b in blocks) else 'end_turn'
    ev('message_delta', delta=dict(stop_reason=stop, stop_sequence=None), usage=dict(output_tokens=10))
    ev('message_stop')
    return ''.join(out)


class Mock:
    """with Mock(script, log_path) as url: ..."""
    def __init__(self, script, log):
        self.script, self.log, self.n, self.main = script, log, itertools.count(), itertools.count()
        self.lock = threading.Lock()

    def blocks(self, req):
        msgs = req.get('messages') or []
        head = json.dumps(req.get('system', '')) + json.dumps(msgs[:1])
        if not req.get('tools'):                     # a side request (title, classifier): plain text
            return [('text', self.script.get('side', 'ok'))]
        if SUB_MARK in head:
            turns, k = self.script.get('sub', []), sum(m.get('role') == 'assistant' for m in msgs)
            if callable(turns): turns = turns(head)            # one script per kind of subagent
        else:
            turns, k = self.script.get('main', []), next(self.main)
        return turns[k] if k < len(turns) else [('text', 'done')]

    def __enter__(self):
        mock = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def send(self, code, body, ctype):
                b = body.encode()
                self.send_response(code); self.send_header('content-type', ctype)
                self.send_header('content-length', str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers['content-length'])) or b'{}')
                if 'count_tokens' in self.path:
                    return self.send(200, json.dumps(dict(input_tokens=10)), 'application/json')
                if '/v1/messages' not in self.path:
                    return self.send(404, '{}', 'application/json')
                with mock.lock:
                    i = next(mock.n)
                    blocks = mock.blocks(req)
                    with open(mock.log, 'a') as f:
                        f.write(json.dumps(dict(i=i, req=req, reply=blocks)) + '\n')
                if req.get('stream'):
                    return self.send(200, _events(i, req.get('model'), blocks), 'text/event-stream')
                content = [dict(type='text', text=b[1]) if b[0] == 'text' else
                           dict(type='tool_use', id=f'toolu_{i}_{k}', name=b[1], input=b[2]) for k, b in enumerate(blocks)]
                self.send(200, json.dumps(dict(id=f'msg_{i}', type='message', role='assistant', model=req.get('model'),
                          content=content, stop_reason='end_turn', stop_sequence=None,
                          usage=dict(input_tokens=10, output_tokens=10))), 'application/json')

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f'http://127.0.0.1:{self.server.server_address[1]}'

    def __exit__(self, *a):
        self.server.shutdown(); self.server.server_close()
