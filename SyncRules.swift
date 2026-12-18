import AppKit
import ApplicationServices

// Only edit the named Skydive page. A full workbench save replaces its instructions.
func fail(_ code: String) -> Never {
    FileHandle.standardError.write(Data(code.utf8))
    exit(1)
}
guard AXIsProcessTrusted() else { fail("accessibility") }
guard let app = NSRunningApplication.runningApplications(withBundleIdentifier: "com.openai.codex").first,
      app.bundleURL?.lastPathComponent == "ChatGPT.app" else { fail("closed") }
let root = AXUIElementCreateApplication(app.processIdentifier)
AXUIElementSetMessagingTimeout(root, 1)
func get(_ el: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(el, name as CFString, &value)
    return value
}
func str(_ el: AXUIElement, _ name: String) -> String {
    get(el, name) as? String ?? ""
}
func matches(_ el: AXUIElement, _ labels: [String], heading: Bool = false) -> Bool {
    let keys = heading ? ["AXTitle", "AXDescription", "AXValue"] : ["AXTitle", "AXDescription"]
    return keys.contains { labels.contains(str(el, $0).trimmingCharacters(in: .whitespacesAndNewlines)) }
}
let settingsTitles = ["Settings", "设置", "設定"]
let skydive = ["Skydive"]

// Focus can stay in the workbench, the native title bar or nowhere at all.
// Look for a named settings web area, never for a button in arbitrary chat content.
var readbackVerified = false
func page() -> AXUIElement? {
    var node = get(root, "AXFocusedUIElement")
    for _ in 0..<45 {
        guard let item = node else { break }
        let el = item as! AXUIElement
        if str(el, "AXRole") == "AXWebArea" {
            if matches(el, settingsTitles) { return el }
            break
        }
        node = get(el, "AXParent")
    }

    var pages: [AXUIElement] = []
    func visit(_ el: AXUIElement, _ depth: Int) {
        if depth > 18 || pages.count > 1 { return }
        let role = str(el, "AXRole")
        if role == "AXWebArea" {
            if matches(el, settingsTitles) { pages.append(el) }
            return
        }
        for child in get(el, "AXChildren") as? [AXUIElement] ?? [] {
            visit(child, depth + 1)
        }
    }
    for window in get(root, "AXWindows") as? [AXUIElement] ?? [] {
        if (get(window, "AXMinimized") as? Bool) != true { visit(window, 0) }
    }
    if pages.count > 1 {
        if readbackVerified { reportReturn("ambiguous") }
        fail("settings_page")
    }
    return pages.first
}

func one(_ role: String, _ labels: [String], in scope: AXUIElement? = nil) -> AXUIElement? {
    guard let area = scope ?? page() else { return nil }
    var hits: [AXUIElement] = []
    func visit(_ el: AXUIElement, _ depth: Int) {
        if depth > 25 || hits.count > 1 { return }
        let actual = str(el, "AXRole")
        if depth > 0 && actual == "AXWebArea" { return }
        if actual == role && matches(el, labels, heading: role == "AXHeading") { hits.append(el) }
        for child in get(el, "AXChildren") as? [AXUIElement] ?? [] { visit(child, depth+1) }
    }
    visit(area, 0)
    return hits.count == 1 ? hits[0] : nil
}
func waitFor(_ stage: String, _ test: () -> Bool) {
    for _ in 0..<32 {
        if test() { return }
        usleep(150000)
    }
    fail(stage)
}
let titles = ["Custom instructions","Custom Instructions","自定义指令","自定义说明"]
let cancel = ["Cancel", "取消"]
let edit = ["Edit…","Edit...", "Edit", "编辑…", "编辑...", "编辑"]

