import AppKit
import ApplicationServices
guard AXIsProcessTrusted() else {exit(21)}
guard let sky=NSRunningApplication.runningApplications(withBundleIdentifier:"com.openai.sky.dive").first,
  String(sky.processIdentifier)==CommandLine.arguments[1] else {exit(22)}
func attr(_ el:AXUIElement,_ k:String)->CFTypeRef? {
  var x:CFTypeRef?
  AXUIElementCopyAttributeValue(el,k as CFString,&x)
  return x
}
func find(_ root:AXUIElement,_ depth:Int)->AXUIElement? {
  if depth>22 {return nil}
  if attr(root,"AXRole") as? String == "AXTextArea" && ["Instructions","指令","说明"].contains(attr(root,"AXDescription") as? String ?? "") {return root}
  for sub in (attr(root,"AXChildren") as? [AXUIElement] ?? []) {
    if let el=find(sub,depth+1) {return el}
  }
  return nil
}
let root=AXUIElementCreateApplication(sky.processIdentifier)
if CommandLine.arguments.last=="wake" {
    if find(root,0) != nil {exit(0)}
    guard let url=sky.bundleURL else {exit(23)}
    sky.unhide()
    let cfg=NSWorkspace.OpenConfiguration()
    cfg.activates=true
    cfg.createsNewApplicationInstance=false
    NSWorkspace.shared.openApplication(at:url,configuration:cfg){_,_ in exit(0)}
    RunLoop.current.run(until:Date().addingTimeInterval(2))
    exit(0)
}
guard let field=find(root,0), let parent=attr(field,"AXParent"), let p=attr(parent as! AXUIElement,"AXPosition"),let s=attr(parent as! AXUIElement,"AXSize") else {exit(23)}
var pos=CGPoint.zero, size=CGSize.zero
guard AXValueGetValue(p as! AXValue,.cgPoint,&pos), AXValueGetValue(s as! AXValue,.cgSize,&size),size.width>10 && size.height>5 else {exit(24)}
let point=CGPoint(x:pos.x+size.width*0.45,y:pos.y+size.height/2)
var hit:AXUIElement?
AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(),Float(point.x),Float(point.y),&hit)
var owner:pid_t=0
guard let hit=hit, AXUIElementGetPid(hit,&owner) == .success,owner==sky.processIdentifier, ["AXGroup","AXScrollArea","AXTextArea"].contains(attr(hit,"AXRole") as? String ?? "") else {exit(25)}
for type in [CGEventType.leftMouseDown,.leftMouseUp] {
    let e=CGEvent(mouseEventSource:nil,mouseType:type,mouseCursorPosition:point,mouseButton:.left)
    e?.setIntegerValueField(.mouseEventClickState,value:1)
    e?.post(tap:.cghidEventTap)
    usleep(45000)
}
usleep(180000)
guard attr(field,"AXFocused") as? Bool == true else {exit(26)}
