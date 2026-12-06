"""Print just the part of the skill you need: sections of SKILL.md and references/ by heading words.

  python <skill>/scripts/how.py locked smart       sections whose heading (or bold lead-in) has all the words
  python <skill>/scripts/how.py prediction --list  matching headings only, with file, line and size
  python <skill>/scripts/how.py --list             each file with its number of sections
  python <skill>/scripts/how.py --list --file quirks   every heading in files whose path has this text

<skill> is the skill's folder; the script finds the skill from its own location, so any working folder works.
A section runs from its heading to the next heading of the same or higher level; a bold lead-in
("- **`LockedSmartOnly` is inverted.** ..." or a paragraph starting "**Tags.** ...") runs to the end of its bullet or
paragraph (and through a code block its lead ends a colon before). Words match case-insensitively, a plural
matches its singular, and words like "the", "how" or "in" are ignored, as are [HARD ...] tags in headings.
A matching section prints whole when it fits; one too big prints its opening and its sub-headings, then the
smaller matches inside it. Closer matches print first; SKILL.md (already loaded) and the generated tables in
references/definition_fields/ print last. With no
heading match, it lists the sections whose own text has the most of the words, so you can open the right one.
Output stops near --max tokens (default 1,600, about 6,400 characters, so with its notes it stays under
Cline's 8,000-character cut of a tool result). Python 3.8 or later.
Adapted from scripts/how.py in the se-dev-blender skill (GV-Server-Mods/se-dev-blender), by the same author.
"""
import argparse, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAST = 'references/definition_fields/'  # generated tables print after the hand-written references
HEAD = re.compile(r'^(#{1,4}) (.*?)\s*$')
BOLD = re.compile(r'^(\s*)(- |\d+\. )?\*\*(.+?)\*\*')
STOP = {'a', 'an', 'the', 'in', 'on', 'of', 'to', 'for', 'and', 'or', 'with', 'from', 'is', 'my', 'how', 'why',
        'what', 'do', 'does', 'i', 'it', 'at', 'by'}


def skill_files(only=None):
    out = [os.path.join(ROOT, 'SKILL.md')]
    for dp, dn, fs in os.walk(os.path.join(ROOT, 'references')):
        dn.sort()
        out += [os.path.join(dp, f) for f in sorted(fs) if f.endswith('.md')]
    rel = lambda p: os.path.relpath(p, ROOT).replace('\\', '/')
    return [(rel(p), p) for p in out if not only or only.lower() in rel(p).lower()]


def sections(path):
    """Yield (line number, heading text, body lines) for headings and bold lead-ins."""
    with open(path, encoding='utf-8') as f:
        lines = f.read().splitlines()
    marks, fence = [], False
    for i, ln in enumerate(lines):
        if ln.startswith('```'):
            fence = not fence
        if fence:
            continue
        h = HEAD.match(ln)
        if h:
            marks.append((i, 'h', len(h.group(1)), h.group(2)))
            continue
        b = BOLD.match(ln)
        if b:
            marks.append((i, 'b' if b.group(2) else 'p', len(b.group(1)), b.group(3).rstrip('.:')))
    for k, (i, kind, level, title) in enumerate(marks):
        if kind == 'h':
            end = next((j for j, kd, lv, _ in marks[k + 1:] if kd == 'h' and lv <= level), len(lines))
        elif kind == 'p':  # a paragraph that opens with a bold lead-in: to the blank line or heading
            end = i + 1
            while end < len(lines) and lines[end].strip() and not HEAD.match(lines[end]):
                end += 1
            if lines[end - 1].rstrip().endswith(':'):  # a lead that introduces a code block takes the block
                j = end
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and lines[j].startswith('```'):
                    j += 1
                    while j < len(lines) and not lines[j].startswith('```'):
                        j += 1
                    end = min(j + 1, len(lines))
        else:  # a bullet: its continuation lines and nested bullets
            end, j = len(lines), i + 1
            while j < len(lines):
                nxt = lines[j]
                indent = len(nxt) - len(nxt.lstrip())
                if HEAD.match(nxt) or (nxt.strip() and indent <= level and not nxt.startswith(' ' * (level + 1))):
                    break
                if not nxt.strip() and (j + 1 >= len(lines) or not lines[j + 1].startswith(' ' * (level + 1))):
                    break
                j += 1
            end = j
        yield i + 1, title, lines[i:end]


def forms(w):
    """A word and its singular: 'backwards' also matches 'backward', 'boxes' 'box'."""
    out = {w}
    if len(w) > 3 and w.endswith('s'):
        out.add(w[:-1])
    if len(w) > 4 and w.endswith('es'):
        out.add(w[:-2])
    return out


def has(text, w):
    return any(v in text for v in forms(w))


def words_in(text, words):
    t = text.lower()
    return all(has(t, w) for w in words)


def clean(title):
    return re.sub(r'\s*\[[^\]]*\]', '', title).replace('`', '')


def inside(g, f):
    """True when section g lies within section f of the same file."""
    return g[0] == f[0] and f[1] < g[1] < f[1] + len(f[3])


