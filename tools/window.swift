// The editor's own window on a Mac: swiftc -O tools/window.swift -o window. See lapix/window.py, which does the same on Linux
import Cocoa
import WebKit

final class Program: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate {
    let address: URL
    var window: NSWindow!, page: WKWebView!, titles: NSKeyValueObservation?, asking = false
    init(_ address: URL) { self.address = address }

    func applicationDidFinishLaunching(_ note: Notification) {
        let bar = NSMenu(), first = NSMenuItem(), edit = NSMenuItem(), about = NSMenu(), words = NSMenu(title: "Edit")
        about.addItem(withTitle: "Quit Lapix", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        // Without this menu a Mac doesn't know the usual keys in text fields
        for (name, action, key) in [("Undo", "undo:", "z"), ("Redo", "redo:", "Z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")] {
            words.addItem(withTitle: name, action: Selector((action)), keyEquivalent: key)
        }
        first.submenu = about; edit.submenu = words; bar.addItem(first); bar.addItem(edit); NSApp.mainMenu = bar
        let how = WKWebViewConfiguration()
        how.preferences.javaScriptCanOpenWindowsAutomatically = false
        page = WKWebView(frame: NSRect(x: 0, y: 0, width: 1400, height: 880), configuration: how)
        page.uiDelegate = self; page.navigationDelegate = self
        window = NSWindow(contentRect: page.frame, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Lapix"; window.contentView = page; window.delegate = self; window.appearance = NSAppearance(named: .darkAqua)
        window.center(); window.setFrameAutosaveName("Lapix"); window.makeKeyAndOrderFront(nil)
        titles = page.observe(\.title) { page, _ in self.window.title = page.title.flatMap { $0.isEmpty ? nil : $0 } ?? "Lapix" }
        page.load(URLRequest(url: address)); NSApp.activate(ignoringOtherApps: true)
    }

    // Asks about what isn't saved: home.js knows
    func leave() {
        if asking { exit(0) }                               // It doesn't answer any more
        asking = true
        page.evaluateJavaScript("!window.leave || leave()") { answer, problem in
            self.asking = false
            if problem != nil || (answer as? Bool) ?? true { exit(0) }
        }
    }
    func windowShouldClose(_ window: NSWindow) -> Bool { leave(); return false }
    func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply { leave(); return .terminateCancel }

    // The questions of the page
    func alert(_ text: String, _ buttons: [String], _ field: NSTextField? = nil) -> Bool {
        let box = NSAlert(); box.messageText = text; for name in buttons { box.addButton(withTitle: name) }
        box.accessoryView = field; if let field = field { box.window.initialFirstResponder = field }
        return box.runModal() == .alertFirstButtonReturn
    }
    func webView(_ v: WKWebView, runJavaScriptAlertPanelWithMessage text: String, initiatedByFrame: WKFrameInfo, completionHandler done: @escaping () -> Void) { _ = alert(text, ["OK"]); done() }
    func webView(_ v: WKWebView, runJavaScriptConfirmPanelWithMessage text: String, initiatedByFrame: WKFrameInfo, completionHandler done: @escaping (Bool) -> Void) { done(alert(text, ["OK", "Cancel"])) }
    func webView(_ v: WKWebView, runJavaScriptTextInputPanelWithPrompt text: String, defaultText usual: String?, initiatedByFrame: WKFrameInfo, completionHandler done: @escaping (String?) -> Void) {
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24)); field.stringValue = usual ?? ""
        done(alert(text, ["OK", "Cancel"], field) ? field.stringValue : nil)
    }
    func webView(_ v: WKWebView, runOpenPanelWith how: WKOpenPanelParameters, initiatedByFrame: WKFrameInfo, completionHandler done: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel(); panel.allowsMultipleSelection = how.allowsMultipleSelection; done(panel.runModal() == .OK ? panel.urls : nil)
    }

    // Other pages open in the browser
    func webView(_ v: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler done: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let there = action.request.url, there.scheme != "about", there.host != address.host || there.port != address.port else { return done(.allow) }
        NSWorkspace.shared.open(there); done(.cancel)
    }
}

guard CommandLine.arguments.count > 1, let address = URL(string: CommandLine.arguments[1]) else { exit(1) }
let program = Program(address), app = NSApplication.shared
app.setActivationPolicy(.regular); app.delegate = program
signal(SIGTERM) { _ in exit(0) }
app.run()