// Failure to close an editor we only read must not invalidate a verified save.
func dismissReadback(_ field: AXUIElement, unchanged value: String, attempt: Int = 1) {
    func unchangedEditor() -> AXUIElement? {
        guard frontmost(), let area = page(),
              let current = one("AXTextArea", titles, in:area),
              CFEqual(current,field), str(current,"AXValue") == value else { return nil }
        return area
    }
    guard let area = unchangedEditor() else { return }
    let button = one("AXButton", cancel, in:area)
    if attempt == 1, let button = button {
        _ = AXUIElementPerformAction(button,kAXPressAction as CFString)
        usleep(350000)
        return
    }
    // An AXPress may be ignored even if macOS reported success. Escape is
    // scoped to the exact unchanged readback field, never to the entire app.
    if attempt == 2 || button == nil {
        guard attempt > 1 else { return }
        guard one("AXHeading",titles,in:area) != nil else { return }
        _ = AXUIElementSetAttributeValue(field,"AXFocused" as CFString,kCFBooleanTrue)
        usleep(120000)
        guard let live = unchangedEditor(), CFEqual(live,area),
              one("AXHeading",titles,in:live) != nil else { return }
        _ = sendFocusedKey(field,key:53)
    } else if let button = button {
        _ = AXUIElementSetAttributeValue(button,"AXFocused" as CFString,kCFBooleanTrue)
        usleep(120000)
        guard let live = unchangedEditor(), CFEqual(live,area),
              let current = one("AXButton",cancel,in:live), CFEqual(current,button) else { return }
        if !sendFocusedKey(button) {
            _ = AXUIElementPerformAction(button,kAXPressAction as CFString)
        }
    }
}

func sendFocusedKey(_ target: AXUIElement, key: CGKeyCode = 49) -> Bool {
    guard get(target, "AXFocused") as? Bool == true,
          let focus = get(root, "AXFocusedUIElement"), CFEqual(target, focus), frontmost() else { return false }
    for down in [true, false] {
        let event = CGEvent(keyboardEventSource:nil, virtualKey:key, keyDown:down)
        event?.flags = []
        event?.postToPid(app.processIdentifier)
    }
    return true
}

// A successful AXPress can be lost when Settings mounts Account. Reacquire
// the exact control on the active Settings page before each bounded retry.
func activateControl(_ button: AXUIElement, named names: [String], attempt: Int) {
    guard frontmost(), (get(button, "AXEnabled") as? Bool) != false else { return }
    if attempt > 1 {
        _ = AXUIElementPerformAction(button, "AXScrollToVisible" as CFString)
        _ = AXUIElementSetAttributeValue(button, "AXFocused" as CFString, kCFBooleanTrue)
        usleep(120000)
    }
    guard let area = page(), let current = one("AXButton", names, in: area),
          CFEqual(button, current), one("AXTextArea", titles, in: area) == nil,
          names != edit || one("AXHeading", skydive, in: area) != nil,
          frontmost() else { return }
    if attempt == 1 || !sendFocusedKey(button) {
        _ = AXUIElementPerformAction(button, kAXPressAction as CFString)
    }
}

// Navigation can revert to Account even after the Skydive heading briefly
// appears. The destination is the named editor, not an intermediate heading.
func editor() -> AXUIElement {
    let start = ProcessInfo.processInfo.systemUptime
    var retryAt = start
    var tabAttempts = 0, editAttempts = 0
    var stableSince: TimeInterval?
    while ProcessInfo.processInfo.systemUptime - start < 12 {
        defer { usleep(150000) }
        guard let area = page() else { stableSince = nil; continue }
        if let field = one("AXTextArea", titles, in: area) {
            guard editAttempts > 0 else { fail("editing") }
            if one("AXHeading", titles, in: area) != nil, get(field, "AXValue") is String {
                return field
            }
            continue
        }
        let now = ProcessInfo.processInfo.systemUptime
        if one("AXHeading", skydive, in: area) != nil {
            guard let button = one("AXButton", edit, in: area) else { stableSince = nil; continue }
            if stableSince == nil { stableSince = now; continue }
            guard now >= retryAt, now - (stableSince ?? now) >= 0.4, editAttempts < 3 else { continue }
            editAttempts += 1
            activateControl(button, named:edit, attempt:editAttempts)
        } else {
            stableSince = nil
            guard now >= retryAt, tabAttempts < 3,
                  let tab = one("AXButton", skydive, in: area) else { continue }
            tabAttempts += 1
            activateControl(tab, named:skydive, attempt:tabAttempts)
        }
        retryAt = ProcessInfo.processInfo.systemUptime + 1.1
    }
    fail(editAttempts > 0 ? "editor" : "skydive_page")
}
let data = FileHandle.standardInput.readDataToEndOfFile()
guard let req = try? JSONDecoder().decode([String:String].self, from: data),
      let value = req["value"], !value.isEmpty, value.utf8.count <= 10000,
      let expected = req["expected"] else { fail("invalid") }
