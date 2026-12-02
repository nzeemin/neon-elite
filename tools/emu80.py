"""Minimal Emu80 MCP client (HTTP JSON-RPC) for capture scripts: keeps
screenshots and dumps out of the chat. Emu80 must be running (user starts it).
    from emu80 import Emu80; e = Emu80(); e.call('cpu_state')"""
import base64
import json
import urllib.request

URL = 'http://127.0.0.1:19781/mcp'


class Emu80:
    def __init__(self, url=URL):
        self.url, self.sid, self.n = url, None, 0
        self._rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {},
                                 'clientInfo': {'name': 'capture', 'version': '1'}})
        self._rpc('notifications/initialized', None, notify=True)

    def _rpc(self, method, params, notify=False):
        msg = {'jsonrpc': '2.0', 'method': method}
        if params is not None:
            msg['params'] = params
        if not notify:
            self.n += 1
            msg['id'] = self.n
        h = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
        if self.sid:
            h['Mcp-Session-Id'] = self.sid
        req = urllib.request.Request(self.url, json.dumps(msg).encode(), h)
        with urllib.request.urlopen(req, timeout=120) as r:
            self.sid = r.headers.get('Mcp-Session-Id', self.sid)
            body = r.read().decode('utf-8', 'replace')
        if notify or not body.strip():
            return None
        if body.lstrip().startswith('{'):
            data = json.loads(body)
        else:                                   # SSE: take the last data: line
            data = json.loads([l[5:] for l in body.splitlines() if l.startswith('data:')][-1])
        if 'error' in data:
            raise RuntimeError(data['error'])
        return data['result']

    def call(self, tool, **args):
        """Returns the parsed JSON text result, or the raw content list."""
        res = self._rpc('tools/call', {'name': tool, 'arguments': args})
        c = res.get('content', [])
        if res.get('isError'):
            raise RuntimeError(c)
        if len(c) == 1 and c[0].get('type') == 'text':
            try:
                return json.loads(c[0]['text'])
            except ValueError:
                return c[0]['text']
        return c

    def mem(self, addr, n):
        """bytes at addr (hex int) .. addr+n-1"""
        out = b''
        while n > 0:
            k = min(n, 4096)
            r = self.call('mem_read', addr='0x%X' % addr, len=k)
            out += bytes.fromhex(r['hex'])
            addr, n = addr + k, n - k
        return out

    def screen(self, path):
        for c in self.call('screen'):
            if c.get('type') == 'image':
                open(path, 'wb').write(base64.b64decode(c['data']))
                return path
        raise RuntimeError('no image')
