#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 Scripts/dependencies.py
mkdir -p Frameworks build/config-tests
swiftc -target "$(uname -m)-apple-macos13.0" -swift-version 5 Shared/Models.swift Shared/NodeConfig.swift Tests/main.swift -o build/fixtures
build/fixtures "$PWD/Resources" "$PWD/build/config-tests"
export CGO_ENABLED=1
(cd Core && go test -p 2 -tags with_gvisor,with_quic,with_low_memory -ldflags=-checklinkname=0 ./...)
(cd Core && go run -tags with_gvisor,with_quic,with_low_memory -ldflags=-checklinkname=0 ./cmd/configcheck ../build/config-tests/*.json)
go install github.com/sagernet/gomobile/cmd/gomobile@v0.1.13
go install github.com/sagernet/gomobile/cmd/gobind@v0.1.13
export PATH="$(go env GOPATH)/bin:$PATH"
(cd Core && gomobile bind -target=ios,iossimulator -iosversion=17.0 -tags=with_gvisor,with_quic,with_low_memory -trimpath -ldflags='-s -w -checklinkname=0 -buildid=' -o ../Frameworks/Qcore.xcframework .)
python3 Scripts/notices.py
build/tooling/xcodegen/bin/xcodegen generate --spec project.yml
xcodebuild -project Qinglian.xcodeproj -scheme Qinglian -configuration Release -destination 'generic/platform=iOS' -derivedDataPath build/device CODE_SIGNING_ALLOWED=NO build > build/device.log 2>&1 || { tail -100 build/device.log; exit 1; }
xcodebuild -project Qinglian.xcodeproj -scheme Qinglian -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath build/simulator CODE_SIGNING_ALLOWED=NO build > build/simulator.log 2>&1 || { tail -100 build/simulator.log; exit 1; }
python3 Scripts/package.py
