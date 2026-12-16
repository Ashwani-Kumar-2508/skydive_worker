import AppKit
import ApplicationServices

// Only edit the named Skydive page. Refuse to replace settings changed outside this app.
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
func matches(_ el: AXUIElement, _ labels: [String]) -> Bool {
    ["AXTitle", "AXDescription"].contains { labels.contains(str(el, $0)) }
}
let settingsTitles = ["Settings", "设置", "設定"]
let skydive = ["Skydive"]

// Focus can stay in the workbench, the native title bar or nowhere at all.
// Look for a named settings web area, never for a button in arbitrary chat content.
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
    if pages.count > 1 { fail("settings_page") }
    return pages.first
}

func one(_ role: String, _ labels: [String]) -> AXUIElement? {
    guard let area = page() else { return nil }
    var hits: [AXUIElement] = []
    func visit(_ el: AXUIElement, _ depth: Int) {
        if depth > 25 { return }
        if str(el, "AXRole") == role && matches(el, labels) { hits.append(el) }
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
func click(_ names: [String]) {
    guard let b = one("AXButton", names),
          AXUIElementPerformAction(b, kAXPressAction as CFString) == .success else { fail("button") }
    usleep(350000)
}
let titles = ["Custom instructions","Custom Instructions","自定义指令","自定义说明"]
let cancel = ["Cancel", "取消"]
func editor() -> AXUIElement {
    waitFor("skydive_page") { one("AXHeading", skydive) != nil }
    click(["Edit…","Edit...", "Edit", "编辑…", "编辑...", "编辑"])
    waitFor("editor") { one("AXHeading", titles) != nil && one("AXTextArea", titles) != nil }
    guard let el = one("AXTextArea", titles), get(el, "AXValue") is String else { fail("editor") }
    return el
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

let wasOpen = page() != nil
if !wasOpen { openSettings() }
var retried = false
let retryAfter = ProcessInfo.processInfo.systemUptime + 2
waitFor("settings_page") {
    if one("AXTextArea", titles) != nil { fail("editing") }
    if one("AXHeading", skydive) != nil || one("AXButton", skydive) != nil { return true }
    if !retried && ProcessInfo.processInfo.systemUptime >= retryAfter && page() == nil && frontmost() {
        retried = true
        settingsShortcut()
    }
    return false
}
if one("AXHeading", skydive) == nil { click(skydive) }
let field = editor()
let old = str(field,"AXValue")
if old != value {
    guard old == expected else {
        click(cancel)
        fail("conflict")
    }
    _ = AXUIElementSetAttributeValue(field, "AXFocused" as CFString, kCFBooleanTrue)
    guard AXUIElementSetAttributeValue(field, "AXValue" as CFString, value as CFString) == .success else {fail("write")}
    usleep(350000)
    guard str(field,"AXValue") == value else { fail("write") }
    click(["Save","保存"])
    let check = editor()
    guard str(check,"AXValue") == value else { fail("verify") }
}
click(cancel)
if !wasOpen, let link = one("AXLink", ["Back to app", "返回应用"]) {
    _ = AXUIElementPerformAction(link,kAXPressAction as CFString)
    // Returning to the main app is asynchronous. A second save must not race navigation.
    for _ in 0..<15 {
        usleep(100000)
        if page() == nil { break }
    }
    usleep(350000)
}
print("verified")
