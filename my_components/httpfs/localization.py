"""Build-time localization; no external tools needed for translation changes."""
from pathlib import Path
import gzip, hashlib, html, json, re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
TOKEN = re.compile(r'@@([A-Z_]+)@@')
STYLES = ('small', 'esphome')

def read_languages(root=ROOT):
    web = root / 'web'
    required = set().union(*(set(TOKEN.findall((web / f).read_text(encoding='utf-8'))) for f in ('httpfs.js','small.html','esphome.html'))) - {'LANGUAGE'}
    result = {}
    for path in sorted((root / 'languages').glob('*.txt')):
        data = {}
        lines = path.read_text(encoding='utf-8-sig').splitlines()
        if not lines or not lines[0].startswith('LANGUAGE='):
            raise ValueError(f'{path.name}: first line must be LANGUAGE=XX')
        for line in lines:
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            key, sep, value = line.partition('=')
            if not sep or key in data:
                raise ValueError(f'{path.name}: invalid or duplicate key {key}')
            data[key] = value
        code = data['LANGUAGE'].strip().upper()
        if not re.fullmatch(r'[A-Z][A-Z0-9_]{1,15}', code) or code in result:
            raise ValueError(f'{path.name}: invalid or duplicate language {code}')
        missing = required - data.keys()
        extra = data.keys() - required - {'LANGUAGE','NAME'}
        if missing or extra:
            raise ValueError(f'{path.name}: missing {sorted(missing)}, unknown {sorted(extra)}')
        if any(not data[k] for k in required):
            raise ValueError(f'{path.name}: empty translation')
        data['LANGUAGE'] = code.lower()
        result[code] = data
    if 'EN' not in result:
        raise ValueError('HTTPFS: EN language is required')
    return result

def js_escape(s):
    return json.dumps(s, ensure_ascii=False)[1:-1].replace("'", "\\u0027").replace('`','\\u0060').replace('$','\\u0024').replace('<','\\u003c').replace('>','\\u003e').replace('\u2028','\\u2028').replace('\u2029','\\u2029')

def write_changed(path, text):
    if not path.exists() or path.read_text(encoding='utf-8') != text:
        path.write_text(text, encoding='utf-8')


def minify_css(source):
    """Minify CSS comments and whitespace while preserving strings and selector spaces."""
    out = []
    i = 0
    pending_space = False
    quote = None
    punctuation = "{}:;,()[]"

    while i < len(source):
        ch = source[i]

        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < len(source):
                i += 1
                out.append(source[i])
            elif ch == quote:
                quote = None
            i += 1
            continue

        if ch in ("'", '"'):
            if pending_space and out and out[-1] not in punctuation:
                out.append(" ")
            pending_space = False
            quote = ch
            out.append(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < len(source) and source[i + 1] == "*":
            end = source.find("*/", i + 2)
            if end < 0:
                raise ValueError("HTTPFS: unterminated CSS comment")
            pending_space = True
            i = end + 2
            continue

        if ch.isspace():
            pending_space = True
            i += 1
            continue

        if pending_space and out:
            prev = out[-1]
            # Keep meaningful token separation and descendant-selector spaces.
            # In particular, whitespace before ':' can distinguish ".a :hover"
            # from ".a:hover", so it is intentionally retained.
            if prev not in punctuation and ch not in "{};,()[]":
                out.append(" ")
        pending_space = False

        if ch == "}" and out and out[-1] == ";":
            out.pop()

        out.append(ch)
        i += 1

    return "".join(out).strip()


def generate(root=ROOT):
    langs = read_languages(root)
    web = root / 'web'
    js = (web/'httpfs.js').read_text(encoding='utf-8')
    switch_component = (web/'esp-switch.js').read_text(encoding='utf-8')
    compact = (web/'httpfs.min.js').read_text(encoding='utf-8')
    if set(TOKEN.findall(js)) != set(TOKEN.findall(compact)):
        raise ValueError('HTTPFS: compact JS template is outdated; run tools/build_pages.py --offline')
    css = (web/'esphome.css').read_text(encoding='utf-8')
    minified_css = minify_css(css)
    write_changed(web/'esphome.min.css', minified_css + '\n')
    svg = (web/'storage_icon.svg').read_text(encoding='utf-8').strip()
    icon = '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,'+quote(svg,safe='/=:')+'">'
    inputs = [Path(__file__), *(x for x in sorted(web.glob('*')) if x.name != 'esphome.min.css'), *sorted((root/'languages').glob('*.txt'))]
    digest = hashlib.sha256(b''.join(x.name.encode()+b'\0'+x.read_bytes() for x in inputs if x.is_file())).hexdigest()
    stamp = root/'tools'/'language_cache.txt'
    if stamp.exists() and stamp.read_text().strip() == digest and all((root/('page_'+style+suffix+'.h')).exists() for style in STYLES for suffix in ('','_icon')):
        return (root/'tools'/'sizes.txt').read_text().splitlines()
    report=[]
    for style in STYLES:
        for enabled in (False,True):
            name=style+('_icon' if enabled else '')
            out=['#pragma once','#include "esphome/core/defines.h"','#include "esphome/core/progmem.h"','#include <cstdint>','#ifdef HTTPFS_PAGE_'+name.upper()]
            for i,(code, strings) in enumerate(langs.items()):
                template=(web/(style+'.html')).read_text(encoding='utf-8').replace('<!--ICON-->',icon if enabled else '')
                template=TOKEN.sub(lambda m:html.escape(strings[m[1]],quote=True),template)
                def render(source, stylesheet):
                    component = switch_component if style == 'esphome' else ''
                    return template.strip().replace('/*ESP_SWITCH*/',component).replace('/*JS*/',TOKEN.sub(lambda m:js_escape(strings[m[1]]),source)).replace('/*CSS*/',stylesheet)
                raw=render(js,css); page=render(compact,minified_css)
                data=gzip.compress(page.encode(),compresslevel=9,mtime=0)
                out += [(' #if' if i==0 else '#elif').strip()+' defined(HTTPFS_LANG_'+code+')','constexpr uint8_t INDEX_GZ[] PROGMEM = {']
                out += ['  '+', '.join(hex(x) for x in data[pos:pos+16])+',' for pos in range(0,len(data),16)]
                out += ['};']
                report.append(f'{name} {code}: {len(raw.encode())} -> {len(page.encode())} -> {len(data)} bytes')
            out += ['#else','#error HTTPFS language not selected','#endif','#endif']
            write_changed(root/('page_'+name+'.h'),'\n'.join(out)+'\n')
    write_changed(root/'tools'/'sizes.txt','\n'.join(report)+'\n')
    write_changed(stamp,digest+"\n")
    return report
