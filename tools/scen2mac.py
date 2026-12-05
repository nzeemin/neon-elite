"""scen2mac.py <scenarios/NN-Name.txt | NN> | --all: scenario -> SCENnn.MAC (NN from the file name) in the repo root."""
import os
import re
import sys


def scen_id(path):
    m = re.fullmatch(r'(\d\d)-.+\.txt', os.path.basename(path))
    if not m or int(m.group(1)) == 0:
        raise SystemExit(f'{path}: file name must be NN-Name.txt with NN = 01..99')
    return int(m.group(1))


def scenario_files(d):
    """scenarios/NN-Name.txt files, sorted."""
    return [n for n in sorted(os.listdir(d))
            if re.fullmatch(r'\d\d-.+\.txt', n) and os.path.isfile(os.path.join(d, n))]


def find_scenario(arg, root):
    """scenarios/NN-Name.txt path or a number -> path of the scenario file."""
    d = os.path.join(root, 'scenarios')
    if re.fullmatch(r'\d+', arg):
        hits = [n for n in scenario_files(d) if n.startswith('%02d-' % int(arg))]
        if len(hits) != 1:
            raise SystemExit(f'scenario {arg}: {len(hits)} files match scenarios/{int(arg):02d}-*.txt')
        arg = os.path.join(d, hits[0])
    arg = os.path.abspath(arg)
    if not os.path.isfile(arg):
        raise SystemExit(f'{arg}: no such scenario file')
    return arg


def parse(path):
    sc = dict(id=scen_id(path), step=None, frames=None, wait=60,
              mask_xor_frame=None, mask_rect=[], hud_mask_rect=[], init=[], data=[],
              capture=None, no_picture=set())
    cur = None
    for n, line in enumerate(open(path, encoding='utf-8'), 1):
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        t = line.split()
        k, a = t[0], t[1:]

        def err(m):
            raise SystemExit(f'{path}:{n}: {m}')

        if k == 'id':
            err('id comes from the file name')
        elif k == 'step':
            sc['step'] = a[0]
        elif k == 'frames_dir':
            err('use "capture NAME" (scenarios/NAME holds the frames)')
        elif k == 'capture':
            cap = os.path.join(os.path.dirname(os.path.abspath(path)), a[0])
            if not os.path.isdir(cap):
                err(f'capture folder {cap} not found')
            sc['capture'] = cap
        elif k == 'frames':
            sc['frames'] = int(a[0])
        elif k == 'wait':
            sc['wait'] = int(a[0])
        elif k == 'mask_xor_frame':
            sc['mask_xor_frame'] = int(a[0])
        elif k == 'hud_mask_rect':
            if len(a) != 4:
                err('hud_mask_rect needs 4 numbers')
            sc['hud_mask_rect'].append(tuple(int(v) for v in a))
        elif k == 'no_picture':          # the ZX picture of these frames shows
            sc['no_picture'] |= {int(v) for v in a}   # something else: numbers only
        elif k == 'mask_rect':
            if len(a) != 4:
                err('mask_rect needs 4 numbers')
            sc['mask_rect'].append(tuple(int(v) for v in a))
        elif k in ('init', 'set', 'expect'):
            if len(a) < 2:
                err(f'{k} needs LABEL and bytes')
            if not re.fullmatch(r'[A-Za-z_$.][A-Za-z0-9_$.]*(\+\d+)?', a[0]):
                err(f'bad label {a[0]}')
            try:
                bs = [int(h, 16) for h in a[1:]]
            except ValueError:
                err('bad hex byte')
            if any(not 0 <= b <= 255 for b in bs) or any(len(h) > 2 for h in a[1:]):
                err('byte out of range')
            rec = (a[0], bs)
            if k == 'init':
                if cur is not None:
                    err('init after first frame')
                sc['init'].append(rec)
            else:
                if cur is None:
                    err(f'{k} before frame')
                cur[k].append(rec)
        elif k == 'frame':
            num = int(a[0])
            last = sc['data'][-1]['num'] if sc['data'] else 0
            if num <= last:
                err(f'frame {num} out of order (must be above {last})')
            cur = {'num': num, 'set': [], 'expect': []}
            sc['data'].append(cur)
        else:
            err(f'unknown directive {k}')
    if not sc['capture']:
        raise SystemExit(f'{path}: no capture (scenarios/NAME with the frames)')
    if not sc['step']:
        raise SystemExit(f'{path}: no step')
    if sc['frames'] is None:
        raise SystemExit(f'{path}: no frames')
    if len(sc['data']) != sc['frames']:
        raise SystemExit(f'{path}: {len(sc["data"])} frames present, '
                         f'{sc["frames"]} declared')
    size = data_size(sc)
    if size > MAX_DATA:
        raise SystemExit(f'{path}: test data {size} bytes, limit {MAX_DATA} '
                         f'(check fewer frames or smaller records)')
    sc['size'] = size
    return sc


MAX_DATA = 8192     # bytes of ScnInit + ScnData in the program


def data_size(sc):
    def recs(rs):
        return sum(4 + len(bs) + (len(bs) & 1) for _, bs in rs) + 2
    n = recs(sc['init'])
    for fr in sc['data']:
        n += recs(fr['set']) + recs(fr['expect'])
    return n


def dest(label):
    m = re.fullmatch(r'(.*)\+(\d+)', label)
    return f'{m.group(1)}+{m.group(2)}.' if m else label


def records(recs):
    out = []
    for label, bs in recs:
        out.append(f'\t.WORD\t{dest(label)}, {len(bs)}.')
        for i in range(0, len(bs), 12):
            out.append('\t.BYTE\t' + ', '.join(f'{b:03o}' for b in bs[i:i + 12]))
        out.append('\t.EVEN')
    out.append('\t.WORD\t0')
    return out


def generate(sc):
    L = ['; Generated by tools/scen2mac.py -- do not edit.',
         f'ScnStep:\t.WORD\t{sc["step"]}',
         f'ScnFrames:\t.WORD\t{sc["frames"]}.',
         'ScnInit:']
    L += records(sc['init'])
    L.append('ScnData:')
    for i, fr in enumerate(sc['data'], 1):
        L.append(f'; --- run {i}: frame {fr["num"]} ---')
        L += records(fr['set'])
        L += records(fr['expect'])
    return '\n'.join(L) + '\n'


def mac_name(sc):
    return f'SCEN{sc["id"]:02d}.MAC'


def write(path, root='.'):
    sc = parse(path)
    out = os.path.join(root, mac_name(sc))
    with open(out, 'w', newline=chr(10)) as f:
        f.write(generate(sc))
    print(f'{out}: {sc["frames"]} frames, {sc["size"]} bytes of data')
    return out


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if sys.argv[1] == '--all':
        d = os.path.join(root, 'scenarios')
        seen = {}
        for n in scenario_files(d):
            i = scen_id(n)
            if i in seen:
                raise SystemExit(f'{n}: same number as {seen[i]}')
            seen[i] = n
        for n in seen.values():
            write(os.path.join(d, n), root)
    else:
        write(find_scenario(sys.argv[1], root), root)


if __name__ == '__main__':
    main()
