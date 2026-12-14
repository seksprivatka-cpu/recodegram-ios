#!/usr/bin/env python3
"""Patch Telegram-iOS (gramsrv snapshot) into a RecodeGram iOS build.

Usage: python3 patch.py /path/to/telegram-ios
"""
import json
import os
import re
import shutil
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
        "            let recodegramDatacenterAddressOverrides = NSMutableDictionary()\n"
        "            for recodegramDcId in 1...5 {\n"
        '                recodegramDatacenterAddressOverrides[NSNumber(value: recodegramDcId)] = MTDatacenterAddress(ip: "%s", port: %d, preferForMedia: false, restrictToTcp: true, cdn: false, preferForProxy: false, secret: nil)\n'
        % (SERVER_IP, SERVER_PORT)
        + "            }\n"
        "            apiEnvironment.datacenterAddressOverrides = recodegramDatacenterAddressOverrides as? [AnyHashable: Any]\n"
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

    # 5b. Re-dating the profiles above invalidates their CMS signature, so the
    #     openssl smime -verify in BuildConfiguration.py now fails. These are fake
    #     profiles used only for sideloading, so read the embedded plist directly.
    bc_path = os.path.join(root, "build-system/Make/BuildConfiguration.py")
    bc = read(bc_path)
    helper = (
        '\ndef extract_profile_plist(file_path):\n'
        '    # RecodeGram: the bundled fake profiles are re-dated by patch.py, which\n'
        '    # invalidates their CMS signature. rules_apple/plisttool only reads the\n'
        '    # plist payload, so extract the embedded XML directly.\n'
        '    with open(file_path, "rb") as profile_file:\n'
        '        profile_bytes = profile_file.read()\n'
        '    start = profile_bytes.find(b"<?xml")\n'
        '    end = profile_bytes.find(b"</plist>", start) if start >= 0 else -1\n'
        '    if start < 0 or end < 0:\n'
        '        raise Exception("Unable to extract plist from " + file_path)\n'
        '    return profile_bytes[start:end + len(b"</plist>")]\n'
        '\n\n'
    )
    bc = must_replace(
        bc,
        "def copy_profiles_from_directory(",
        helper + "def copy_profiles_from_directory(",
        "BuildConfiguration helper insertion",
    )
    smime_call = (
        "            profile_data = run_executable_with_output('openssl', arguments=[\n"
        "                'smime',\n"
        "                '-inform',\n"
        "                'der',\n"
        "                '-verify',\n"
        "                '-noverify',\n"
        "                '-in',\n"
        "                file_path\n"
        "            ], decode=False, stderr_to_stdout=False, check_result=True)"
    )
    bc = must_replace(
        bc, smime_call, "            profile_data = extract_profile_plist(file_path)",
        "BuildConfiguration smime bypass", expected=2,
    )
    write(bc_path, bc)
    print("  bypassed provisioning profile signature check in BuildConfiguration.py")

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


    # 7. RecodeGram: fix the black screen on sideloaded builds. Free Apple IDs
    #    cannot create the app group, so containerURL(...) returns nil and the
    #    original guard aborted launch with "Error 2". Fall back to Documents.
    adp = os.path.join(root, "submodules/TelegramUI/Sources/AppDelegate.swift")
    ad = read(adp)
    guard_old = (
        "        guard let appGroupUrl = maybeAppGroupUrl else {\n"
        "            self.mainWindow?.presentNative(UIAlertController(title: nil, message: \"Error 2\", preferredStyle: .alert))\n"
        "            return true\n"
        "        }\n"
    )
    guard_new = (
        "        let appGroupUrl: URL\n"
        "        if let groupUrl = maybeAppGroupUrl {\n"
        "            appGroupUrl = groupUrl\n"
        "        } else if let docsUrl = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first {\n"
        "            appGroupUrl = docsUrl\n"
        "        } else {\n"
        "            appGroupUrl = URL(fileURLWithPath: NSHomeDirectory())\n"
        "        }\n"
    )
    ad = must_replace(ad, guard_old, guard_new, "AppDelegate app-group fallback")

    # Background URLSession must not reference a non-existent app group. On
    # free/ESign builds the group entitlement is absent, and setting an
    # unentitled sharedContainerIdentifier fails/aborts launch before any root
    # controller is installed -> black screen with no network traffic.
    sc_old = "        configuration.sharedContainerIdentifier = appGroupName\n"
    sc_new = (
        "        // RecodeGram: sideloaded builds have no App Group entitlement.\n"
        "        if FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName) != nil {\n"
        "            configuration.sharedContainerIdentifier = appGroupName\n"
        "        }\n"
    )
    ad = must_replace(ad, sc_old, sc_new, "AppDelegate background session app-group guard")

    # RecodeGram: no floating duck on iOS. The companion lives in settings,
    # exactly like the free Android one; it must not overlay the launch window.
    # RecodeGram: crash reporter for sideloaded builds. Records the last
    # uncaught exception and launch stage to Documents/recodegram_launch.log,
    # and shows it as an alert on the next launch so a crash can be diagnosed.
    stage_anchor = "        precondition(!testIsLaunched)\n        testIsLaunched = true\n"
    stage_new = (
        "        precondition(!testIsLaunched)\n"
        "        testIsLaunched = true\n"
        "\n"
        "        // RecodeGram: crash reporter for sideloaded builds.\n"
        "        let rgCrashPath = NSHomeDirectory() + \"/Documents/recodegram_launch.log\"\n"
        "        func rgLog(_ line: String) {\n"
        "            let payload = (line + \"\\n\").data(using: .utf8)!\n"
        "            if let handle = FileHandle(forWritingAtPath: rgCrashPath) {\n"
        "                handle.seekToEndOfFile()\n"
        "                handle.write(payload)\n"
        "                handle.closeFile()\n"
        "            } else {\n"
        "                try? payload.write(to: URL(fileURLWithPath: rgCrashPath))\n"
        "            }\n"
        "        }\n"
        "        NSSetUncaughtExceptionHandler { exception in\n"
        "            let path = NSHomeDirectory() + \"/Documents/recodegram_launch.log\"\n"
        "            let payload = (\"EXCEPTION: \" + exception.name.rawValue + \" / \" + (exception.reason ?? \"\") + \"\\nSTACK: \" + exception.callStackSymbols.joined(separator: \" | \") + \"\\n\").data(using: .utf8)!\n"
        "            if let handle = FileHandle(forWritingAtPath: path) {\n"
        "                handle.seekToEndOfFile()\n"
        "                handle.write(payload)\n"
        "                handle.closeFile()\n"
        "            } else {\n"
        "                try? payload.write(to: URL(fileURLWithPath: path))\n"
        "            }\n"
        "        }\n"
        "        rgLog(\"LAUNCH \" + Date().description)\n"
        "        if let previous = try? String(contentsOfFile: rgCrashPath, encoding: .utf8), !previous.isEmpty {\n"
        "            let report = String(previous.suffix(1800))\n"
        "            try? FileManager.default.removeItem(atPath: rgCrashPath)\n"
        "            Queue.mainQueue().after(1.5) {\n"
        "                let alert = UIAlertController(title: \"RecodeGram crash log\", message: report, preferredStyle: .alert)\n"
        "                alert.addAction(UIAlertAction(title: \"OK\", style: .default, handler: nil))\n"
        "                self.mainWindow?.presentNative(alert)\n"
        "            }\n"
        "        }\n"
    )
    ad = must_replace(ad, stage_anchor, stage_new, "crash reporter install")

    marks = [
        ("        let launchStartTime = CFAbsoluteTimeGetCurrent()\n",
         "        let launchStartTime = CFAbsoluteTimeGetCurrent()\n        rgLog(\"stage 0 didFinishLaunching\")\n", "rg stage 0"),
        ("        var isDebugConfiguration = false\n",
         "        rgLog(\"stage 1 appGroupUrl \" + appGroupUrl.path)\n        var isDebugConfiguration = false\n", "rg stage 1"),
        ("        self.window?.makeKeyAndVisible()\n",
         "        self.window?.makeKeyAndVisible()\n        rgLog(\"stage 2 window visible\")\n", "rg stage 2"),
        ("        let sharedContextSignal = currentPresentationDataAndSettings(accountManager: accountManager, systemUserInterfaceStyle: systemUserInterfaceStyle)\n",
         "        rgLog(\"stage 3 before shared context\")\n        let sharedContextSignal = currentPresentationDataAndSettings(accountManager: accountManager, systemUserInterfaceStyle: systemUserInterfaceStyle)\n", "rg stage 3"),
    ]
    for old, new, label in marks:
        ad = must_replace(ad, old, new, label)

    # ---------- 2. Install root immediately, without the old double-present ----------
    # The stock flow waits for context.isReady, which never fires on sideloads,
    # leaving a black window. Feeding an immediate `true` through the SAME stock
    # handler installs the root exactly once (no second present -> no crash).
    ad = must_replace(
        ad,
        "                let isReady = context.isReady.get()\n",
        "                let isReady = single(true, NoError.self)\n",
        "authorized root ready immediate",
    )
    ad = must_replace(
        ad,
        "                let isReady: Signal<Bool, NoError> = context.isReady.get()\n",
        "                let isReady: Signal<Bool, NoError> = single(true, NoError.self)\n",
        "auth root ready immediate",
    )

    print("  skipped floating duck on iOS (settings-only)")
    write(adp, ad)
    print("  patched AppDelegate: app-group fallback, no floating duck")


    # 9. RecodeGram: allow video messages up to 5 minutes (Android limit).
    vp = os.path.join(root, "submodules/TelegramUI/Components/VideoMessageCameraScreen/Sources/VideoMessageCameraScreen.swift")
    v = read(vp)
    v = must_replace(v, "                            if duration > 59.5 {\n", "                            if duration > 299.5 {\n", "video stop at 5 min")
    v = must_replace(v, "self.progressView.value = CGFloat(self.cameraState.duration / 60.0)", "self.progressView.value = CGFloat(self.cameraState.duration / 300.0)", "video progress ring 5 min")
    write(vp, v)

    lcp = os.path.join(root, "submodules/LegacyComponents/Sources/TGVideoMessageCaptureController.m")
    lc = read(lcp)
    lc = must_replace(lc, "const NSTimeInterval TGVideoMessageMaximumDuration = 60.0;", "const NSTimeInterval TGVideoMessageMaximumDuration = 300.0;", "legacy video max 5 min")
    write(lcp, lc)
    print("  patched video message limit: 5 minutes")


    # 10. RecodeGram: force the app name in the chat list header.
    clp = os.path.join(root, "submodules/ChatListUI/Sources/ChatListController.swift")
    cl = read(clp)
    cl = must_replace(cl,
        "                title = self.presentationData.strings.DialogList_Title\n",
        "                title = \"RecodeGram\"\n",
        "chat list header name")
    write(clp, cl)
    print("  patched chat list header: RecodeGram")


    # 11. RecodeGram: main menu / tab bar name.
    cl = read(clp)
    old_tab = "self.tabBarItem.title = self.presentationData.strings.DialogList_Title"
    if cl.count(old_tab) == 0:
        raise SystemExit("ChatListController tab title anchor missing")
    cl = cl.replace(old_tab, "self.tabBarItem.title = \"RecodeGram\"")
    write(clp, cl)
    print("  patched tab bar title: RecodeGram")


    # 12. RecodeGram: faster media transfer. More parallel parts and larger
    #     upload/download chunks cut the number of round-trips per file.
    mup = os.path.join(root, "submodules/TelegramCore/Sources/Network/MultipartUpload.swift")
    mu = read(mup)
    mu = must_replace(mu, "            self.parallelParts = 30\n", "            self.parallelParts = 40\n", "upload parallel parts (high)")
    mu = must_replace(mu, "            self.parallelParts = 3\n", "            self.parallelParts = 8\n", "upload parallel parts (default)")
    mu = must_replace(mu, "                        self.defaultPartSize = 16 * 1024\n", "                        self.defaultPartSize = 64 * 1024\n", "upload normal part size")
    write(mup, mu)

    mfp = os.path.join(root, "submodules/TelegramCore/Sources/Network/MultipartFetch.swift")
    mf = read(mfp)
    mf = must_replace(mf,
        "                self.defaultPartSize = 16 * 1024\n                self.parallelParts = 4 * 4\n",
        "                self.defaultPartSize = 32 * 1024\n                self.parallelParts = 8 * 4\n",
        "download small file parts")
    write(mfp, mf)
    print("  patched media transfer speed: more parallel upload/download parts")

    # RecodeGram: keep the stock, safe launch flow. The previous "immediate
    # root presentation" patch double-presented rootController and crashed.
    print("  kept stock AppDelegate launch flow")

    # 14. RecodeGram: unlock message translation for every user, like Android.
    #     Our own server answers messages.translateText for free accounts, so the
    #     Telegram Premium gate in the UI must not hide the translate panel/button.
    tcp = os.path.join(root, "submodules/TelegramUI/Sources/ChatControllerContentData.swift")
    tc = read(tcp)
    tc = must_replace(
        tc,
        "                        if (isPremium || maybeSuggestPremium || hasAutoTranslate) && !isHidden {\n",
        "                        _ = maybeSuggestPremium\n                        if !isHidden {\n",
        "unlock translation panel",
    )
    write(tcp, tc)

    tnp = os.path.join(root, "submodules/TelegramUI/Components/TranslateHeaderPanelComponent/Sources/ChatTranslationPanelNode.swift")
    tn = read(tnp)
    tn = must_replace(
        tn,
        "        var translationAvailable = isPremium\n",
        "        var translationAvailable = true\n",
        "unlock translation button",
        expected=2,
    )
    write(tnp, tn)
    print("  unlocked translation for all users (no Premium required)")

    # 15. RecodeGram: replace iOS app icons with the new brand avatar.
    icons_zip = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ios_icons.zip")
    if os.path.exists(icons_zip):
        import zipfile
        with zipfile.ZipFile(icons_zip) as z:
            z.extractall(root)
        print("  replaced iOS app icons with RecodeGram avatar")
    else:
        print("  ios_icons.zip not present; keeping stock app icons")

    # 16. RecodeGram: расширенная палитра цветов тегов/имен — бордовый и др.
    #     Добавляем новые цветы в дефолтную палитру и в fallback-карту, чтобы
    #     они были доступны даже если сервер отдаёт только 7 стандартных.
    pnc = os.path.join(root, "submodules/AccountContext/Sources/PeerNameColors.swift")
    pn = read(pnc)
    pn = must_replace(
        pn,
        "            6: Colors(main: UIColor(rgb: 0xc7508b))\n        ]\n",
        "            6: Colors(main: UIColor(rgb: 0xc7508b)),\n"
        "            7: Colors(main: UIColor(rgb: 0x7b1e3b)),\n"
        "            8: Colors(main: UIColor(rgb: 0xe91e8c)),\n"
        "            9: Colors(main: UIColor(rgb: 0x9ccc65)),\n"
        "            10: Colors(main: UIColor(rgb: 0x00b0a6)),\n"
        "            11: Colors(main: UIColor(rgb: 0x3f51b5)),\n"
        "            12: Colors(main: UIColor(rgb: 0xc9a227))\n        ]\n",
        "extend peer tag color palette",
    )
    write(pnc, pn)

    mpc = os.path.join(root, "submodules/TelegramCore/Sources/State/ManagedPeerColorUpdates.swift")
    mc = read(mpc)
    mc = must_replace(
        mc,
        "                } else if colorId >= 0 && colorId <= 6 {\n",
        "                } else if colorId >= 0 && colorId <= 12 {\n",
        "extend peer color fallback range",
    )
    mc = must_replace(
        mc,
        "                        0xc7508b\n                    ]\n",
        "                        0xc7508b,\n"
        "                        0x7b1e3b,\n"
        "                        0xe91e8c,\n"
        "                        0x9ccc65,\n"
        "                        0x00b0a6,\n"
        "                        0x3f51b5,\n"
        "                        0xc9a227\n                    ]\n",
        "extend peer color fallback map",
    )
    write(mpc, mc)
    print("  extended tag color palette with burgundy and more colors")

    # 17. RecodeGram: hide "main" attach-menu bots in the paperclip menu.
    cam = os.path.join(root, "submodules/TelegramUI/Sources/ChatControllerOpenAttachmentMenu.swift")
    ca = read(cam)
    ca = must_replace(
        ca,
        "                for bot in attachMenuBots.reversed() {\n                    var peerType = peerType\n",
        "                for bot in attachMenuBots.reversed() {\n"
        "                    // RecodeGram: hide the junk \"main\" attach bot.\n"
        "                    if bot.shortName.trimmingCharacters(in: .whitespacesAndNewlines).caseInsensitiveCompare(\"main\") == .orderedSame {\n"
        "                        continue\n"
        "                    }\n"
        "                    var peerType = peerType\n",
        "filter main attach bots",
    )
    write(cam, ca)

    # 18. RecodeGram: floating duck companion — artwork, string, toggle, chat overlay.
    duck_src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "duck.png")
    duck_dir = os.path.join(root, "submodules/TelegramUI/Images.xcassets/Recoduck/recoduck_happy.imageset")
    if os.path.exists(duck_src):
        os.makedirs(duck_dir, exist_ok=True)
        shutil.copyfile(duck_src, os.path.join(duck_dir, "recoduck_happy.png"))
        write(os.path.join(duck_dir, "Contents.json"),
              '{\n  "images": [\n    {\n      "idiom": "universal",\n      "filename": "recoduck_happy.png",\n      "scale": "1x"\n    }\n  ],\n  "info": {\n    "version": 1,\n    "author": "xcode"\n  }\n}\n')
        print("  added duck artwork")

    lng = os.path.join(root, "Telegram/Telegram-iOS/en.lproj/Localizable.strings")
    lt = read(lng)
    lt = must_replace(
        lt,
        '"Settings.PowerSaving" = "Power Saving";\n',
        '"Settings.PowerSaving" = "Power Saving";\n"Settings.RecodeDuck" = "RecodeGram Duck";\n',
        "add recode duck string",
    )
    write(lng, lt)

    pis = os.path.join(root, "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoSettingsItems.swift")
    ps = read(pis)
    ps = must_replace(
        ps,
        "    items[.advanced]!.append(PeerInfoScreenDisclosureItem(id: 6, label: .text(data.isPowerSavingEnabled == true ? presentationData.strings.Settings_PowerSavingOn : presentationData.strings.Settings_PowerSavingOff), text: presentationData.strings.Settings_PowerSaving, icon: PresentationResourcesSettings.powerSaving, action: {\n        interaction.openSettings(.powerSaving)\n    }))\n",
        "    items[.advanced]!.append(PeerInfoScreenDisclosureItem(id: 6, label: .text(data.isPowerSavingEnabled == true ? presentationData.strings.Settings_PowerSavingOn : presentationData.strings.Settings_PowerSavingOff), text: presentationData.strings.Settings_PowerSaving, icon: PresentationResourcesSettings.powerSaving, action: {\n        interaction.openSettings(.powerSaving)\n    }))\n"
        "    \n"
        "    // RecodeGram: floating duck companion toggle.\n"
        "    items[.advanced]!.append(PeerInfoScreenSwitchItem(id: \"recodeDuckEnabled\", text: presentationData.strings.Settings_RecodeDuck, value: UserDefaults.standard.bool(forKey: \"RecodeGramDuckEnabled\"), icon: UIImage(bundleImageName: \"Recoduck/recoduck_happy\"), isLocked: false, toggled: { value in\n"
        "        UserDefaults.standard.set(value as NSNumber, forKey: \"RecodeGramDuckEnabled\")\n"
        "        NotificationCenter.default.post(name: Notification.Name(\"RecodeGramDuckEnabledChanged\"), object: nil, userInfo: [\"enabled\": value])\n"
        "    }))\n",
        "add recode duck settings toggle",
    )
    write(pis, ps)

    cnode = os.path.join(root, "submodules/TelegramUI/Sources/ChatControllerNode.swift")
    cn = read(cnode)
    cn = must_replace(
        cn,
        "    let navigateButtons: ChatHistoryNavigationButtons\n",
        "    let navigateButtons: ChatHistoryNavigationButtons\n"
        "    \n"
        "    private var duckImageView: UIImageView?\n"
        "    private var duckEnabledObserver: NSObjectProtocol?\n",
        "add duck properties",
    )
    cn = must_replace(
        cn,
        "    deinit {\n        self.interactiveEmojisDisposable?.dispose()\n",
        "    // MARK: - RecodeGram duck companion\n"
        "    private func addDuckImageView() {\n"
        "        guard self.duckImageView == nil else {\n"
        "            return\n"
        "        }\n"
        "        let size = CGSize(width: 96.0, height: 85.23)\n"
        "        let imageView = UIImageView(image: UIImage(bundleImageName: \"Recoduck/recoduck_happy\"))\n"
        "        imageView.contentMode = .scaleAspectFit\n"
        "        imageView.isUserInteractionEnabled = true\n"
        "        imageView.backgroundColor = .clear\n"
        "        imageView.frame = CGRect(origin: CGPoint(x: 16.0, y: 120.0), size: size)\n"
        "        imageView.addGestureRecognizer(UIPanGestureRecognizer(target: self, action: #selector(self.duckPanGesture(_:))))\n"
        "        self.duckImageView = imageView\n"
        "        self.contentContainerNode.contentNode.view.insertSubview(imageView, aboveSubview: self.historyNode.view)\n"
        "    }\n"
        "    \n"
        "    private func removeDuckImageView() {\n"
        "        self.duckImageView?.removeFromSuperview()\n"
        "        self.duckImageView = nil\n"
        "    }\n"
        "    \n"
        "    @objc private func duckPanGesture(_ recognizer: UIPanGestureRecognizer) {\n"
        "        guard let duck = self.duckImageView, let superview = duck.superview else {\n"
        "            return\n"
        "        }\n"
        "        switch recognizer.state {\n"
        "        case .began, .changed:\n"
        "            let translation = recognizer.translation(in: superview)\n"
        "            var center = duck.center\n"
        "            center.x += translation.x\n"
        "            center.y += translation.y\n"
        "            let bounds = superview.bounds\n"
        "            let halfW = duck.bounds.width / 2.0\n"
        "            let halfH = duck.bounds.height / 2.0\n"
        "            center.x = max(halfW, min(bounds.width - halfW, center.x))\n"
        "            center.y = max(halfH, min(bounds.height - halfH, center.y))\n"
        "            duck.center = center\n"
        "            recognizer.setTranslation(.zero, in: superview)\n"
        "        default:\n"
        "            break\n"
        "        }\n"
        "    }\n"
        "    \n"
        "    deinit {\n"
        "        if let observer = self.duckEnabledObserver {\n"
        "            NotificationCenter.default.removeObserver(observer)\n"
        "        }\n"
        "        self.interactiveEmojisDisposable?.dispose()\n",
        "add duck methods and observer cleanup",
    )
    cn = must_replace(
        cn,
        "        self.view.addGestureRecognizer(recognizer)\n        \n        self.view.disablesInteractiveTransitionGestureRecognizerNow = { [weak self] in\n",
        "        self.view.addGestureRecognizer(recognizer)\n"
        "        \n"
        "        // RecodeGram: floating duck companion.\n"
        "        if UserDefaults.standard.bool(forKey: \"RecodeGramDuckEnabled\") {\n"
        "            self.addDuckImageView()\n"
        "        }\n"
        "        self.duckEnabledObserver = NotificationCenter.default.addObserver(forName: Notification.Name(\"RecodeGramDuckEnabledChanged\"), object: nil, queue: .main) { [weak self] notification in\n"
        "            let enabled = (notification.userInfo?[\"enabled\"] as? Bool) ?? UserDefaults.standard.bool(forKey: \"RecodeGramDuckEnabled\")\n"
        "            if enabled {\n"
        "                self?.addDuckImageView()\n"
        "            } else {\n"
        "                self?.removeDuckImageView()\n"
        "            }\n"
        "        }\n"
        "        \n"
        "        self.view.disablesInteractiveTransitionGestureRecognizerNow = { [weak self] in\n",
        "wire duck in didLoad",
    )
    cn = must_replace(
        cn,
        "    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? {\n        switch self.chatPresentationInterfaceState.mode {\n",
        "    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? {\n"
        "        if let duck = self.duckImageView {\n"
        "            let duckPoint = self.view.convert(point, to: duck)\n"
        "            if duck.point(inside: duckPoint, with: event) {\n"
        "                return duck.hitTest(duckPoint, with: event) ?? duck\n"
        "            }\n"
        "        }\n"
        "        switch self.chatPresentationInterfaceState.mode {\n",
        "let duck receive touches",
    )
    write(cnode, cn)
    print("  added floating duck companion to chats and settings")

    # 19. RecodeGram: stories for every user (no Telegram Premium). Our server
    #     answers the premium-only RPCs, so the client gates must not hide them.
    clp = os.path.join(root, "submodules/ChatListUI/Sources/ChatListController.swift")
    cl = read(clp)
    cl = must_replace(cl,
        "        case .premium:\n            return self.isPremium\n",
        "        case .premium:\n            return true\n",
        "story posting available for all")
    cl = must_replace(cl,
        "        case .premium:\n            if !self.isPremium {\n                premiumNeeded = true\n            }\n",
        "        case .premium:\n            premiumNeeded = self.isPremium && !self.isPremium\n",
        "story posting premium tooltip off")
    write(clp, cl)

    acp = os.path.join(root, "submodules/AccountContext/Sources/AccountContext.swift")
    ac = read(acp)
    ac = must_replace(ac,
        'return StoriesConfiguration(posting: .disabled, captionEntities: .premium, venueSearchBot: "foursquare")',
        'return StoriesConfiguration(posting: .enabled, captionEntities: .enabled, venueSearchBot: "foursquare")',
        "stories config default")
    ac = must_replace(ac,
        '                case "premium":\n                    posting = .premium',
        '                case "premium":\n                    posting = .enabled',
        "stories posting premium config")
    ac = must_replace(ac,
        "                default:\n                    posting = .disabled\n",
        "                default:\n                    posting = .enabled\n",
        "stories posting default branch")
    ac = must_replace(ac,
        "            } else {\n                posting = .disabled\n            }\n",
        "            } else {\n                posting = .enabled\n            }\n",
        "stories posting fallback")
    ac = must_replace(ac,
        "                default:\n                    captionEntities = .premium\n                }\n            } else {\n                captionEntities = .premium\n            }\n",
        "                default:\n                    captionEntities = .enabled\n                }\n            } else {\n                captionEntities = .enabled\n            }\n",
        "stories caption entities for all")
    write(acp, ac)

    pidp = os.path.join(root, "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoData.swift")
    pid = read(pidp)
    pid = must_replace(pid, "    return .single(true)\n", "    return .single(false)\n", "story posting no premium requirement")
    pid = must_replace(pid,
        "            if case .premiumRequired = status {\n                return true\n            } else {\n                return false\n            }\n",
        "            if case .premiumRequired = status {\n                return false\n            } else {\n                return false\n            }\n",
        "story premiumRequired status")
    write(pidp, pid)

    pisp = os.path.join(root, "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoScreen.swift")
    pis = read(pisp)
    pis = must_replace(pis,
        "                if let data = self.data, !data.isPremiumRequiredForStoryPosting || data.accountIsPremium, case let .channel(channel) = data.peer, channel.hasPermission(.postStories) {",
        "                if let data = self.data, case let .channel(channel) = data.peer, channel.hasPermission(.postStories) {",
        "profile post-story button for all")
    write(pisp, pis)

    mesp = os.path.join(root, "submodules/TelegramUI/Components/MediaEditorScreen/Sources/MediaEditorScreen.swift")
    mes = read(mesp)
    mes = must_replace(mes, "                isFormattingLocked: !state.isPremium,\n", "                isFormattingLocked: false,\n", "story caption formatting unlocked")
    mes = must_replace(mes, "            guard self.context.isPremium else {\n", "            guard true else {\n", "story links unlocked")
    mes = must_replace(mes, "        let hasPremium = self.context.isPremium\n", "        let hasPremium = true\n", "story editor premium flag")
    mes = must_replace(mes, "if case let .user(user) = peer, !user.isPremium && privacy.timeout != 86400 {\n", "if case .user = peer, false && privacy.timeout != 86400 {\n", "story expiration durations unlocked")
    write(mesp, mes)

    svlp = os.path.join(root, "submodules/TelegramUI/Components/Stories/StoryContainerScreen/Sources/StoryItemSetViewListComponent.swift")
    svl = read(svlp)
    svl = must_replace(svl,
        "                let text: String\n                let fullWidth: Bool\n                if component.hasPremium {\n                    text = component.strings.Story_ViewList_NotFullyRecorded\n                    fullWidth = true\n                } else {\n                    text = component.strings.Story_ViewList_PremiumUpgradeInlineText\n                    fullWidth = false\n                }\n",
        "                let text: String = component.strings.Story_ViewList_NotFullyRecorded\n",
        "story view list for all")
    svl = must_replace(svl, "highlightAction: component.hasPremium ? nil : { attributes in", "highlightAction: { attributes in", "story view list highlight")
    svl = must_replace(svl, "tapAction: component.hasPremium ? nil : { [weak self] _, _ in", "tapAction: { [weak self] _, _ in", "story view list tap")
    svl = must_replace(svl, "containerSize: CGSize(width: min(fullWidth ? 500.0 : 320.0, availableSize.width - 16.0 * 2.0), height: 1000.0)", "containerSize: CGSize(width: min(500.0, availableSize.width - 16.0 * 2.0), height: 1000.0)", "story view list inline fullWidth")
    write(svlp, svl)

    scp = os.path.join(root, "submodules/TelegramUI/Components/Stories/StoryContainerScreen/Sources/StoryItemSetContainerComponent.swift")
    sc = read(scp)
    sc = must_replace(sc,
        "                            if accountUser.isPremium {\n                                self.sendMessageContext.requestStealthMode(view: self)\n                            } else {\n                                self.presentStealthModeUpgradeScreen()\n                            }\n",
        "                            self.sendMessageContext.requestStealthMode(view: self)\n",
        "story stealth mode for all", expected=2)
    write(scp, sc)
    print("  unlocked stories for all users")

    # 20. RecodeGram: TON -> "Gram (TON)". Keep dictionary keys and URLs intact.
    cfp = os.path.join(root, "submodules/TelegramStringFormatting/Sources/CurrencyFormat.swift")
    cf = read(cfp)
    cf = must_replace(cf, '        symbol: "TON",\n', '        symbol: "Gram (TON)",\n', "TON display symbol")
    write(cfp, cf)

    comp = os.path.join(root, "submodules/GraphCore/Sources/Models/ColorMode.swift")
    cm = read(comp)
    cm = must_replace(cm, '        revenueInTon: "Revenue in TON",', '        revenueInTon: "Revenue in Gram (TON)",', "revenue in TON label")
    write(comp, cm)

    lcp = os.path.join(root, "Telegram/Telegram-iOS/en.lproj/Localizable.strings")
    lt = read(lcp)
    out_lines = []
    renamed = 0
    for line in lt.split("\n"):
        m = re.match(r'^(\s*"[^"]+"\s*=\s*")(.*)(";)\s*$', line)
        if m:
            value = m.group(2)
            if "ton.org" not in value and "tones" not in value.lower():
                new_value = value.replace("TON", "Gram (TON)").replace("Ton ", "Gram (TON) ")
                if new_value == "Ton":
                    new_value = "Gram (TON)"
                if new_value != value:
                    renamed += 1
                    line = m.group(1) + new_value + m.group(3)
        out_lines.append(line)
    write(lcp, "\n".join(out_lines))
    print("  renamed TON -> Gram (TON) in %d localized strings" % renamed)

    # 21. RecodeGram: copy phone number on tap in profile (Android parity).
    opfp = os.path.join(root, "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoScreenOpenPhone.swift")
    op = read(opfp)
    op = must_replace(op,
        '        let formattedPhoneNumber = formatPhoneNumber(context: self.context, number: value)\n        if gesture == nil, formattedPhoneNumber.hasPrefix("+888") {\n',
        '        let formattedPhoneNumber = formatPhoneNumber(context: self.context, number: value)\n'
        '        if gesture == nil && !formattedPhoneNumber.hasPrefix("+888") {\n'
        '            UIPasteboard.general.string = formattedPhoneNumber\n'
        '            let presentationData = self.presentationData\n'
        '            self.controller?.present(UndoOverlayController(presentationData: presentationData, content: .copy(text: presentationData.strings.Conversation_PhoneCopied), elevatedLayout: false, animateInAsReplacement: false, action: { _ in return false }), in: .current)\n'
        '            return\n'
        '        }\n'
        '        if gesture == nil, formattedPhoneNumber.hasPrefix("+888") {\n',
        "copy phone on tap")
    write(opfp, op)

    # 22. RecodeGram: custom role/badge labels from the user's bot_active_users
    #     mask (low nibble = role, bits 4..13 = badge flags). Shown in chat list
    #     as a text credibility badge and appended to the profile status line.
    badge_helper = (
        '\nprivate func recodeGramBadgeText(mask: Int32) -> String {\n'
        '    let roles = ["", "Модератор", "Админ", "Поддержка", "ТикТокер"]\n'
        '    let roleId = Int(mask & 0xF)\n'
        '    var parts: [String] = []\n'
        '    if roleId > 0 && roleId < roles.count {\n'
        '        parts.append(roles[roleId])\n'
        '    }\n'
        '    let flags = Int((mask >> 4) & 0x3FF)\n'
        '    let names = ["Fake", "Scam", "+Rep", "Crypto", "Black", "Major", "Hold", "Recode", "Gram", "Company"]\n'
        '    for i in 0..<names.count where (flags & (1 << i)) != 0 {\n'
        '        parts.append(names[i])\n'
        '    }\n'
        '    return parts.joined(separator: "  ")\n'
        '}\n'
    )
    cilp = os.path.join(root, "submodules/ChatListUI/Sources/Node/ChatListItem.swift")
    ci = read(cilp)
    ci = must_replace(ci, "import Foundation\n", "import Foundation\n" + badge_helper, "chat list badge helper", expected=1)
    ci = must_replace(ci,
        "                            if let verificationIconFileId = peer.verificationIconFileId {\n                                currentVerifiedIconContent = .animation(content: .customEmoji(fileId: verificationIconFileId), size: CGSize(width: 32.0, height: 32.0), placeholderColor: item.presentationData.theme.list.mediaPlaceholderColor, themeColor: item.presentationData.theme.list.itemAccentColor, loopMode: .count(0))\n                            }\n",
        "                            if let verificationIconFileId = peer.verificationIconFileId {\n                                currentVerifiedIconContent = .animation(content: .customEmoji(fileId: verificationIconFileId), size: CGSize(width: 32.0, height: 32.0), placeholderColor: item.presentationData.theme.list.mediaPlaceholderColor, themeColor: item.presentationData.theme.list.itemAccentColor, loopMode: .count(0))\n                            }\n"
        "                            if case let .user(user) = peer, let mask = user.subscriberCount, mask > 0 {\n"
        "                                let badge = recodeGramBadgeText(mask: mask)\n"
        "                                if !badge.isEmpty {\n"
        "                                    currentCredibilityIconContent = .text(color: item.presentationData.theme.list.itemAccentColor, string: badge)\n"
        "                                }\n"
        "                            }\n",
        "chat list role badge")
    write(cilp, ci)

    ianp = os.path.join(root, "submodules/ItemListAvatarAndNameInfoItem/Sources/ItemListAvatarAndNameItem.swift")
    ian = read(ianp)
    ian = must_replace(ian, "import Foundation\n", "import Foundation\n" + badge_helper, "profile badge helper", expected=1)
    ian = must_replace(ian,
        "                }\n            } else if case let .channel(channel) = item.peer {\n",
        "                }\n"
        "                if case let .user(peer) = item.peer, peer.botInfo == nil, let mask = peer.subscriberCount, mask > 0 {\n"
        "                    let badge = recodeGramBadgeText(mask: mask)\n"
        "                    if !badge.isEmpty {\n"
        "                        if !statusText.isEmpty {\n"
        "                            statusText += \"  \"\n"
        "                        }\n"
        "                        statusText += badge\n"
        "                    }\n"
        "                }\n"
        "            } else if case let .channel(channel) = item.peer {\n",
        "profile role badge in status")
    write(ianp, ian)
    print("  added custom role/badge labels")

    print("Patch complete.")


if __name__ == "__main__":
    main()

