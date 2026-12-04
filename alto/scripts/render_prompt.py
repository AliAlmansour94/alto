"""Alto — يعبّئ قوالب البرومبت (الملخص اليومي، الجلسة الأسبوعية) من config.json.

الاستخدام:
    python3 -I render_prompt.py daily  [--config path/to/config.json] > daily.txt
    python3 -I render_prompt.py weekly [--config path/to/config.json] > weekly.txt
    python3 -I render_prompt.py cron   [--config ...]   # يطبع تعبيرَي الجدولة

العناصر في القوالب:
  {{user.name}}            قيمة من الإعدادات بمسار نقطي
  {{list:departments}}     قائمة مفصولة بفاصلة عربية
  {{workweek_text}}        مثل "Sun–Thu"
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..'))
DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
CRON_DAY = {d: i for i, d in enumerate(DAYS)}


def get(cfg, path):
    cur = cfg
    for k in path.split('.'):
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            raise KeyError(path)
    return cur


def fmt(v):
    if isinstance(v, list):
        return '، '.join(str(x) for x in v) if v else '—'
    if isinstance(v, bool):
        return 'yes' if v else 'no'
    return str(v) if v not in (None, '') else '—'


def render(text, cfg):
    ww = cfg.get('workweek', DAYS[:5])
    extra = {
        'workweek_text': f'{ww[0]}–{ww[-1]}',
        'weekend_text': ', '.join(d for d in DAYS if d not in ww),
    }

    def rep(m):
        key = m.group(1).strip()
        if key.startswith('list:'):
            return fmt(get(cfg, key[5:]))
        if key in extra:
            return extra[key]
        try:
            return fmt(get(cfg, key))
        except KeyError:
            sys.exit(f'missing config value: {key}')
    out = re.sub(r'\{\{\s*([^}]+?)\s*\}\}', rep, text)
    return out


def cron(cfg):
    tz = cfg.get('timezone', 'UTC')
    ww = cfg.get('workweek', DAYS[:5])
    idx = sorted(CRON_DAY[d] for d in ww)
    days = f'{idx[0]}-{idx[-1]}' if idx == list(range(idx[0], idx[-1] + 1)) else ','.join(map(str, idx))
    h, m = cfg['schedule']['daily_brief'].split(':')
    wh, wm = cfg['schedule']['weekly_session_time'].split(':')
    wd = CRON_DAY[cfg['schedule']['weekly_session_day']]
    return (f'CRON_TZ={tz} {int(m)} {int(h)} * * {days}', f'CRON_TZ={tz} {int(wm)} {int(wh)} * * {wd}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('which', choices=['daily', 'weekly', 'cron'])
    ap.add_argument('--config', default=os.path.join(ROOT, 'config.json'))
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding='utf8'))
    if a.which == 'cron':
        d, w = cron(cfg)
        print('daily :', d)
        print('weekly:', w)
        return
    name = {'daily': 'daily-brief.md', 'weekly': 'weekly-session.md'}[a.which]
    tpl = open(os.path.join(ROOT, 'references', name), encoding='utf8').read()
    tpl = tpl.split('<!-- PROMPT START -->', 1)[-1].split('<!-- PROMPT END -->', 1)[0].strip()
    print(render(tpl, cfg))


if __name__ == '__main__':
    main()