def fallback(files, words, limit=20):
    """Sections whose own text (outside the smaller sections in them) has the most of the words."""
    scored = []
    for rel, path in files:
        secs = list(sections(path))
        for line, title, body in secs:
            inner = {l2 + k for l2, _, b2 in secs if line < l2 < line + len(body) for k in range(len(b2))}
            own = '\n'.join(ln for k, ln in enumerate(body) if line + k not in inner).lower()
            got = [w for w in words if has(own, w)]
            if got:
                count = sum(max(own.count(v) for v in forms(w)) for w in got)
                scored.append((len(got), count, rel, line, title, got))
    best = max((s[0] for s in scored), default=0)
    hits = [s for s in scored if s[0] == best and best >= min(2, len(words))]
    if not hits:
        print(f'No section has two or more of: {" ".join(words)}. Try other words, or --list --file <name>.',
              file=sys.stderr)
        return 1
    hits.sort(key=lambda s: (s[2].startswith(LAST), -s[1]))
    for n, _, rel, line, title, got in hits[:limit]:
        print(f'{rel}:{line}  {title}' + ('' if n == len(words) else f'  (has: {" ".join(got)})'))
    what = 'mention them' if best == len(words) else f'have {best} of the {len(words)} words'
    print(f'No heading has all of: {" ".join(words)}. {len(hits)} section(s) {what}, most mentions first'
          + (f' (first {limit} shown).' if len(hits) > limit else '.') + ' Rerun with heading words from the list,'
          ' or open the file at that line.', file=sys.stderr)
    return 0


def main():
    for s in (sys.stdout, sys.stderr):  # reference text has arrows and Greek letters; a Windows pipe is cp1252
        try:
            s.reconfigure(encoding='utf-8', errors='replace')
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('words', nargs='*')
    ap.add_argument('--list', action='store_true', help='list matching headings instead of printing them')
    ap.add_argument('--file', help='only files whose path contains this text')
    ap.add_argument('--max', type=int, default=1600, help='stop near this many tokens (characters / 4)')
    a = ap.parse_args()
    asked = [w.lower() for w in a.words]
    words = [w for w in asked if w not in STOP] or asked
    if not words and not a.file:
        for rel, path in skill_files():
            n = sum(1 for _ in sections(path))
            print(f'{rel}  ({n} sections)')
        print('Rerun with heading words, or --list --file <name> for one file\'s headings.', file=sys.stderr)
        return 0
    files = skill_files(a.file)
    secs = {rel: list(sections(path)) for rel, path in files}
    found = [(rel, line, title, body) for rel, _ in files for line, title, body in secs[rel]
             if not words or words_in(clean(title), words)]
    if words:  # a file's title holds the whole file: use it only when nothing smaller matches
        smaller = [f for f in found if not f[3][0].startswith('# ')]
        found = smaller or found
    if a.list or not words:
        for rel, line, title, body in found:
            print(f'{rel}:{line}  {title}  ({len(chr(10).join(body)) // 4} tokens)')
        return 0 if found else fallback(files, words)
    if not found:
        return fallback(files, words)

    def rank(f):
        title = set(re.findall(r'[a-z0-9]+', clean(f[2]).lower()))
        extra = sum(1 for t in title if not any(t in forms(w) or w in t for w in words))
        # SKILL.md is already in the agent's context, and the generated field tables are long: both print last
        where = 2 if f[0].startswith(LAST) else 1 if f[0] == 'SKILL.md' else 0
        return where, extra, len('\n'.join(f[3]))

    state = {'budget': a.max * 4, 'left': [], 'printed': False}

    def emit(f):
        rel, line, title, body = f
        text = f'==> {rel}:{line}\n' + '\n'.join(body) + '\n'
        if len(text) <= state['budget']:
            print(text)
            state['budget'] -= len(text) + 1
            state['printed'] = True
            return
        kids = sorted((g for g in found if inside(g, f) and not any(inside(g, h) and inside(h, f) for h in found)),
                      key=lambda g: g[1])
        if state['budget'] < 600:
            state['left'].append(f'{rel}:{line}  {title}  ({len(text) // 4} tokens)')
            for g in kids:
                emit(g)
            return
        subs = [(l2, t2) for l2, t2, b2 in secs[rel] if line < l2 < line + len(body) and b2[0].startswith('#')]
        lead_end = (subs[0][0] - line) if subs else len(body)
        room = min(state['budget'] - 500, 1200 if kids else state['budget'] - 500)
        out, size = [], 0
        for ln in body[:lead_end]:
            if size + len(ln) + 1 > room:
                break
            out.append(ln)
            size += len(ln) + 1
        cut = len(out) < lead_end
        note = [f'... ({len(text) // 4} tokens in all, cut at --max' + (', lead text cut' if cut else '') + ')']
        if subs:
            note.append('  sections inside: ' + '; '.join(f'{t2} ({l2})' for l2, t2 in subs[:15])
                        + ('; ...' if len(subs) > 15 else ''))
        block = f'==> {rel}:{line}\n' + '\n'.join(out + note) + '\n'
        print(block)
        state['budget'] -= len(block) + 1
        state['printed'] = True
        for g in kids:
            emit(g)

    tops = sorted((f for f in found if not any(inside(f, g) for g in found)), key=rank)
    for f in tops:
        emit(f)
    left = state['left']
    if left:
        print('Not printed, over what is left of --max: open the file at that line, add words, or raise --max:\n  '
              + '\n  '.join(left[:12]) + (f'\n  ... and {len(left) - 12} more' if len(left) > 12 else ''),
              file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
