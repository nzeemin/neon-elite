"""ovlgen.py -- overlay export stubs for the two 8K overlays.

The UI overlay (ELCOD3.MAC) and the 3D overlay (ELCOD4.MAC, which includes
ELSHIP.MAC) are both assembled at 100000-117777. Core code (ELCOD1, ELCODT,
ELCOD2) calls into them directly by address; a build that leaves an overlay
out gets that overlay's exported labels from a generated stub include:

    ELCOD3.INC / ELCOD4.INC:   Label = address

An exported label is marked by a comment line right before it:

    ; !!EXPORT!!
    DrawObject:

(blank and comment lines may sit between the marker and the label.)

Usage:
    python tools/ovlgen.py                    stubs with placeholder 100000
    python tools/ovlgen.py --addr ELCOD3=A.LST --addr ELCOD4=B.LST
                                              stubs with the addresses from
                                              the listings' symbol tables
    python tools/ovlgen.py --check            checks only, writes nothing
    python tools/ovlgen.py --list             print the exports per overlay

Checks (errors make the exit code 1):
  - a marker not followed by a label, or a marker outside an overlay file;
  - core referencing an overlay label that has no marker;
  - core referencing a constant (NAME = value) defined in an overlay;
  - one overlay referencing a label or constant of the other.
Warning: an exported label that core never references.
"""
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CORE = ['ELCOD1.MAC', 'ELCODT.MAC', 'ELCOD2.MAC']
OVERLAYS = {'ELCOD3': ['ELCOD3.MAC'], 'ELCOD4': ['ELCOD4.MAC']}
PLACEHOLDER = 0o100000
MARKER = re.compile(r'^\s*;\s*!!EXPORT!!')
LABEL = re.compile(r'^([A-Za-z_.][A-Za-z0-9_$.]*)::?')
ASSIGN = re.compile(r'^\s*([A-Za-z_.][A-Za-z0-9_$.]*)\s*==?(?!=)')
INCLUDE = re.compile(r'^\s*\.INCLUDE\s*/([^/]+)/', re.I)
TOKEN = re.compile(r'(?<![\w$.])([A-Za-z_.][A-Za-z0-9_$.]*)')
TEXTDIR = re.compile(r'^\s*\.(ASCII|ASCIZ|TITLE|SBTTL|INCLUDE|MCALL|IDENT)\b', re.I)


def read(name):
    with open(os.path.join(ROOT, name), encoding='latin-1') as f:
        return f.read().split('\n')


def expand(files, skip=()):
    """files plus the .INCLUDEs inside them (overlay files only)."""
    out = []
    for name in files:
        out.append(name)
        for line in read(name):
            m = INCLUDE.match(line)
            if m and m.group(1).upper() not in skip:
                out += expand([m.group(1).upper()], skip)
    return out


def code_part(line):
    """The line without its comment and its leading label definitions."""
    if TEXTDIR.match(line):
        return ''
    c = line.split(';', 1)[0]
    while True:
        m = LABEL.match(c)
        if not m:
            break
        c = c[m.end():]
    if ASSIGN.match(c):
        c = c[ASSIGN.match(c).end():]
    return c


def scan(files):
    """-> labels {name: (file, line)}, consts {name: ...}, refs {name: [(file, line)]}"""
    labels, consts, refs = {}, {}, {}
    for name in files:
        for n, line in enumerate(read(name), 1):
            c = line.split(';', 1)[0]
            rest = c
            while True:
                m = LABEL.match(rest)
                if not m:
                    break
                if not re.fullmatch(r'\d+\$', m.group(1)):
                    labels.setdefault(m.group(1).upper(), (name, n, m.group(1)))
                rest = rest[m.end():]
            m = ASSIGN.match(rest)
            if m and not TEXTDIR.match(line):
                consts.setdefault(m.group(1).upper(), (name, n, m.group(1)))
            for t in TOKEN.findall(code_part(line)):
                refs.setdefault(t.upper(), []).append((name, n))
    return labels, consts, refs


def markers(files, errors):
    """Exported labels in file order, from the !!EXPORT!! markers."""
    out = []
    for name in files:
        lines = read(name)
        for n, line in enumerate(lines):
            if not MARKER.match(line):
                continue
            k = n + 1
            while k < len(lines) and (not lines[k].strip() or lines[k].lstrip().startswith(';')):
                if MARKER.match(lines[k]):
                    break
                k += 1
            m = LABEL.match(lines[k]) if k < len(lines) else None
            if not m or re.fullmatch(r'\d+\$', m.group(1)):
                errors.append(f'{name}:{n + 1}: !!EXPORT!! is not followed by a label')
            else:
                out.append(m.group(1))
    return out