app.unhide()
app.activate(options: [])
// This command-line helper has no AppKit event loop. NSRunningApplication.isActive
// can remain stale after activation. Query the target's live accessibility state.
func frontmost() -> Bool {
    (get(root, kAXFrontmostAttribute as String) as? Bool) == true
}
// Chromium can expose a native window with no web content until assistive
// technology queries the APPLICATION role. Walking AXWindows alone skips it.
// Request the tree without changing the user's accessibility preferences.
func requestWebContent() {
    _ = get(root, kAXRoleAttribute as String)
}

func settingsWindowVisible() -> Bool {
    guard let window = get(root, "AXFocusedWindow") else { return false }
    return matches(window as! AXUIElement, settingsTitles)
}
requestWebContent()
usleep(200000)
if !frontmost() {
    _ = AXUIElementSetAttributeValue(root, kAXFrontmostAttribute as CFString, kCFBooleanTrue)
}
waitFor("activate", frontmost)
usleep(250000)
// The application menu works even when the web view has no keyboard focus.
// Limit it to the app's Cmd+, item, never macOS System Settings.
func openSettings() {
    if let menu = get(root, "AXMenuBar") {
        let items = get(menu as! AXUIElement, "AXChildren") as? [AXUIElement] ?? []
        for item in items {
            for section in get(item, "AXChildren") as? [AXUIElement] ?? [] {
                for action in get(section, "AXChildren") as? [AXUIElement] ?? [] {
                    if str(action, "AXMenuItemCmdChar") == ",",
                       get(action, "AXMenuItemCmdModifiers") as? Int == 0,
                       matches(action, ["Settings…", "Settings...", "Settings", "设置…", "设置...", "设置"]),
                       AXUIElementPerformAction(action, kAXPressAction as CFString) == .success {
                        return
                    }
                }
            }
        }
    }
    settingsShortcut()
}

func settingsShortcut() {
    for down in [true, false] {
        let event = CGEvent(keyboardEventSource:nil,virtualKey:43,keyDown:down)
        event?.flags = .maskCommand
        event?.postToPid(app.processIdentifier)
    }
}

func enterSettings() {
    if page() == nil && !settingsWindowVisible() && frontmost() { openSettings() }
    let start = ProcessInfo.processInfo.systemUptime
    var retried = false
    while ProcessInfo.processInfo.systemUptime - start < 8 {
        defer { usleep(150000) }
        if let area = page() {
            if one("AXTextArea", titles, in: area) != nil ||
                one("AXHeading", skydive, in: area) != nil ||
                one("AXButton", skydive, in: area) != nil { return }
            continue
        }
        // Settings can already be visible while its web area is mounting.
        // Reopening it then can reset navigation to Account. A window title
        // alone never authorizes a click or a write.
        requestWebContent()
        if !retried && ProcessInfo.processInfo.systemUptime - start >= 2 &&
            frontmost() && !settingsWindowVisible() {
            retried = true
            settingsShortcut()
        }
    }
    fail("settings_page")
}
enterSettings()
// Only repeat a save if the SAME editor is still visible with the exact
// requested draft. A dismissed dialog is required before readback.
func saveDraft(_ field: AXUIElement, _ requested: String) {
    let save = ["Save","保存"]
    let start = ProcessInfo.processInfo.systemUptime
    var next = start, attempts = 0
    while ProcessInfo.processInfo.systemUptime - start < 7 {
        defer { usleep(150000) }
        guard let area = page() else { continue }
        guard let current = one("AXTextArea", titles, in: area) else {
            if one("AXButton", save, in: area) == nil &&
                (one("AXHeading", skydive, in: area) != nil || one("AXButton", skydive, in: area) != nil) {
                return
            }
            continue
        }
        guard CFEqual(current, field), str(current, "AXValue") == requested else { fail("editing") }
        guard attempts < 2, ProcessInfo.processInfo.systemUptime >= next,
              one("AXHeading", titles, in: area) != nil, frontmost(),
              let button = one("AXButton", save, in: area),
              (get(button, "AXEnabled") as? Bool) != false else { continue }
        _ = AXUIElementSetAttributeValue(button, "AXFocused" as CFString, kCFBooleanTrue)
        usleep(150000)
        guard let live = one("AXTextArea", titles), CFEqual(live, field),
              str(live, "AXValue") == requested, frontmost(),
              let target = one("AXButton", save), CFEqual(button, target) else { continue }
        if attempts == 0 || !sendFocusedKey(target) {
            _ = AXUIElementPerformAction(target, kAXPressAction as CFString)
        }
        attempts += 1
        next = ProcessInfo.processInfo.systemUptime + 2
    }
    fail("button")
}

