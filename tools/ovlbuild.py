"""ovlbuild.py -- build the core and the 8K overlays: ELCOD3 (UI), ELCOD4 (3D),
ELCOD5 (HUD: the cockpit picture ELHUD.MAC, then the HUD code).

ELCOD1.MAC is assembled with the BLDOVL switch (macro11 -s):
  1. BLDOVL=3/4/5: core + that overlay at 100000, the other overlays'
     labels from their .INC stubs (placeholders) -> ELCODn.LST/.SAV,
     ELCODn.RAW = 100000..end
  2. ovlgen.py regenerates the .INC files with the real addresses from the
     listings; BLDOVL=0: core only -> ELCOD1.LST/.SAV, ELCODE.COD =
     002000 (START)..end
The map's "High limit" is the address of the last word: end = it + 2.
Then every symbol common to the core build and an overlay build must have
the same value (the other overlays' placeholders excepted), so the overlay
code agrees with the core it is loaded beside. Finally everything is
compressed (lzsa3): ELCODE.LZS, ELCODn.LZS; the overlays become ELBOOT
data ELCnLZ.MAC (label CnLZS). Scenario builds are the same (the test
code and the scenario data are part of core).

Usage: python tools/ovlbuild.py      (exit code 1 on any error; run by
!compilelink.bat)
"""
import os
import re
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
TOOLS = os.path.join(ROOT, 'tools')
OVL_BASE = 0o100000
OVLS = (3, 4, 5)                 # ELCOD3 UI, ELCOD4 3D, ELCOD5 HUD
ERRLINE = re.compile(r'^[ABDEILMNOPQRTUZ*] ', re.M)


def run(args):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def fail(msg):
    print('ERROR:', msg)
    sys.exit(1)


def build(bldovl, name):
    """Assemble + link ELCOD1.MAC with BLDOVL=bldovl into name.LST/.OBJ/.SAV/.MAP."""
    for ext in ('LST', 'OBJ', 'SAV', 'MAP'):
        f = os.path.join(ROOT, f'{name}.{ext}')
        if os.path.exists(f):
            os.remove(f)
    sw = [] if bldovl is None else ['-s', f'BLDOVL={bldovl}']
    rc, out = run([os.path.join(TOOLS, 'macro11.exe')] + sw + ['ELCOD1.MAC',
                   '-l', f'{name}.LST', '-o', f'{name}.OBJ', '-rt11', '-se', '-ysl', '32', '-yus'])
    lst = open(os.path.join(ROOT, f'{name}.LST'), encoding='latin-1').read() \
        if os.path.exists(os.path.join(ROOT, f'{name}.LST')) else ''
    errs = ERRLINE.findall(lst)
    if rc or errs:
        for line in lst.split('\n'):
            if ERRLINE.match(line):
                print(line)
        fail(f'BLDOVL={bldovl}: assembly failed\n{out}')
    rc, out = run([os.path.join(TOOLS, 'pclink11.exe'), '/VERBOSITY:1', f'{name}.OBJ', '/MAP',
                   f'/EXECUTE:{name}.SAV'])
    mp = open(os.path.join(ROOT, f'{name}.MAP'), encoding='latin-1').read()
    if rc or re.search(r'^Undefined globals', mp, re.M):
        fail(f'BLDOVL={bldovl}: link failed\n{out}')
    m = re.search(r'High limit = ([0-7]+)', mp)
    high = int(m.group(1), 8) + 2     # the map's high limit = address of the last word
    sav = open(os.path.join(ROOT, f'{name}.SAV'), 'rb').read()
    print(f'BLDOVL={bldovl}: {name}.SAV, high limit {high:06o}')
    return lst, high, sav


def symtab(lst):
    i = lst.find('Symbol table')
    if i < 0:
        fail('no symbol table in listing')
    return {m.group(1): int(m.group(2), 8)
            for m in re.finditer(r'([A-Za-z0-9_$.]+)\s+=\s+([0-7]{6})', lst[i:])}


def exports(ovl):
    with open(os.path.join(ROOT, f'{ovl}.INC'), encoding='latin-1') as f:
        return {m.group(1).upper() for m in re.finditer(r'(?m)^(\S+) = [0-7]+$', f.read())}


def write(name, data):
    with open(os.path.join(ROOT, name), 'wb') as f:
        f.write(data)


def compress(src, dst):
    if os.path.exists(os.path.join(ROOT, dst)):
        os.remove(os.path.join(ROOT, dst))
    rc, out = run([os.path.join(TOOLS, 'lzsa3.exe'), src, dst])
    if rc:
        fail(f'lzsa3 {src}: {out}')
    print(f'{src} {os.path.getsize(os.path.join(ROOT, src))} -> '
          f'{dst} {os.path.getsize(os.path.join(ROOT, dst))} bytes')


def bin2mac(src, dst, label):
    rc, out = run([sys.executable, os.path.join(TOOLS, 'bin2mac.py'), src, dst, label])
    if rc:
        fail(out)


def main():
    gen = [sys.executable, os.path.join(TOOLS, 'ovlgen.py')]
    rc, out = run(gen)
    print(out.rstrip())
    if rc:
        fail('ovlgen.py failed')

    raws = {}
    tabs = {}
    for n in OVLS:
        name = f'ELCOD{n}'
        lst, high, sav = build(n, name)
        if high <= OVL_BASE:
            fail(f'{name}: nothing above 100000')
        raws[name] = sav[OVL_BASE:high]
        tabs[name] = symtab(lst)

    rc, out = run(gen + [a for n in OVLS for a in ('--addr', f'ELCOD{n}=ELCOD{n}.LST')])
    print(out.rstrip())
    if rc:
        fail('ovlgen.py --addr failed')

    lst, high, sav = build(0, 'ELCOD1')
    if high > OVL_BASE:
        fail(f'core ends at {high:06o}, above 100000')
    core = symtab(lst)

    # the overlay builds must see the same core as the final one
    bad = 0
    for n in OVLS:
        name = f'ELCOD{n}'
        skip = {'BLDOVL'}                # the switch, and the placeholders
        for m in OVLS:                   # of the other overlays in that build
            if m != n:
                skip |= exports(f'ELCOD{m}')
        for sym, v in tabs[name].items():
            if sym in core and sym not in skip and core[sym] != v:
                print(f'ERROR: {sym} = {core[sym]:06o} in core, {v:06o} in the {name} build')
                bad += 1
    if bad:
        fail(f'{bad} symbols differ between the builds')
    print(f'core 002000-{high:06o} ({high - 0o2000} bytes); symbols agree')

    write('ELCODE.COD', sav[0o2000:high])
    for name, raw in raws.items():
        write(f'{name}.RAW', raw)
        print(f'{name}.RAW 100000-{OVL_BASE + len(raw):06o} ({len(raw)} bytes, '
              f'{0o20000 - len(raw)} free)')
    compress('ELCODE.COD', 'ELCODE.LZS')
    for name in raws:
        compress(f'{name}.RAW', f'{name}.LZS')
        bin2mac(f'{name}.LZS', f'{name[:3]}{name[-1]}LZ.MAC', f'C{name[-1]}LZS')
    print('OK')


if __name__ == '__main__':
    main()
