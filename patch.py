#!/usr/bin/env python3
"""Patch Telegram-iOS (gramsrv snapshot) into a RecodeGram iOS build.

Usage: python3 patch.py /path/to/telegram-ios
"""
import json
import os
import re
import sys

SERVER_IP = "31.77.232.21"
SERVER_PORT = 2398

# RecodeGram production RSA key (same as Android OwpengramServers.OWPENGRAM_RSA_KEY).
RSA_BODY = [
    "MIIBCgKCAQEA53Tjy+zVgYBH0y4QtSjUcKj0RwLZPZlV/hDW7LXxWZRkdTR8jvSA",
    "DErIJnpeq3qTaIMxfkRJ//kgf1XHt/tH9kERB3xKRBctcUBR5ruyho6DeCi3p2pP",
    "jvCzYttIVn0+cnV4sAjpzQ+V90VUbkNkYiEhasmUJ/PFTmmR5V8vMpMPG6OLRD8/",
    "JJKzKPXsbHF0KdY2fRv81QptYELHosXC8CQ5BMEQ5X5X33sDyYXIEQwvKy4ZS7Yw",
    "ZJlSQgrHwwOq4EHELgdJbflqY+MqvXbgD01NH57MlZlq2rgwggDy6XbgMcIelKA3",
    "awUJoadggJ65n72XujrnhIanSuZmJKGs4QIDAQAB",
]

APP_ID = "17349"
APP_HASH = "344583e45741c457fe1862106095a5eb"
APP_NAME = "RecodeGram"


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def must_replace(text, old, new, label, expected=1):
    count = text.count(old)
    if expected is not None and count != expected:
        raise SystemExit("%s: expected %d occurrence(s), found %d" % (label, expected, count))
    if count == 0:
        raise SystemExit("%s: no occurrences found" % label)
    return text.replace(old, new)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch.py <telegram-ios source dir>")
    root = os.path.abspath(sys.argv[1])
    print("Patching source at", root)

    # 1. Submodule URLs: two relative URLs break when cloned from the gramsrv fork.
    gp = os.path.join(root, ".gitmodules")
    g = read(gp)
    g = must_replace(g, "url=../rlottie.git", "url = https://github.com/TelegramMessenger/rlottie.git", "gitmodules rlottie")
    g = must_replace(g, "url=../tgcalls.git", "url = https://github.com/TelegramMessenger/tgcalls.git", "gitmodules tgcalls")
    write(gp, g)

    # 2. RSA public key used during MTProto auth (both testing and production sets).
    ap = os.path.join(root, "submodules/MtProtoKit/Sources/MTDatacenterAuthMessageService.m")
    a = read(ap)
    key_re = re.compile(
        r'initWithPublicKey:@"-----BEGIN RSA PUBLIC KEY-----\\n"\s*'
        r'(?:"[^"\n]*\\n"\s*)+'
        r'"-----END RSA PUBLIC KEY-----"\]'
    )
    body = "\n".join('             "%s\\n"' % line for line in RSA_BODY)
    replacement = (
        'initWithPublicKey:@"-----BEGIN RSA PUBLIC KEY-----\\n"\n'
        + body
        + '\n             "-----END RSA PUBLIC KEY-----"]'
    )
    # Use a callable replacement so re.sub does not interpret the literal \n
    # sequences that are part of the Objective-C string.
    a, n = key_re.subn(lambda m: replacement, a)
    if n != 2:
        raise SystemExit("RSA key blocks replaced: %d (expected 2)" % n)
    write(ap, a)
    print("  patched RSA key in 2 blocks")

    # 3. Datacenter address: seed + hard override so nothing reaches Telegram DCs.
    np_ = os.path.join(root, "submodules/TelegramCore/Sources/Network/Network.swift")
    n = read(np_)
    n = must_replace(
        n,
        '                2: ["10.172.61.102"]',
        '                2: ["%s"]' % SERVER_IP,
        "seed address",
    )
    anchor = '            apiEnvironment = apiEnvironment.withUpdatedLangPackCode(languageCode ?? "en")\n'
    override = anchor + (
        "\n"
        "            // RecodeGram: force every datacenter to our own MTProto server.\n"
        "            var recodegramDatacenterAddressOverrides: [NSNumber: MTDatacenterAddress] = [:]\n"
        "            for recodegramDcId in 1...5 {\n"
        '                recodegramDatacenterAddressOverrides[NSNumber(value: recodegramDcId)] = MTDatacenterAddress(ip: "%s", port: %d, preferForMedia: false, restrictToTcp: true, cdn: false, preferForProxy: false, secret: nil)\n'
        % (SERVER_IP, SERVER_PORT)
        + "            }\n"
        "            apiEnvironment.datacenterAddressOverrides = recodegramDatacenterAddressOverrides\n"
    )
    n = must_replace(n, anchor, override, "datacenter override anchor")
    write(np_, n)
    print("  patched datacenter seed + override")

    # 4. Branding in Bazel plist fragments and localized InfoPlist.strings.
    bp = os.path.join(root, "Telegram/BUILD")
    b = read(bp)
    for key in ("CFBundleDisplayName", "CFBundleName"):
        old = "    <key>%s</key>\n    <string>Telegram</string>" % key
        new = "    <key>%s</key>\n    <string>%s</string>" % (key, APP_NAME)
        b = must_replace(b, old, new, "BUILD " + key, expected=None)
    write(bp, b)

    strings_dir = os.path.join(root, "Telegram/Telegram-iOS")
    changed = 0
    for dirpath, _, filenames in os.walk(strings_dir):
        if not os.path.basename(dirpath).endswith(".lproj"):
            continue
        for fname in filenames:
            if fname != "InfoPlist.strings":
                continue
            sp = os.path.join(dirpath, fname)
            s = read(sp)
            s2, c = re.subn(r'("CFBundleDisplayName"\s*=\s*")[^"]*(";)', r"\1" + APP_NAME + r"\2", s)
            if c:
                write(sp, s2)
                changed += c
    print("  patched app name in BUILD and %d localized strings" % changed)

    # 5. The bundled fake provisioning profiles expired in 2026; push their
    #    expiration into the future so Bazel's plisttool accepts them.
    prov_dir = os.path.join(root, "build-system/fake-codesigning/profiles")
    prov_count = 0
    for fname in os.listdir(prov_dir):
        if not fname.endswith(".mobileprovision"):
            continue
        pp = os.path.join(prov_dir, fname)
        raw = open(pp, "rb").read()
        updated = raw.replace(b"<date>2026-", b"<date>2028-")
        if updated != raw:
            open(pp, "wb").write(updated)
            prov_count += 1
    print("  extended expiration in %d provisioning profiles" % prov_count)

    # 6. Build configuration: RecodeGram API credentials, keep fake-signing team id.
    cp = os.path.join(root, "build-system/appstore-configuration.json")
    cfg = json.loads(read(cp))
    cfg["api_id"] = APP_ID
    cfg["api_hash"] = APP_HASH
    # bundle_id/team_id intentionally unchanged: the bundled fake provisioning
    # profiles are issued for ph.telegra.Telegraph under C67CF9S4VU.
    out_cfg = os.path.join(root, "build-system/recodegram-configuration.json")
    write(out_cfg, json.dumps(cfg, indent="\t", ensure_ascii=False) + "\n")
    print("  wrote", out_cfg)

    print("Patch complete.")


if __name__ == "__main__":
    main()
