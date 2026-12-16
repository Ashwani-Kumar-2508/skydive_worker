import Foundation
import AppKit
import ApplicationServices

let appID = "com.openai.sky.dive"
let fm = FileManager.default
let state = fm.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/FeishuSkydive")
try fm.createDirectory(at: state, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let trustedKey = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
let prompted = state.appendingPathComponent("prompted")
if !AXIsProcessTrusted() && !fm.fileExists(atPath: prompted.path) {
    _ = AXIsProcessTrustedWithOptions([trustedKey: true] as CFDictionary)
    try? Data().write(to: prompted)
}
func readAX(_ el: AXUIElement,_ key: String) -> CFTypeRef? {
    var v: CFTypeRef?
    return AXUIElementCopyAttributeValue(el, key as CFString, &v) == .success ? v : nil
}
func str(_ el: AXUIElement,_ key: String) -> String { readAX(el,key) as? String ?? "" }
func tree(_ pid: pid_t) -> [(AXUIElement,[String:Any])] {
    let root = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(root, 1.5)
    var rows: [(AXUIElement,[String:Any])] = []
    func visit(_ el: AXUIElement,_ parent: Int,_ depth: Int) {
        if depth>24 || rows.count >= 450 { return }
        let i = rows.count
        let role = str(el,"AXRole")
        var row: [String:Any] = ["role":role,"parent":parent,"i":i]
        for key in ["AXTitle","AXDescription","AXIdentifier","AXValue","AXPlaceholderValue","AXHelp","AXSubrole"] {
            let v = str(el,key)
            if !v.isEmpty { row[key] = String(v.prefix(24000)) }
        }
        for key in ["AXEnabled","AXFocused","AXHidden","AXMinimized"] {
            if let b = readAX(el,key) as? Bool { row[key] = b }
        }
        rows.append((el,row))
        for child in (readAX(el,"AXChildren") as? [AXUIElement] ?? []) { visit(child,i,depth+1) }
    }
    for w in (readAX(root,"AXWindows") as? [AXUIElement] ?? []) { visit(w,-1,0) }
    return rows
}
func handle(_ q: [String:Any]) -> [String:Any] {
    guard AXIsProcessTrusted() else { return ["error":"accessibility"] }
    guard let sky = NSRunningApplication.runningApplications(withBundleIdentifier: appID).first,
          let url = sky.bundleURL, ["/Applications/ChatGPT.app/Contents/Resources/Skydive.app",
            fm.homeDirectoryForCurrentUser.appendingPathComponent(".codex/skydive/Skydive.app").path].contains(url.standardizedFileURL.path) else {return ["error":"closed"]}
    let pid = sky.processIdentifier
    let op = q["op"] as? String ?? "tree"
    if op == "show" {
        sky.activate(options: [])
        return ["ok":true]
    }
    let rows = tree(pid)
    if op == "tree" { return ["rows":rows.map{$0.1},"pid":pid] }
    guard let i = q["i"] as? Int, rows.indices.contains(i), let expected = q["row"] as? [String:Any],
          (q["pid"] as? Int) == Int(pid), (rows[i].1 as NSDictionary).isEqual(to: expected)
        else { return ["error":"changed"] }
    let el = rows[i].0
    if op == "enter", let input = q["text"] as? String, !input.isEmpty,
        str(el,"AXValue") == input, readAX(el,"AXFocused") as? Bool == true,
        ["AXTextField","AXTextArea"].contains(str(el,"AXRole")) {
        for down in [true,false] {
            let e = CGEvent(keyboardEventSource:nil,virtualKey:36,keyDown:down)
            e?.flags = []
            e?.postToPid(pid)
        }
        return ["ok":true]
    }
    if op == "press" && str(el,"AXRole") == "AXButton" {
        return AXUIElementPerformAction(el,kAXPressAction as CFString) == .success ? ["ok":true] : ["error":"press"]
    }
    guard op == "type", let input = q["text"] as? String, !input.isEmpty,
          ["AXTextField","AXTextArea","AXComboBox"].contains(str(el,"AXRole")),
          str(el,"AXSubrole") != "AXSecureTextField", str(el,"AXValue").isEmpty else { return ["error":"draft"] }
    _ = AXUIElementSetAttributeValue(el, "AXFocused" as CFString, kCFBooleanTrue)
    _ = AXUIElementSetAttributeValue(el, "AXValue" as CFString, input as CFString)
    if str(el,"AXValue").isEmpty {
        _ = AXUIElementSetAttributeValue(el, "AXSelectedText" as CFString, input as CFString)
    }
    guard str(el,"AXValue") == input else { return ["error":"input"] }
    return ["ok":true]
}
let task = Process()
let requests = Pipe(), replies = Pipe()
task.executableURL = URL(fileURLWithPath:"/usr/bin/python3")
task.arguments = ["-u",state.appendingPathComponent("bot.py").path]
task.currentDirectoryURL = state
task.standardInput = replies
task.standardOutput = requests
let logURL = state.appendingPathComponent("service.log")
if !fm.fileExists(atPath: logURL.path) { fm.createFile(atPath:logURL.path,contents:nil,attributes:[.posixPermissions:0o600]) }
let log = try FileHandle(forWritingTo: logURL)
try log.seekToEnd()
task.standardError = log
task.terminationHandler = { child in exit(child.terminationStatus) }
try task.run()
DispatchQueue.global().async {
    var buf = Data()
    while true {
        let chunk = requests.fileHandleForReading.availableData
        if chunk.isEmpty { exit(0) }
        buf.append(chunk)
        while let end = buf.firstIndex(of:10) {
            let line = Data(buf[..<end])
            buf.removeSubrange(...end)
            let q = (try? JSONSerialization.jsonObject(with: line) as? [String:Any]) ?? [:]
            let result = DispatchQueue.main.sync { handle(q) }
            if var data = try? JSONSerialization.data(withJSONObject: result) {
                data.append(10)
                try? replies.fileHandleForWriting.write(contentsOf:data)
            }
        }
    }
}
app.run()
