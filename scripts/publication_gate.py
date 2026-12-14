"""Check inventory and additional confidentiality patterns without printing matches."""

import argparse
from collections import Counter
from math import log2
from pathlib import Path
import re
import subprocess


RULES = {
    'private-path': re.compile(r'(?i)(?:[a-z]:[/\\](?:users|claude|freecc)\b|/(?:home|users)/[\w.-]+/)'),
    'direct-personal-contact': re.compile(r'(?i)[\w.+-]+@(?:gmail|outlook|hotmail|yahoo|protonmail)\.[a-z]+'),
    'credential-format': re.compile(r'(?i)(?:ghp_|github_pat_|sk-or-v1-|nvapi-|AIza)[a-z0-9_-]{18,}'),
    'private-key-format': re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
    'authorization-value': re.compile(r'(?i)\bBearer\s+[a-z0-9._~+/=-]{20,}'),
}
ASSIGNMENT = re.compile(r'''(?i)(?:\b(?:secret|token|password|api[_-]?key)\b)["']?\s*[:=]\s*["']?([a-z0-9_./+=-]{25,})''')


def git(*arguments, input_data=None):
    return subprocess.run(('git', *arguments), input=input_data, capture_output=True, check=False)


def git_success(*arguments):
    result = git(*arguments)
    if result.returncode:
        raise RuntimeError('Git inventory command failed')
    return result.stdout


def names(raw):
    return {item.decode('utf-8') for item in raw.split(b'\0') if item}


def entropy(value):
    return -sum((count / len(value)) * log2(count / len(value)) for count in Counter(value).values())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--staged', action='store_true')
    args = parser.parse_args()
    allowlist_name = 'publication-allowlist.txt'
    if args.staged:
        allowlist_data = git_success('show', f':{allowlist_name}').decode('utf-8')
        actual = names(git_success('ls-files', '--cached', '-z'))
    else:
        allowlist_data = Path(allowlist_name).read_text(encoding='utf-8')
        actual = names(git_success('ls-files', '--cached', '--others', '--exclude-standard', '-z'))
    entries = allowlist_data.splitlines()
    expected = set(entries)
    if actual != expected or len(expected) != len(entries):
        raise SystemExit(f'File allowlist mismatch: {len(actual - expected)} unexpected, {len(expected - actual)} missing.')
    ignored = git('check-ignore', '--no-index', '-z', '--stdin', input_data=b'\0'.join(name.encode() for name in sorted(actual)) + b'\0')
    if ignored.returncode != 1:
        raise SystemExit('Ignored file tracked or ignore policy could not be verified.')
    findings = []
    for name in sorted(actual):
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or path.is_symlink():
            raise SystemExit('Unsafe repository path.')
        data = git_success('show', f':{name}') if args.staged else path.read_bytes()
        if b'\0' in data or len(data) > 256 * 1024:
            raise SystemExit('Unexpected binary or oversized publication file.')
        contents = data.decode('utf-8')
        for number, line in enumerate(contents.splitlines(), 1):
            for label, pattern in RULES.items():
                if pattern.search(line):
                    findings.append((name, number, label))
            for match in ASSIGNMENT.finditer(line):
                if entropy(match[1]) >= 3.8:
                    findings.append((name, number, 'high-entropy credential assignment'))
    for name, number, rule in findings:
        print(f'{name}:{number}: {rule}')
    if findings:
        raise SystemExit('Secondary confidentiality scan failed. Inspect privately.')
    print(f'Publication inventory and secondary confidentiality checks passed for {len(actual)} files.')


if __name__ == '__main__':
    main()
