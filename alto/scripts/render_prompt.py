"""Alto — يعبّئ قوالب البرومبت (الملخص اليومي، الجلسة الأسبوعية) من config.json.

الاستخدام:
    python3 -I render_prompt.py daily  [--config path/to/config.json] > daily.txt
    python3 -I render_prompt.py weekly [--config path/to/config.json] > weekly.txt
    python3 -I render_prompt.py cron   [--config ...]   # يطبع تعبيرَي الجدولة

العناصر في القوالب:
  {{user.name}}            قيمة من الإعدادات بمسار نقطي
  {{list:departments}}     قائمة مفصولة بفاصلة عربية
  {{workweek_text}}        مثل "Sun–Thu" (متصل) أو "Sun, Tue, Thu" (غير متصل)

يتحقق السكربت من الإعدادات قبل أي إخراج، ويخرج برمز 2 ورسالة واضحة عند أي نقص.
"""
import argparse, json, os, re, sys

for _s in (sys.stdout, sys.stderr):   # Windows consoles/pipes default to cp1252/cp1256
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..'))
DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
CRON_DAY = {d: i for i, d in enumerate(DAYS)}
PLACEHOLDER = re.compile(r'\{\{\s*([^}]+?)\s*\}\}')

# قيم يجب ألا تكون فارغة قبل توليد أي برومبت مجدول.
REQUIRED = [
    'user.name', 'timezone', 'workweek',
    'schedule.daily_brief', 'schedule.weekly_session_day', 'schedule.weekly_session_time',
    'notion.home_url', 'notion.tasks_ds', 'notion.directives_ds', 'notion.goals_ds', 'notion.habits_ds',
    'calendar.calendar_id', 'read_only_sources', 'areas', 'departments',
    'defaults.next_review_working_days', 'defaults.delegated_followup_working_days',
    'defaults.urgent_if_deadline_within_working_days', 'defaults.chase_sent_requests_after_working_days',
    'defaults.stale_after_days', 'defaults.directive_stuck_after_days',
]


def die(msg):
    print(f'خطأ في الإعدادات / config error: {msg}', file=sys.stderr)
    sys.exit(2)


def get(cfg, path):
    cur = cfg
    for k in path.split('.'):
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            raise KeyError(path)
    return cur


def empty(v):
    return v is None or v == '' or v == [] or v == {}


def parse_time(path, v):
    m = re.fullmatch(r'(\d{1,2}):(\d{2})', str(v))
    if not m or not (0 <= int(m.group(1)) <= 23 and 0 <= int(m.group(2)) <= 59):
        die(f'{path} = "{v}" — المطلوب HH:MM بنظام 24 ساعة (مثل 07:05 أو 23:59)')
    return int(m.group(1)), int(m.group(2))


def ordered_workweek(ww):
    """يرتب الأيام ويعيدها بداية من أول يوم بعد فجوة (يدعم أسبوعًا يلتف مثل Sat–Wed)."""
    idx = sorted(CRON_DAY[d] for d in ww)
    if len(idx) == 7:
        return idx, True
    # ابدأ من اليوم الذي قبله يوم ليس من أيام العمل
    start = next(i for i in idx if (i - 1) % 7 not in idx) if len(idx) < 7 else idx[0]
    seq = [(start + k) % 7 for k in range(7) if (start + k) % 7 in idx]
    contiguous = all((seq[k + 1] - seq[k]) % 7 == 1 for k in range(len(seq) - 1))
    return seq, contiguous


def validate(cfg, which):
    if not isinstance(cfg, dict):
        die('الملف لا يحتوي كائن JSON')
    if cfg.get('configured') is not True and which != 'cron':
        die('"configured" ليست true — أكمل الإعداد أولًا (SKILL.md › الإعداد)')
    for p in REQUIRED:
        try:
            v = get(cfg, p)
        except KeyError:
            die(f'القيمة "{p}" ناقصة')
        if empty(v):
            die(f'القيمة "{p}" فارغة')
    ww = cfg['workweek']
    if not isinstance(ww, list):
        die('workweek يجب أن تكون قائمة مثل ["Sun","Mon"]')
    bad = [d for d in ww if d not in CRON_DAY]
    if bad:
        die(f'أيام غير معروفة في workweek: {bad} — المسموح: {DAYS}')
    if len(set(ww)) != len(ww):
        die('workweek فيها يوم مكرر')
    if cfg['schedule']['weekly_session_day'] not in CRON_DAY:
        die(f'schedule.weekly_session_day = "{cfg["schedule"]["weekly_session_day"]}" — المسموح: {DAYS}')
    parse_time('schedule.daily_brief', cfg['schedule']['daily_brief'])
    parse_time('schedule.weekly_session_time', cfg['schedule']['weekly_session_time'])
    if not isinstance(cfg['read_only_sources'], list):
        die('read_only_sources يجب أن تكون قائمة')
    work = (cfg.get('email', {}).get('work', {}) or {}).get('address', '')
    if work and str(cfg['calendar']['calendar_id']).strip().lower() == str(work).strip().lower():
        die('calendar.calendar_id هو بريد العمل — التذكيرات تُكتب في التقويم الشخصي فقط، وتقويم العمل للقراءة فقط')


