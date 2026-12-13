#!/usr/bin/env python3
"""RecodeGram: replace t.me -> r.me and tg:// -> rg:// across the iOS source.

Run AFTER patch.py on the freshly cloned source tree. Handler files that parse
the tg:// scheme are kept canonical (tg:) and get an rg:// alias instead, so
both old and new links keep working.
"""
import os, re, sys

root = sys.argv[1] if len(sys.argv) > 1 else '.'
skip_dirs = {'.git', 'bazel-out', 'bazel-bin', 'bazel-testlogs', 'Pods', '.build'}
exts = {'.swift', '.m', '.h', '.mm', '.strings', '.plist', '.json', '.py', '.entitlements'}
# Files that parse tg:// themselves: keep canonical, add alias below.
handler_names = {
    'UrlHandling.swift', 'UrlWhitelist.swift', 'BrowserWebContent.swift',
    'BrowserMarkdown.swift', 'CustomEmojiMarkdownMarker.swift',
}
rx_me = re.compile(r'(?<![A-Za-z0-9_.])t\.me')
rx_tg = re.compile(r'(?<![A-Za-z0-9_])tg://')

changed = 0
for dp, dns, fns in os.walk(root):
    dns[:] = [d for d in dns if d not in skip_dirs]
    for fn in fns:
        if os.path.splitext(fn)[1] not in exts:
            continue
        if fn in handler_names:
            continue
        p = os.path.join(dp, fn)
        try:
            t = open(p, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        n = rx_me.sub('r.me', t)
        n = rx_tg.sub('rg://', n)
        if n != t:
            try:
                open(p, 'w', encoding='utf-8', newline='').write(n)
                changed += 1
            except Exception:
                pass
print('rebrand: files changed:', changed)

def patch(path, old, new, label):
    p = os.path.join(root, path)
    if not os.path.exists(p):
        print('rebrand: MISSING', path, 'for', label)
        return
    t = open(p, encoding='utf-8', errors='ignore').read()
    if old not in t:
        print('rebrand: anchor missing', label)
        return
    open(p, 'w', encoding='utf-8', newline='').write(t.replace(old, new))
    print('rebrand: patched', label)

# r.me host aliases
patch('submodules/UrlHandling/Sources/UrlHandling.swift',
      '"t.me", "telegram.dog"',
      '"t.me", "r.me", "www.r.me", "telegram.dog"', 'UrlHandling hosts')
patch('submodules/UrlWhitelist/Sources/UrlWhitelist.swift',
      '"t.me",',
      '"t.me", "r.me", "www.r.me",', 'UrlWhitelist hosts')
# tg:// aliases in handlers
patch('submodules/UrlWhitelist/Sources/UrlWhitelist.swift',
      'url.hasPrefix("tg://premium_multigift") || url.hasPrefix("tg://premium_offer")',
      'url.hasPrefix("tg://premium_multigift") || url.hasPrefix("rg://premium_multigift") || url.hasPrefix("tg://premium_offer") || url.hasPrefix("rg://premium_offer")',
      'UrlWhitelist tg alias')
patch('submodules/BrowserUI/Sources/BrowserWebContent.swift',
      'url.hasPrefix("tg://")',
      '(url.hasPrefix("tg://") || url.hasPrefix("rg://"))', 'BrowserWebContent tg alias')
uh = os.path.join(root, 'submodules/UrlHandling/Sources/UrlHandling.swift')
if os.path.exists(uh):
    t = open(uh, encoding='utf-8', errors='ignore').read()
    cnt = t.count('parsedUrl.scheme == "tg"')
    if cnt:
        t = t.replace('parsedUrl.scheme == "tg"',
                      '(parsedUrl.scheme == "tg" || parsedUrl.scheme == "rg")')
        open(uh, 'w', encoding='utf-8', newline='').write(t)
        print('rebrand: UrlHandling scheme aliases:', cnt)
print('rebrand: done')
