"""runscen.py <scenarios/NN-Name.txt | NN> [--keep-switch]: build, run headless, compare."""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import scen2mac                      # noqa: E402
import scencmp                       # noqa: E402
from PIL import Image                # noqa: E402

MAC = os.path.join(ROOT, 'ELCODT.MAC')
PASS_PNG = os.path.join(HERE, 'scen_pass.png')
# Result screen region holding the three numbers (PNG pixels): x0,y0,x1,y1
RESULT_BOX = (scencmp.NEON_X0, scencmp.NEON_Y0 - 4,
              scencmp.NEON_X0 + 160, scencmp.NEON_Y0 + 22)
DBG = os.path.join(ROOT, 'x-neonbtl-debugger')


def set_switch(value):
    with open(MAC, 'rb') as f:
        data = f.read()
    new, n = re.subn(rb'(?m)^(SCENARIO\s*=\s*)\d+\.?', rb'\g<1>' + (str(value) + ('.' if value else '')).encode(), data, count=1)
    if n != 1:
        raise SystemExit('SCENARIO line not found in ELCODT.MAC')
    if new != data:
        with open(MAC, 'wb') as f:
            f.write(new)


def build():
    r = subprocess.run(['powershell', '-NoProfile', '-Command',
                        r"""cmd /c 'call ".\!compilelink.bat"'"""],
                       cwd=ROOT, capture_output=True, text=True, errors='replace')
    out = r.stdout + r.stderr
    errs = []
    lst = os.path.join(ROOT, 'ELCOD1.lst')
    if os.path.exists(lst):
        errs = [l for l in open(lst, errors='replace') if 'ERROR' in l]
    if 'SUCCESS' not in out or errs:
        print(out[-3000:])
        print(''.join(errs[:40]))
        raise SystemExit('BUILD FAILED')
    return out


def prepare(work):
    os.makedirs(work, exist_ok=True)
    for f in os.listdir(work):           # old screenshots and the debugger's
        if f.endswith('.png') or f == 'trace.log':   # trace.log (appended, grows)
            os.remove(os.path.join(work, f))
    shutil.copy(os.path.join(ROOT, 'x-neonbtl', 'SystemOrig.dsk'), os.path.join(work, 'System.dsk'))
    for n in ('ELITE.SAV', 'ELCODE.LZS'):
        shutil.copy(os.path.join(ROOT, n), work)
    shutil.copy(os.path.join(DBG, 'pk11.rom'), work)
    for n in ('ELITE.SAV', 'ELCODE.LZS'):
        r = subprocess.run(['C:/bin/rt11dsk.exe', 'a', 'System.dsk', n], cwd=work,
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('rt11dsk failed: ' + r.stdout + r.stderr)


def run_debugger(work, n, wait):
    lines = ['diskfd0 attach System.dsk', 'cf1200', 'screen s1.png']
    for i in range(2, n + 2):
        lines += ['k SPACE', f'cf{wait}', f'screen s{i}.png']
    lines.append('q')
    for f in os.listdir(work):
        if re.fullmatch(r's\d+\.png', f):
            os.remove(os.path.join(work, f))
    r = subprocess.run([os.path.join(DBG, 'neonbtldebug.exe'), '--ram:512'], cwd=work,
                       input=('\n'.join(lines) + '\n').encode(), capture_output=True,
                       timeout=900)
    log = r.stdout.decode('utf-16-le', errors='replace')
    with open(os.path.join(work, 'run.log'), 'w', encoding='utf-8') as f:
        f.write(log)


def numbers_check(png):
    if not os.path.exists(PASS_PNG):
        print('numbers: UNKNOWN (tools/scen_pass.png needs creating)')
        return None
    ref = Image.open(PASS_PNG).convert('RGB')
    im = Image.open(png).convert('RGB').crop(RESULT_BOX)
    if im.size != ref.size:
        print('numbers: UNKNOWN (scen_pass.png size mismatch)')
        return None
    ok = im.tobytes() == ref.tobytes()
    print('numbers: ' + ('PASS' if ok else 'FAIL'))
    return ok


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    keep = '--keep-switch' in sys.argv
    if not args:
        raise SystemExit(__doc__)
    scen = scen2mac.find_scenario(args[0], ROOT)
    sc = scen2mac.parse(scen)
    N = sc['frames']
    src = open(os.path.join(ROOT, 'ELCOD1.MAC'), errors='replace').read()
    if not re.search(r'(?m)^\.IF EQ SCENARIO-%d\.\s*$' % sc['id'], src):
        raise SystemExit('ELCOD1.MAC has no ".IF EQ SCENARIO-%d." block (.INCLUDE /%s/)'
                         % (sc['id'], scen2mac.mac_name(sc)))
    scen2mac.write(scen, ROOT)
    set_switch(sc['id'])
    try:
        build()
    finally:
        if not keep:
            set_switch(0)
    work = os.path.join(ROOT, 'x-temp')
    prepare(work)
    run_debugger(work, N, sc['wait'])

    fdir = sc['capture']                 # frameNN.png
    mask = None
    if sc['mask_xor_frame']:
        mask = scencmp.zx_view(os.path.join(fdir, f'frame{sc["mask_xor_frame"]:02d}.png'))
    good = 0
    for i in range(1, N + 1):
        png = os.path.join(work, f's{i}.png')
        num = sc['data'][i - 1]['num']      # ZX frame number of run step i
        if not os.path.exists(png):
            print(f'frame {num}: FAIL (no screenshot)')
            continue
        zx = os.path.join(fdir, f'frame{num:02d}.png')
        if not os.path.exists(zx) or num in sc['no_picture']:   # e.g. Game Over
            print(f'frame {num}: no ZX picture, numbers only')
            good += 1
            continue
        ex, mi = scencmp.compare_frame(png, os.path.join(fdir, f'frame{num:02d}.png'), mask,
                                       sc['mask_rect'])
        if not ex and not mi:
            good += 1
        else:
            print(f'frame {num}: FAIL extra {len(ex)} {ex[:5]} missing {len(mi)} {mi[:5]}')
    print(f'pictures {good}/{N} exact')
    hgood = 0
    # StepFlight runs PrintCompass (as GameMain): compare the compass too
    unmask = [scencmp.COMPASS_MASK] if sc['step'] == 'StepFlight' else []
    for i in range(1, N + 1):
        png = os.path.join(work, f's{i}.png')
        num = sc['data'][i - 1]['num']
        if not os.path.exists(png):
            continue
        if (not os.path.exists(os.path.join(fdir, f'frame{num:02d}.png'))
                or num in sc['no_picture']):
            hgood += 1                       # no ZX picture (see above)
            continue
        d = scencmp.hud_compare(png, os.path.join(fdir, f'frame{num:02d}.png'),
                                sc['hud_mask_rect'], unmask)
        if not d:
            hgood += 1
        else:
            print(f'hud frame {num}: {len(d)} differ {d[:5]}')
    print(f'hud {hgood}/{N} exact')
    res = os.path.join(work, f's{N + 1}.png')
    if os.path.exists(res):
        numbers_check(res)
    else:
        print('numbers: UNKNOWN (no result screenshot)')


if __name__ == '__main__':
    main()
