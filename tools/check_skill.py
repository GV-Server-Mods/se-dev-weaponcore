"""Check the skill stays loadable by any agent: size budgets, frontmatter, paths and section references.

Adapted from tools/check_skill.py in the se-dev-blender skill (GV-Server-Mods/se-dev-blender), by the same author.

  python tools/check_skill.py          report problems; exit 1 if any
  python tools/check_skill.py --sizes  also list every file's estimated tokens
  python tools/check_skill.py --root <skill folder>   check another copy (the tests use this)

Budgets (tokens estimated as characters / 4, line endings excluded):
- SKILL.md: description plus body at most 7,500 characters. Cline hands the model a skill as one tool result
  ("Description: <description>" plus the body) and cuts any tool result over 8,000 characters out of the
  middle (DEFAULT_MAX_TOOL_RESULT_CHARS in its message-builder.ts, checked 2026-12-03). That is stricter than
  the Agent Skills spec's 5,000 tokens and 500 lines, which are checked too. The description: at most 1,024
  characters (spec limit); name: lowercase letters, digits and hyphens, at most 64, the same as the folder.
- Each references/**/*.md: at most 5,000 tokens. Split a file that grows past it into an index at the same
  path plus parts in a folder of the same name (see references/quirks.md).
Reads: an agent's read tool takes one file per call up to a limit; the strictest seen is Antigravity's 800 lines
or 46,080 bytes, and most cut lines over 2,000 characters. So every shipped .md (SKILL.md, references/) stays
within 800 lines and 46,080 bytes, every line of a shipped .md or .py is at most 2,000 characters, and every
script's docstring (how to call it) ends before line 800. The .json data files are exempt: scripts read them,
agents query them with scripts/query_wc_fields.py.
Paths: every `references/...md`, `scripts/...py` and `tools/...py` named in a .md or .py file exists.
Sections: a path followed by quoted section names ("Targeting", "Damage") names headings or bold
lead-ins that exist in that file.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_TOKENS, SKILL_LINES, REF_TOKENS, DESC_CHARS, CLINE_CHARS = 5000, 500, 5000, 1024, 7500
READ_LINES, READ_BYTES, LINE_CHARS = 800, 46080, 2000

HEAD = re.compile(r'^#{1,4} (.*?)\s*$')
BOLD = re.compile(r'^\s*(?:- |\d+\. )?\*\*(.+?)\*\*')
PATH = re.compile(r'\b((?:references|scripts|tools)/[A-Za-z0-9_./-]+\.(?:md|py|json))')
# a path, then quoted names: `references/x.md` ("A", "B") or `references/x.md`, "A" and "B"
SECREF = re.compile(r'(?<![A-Za-z0-9_/.-])((?:references/[A-Za-z0-9_/-]+\.md)|[a-z0-9-]+\.md|SKILL\.md)`?\s*(?:\(|,|:)?\s*((?:["“][^"”]+["”]'
                    r'(?:\s*(?:,|and|or)\s*)?)+)')
QUOTED = re.compile(r'["“]([^"”]+)["”]')


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def tokens(text):
    return len(text.replace('\r', '')) // 4


def norm(s):
    s = re.sub(r'\[[^\]]*\]', '', s.replace('`', ''))
    return re.sub(r'\s+', ' ', s).strip().strip('.:').strip().lower()


def sections(path, cache={}):
    if path not in cache:
        names, fence = set(), False
        for line in read(path).splitlines():
            if line.startswith('```'):
                fence = not fence
            if fence:
                continue
            m = HEAD.match(line) or BOLD.match(line)
            if m:
                names.add(norm(m.group(1)))
        cache[path] = names
    return cache[path]


def files(exts):
    for dp, dn, fs in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in ('.git', '__pycache__', 'evals')]
        for f in fs:
            if f.endswith(exts):
                yield os.path.join(dp, f)


def frontmatter(text):
    m = re.match(r'---\r?\n(.*?)\r?\n---', text, re.S)
    if not m:
        return {}
    fm, key = {}, None
    for line in m.group(1).splitlines():
        k = re.match(r'^([a-z-]+):\s*(.*)$', line)
        if k:
            key = k.group(1); fm[key] = '' if k.group(2) in ('>-', '>', '|', '|-') else k.group(2)
        elif key:
            fm[key] = (fm[key] + ' ' + line.strip()).strip()
    return fm


def main(argv=None):
    global ROOT
    argv = sys.argv[1:] if argv is None else argv
    if '--root' in argv:
        ROOT = os.path.abspath(argv[argv.index('--root') + 1])
    problems, sizes = [], []
    rel = lambda p: os.path.relpath(p, ROOT).replace('\\', '/')

    skill = read(os.path.join(ROOT, 'SKILL.md'))
    fm = frontmatter(skill)
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', fm.get('name', '')) or len(fm.get('name', '')) > 64:
        problems.append(f"SKILL.md: name {fm.get('name')!r} must be lowercase letters, digits and hyphens, at most 64")
    folder = os.path.basename(os.path.normpath(ROOT))
    if fm.get('name') != folder:
        problems.append(f"SKILL.md: name {fm.get('name')!r} differs from the folder {folder!r} (Cline skips the skill)")
    d = fm.get('description', '')
    if not d or len(d) > DESC_CHARS:
        problems.append(f'SKILL.md: description is {len(d)} characters (limit {DESC_CHARS})')
    body = re.sub(r'^---\r?\n.*?\r?\n---\r?\n', '', skill, count=1, flags=re.S)
    cline = len(d) + len(body)
    if cline > CLINE_CHARS:
        problems.append(f'SKILL.md: description plus body is {len(d) + len(body)} characters (limit {CLINE_CHARS}: '
                        'Cline cuts the middle out of a longer skill)')
    t, n = tokens(skill), skill.count('\n') + 1
    if t > SKILL_TOKENS or n > SKILL_LINES:
        problems.append(f'SKILL.md: about {t} tokens, {n} lines (limits {SKILL_TOKENS} tokens, {SKILL_LINES} lines)')
    sizes.append((t, 'SKILL.md'))

    for p in files(('.md',)):
        r = rel(p)
        if r.startswith('references/'):
            t = tokens(read(p))
            sizes.append((t, r))
            if t > REF_TOKENS:
                problems.append(f'{r}: about {t} tokens (limit {REF_TOKENS}); split it into an index and parts')

    for p in files(('.md', '.py')):
        r, text = rel(p), read(p)
        if not (r in ('SKILL.md', 'README.md') or r.startswith(('references/', 'scripts/'))):
            continue  # shipped content only: maintainer docs and this script hold example paths
        lines = text.splitlines()
        for i, ln in enumerate(lines, 1):
            if len(ln) > LINE_CHARS:
                problems.append(f'{r}:{i}: line is {len(ln)} characters (limit {LINE_CHARS})')
        if r.endswith('.md') and r != 'README.md':
            size = os.path.getsize(p)
            if len(lines) > READ_LINES or size > READ_BYTES:
                problems.append(f'{r}: {len(lines)} lines, {size} bytes (one read takes {READ_LINES} lines, '
                                f'{READ_BYTES} bytes)')
        if r.endswith('.py'):
            m = re.match(r'\s*(?:#[^\n]*\n\s*)*[rRbBuU]?("""|\'\'\')(.*?)\1', text, re.S)
            end = text.count('\n', 0, m.end()) + 1 if m else None
            if end is None or end > READ_LINES:
                problems.append(f'{r}: its docstring (how to call it) must open the file and end before line '
                                f'{READ_LINES}')
        for m in PATH.finditer(text):
            target = m.group(1).rstrip('.')
            if '<' in target or '*' in target:
                continue
            if not os.path.exists(os.path.join(ROOT, target)):
                line = text.count('\n', 0, m.start()) + 1
                problems.append(f'{r}:{line}: path {target} does not exist')
        for m in SECREF.finditer(text):
            name = m.group(1)
            if '/' not in name and name != 'SKILL.md':
                name = 'references/' + name  # a bare reference name, as references write each other
            target = os.path.join(ROOT, name)
            if not os.path.isfile(target):
                continue
            have = sections(target)
            for q in QUOTED.findall(m.group(2)):
                k = norm(q)
                if not any(h == k or h.startswith(k) for h in have):
                    line = text.count('\n', 0, m.start()) + 1
                    problems.append(f'{r}:{line}: section "{q.strip()}" is not in {name}')

    if '--sizes' in argv:
        print(f'SKILL.md description plus body: {cline} characters (limit {CLINE_CHARS})')
        for t, r in sorted(sizes, reverse=True):
            print(f'{t:6d}  {r}')
    for pr in problems:
        print(pr)
    print(f'{len(problems)} problem(s)')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
