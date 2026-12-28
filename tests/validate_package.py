#!/usr/bin/env python3
"""Offline structural checks. Does not execute tutorial commands or validate live APIs."""
from pathlib import Path
import argparse
import ast
import json
import re
import shutil
import subprocess
import tempfile
import urllib.parse
ROOT=Path(__file__).resolve().parents[1]


# Outline only: this checker handles inline link/image destinations, not
# Markdown reference definitions or block structure.
# A label may wrap onto following lines, but a blank line ends the paragraph.
LINK_START = re.compile(r'!?\[(?:[^\]\n]|\n(?![ \t]*\n))*\]\([ \t]*')
ANGLE_TARGET = re.compile(r'<((?:\\[^\n]|[^<>\\\n])*)>')
LINK_END = re.compile(r"""(?:[ \t]+(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\((?:\\.|[^()\\\n])*\)))?[ \t]*\)""")


# Not a destination this checker understands, e.g. unescaped spaces. Such text
# still looks like a link, so its path is checked rather than skipped.
LOOSE_TARGET = re.compile(r'([^)]+)\)')


def loose_target(text, start):
    match = LOOSE_TARGET.match(text, start)
    if match:
        target = re.split(r'\s+["\'(]', match[1], maxsplit=1)[0].strip().strip('<>')
        if target:
            yield target


def link_targets(text):
    for match in LINK_START.finditer(text):
        start = end = match.end()
        if text.startswith('<', start):
            angled = ANGLE_TARGET.match(text, start)
            if not angled:
                yield from loose_target(text, start)
                continue
            target, end = angled[1], angled.end()
        else:
            depth = 0
            while end < len(text):
                char = text[end]
                if char.isspace() or (char == ')' and not depth):
                    break
                if char == '\\' and end + 1 < len(text) and text[end + 1] in r'\()':
                    end += 2
                    continue
                if char == '(':
                    depth += 1
                elif char == ')':
                    depth -= 1
                end += 1
            if depth:
                yield from loose_target(text, start)
                continue
            target = text[start:end]
        if target and LINK_END.match(text, end):
            yield re.sub(r'\\([\\()<>])', r'\1', target)
        elif target:
            yield from loose_target(text, start)


def split_fences(text):
    """Collect top-level shell examples and linkable prose in a single pass."""
    prose, scripts = [], []
    lines = iter(text.splitlines(keepends=True))
    for line in lines:
        opener = re.match(r'^( {0,3})(`{3,}|~{3,})(.*)', line)
        if not opener or (opener[2][0] == '`' and '`' in opener[3]):
            prose.append(line)
            continue

        indent, marker, info = opener.groups()
        # A shorter or different fence can occur in a Markdown example.
        closing = re.compile(r'^ {0,3}' + marker[0] + r'{%d,}[ \t]*$' % len(marker))
        body = []
        for part in lines:
            if closing.match(part):
                break
            body.append(re.sub(r'^ {0,%d}' % len(indent), '', part))
        words = info.split(maxsplit=1)
        if words and words[0].lower() in ('bash', 'sh'):
            scripts.append(''.join(body))
        prose.append('\n')
    return ''.join(prose), scripts


def read_catalog(path, counts, problems):
    """Check record types before comparing IDs or looking up tutorial files."""
    try:
        catalog = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        problems.append(f'catalog.json: {exc}')
        return []
    counts['json_files'] += 1
    if not isinstance(catalog, list):
        problems.append('catalog.json: expected a list of tutorials')
        return []

    entries = []
    for row, item in enumerate(catalog, 1):
        # True and 1.0 both compare equal to 1 in a set of Python values.
        if (not isinstance(item, dict) or type(item.get('id')) is not int
                or not isinstance(item.get('path'), str) or not item['path'].strip()):
            problems.append(f'catalog.json: row {row} needs an integer id and a nonempty path')
            continue
        entries.append(item)
    if len(catalog) != 48 or {item['id'] for item in entries} != set(range(1, 49)):
        problems.append('catalog must contain IDs 1..48 exactly')
    return entries


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path);args=p.parse_args()
    problems=[];counts={'tutorials':0,'markdown_files':0,'local_links':0,'bash_blocks':0,'python_files':0,'json_files':0,'node_files':0,'yaml_files':0}
    catalog = ROOT / 'catalog.json'
    seen_sources = {}
    for item in read_catalog(catalog, counts, problems):
        f=ROOT/item['path']
        if not f.is_file():problems.append('missing tutorial: '+item['path']);continue
        source = f.resolve()
        if source in seen_sources:
            problems.append(f"catalog.json: ID {item['id']} repeats the tutorial source for ID {seen_sources[source]}: {item['path']}")
            continue
        seen_sources[source] = item['id']
        text=f.read_text();counts['tutorials']+=1
        if len(text)<1000:problems.append('tutorial too short for a full article: '+item['path'])
        if '##' not in text or '验收' not in text and '检查' not in text:problems.append('missing practical checks: '+item['path'])
    for f in sorted(ROOT.rglob('*')):
        if f == catalog or not f.is_file() or '__pycache__' in f.parts:continue
        rel=f.relative_to(ROOT).as_posix()
        try:
            if f.suffix=='.py':ast.parse(f.read_text(),filename=rel);counts['python_files']+=1
            if f.suffix=='.json':json.loads(f.read_text());counts['json_files']+=1
            if f.suffix=='.mjs':
                proc=subprocess.run(['node','--check',str(f)],capture_output=True,text=True)
                counts['node_files']+=1
                if proc.returncode:problems.append(rel+': '+proc.stderr[:300])
            if f.suffix in {'.yaml','.yml'}:
                try:
                    import yaml
                    yaml.load(f.read_text(),Loader=yaml.BaseLoader);counts['yaml_files']+=1
                except ImportError:problems.append('PyYAML absent; YAML parse not performed')
            if f.suffix!='.md':continue
            stripped, scripts = split_fences(f.read_text())
            counts['markdown_files']+=1
            for index,script in enumerate(scripts,1):
                counts['bash_blocks']+=1
                proc=subprocess.run(['bash','-n'],input=script,capture_output=True,text=True)
                if proc.returncode:problems.append(f'{rel} shell block {index}: {proc.stderr}')
            for target in link_targets(stripped):
                if target.startswith(('https://','http://','mailto:','#','data:')):continue
                path=urllib.parse.unquote(target.split('#',1)[0].split('?',1)[0])
                if not path:continue
                counts['local_links']+=1
                if not (f.parent/path).exists():problems.append(f'{rel}: missing link {target}')
        except (ValueError,SyntaxError,OSError) as e:problems.append(rel+': '+str(e))
    result={'passed':not problems,'counts':counts,'problems':problems,'scope':'syntax, document paths and presence only; shell blocks NOT executed; no live generation'}
    text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.output:args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(text)
    print(text);return 1 if problems else 0
if __name__=='__main__':raise SystemExit(main())
