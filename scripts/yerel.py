"""Fon verilerini bu bilgisayarda güncelleyip GitHub'a gönderir.

Ekofin, GitHub Actions sunucularına HTTP 403 veriyor (IP engeli); Türkiye'deki bir
bilgisayardan erişim sorunsuz. Bu yüzden veri toplama Windows Görev Zamanlayıcı ile
burada çalışır, site yayını (GitHub Pages) yine GitHub'da yapılır:

    python scripts/yerel.py intraday   # 07:00–19:00 saat başı
    python scripts/yerel.py nightly    # 23:47 tam tarama

Akış: git pull → run.py <mod> → data/ değiştiyse commit + push →
`gh workflow run guncelle.yml -f mod=render` (Pages'i yeni veriyle yayınlar).
Günlük: logs/yerel.log (depoya girmez).
"""
import datetime as dt
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, 'logs')
LOG = os.path.join(LOGS, 'yerel.log')
LOCK = os.path.join(LOGS, 'yerel.lock')
TR = dt.timezone(dt.timedelta(hours=3))
GIT = r'C:\Users\hsyna\AppData\Local\Programs\Git\cmd\git.exe'
GH = r'C:\Program Files\GitHub CLI\gh.exe'
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def now():
    return dt.datetime.now(TR)


def log(msg):
    os.makedirs(LOGS, exist_ok=True)
    line = f'{now():%Y-%m-%d %H:%M:%S} {msg}'
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')
    try:
        print(line, flush=True)
    except Exception:  # pythonw: konsol yok
        pass


def sh(*args, check=True, timeout=600):
    p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout,
                       creationflags=NOWIN)
    out = (p.stdout + p.stderr).strip()
    if check and p.returncode != 0:
        raise RuntimeError(f'{os.path.basename(args[0])} {" ".join(args[1:3])} → {p.returncode}: {out[-800:]}')
    return p.returncode, out


def kilit_al():
    """Önceki tur hâlâ sürüyorsa bu turu atla (3 saatten eski kilit bayat sayılır)."""
    os.makedirs(LOGS, exist_ok=True)
    if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 3 * 3600:
        return False
    with open(LOCK, 'w') as f:
        f.write(str(os.getpid()))
    return True


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'intraday'
    if mode not in ('intraday', 'nightly', 'render'):
        sys.exit('mod: intraday | nightly | render')
    if not kilit_al():
        log(f'{mode}: önceki tur sürüyor, atlandı')
        return 0
    rc = 0
    try:
        log(f'{mode}: başladı')
        sh(GIT, 'pull', '-q', '--rebase', '--autostash')
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'run.py'), mode],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=2 * 3600, creationflags=NOWIN,
                           env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
        son = [l for l in (p.stdout + p.stderr).strip().splitlines() if l.strip()][-3:]
        log(f'{mode}: run.py çıkış {p.returncode} | ' + ' / '.join(son))
        if p.returncode != 0:
            rc = p.returncode
        sh(GIT, 'add', '-A', 'data')
        changed = sh(GIT, 'diff', '--cached', '--quiet', check=False)[0] != 0
        if changed:
            sh(GIT, 'commit', '-q', '-m', f'Veri: {now():%d.%m.%Y %H:%M}')
            for i in range(3):
                if sh(GIT, 'push', '-q', check=False)[0] == 0:
                    break
                sh(GIT, 'pull', '-q', '--rebase')
            else:
                raise RuntimeError('git push 3 denemede başarısız')
            log(f'{mode}: veri gönderildi')
        if changed or mode in ('nightly', 'render'):
            sh(GH, 'workflow', 'run', 'guncelle.yml', '-R', 'hsynaltunta/duzenli-fonlar',
               '-f', 'mod=render')
            log(f'{mode}: site yayını başlatıldı')
        else:
            log(f'{mode}: yeni veri yok')
    except Exception as e:  # noqa: BLE001
        log(f'{mode}: HATA {e}')
        rc = 1
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass
    return rc


if __name__ == '__main__':
    sys.exit(main())
