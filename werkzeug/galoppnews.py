"""Übernimmt neue Vorlagen aus der Auslandswertung. Keine fremden SVGs."""
from datetime import date
import json
from pathlib import Path
import re
import urllib.request
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
BOOK = json.loads(Path(__file__).with_name('rennfarben-muster.json').read_text())
URL = 'https://galoppnews.com/.netlify/functions/galopp-daten?key=rennfarben162'


def draw(design):
    def part(zone, index):
        name, *colors = design[zone]
        pattern = BOOK[zone][name][index]
        if len(colors) != 1 + int('@1' in pattern):
            raise ValueError('Farbanzahl')
        for i, color in enumerate(colors):
            if not re.fullmatch('[A-F0-9]{6}', color):
                raise ValueError('Farbwert')
            pattern = pattern.replace('@' + str(i), '#' + color)
        return pattern
    left, right, body = part('arms', 0), part('arms', 1), part('torso', 0)
    frame = BOOK['frame']
    if all(sum(bytes.fromhex(design[z][1])) >= 80 for z in ('arms', 'torso')):
        frame = frame.replace('#6B7480', '#111111')
    svg = frame.replace('$L', left).replace('$R', right).replace('$T', body)
    svg = svg.replace('$K', '#' + design['torso'][1])
    ElementTree.fromstring(svg)
    return svg


def apply(feed, root=ROOT):
    if feed['version'] != 1 or not isinstance(feed['entries'], list) or len(feed['entries']) > 100:
        raise ValueError('Datenformat')
    path = root / 'rennfarben-vorlagen.json'
    data = json.loads(path.read_text())
    known = data['vorlagen']
    count = errors = 0
    for item in feed['entries']:
        try:
            key = item['template']
            if not re.fullmatch('[0-9a-f]{32}', key) or key == '71cd4521f6652eac8803fe766d595d66':
                raise ValueError('Leere oder ungültige Vorlage')
            if key in known:
                continue
            if not re.fullmatch('[0-9a-f]{64}', item['digest']):
                raise ValueError('Bildkennung')
            owner, horse = (item[k].strip() for k in ('owner', 'horse'))
            if not all(0 < len(s) <= 200 and s.isprintable() and not set('<>') & set(s) for s in (owner, horse)):
                raise ValueError('Name')
            record = dict(besitzer=[owner], pferd=horse, renntag=date.fromisoformat(item['date']).isoformat(),
                          automatisch=True, sha256=item['digest'])
            if re.fullmatch('[0-9]{1,20}', str(item.get('owner_id'))):
                record['pw_owner_id'] = str(item['owner_id'])
            svg = draw(item['design'])
            dest = root / 'zeichnungen' / 'vorlagen' / (key + '.svg')
            if dest.exists() and dest.read_text() != svg:
                raise ValueError('Zeichnung vorhanden')
            if not dest.exists():
                dest.write_text(svg)
            record['svg_override'] = dest.relative_to(root).as_posix()
            known[key] = record
            count += 1
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            errors += 1
    if count:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n')
    print(f'{count} neue Zeichnungen, {errors} ungültige Datensätze')
    return count, errors


if __name__ == '__main__':
    with urllib.request.urlopen(URL, timeout=30) as response:
        if response.url != URL:
            raise ValueError('Unerwartete Weiterleitung')
        _, errors = apply(json.loads(response.read(1000000)))
    if errors:
        print('::warning::Ungültige Einträge im GaloppNews-Import')