// Support a running pre-upgrade workbench without restarting it and losing
// its open draft. Only the old memory action changed just the final section.
let evolutionDivider = "\n\n【自进化记忆】\n"
let legacyMemoryEdit = expected != value &&
    expected.components(separatedBy:evolutionDivider).first == value.components(separatedBy:evolutionDivider).first
let syncMode = req["mode"] ?? (legacyMemoryEdit ? "memory" : "replace")
guard ["replace", "memory", "initialize"].contains(syncMode) else { fail("invalid") }

// A newly mounted textarea can briefly contain an empty or stale value.
// Compare line endings as the workbench does, without folding interior spaces.
func settingText(_ text: String) -> String {
    text.replacingOccurrences(of: "\r\n", with: "\n").trimmingCharacters(in: .newlines)
}

func initialText(_ field: AXUIElement) -> String {
    let start = ProcessInfo.processInfo.systemUptime
    var previous: String?, since = start
    while ProcessInfo.processInfo.systemUptime - start < 4 {
        defer { usleep(140000) }
        guard frontmost(), let area = page(), let current = one("AXTextArea",titles,in:area),
              CFEqual(field,current), one("AXHeading",titles,in:area) != nil,
              let text = get(current,"AXValue") as? String else { fail("editing") }
        let now = ProcessInfo.processInfo.systemUptime
        if text != previous { previous = text; since = now; continue }
        let waiting = text.isEmpty || (syncMode == "memory" && ![expected,value].contains(settingText(text)))
        if now - since >= (waiting ? 2.5 : 0.4) { return text }
    }
    fail("editor")
}

var didSave = false
let existing = one("AXTextArea", titles)
if syncMode == "initialize" && existing != nil { fail("editing") }
if existing != nil && one("AXHeading", skydive) == nil { fail("editing") }
let field = existing ?? editor()
let old = initialText(field)
if settingText(old) != value {
    // Installation may fill an empty editor, never replace existing instructions.
    if (syncMode == "initialize" && !settingText(old).isEmpty) ||
       (syncMode == "memory" && settingText(old) != expected) {
        if existing == nil { dismissReadback(field, unchanged:old) }
        fail("conflict")
    }
    _ = AXUIElementSetAttributeValue(field, "AXFocused" as CFString, kCFBooleanTrue)
    usleep(120000)
    guard frontmost(), let current = one("AXTextArea",titles), CFEqual(current,field),
          let beforeWrite = get(current,"AXValue") as? String, beforeWrite == old else { fail("editing") }
    guard AXUIElementSetAttributeValue(field, "AXValue" as CFString, value as CFString) == .success else {fail("write")}
    usleep(350000)
    guard str(field,"AXValue") == value else { fail("write") }
    saveDraft(field, value)
    didSave = true
} else if existing != nil {
    saveDraft(field, old)
    didSave = true
}
// An already-matching freshly opened editor needs no write. When a write
// occurred, wait for the modal to close and the updated setting to propagate.
if didSave {
    usleep(550000)
    let check = editor()
    waitFor("verify") {
        guard let live = one("AXTextArea", titles), CFEqual(live, check) else { return false }
        return settingText(str(live,"AXValue")) == value
    }
}
guard let verified = one("AXTextArea", titles), let readback = get(verified,"AXValue") as? String,
      settingText(readback) == value else { fail("verify") }
// Report navigation separately so a failed return never causes a second write.
func reportReturn(_ reason: String) -> Never {
    FileHandle.standardError.write(Data(reason.utf8))
    print("verified_return_pending")
    exit(0)
}