def fmt(v):
    if isinstance(v, list):
        return '، '.join(str(x) for x in v) if v else '—'
    if isinstance(v, bool):
        return 'yes' if v else 'no'
    return str(v) if v not in (None, '') else '—'


def render(text, cfg):
    seq, contiguous = ordered_workweek(cfg['workweek'])
    names = [DAYS[i] for i in seq]
    extra = {
        'workweek_text': f'{names[0]}–{names[-1]}' if contiguous and len(names) > 1 else ', '.join(names),
        'weekend_text': ', '.join(d for d in DAYS if d not in cfg['workweek']) or '—',
    }

    def rep(m):
        key = m.group(1).strip()
        if key in extra:
            return extra[key]
        path = key[5:] if key.startswith('list:') else key
        try:
            return fmt(get(cfg, path))
        except KeyError:
            die(f'القالب يحتاج "{path}" وهي غير موجودة في الإعدادات')
    out = PLACEHOLDER.sub(rep, text)
    left = PLACEHOLDER.findall(out)
    if left:
        die(f'بقيت عناصر غير معبأة في المخرج (غالبًا قيمة إعداد تحتوي {{{{…}}}}): {left}')
    return out


def cron(cfg):
    tz = cfg['timezone']
    idx = sorted(CRON_DAY[d] for d in cfg['workweek'])
    runs, cur = [], [idx[0]]
    for i in idx[1:]:
        if i == cur[-1] + 1:
            cur.append(i)
        else:
            runs.append(cur); cur = [i]
    runs.append(cur)
    days = ','.join(f'{r[0]}-{r[-1]}' if len(r) > 2 else ','.join(map(str, r)) for r in runs)
    h, m = parse_time('schedule.daily_brief', cfg['schedule']['daily_brief'])
    wh, wm = parse_time('schedule.weekly_session_time', cfg['schedule']['weekly_session_time'])
    wd = CRON_DAY[cfg['schedule']['weekly_session_day']]
    return (f'CRON_TZ={tz} {m} {h} * * {days}', f'CRON_TZ={tz} {wm} {wh} * * {wd}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('which', choices=['daily', 'weekly', 'cron'])
    ap.add_argument('--config', default=os.path.join(ROOT, 'config.json'))
    a = ap.parse_args()
    try:
        with open(a.config, encoding='utf8') as f:
            cfg = json.load(f)
    except FileNotFoundError:
        die(f'الملف غير موجود: {a.config}')
    except json.JSONDecodeError as e:
        die(f'JSON غير صالح في {a.config}: سطر {e.lineno} عمود {e.colno}: {e.msg}')
    validate(cfg, a.which)
    if a.which == 'cron':
        d, w = cron(cfg)
        print('daily :', d)
        print('weekly:', w)
        wd = cfg['schedule']['weekly_session_day']
        if wd not in cfg['workweek']:
            print(f'تنبيه: يوم الجلسة الأسبوعية ({wd}) ليس من أيام العمل', file=sys.stderr)
        return
    name = {'daily': 'daily-brief.md', 'weekly': 'weekly-session.md'}[a.which]
    with open(os.path.join(ROOT, 'references', name), encoding='utf8') as f:
        tpl = f.read()
    if '<!-- PROMPT START -->' not in tpl or '<!-- PROMPT END -->' not in tpl:
        die(f'علامتا PROMPT START/END غير موجودتين في references/{name}')
    tpl = tpl.split('<!-- PROMPT START -->', 1)[1].split('<!-- PROMPT END -->', 1)[0].strip()
    print(render(tpl, cfg))


if __name__ == '__main__':
    main()