def symtab(lst):
    """Symbol table of a MACRO-11 listing -> {NAME: value}."""
    with open(lst, encoding='latin-1') as f:
        text = f.read()
    i = text.find('Symbol table')
    if i < 0:
        raise SystemExit(f'{lst}: no symbol table')
    return {m.group(1): int(m.group(2), 8)
            for m in re.finditer(r'([A-Za-z0-9_$.]+)\s+=\s+([0-7]{6})', text[i:])}


def main():
    args = sys.argv[1:]
    check = '--check' in args
    listing = '--list' in args
    addr = {}
    while '--addr' in args:
        i = args.index('--addr')
        ovl, _, lst = args[i + 1].partition('=')
        addr[ovl.upper()] = lst
        del args[i:i + 2]

    errors, warnings = [], []
    core = expand(CORE, skip={'ELCOD3.MAC', 'ELCOD4.MAC'} | {f for f in os.listdir(ROOT)
                                                              if re.fullmatch(r'SCEN\d\d\.MAC', f, re.I)}
                  | {'VERSIO.MAC', 'ELCOD3.INC', 'ELCOD4.INC'})
    core = [f for f in core if f not in ('ELCOD3.MAC', 'ELCOD4.MAC', 'VERSIO.MAC',
                                         'ELCOD3.INC', 'ELCOD4.INC')
            and not re.fullmatch(r'SCEN\d\d\.MAC', f)]
    groups = {'core': core}
    for ovl, files in OVERLAYS.items():
        groups[ovl] = expand(files)
    info = {g: scan(fs) for g, fs in groups.items()}

    # markers in core files are errors
    for name in core:
        for n, line in enumerate(read(name), 1):
            if MARKER.match(line):
                errors.append(f'{name}:{n}: !!EXPORT!! outside an overlay')
    exports = {ovl: markers(groups[ovl], errors) for ovl in OVERLAYS}

    for ovl in OVERLAYS:
        labels, consts, _ = info[ovl]
        exp = {e.upper() for e in exports[ovl]}
        for e in exports[ovl]:
            if e.upper() not in labels:
                errors.append(f'{ovl}: exported {e} is not a label')
        used = set()
        for g in groups:
            if g == ovl:
                continue
            refs = info[g][2]
            for sym, where in refs.items():
                f, n = where[0]
                if sym in labels:
                    if g == 'core':
                        used.add(sym)
                        if sym not in exp:
                            errors.append(f'{f}:{n}: core uses {labels[sym][2]} ({labels[sym][0]}) '
                                          f'without !!EXPORT!!')
                    else:
                        errors.append(f'{f}:{n}: {g} uses {labels[sym][2]} of {ovl} '
                                      f'(overlays must not call each other)')
                elif sym in consts and sym not in info[g][1] and sym not in info['core'][1]:
                    errors.append(f'{f}:{n}: {g} uses constant {consts[sym][2]} defined in '
                                  f'{consts[sym][0]}: define it in core')
        for e in exports[ovl]:
            if e.upper() not in used:
                warnings.append(f'{ovl}: {e} is exported but core never uses it')

    for w in warnings:
        print('warning:', w)
    for e in errors:
        print('ERROR:', e)
    if listing:
        for ovl, ex in exports.items():
            print(f'{ovl}: {len(ex)} exports: ' + ' '.join(ex))
    if errors:
        sys.exit(1)
    if check or listing:
        return

    for ovl, ex in exports.items():
        values = None
        if ovl in addr:
            tab = symtab(addr[ovl])
            values = {}
            for e in ex:
                if e.upper() not in tab:
                    raise SystemExit(f'ERROR: {e} not in {addr[ovl]}')
                values[e] = tab[e.upper()]
        out = [f'; {ovl}.INC -- generated by tools/ovlgen.py, do not edit.',
               f'; The labels {ovl}.MAC exports (!!EXPORT!!), for builds without that',
               f'; overlay. Addresses: ' + (f'from {os.path.basename(addr[ovl])}' if values
                                             else 'placeholders (100000)') + '.']
        for e in ex:
            v = values[e] if values else PLACEHOLDER
            out.append(f'{e} = {v:06o}')
        with open(os.path.join(ROOT, f'{ovl}.INC'), 'w', encoding='latin-1', newline='\n') as f:
            f.write('\n'.join(out) + '\n')
        print(f'{ovl}.INC: {len(ex)} exports' + (f' from {addr[ovl]}' if values else ', placeholders'))


if __name__ == '__main__':
    main()