// WebKit can expose the visible label on a nested static text node instead
// of on its parent. Only activate a single named control inside Settings.
func backControl(in area: AXUIElement) -> AXUIElement? {
    let labels: Set<String> = ["back to app", "back to chatgpt", "return to chatgpt",
                               "返回应用", "返回应用程序", "返回 chatgpt", "返回chatgpt", "返回應用程式"]
    var hits: [AXUIElement] = []
    func visit(_ el: AXUIElement, _ depth: Int, _ ancestor: AXUIElement?) {
        if depth > 25 || hits.count > 1 { return }
        let role = str(el,"AXRole")
        if (depth > 0 && role == "AXWebArea") || ["AXTextArea","AXTextField","AXDialog"].contains(role) { return }
        let clickable = ["AXLink","AXButton","AXMenuItem"].contains(role)
        let target = clickable ? el : ancestor
        if clickable || role == "AXStaticText" || role == "AXGroup" {
            let named = ["AXTitle","AXDescription","AXValue","AXHelp"].contains { key in
                let name = str(el,key).trimmingCharacters(in:.whitespacesAndNewlines).lowercased()
                return labels.contains(name)
            }
            if named {
                let match = target ?? el
                if !hits.contains(where:{ CFEqual($0,match) }) { hits.append(match) }
                return
            }
        }
        for child in get(el,"AXChildren") as? [AXUIElement] ?? [] { visit(child,depth+1,target) }
    }
    visit(area,0,nil)
    return hits.count == 1 ? hits[0] : nil
}

func returnToApp(_ verified: AXUIElement, unchanged value: String) -> String? {
    let start = ProcessInfo.processInfo.systemUptime
    var dismissals = 0, presses = 0, absent = 0, closed = 0
    var retry = start, reason = "missing"
    while ProcessInfo.processInfo.systemUptime-start < 6 {
        defer { usleep(120000) }
        guard let area = page() else {
            // A single empty accessibility tree can just be a transient render.
            absent += 1
            if presses > 0 && absent >= 3 { return nil }
            continue
        }
        absent = 0
        guard frontmost() else { return "focus" }
        let now = ProcessInfo.processInfo.systemUptime
        if let field = one("AXTextArea",titles,in:area) {
            guard CFEqual(field,verified), str(field,"AXValue")==value else { return "changed" }
            closed = 0
            reason = "editor_open"
            if dismissals < 3 && now >= retry {
                dismissals += 1
                dismissReadback(field,unchanged:value,attempt:dismissals)
                retry = now+0.65
            }
            continue
        }
        // Wait out the editor unmount. Never press a link behind a visible modal.
        if one("AXButton",cancel,in:area) != nil || one("AXButton",["Save","保存"],in:area) != nil {
            closed = 0
            reason = "editor_open"
            continue
        }
        closed += 1
        guard closed >= 2 else { continue }
        // The Custom Instructions section heading can remain after the modal
        // closes. Test the editor itself, not that persistent heading.
        if presses == 0 { reason = "missing" }
        guard now >= retry, presses < 3, let back = backControl(in:area),
              (get(back,"AXEnabled") as? Bool) != false else { continue }
        if presses > 0 {
            _ = AXUIElementPerformAction(back,"AXScrollToVisible" as CFString)
            _ = AXUIElementSetAttributeValue(back,"AXFocused" as CFString,kCFBooleanTrue)
            usleep(120000)
        }
        guard frontmost(), let live = page(), CFEqual(area,live),
              one("AXTextArea",titles,in:live) == nil,
              let current = backControl(in:live), CFEqual(current,back) else { continue }
        let role = str(current,"AXRole")
        let keyboard = presses == 1 && ["AXButton","AXLink"].contains(role)
            && sendFocusedKey(current,key:role=="AXLink" ? 36 : 49)
        if !keyboard { _ = AXUIElementPerformAction(current,kAXPressAction as CFString) }
        presses += 1
        reason = "still_open"
        retry = ProcessInfo.processInfo.systemUptime+1
    }
    return reason
}
readbackVerified = true
if let reason = returnToApp(verified,unchanged:readback) { reportReturn(reason) }
print("verified")
