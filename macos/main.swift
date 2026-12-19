import AppKit
import SwiftUI

let arguments = Array(CommandLine.arguments.dropFirst())
if let first = arguments.first, !first.hasPrefix("-psn_"), !first.hasPrefix("-NS") {
    do {
        let command = try Runner.command(arguments)
        try command.run()
        command.waitUntilExit()
        exit(command.terminationStatus)
    } catch {
        FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
        exit(1)
    }
}
TokenQuiltApp.main()
