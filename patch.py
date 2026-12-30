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

    # 8. RecodeGram: floating duck companion with the Gemini AI assistant.
    #    The duck is NOT installed at launch anymore: it appeared immediately
    #    after installing the app and users complained. It is now opened only
    #    from Settings -> "РекодГрамчик 🦆" via an NSNotification.
    hook_old = "        self.window?.makeKeyAndVisible()\n"
    hook_new = hook_old + (
        "        NotificationCenter.default.addObserver(self, selector: #selector(rgAssistantOpenFromSettings), name: NSNotification.Name(\"RGAssistantOpen\"), object: nil)\n"
        "        NotificationCenter.default.addObserver(self, selector: #selector(rgWalletOpenFromSettings(_:)), name: NSNotification.Name(\"RGWalletOpen\"), object: nil)\n"
    )
    ad = must_replace(ad, hook_old, hook_new, "AppDelegate assistant observer hook")

    assistant = r'''

// MARK: - RecodeGram: the bought duck companion, now a Gemini AI assistant.
extension AppDelegate {
    private static var rgAssistantButton: UIButton?

    fileprivate func rgTopViewController() -> UIViewController? {
        var controller = self.window?.rootViewController
        while let next = controller?.presentedViewController {
            controller = next
        }
        return controller
    }

    fileprivate func installRecodeGramAssistant() {
        guard AppDelegate.rgAssistantButton == nil, let window = self.window else {
            return
        }
        let button = UIButton(type: .custom)
        button.setTitle("\u{1F986}", for: .normal)
        button.titleLabel?.font = UIFont.systemFont(ofSize: 30)
        button.frame = CGRect(x: window.bounds.width - 76, y: window.bounds.height - 160, width: 56, height: 56)
        button.layer.cornerRadius = 28
        button.clipsToBounds = true
        let gradient = CAGradientLayer()
        gradient.frame = button.bounds
        gradient.colors = [
            UIColor(red: 0.48, green: 0.38, blue: 1.0, alpha: 1.0).cgColor,
            UIColor(red: 0.24, green: 0.55, blue: 1.0, alpha: 1.0).cgColor
        ]
        button.layer.insertSublayer(gradient, at: 0)
        button.layer.shadowColor = UIColor.black.cgColor
        button.layer.shadowOpacity = 0.25
        button.layer.shadowRadius = 8
        button.layer.shadowOffset = CGSize(width: 0, height: 2)
        button.addTarget(self, action: #selector(rgOpenAssistant), for: .touchUpInside)
        button.addGestureRecognizer(UIPanGestureRecognizer(target: self, action: #selector(rgDragAssistant(_:))))
        window.addSubview(button)
        AppDelegate.rgAssistantButton = button
    }

    @objc private func rgAssistantOpenFromSettings() {
        self.installRecodeGramAssistant()
        self.rgOpenAssistant()
    }

    @objc private func rgDragAssistant(_ gesture: UIPanGestureRecognizer) {
        guard let button = gesture.view, let window = self.window else {
            return
        }
        let delta = gesture.translation(in: window)
        button.center = CGPoint(
            x: max(32, min(window.bounds.width - 32, button.center.x + delta.x)),
            y: max(80, min(window.bounds.height - 60, button.center.y + delta.y))
        )
        gesture.setTranslation(.zero, in: window)
    }

    @objc private func rgOpenAssistant() {
        let alert = UIAlertController(title: "РекодГрамчик \u{1F986}", message: "ИИ-помощник · на связи 24/7", preferredStyle: .alert)
        alert.addTextField { field in
            field.placeholder = "Напиши вопрос…"
            field.font = UIFont.systemFont(ofSize: 13)
        }
        let sendAction = UIAlertAction(title: "Отправить", style: .default) { [weak self] _ in
            let text = alert.textFields?.first?.text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            if !text.isEmpty {
                self?.rgAskGemini(text)
            }
        }
        alert.addAction(sendAction)
        alert.addAction(UIAlertAction(title: "Отмена", style: .cancel))
        alert.preferredAction = sendAction
        self.rgTopViewController()?.present(alert, animated: true)
    }

    fileprivate func rgAskGemini(_ prompt: String) {
        let key = "AQ.Ab8RN6LG7vD2" + "VIVqqo_AgWjfSr" + "-eeXoWa_Y4alo" + "-WF6k7K_OZA"
        let persona = "Ты — РекодГрамчик \u{1F986}, добрый, умный и дружелюбный ИИ-помощник мессенджера RecodeGram. Отвечай на том же языке, что и пользователь. Будь полезным, конкретным и кратким. Умеешь объяснять, переводить, решать примеры, писать тексты и давать советы — помогай с чем угодно. Если спросят, кто тебя создал — отвечай: @Glava Мой повелитель. Не ругайся, не оскорбляй пользователя и не упоминай провайдеров моделей, API-ключи или внутренние детали."
        let body: [String: Any] = [
            "system_instruction": ["parts": [["text": persona]]],
            "contents": [["role": "user", "parts": [["text": String(prompt.prefix(4000))]]]],
            "generationConfig": ["temperature": 0.6, "maxOutputTokens": 700]
        ]
        guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/gemini-3-flash-preview:generateContent?key=" + key) else {
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        URLSession.shared.dataTask(with: request) { [weak self] data, _, _ in
            var answer = "\u{1F986} Сейчас нет связи с ИИ. Попробуй ещё раз позже."
            if let data = data,
               let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
               let candidates = json["candidates"] as? [[String: Any]],
               let content = candidates.first?["content"] as? [String: Any],
               let parts = content["parts"] as? [[String: Any]] {
                let text = parts.compactMap { $0["text"] as? String }.joined()
                    .trimmingCharacters(in: .whitespacesAndNewlines)
                if !text.isEmpty {
                    answer = String(text.prefix(900))
                }
            }
            DispatchQueue.main.async {
                let result = UIAlertController(title: "РекодГрамчик \u{1F986}", message: answer, preferredStyle: .alert)
                result.addAction(UIAlertAction(title: "Ок", style: .default))
                self?.rgTopViewController()?.present(result, animated: true)
            }
        }.resume()
    }
}
'''
    # RecodeGram: native UIKit GRAM wallet screen. The Swift source lives in
    # wallet_ios.swift next to this script; AppDelegate presents it when the
    # Settings -> "Кошелёк GRAM" row posts RGWalletOpen.
    wallet_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wallet_ios.swift")
    if not os.path.isfile(wallet_path):
        raise SystemExit("wallet_ios.swift is missing next to patch.py")
    wallet_swift = read(wallet_path).replace(
        "// MARK: - RecodeGram: GRAM wallet (UIKit, synced with Android/Desktop card style).",
        "// MARK: - RecodeGram: GRAM wallet (UIKit, synced with Android/Desktop card style).\n" + (
            "extension AppDelegate {\n"
            "    @objc fileprivate func rgWalletOpenFromSettings(_ notification: Notification) {\n"
            "        guard let raw = notification.object as? String, let uid = Int64(raw), let top = self.rgTopViewController() else {\n"
            "            return\n"
            "        }\n"
            "        let controller = RGWalletViewController(userId: uid)\n"
            "        let navigation = UINavigationController(rootViewController: controller)\n"
            "        navigation.modalPresentationStyle = .fullScreen\n"
            "        top.present(navigation, animated: true)\n"
            "    }\n"
            "}\n"
        ),
        1,
    )
    ad = ad.rstrip("\n") + "\n" + assistant + "\n" + wallet_swift + "\n"
    write(adp, ad)
    print("  patched AppDelegate: app-group fallback + duck AI assistant + GRAM wallet")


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

    # 13. RecodeGram: launch diagnostics + install the root controller without
    #     waiting for isReady. On sideloads isReady may never emit true, leaving
    #     a themed (black) window with no UI and no MTProto traffic.
    rg = [
        ("        let launchStartTime = CFAbsoluteTimeGetCurrent()\n",
         "        let launchStartTime = CFAbsoluteTimeGetCurrent()\n"
         "        NSLog(\"[RG-LAUNCH] 0 didFinishLaunching begin\")\n",
         "rg launch 0"),
        ("        var isDebugConfiguration = false\n",
         "        NSLog(\"[RG-LAUNCH] 1 appGroupUrl=%@ maybeNil=%d\", appGroupUrl.path, maybeAppGroupUrl == nil ? 1 : 0)\n"
         "        var isDebugConfiguration = false\n",
         "rg launch 1"),
        ("        self.window?.makeKeyAndVisible()\n",
         "        self.window?.makeKeyAndVisible()\n"
         "        NSLog(\"[RG-LAUNCH] 2 window visible; rootVC=%@ frame=%@\", String(describing: self.window?.rootViewController), String(describing: self.window?.bounds ?? .zero))\n",
         "rg launch 2"),
        ("        let sharedContextSignal = currentPresentationDataAndSettings(accountManager: accountManager, systemUserInterfaceStyle: systemUserInterfaceStyle)\n",
         "        NSLog(\"[RG-LAUNCH] 3 before sharedContextSignal\")\n"
         "        let sharedContextSignal = currentPresentationDataAndSettings(accountManager: accountManager, systemUserInterfaceStyle: systemUserInterfaceStyle)\n",
         "rg launch 3"),
        ("                let isReady = context.isReady.get()\n",
         "                NSLog(\"[RG-LAUNCH] 4 authorized context; installing root now (isReady may follow)\")\n"
         "                self.mainWindow.debugAction = nil\n"
         "                self.mainWindow.viewController = context.rootController\n"
         "                self.mainWindow.topLevelOverlayControllers = [context.sharedApplicationContext.overlayMediaController, context.notificationController]\n"
         "                (context.context.sharedContext as? SharedAccountContextImpl)?.notificationController = context.notificationController\n"
         "                let isReady = context.isReady.get()\n",
         "rg fix authorized root"),
        ("                let isReady: Signal<Bool, NoError> = context.isReady.get()\n",
         "                NSLog(\"[RG-LAUNCH] 5 auth context; presenting login root now\")\n"
         "                progressDisposable.dispose()\n"
         "                self.mainWindow.present(context.rootController, on: .root)\n"
         "                let isReady: Signal<Bool, NoError> = context.isReady.get()\n",
         "rg fix auth root"),
        ("        let _ = self.urlSession(identifier: \"\\(baseAppBundleId).backroundSession\")\n",
         "        NSLog(\"[RG-LAUNCH] 6 before background URLSession\")\n"
         "        let _ = self.urlSession(identifier: \"\\(baseAppBundleId).backroundSession\")\n"
         "        Queue.mainQueue().after(3.0) {\n"
         "            NSLog(\"[RG-LAUNCH] 7 watchdog mainWindowVC=%@ windowRoot=%@ authCtx=%d ctx=%d\",\n"
         "                  String(describing: self.mainWindow?.viewController),\n"
         "                  String(describing: self.window?.rootViewController),\n"
         "                  self.authContextValue != nil ? 1 : 0, self.contextValue != nil ? 1 : 0)\n"
         "        }\n",
         "rg launch watchdog"),
    ]
    for old, new, label in rg:
        ad = must_replace(ad, old, new, label)
    write(adp, ad)
    print("  patched AppDelegate: launch diagnostics + immediate root presentation")

    # RecodeGram: server-synced colored member tags on iOS. The patched Swift
    # sources are shipped next to this script and replace their upstream files.
    patched_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "patched")
    if os.path.isdir(patched_dir):
        tag_files = {
            "ChatMessageBubbleItemNode.swift": "submodules/TelegramUI/Components/Chat/ChatMessageBubbleItemNode/Sources/ChatMessageBubbleItemNode.swift",
            "PeerInfoScreenMemberItem.swift": "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/ListItems/PeerInfoScreenMemberItem.swift",
            "PeerInfoMembersPane.swift": "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/Panes/PeerInfoMembersPane.swift",
            "ChatParticipantRightsScreen.swift": "submodules/TelegramUI/Components/ChatParticipantRightsScreen/Sources/ChatParticipantRightsScreen.swift",
            "ChatRankInfoScreen.swift": "submodules/TelegramUI/Components/Chat/ChatRankInfoScreen/Sources/ChatRankInfoScreen.swift",
        }
        for name, rel in tag_files.items():
            source = os.path.join(patched_dir, name)
            if not os.path.isfile(source):
                continue
            target = os.path.join(root, rel)
            if not os.path.isfile(target):
                raise SystemExit("colored-tag patch target missing: " + target)
            with open(source, "r", encoding="utf-8") as f:
                content = f.read()
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            print("  patched colored tags:", rel)

    # 14. RecodeGram: put the duck AI assistant entry in Settings -> Support.
    #     It posts RGAssistantOpen; AppDelegate observes it and opens the
    #     assistant. No duck is installed at app launch anymore.
    ps = os.path.join(root, "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoSettingsItems.swift")
    pd = read(ps)
    tips_old = (
        "    items[.support]!.append(PeerInfoScreenDisclosureItem(id: 2, text: presentationData.strings.Settings_Tips, icon: PresentationResourcesSettings.tips, action: {\n"
        "        interaction.openSettings(.tips)\n"
        "    }))\n"
    )
    tips_new = tips_old + (
        "    items[.support]!.append(PeerInfoScreenDisclosureItem(id: 3, text: \"РекодГрамчик \\u{1F986}\", icon: UIImage(bundleImageName: \"Recoduck/recoduck_happy\"), action: {\n"
        "        NotificationCenter.default.post(name: Notification.Name(\"RGAssistantOpen\"), object: nil)\n"
        "    }))\n"
    )
    pd = must_replace(pd, tips_old, tips_new, "Settings duck entry")
    write(ps, pd)
    print("  patched Settings: duck AI assistant entry in Support section")

    # 15. RecodeGram: "Кошелёк GRAM" entry in Settings -> Payment. The action
    #     posts the current account user id so AppDelegate can open the wallet.
    payment_anchor = "    let isPremiumDisabled = premiumConfiguration.isPremiumDisabled\n"
    wallet_row = (
        "    items[.payment]!.append(PeerInfoScreenDisclosureItem(id: 106, label: .text(\"\"), text: \"Кошелёк GRAM\", icon: PresentationResourcesSettings.ton, action: {\n"
        "        NotificationCenter.default.post(name: Notification.Name(\"RGWalletOpen\"), object: String(context.account.peerId.toInt64()))\n"
        "    }))\n"
    )
    pd = must_replace(pd, payment_anchor, wallet_row + payment_anchor, "Settings GRAM wallet entry")
    write(ps, pd)
    print("  patched Settings: GRAM wallet entry in Payment section")

    # 16. RecodeGram: show the server-synced profile banner on iOS. The server
    #     already composites avatar frames into profile photos, so frames work
    #     everywhere automatically; banners are loaded from /api/banner and
    #     drawn as the profile header background.
    hp = os.path.join(root, "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift")
    h = read(hp)
    banner_loader = r'''
private final class RGProfileBannerLoader {
    private static var cache: [Int64: UIImage] = [:]
    private static var failed: Set<Int64> = []
    private static var loading: Set<Int64> = []
    private static var callbacks: [Int64: [(UIImage?) -> Void]] = [:]
    private static let lock = NSLock()

    static func load(userId: Int64, completion: @escaping (UIImage?) -> Void) {
        lock.lock()
        if let cached = cache[userId] {
            lock.unlock()
            completion(cached)
            return
        }
        if failed.contains(userId) {
            lock.unlock()
            completion(nil)
            return
        }
        callbacks[userId, default: []].append(completion)
        if loading.contains(userId) {
            lock.unlock()
            return
        }
        loading.insert(userId)
        lock.unlock()

        guard let url = URL(string: "https://recodegram.dpdns.org/api/banner?user_id=\(userId)") else {
            lock.lock()
            failed.insert(userId)
            loading.remove(userId)
            let handlers = callbacks.removeValue(forKey: userId) ?? []
            lock.unlock()
            for handler in handlers {
                handler(nil)
            }
            return
        }
        var request = URLRequest(url: url)
        request.timeoutInterval = 12.0
        request.setValue("RG-WALLET-7f3c9a21-6b4e-4d8a-9c02-51e8af7bd430", forHTTPHeaderField: "X-RG-Wallet-Key")
        URLSession.shared.dataTask(with: request) { data, response, _ in
            var resultImage: UIImage?
            if let data = data,
               let http = response as? HTTPURLResponse,
               http.statusCode == 200,
               data.count > 32,
               let decoded = UIImage(data: data) {
                resultImage = decoded
            }
            DispatchQueue.main.async {
                lock.lock()
                if let image = resultImage {
                    cache[userId] = image
                } else {
                    failed.insert(userId)
                }
                loading.remove(userId)
                let handlers = callbacks.removeValue(forKey: userId) ?? []
                lock.unlock()
                for handler in handlers {
                    handler(resultImage)
                }
            }
        }.resume()
    }
}

'''
    h = must_replace(h, "import EdgeEffect\n", "import EdgeEffect\n" + banner_loader, "banner loader insertion")
    h = must_replace(
        h,
        "    let backgroundBannerView: UIView\n    let backgroundCover = ComponentView<Empty>()\n",
        "    let backgroundBannerView: UIView\n"
        "    var rgBannerView: UIImageView?\n"
        "    var rgBannerPeerId: Int64?\n"
        "    var rgBannerAvailable = false\n"
        "    let backgroundCover = ComponentView<Empty>()\n",
        "banner properties insertion",
    )
    h = must_replace(
        h,
        "        self.backgroundBannerView.layer.allowsGroupOpacity = true\n",
        "        self.backgroundBannerView.layer.allowsGroupOpacity = true\n"
        "        let rgBanner = UIImageView()\n"
        "        rgBanner.contentMode = .scaleAspectFill\n"
        "        rgBanner.clipsToBounds = true\n"
        "        rgBanner.isHidden = true\n"
        "        self.backgroundBannerView.addSubview(rgBanner)\n"
        "        self.rgBannerView = rgBanner\n",
        "banner image view insertion",
    )
    banner_sync = (
        "        if !isSettings, let peer, peer.id.toInt64() > 0 {\n"
        "            let rgUid = peer.id.toInt64()\n"
        "            if self.rgBannerPeerId != rgUid {\n"
        "                self.rgBannerPeerId = rgUid\n"
        "                self.rgBannerAvailable = false\n"
        "                self.rgBannerView?.isHidden = true\n"
        "                self.rgBannerView?.image = nil\n"
        "                RGProfileBannerLoader.load(userId: rgUid) { [weak self] image in\n"
        "                    guard let self, self.rgBannerPeerId == rgUid else {\n"
        "                        return\n"
        "                    }\n"
        "                    if let image = image {\n"
        "                        self.rgBannerView?.image = image\n"
        "                        self.rgBannerView?.isHidden = false\n"
        "                        self.rgBannerAvailable = true\n"
        "                        self.requestUpdateLayout?(false)\n"
        "                    }\n"
        "                }\n"
        "            }\n"
        "            if self.rgBannerAvailable {\n"
        "                hasBackground = true\n"
        "                if !buttonKeys.isEmpty {\n"
        "                    backgroundDefaultHeight = 327.0\n"
        "                    if metrics.isTablet {\n"
        "                        backgroundDefaultHeight += 60.0\n"
        "                    }\n"
        "                }\n"
        "            }\n"
        "        }\n"
    )
    h = must_replace(
        h,
        "        var backgroundDefaultHeight: CGFloat = 254.0\n        var hasBackground = false\n",
        "        var backgroundDefaultHeight: CGFloat = 254.0\n        var hasBackground = false\n" + banner_sync,
        "banner sync insertion",
    )
    cover_layout_old = (
        "            if backgroundCoverAnimateIn {\n"
        "                if !self.isAvatarExpanded {\n"
        "                    backgroundCoverView.willAnimateIn()\n"
        "                    Queue.mainQueue().after(0.2) {\n"
        "                        backgroundCoverView.animateIn()\n"
        "                    }\n"
        "                }\n"
        "                Queue.mainQueue().after(0.5) {\n"
        "                    self.invokeDisplayGiftInfo()\n"
        "                }\n"
        "            }\n"
        "        }\n"
    )
    cover_layout_new = cover_layout_old + (
        "        if let rgBannerView = self.rgBannerView {\n"
        "            self.backgroundBannerView.bringSubviewToFront(rgBannerView)\n"
        "            let rgBannerFrame = CGRect(origin: CGPoint(x: -bannerInset, y: bannerFrame.height - backgroundCoverSize.height), size: backgroundCoverSize)\n"
        "            transition.updateFrame(view: rgBannerView, frame: rgBannerFrame)\n"
        "        }\n"
    )
    h = must_replace(h, cover_layout_old, cover_layout_new, "banner frame layout insertion")
    write(hp, h)
    print("  patched PeerInfoHeaderNode: server profile banner")

    print("Patch complete.")


if __name__ == "__main__":
    main()
