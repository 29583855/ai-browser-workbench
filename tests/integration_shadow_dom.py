"""本地受管 Chromium 的开放根验收；日期：2026-12-22。"""
import argparse
import hashlib
import json
import subprocess
import threading
from fixtures.web_app import FixtureServer
from integration_workflow import start, wait
from pathlib import Path

from integration_browser import Client
from integration_visual_protocols import Http, Mcp


# 用途：复现旧版间隙误点并验证修复后的行为；日期：2026-12-22。
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--executable", type=Path, default=Path("build/native-vs2019/x64/Release/workbench-cli.exe"))
    parser.add_argument("--browser", type=Path, default=Path("build/runtime/browser/chrome-win64/chrome.exe"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--transport", choices=["CLI", "HTTP", "MCP"], default="CLI")
    args = parser.parse_args()
    if args.transport == "MCP":
        args.executable = args.executable.with_name("workbench-mcp.exe")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    server = FixtureServer()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    url = origin + "/shadow.html"
    transport = {"CLI": Client, "HTTP": Http, "MCP": Mcp}[args.transport]
    client = transport(args.executable.resolve(), out / "profiles", args.browser.resolve())
    report = {"cliSha256": hashlib.sha256(args.executable.read_bytes()).hexdigest(),
              "baseline": args.baseline, "result": "failed", "checks": []}
    try:
        identity = client.call("profile_create", {"name": "发布测试", "allowedOrigins": [origin]})["id"]
        client.call("browser_start", {"profileId": identity, "headless": True})
        lease = client.call("lease_acquire", {"profileId": identity, "owner": "shadow", "ttlMs": 300000})
        base = {"profileId": identity, "lease": lease}

        # 用途：所有页面操作绑定当前租约；日期：2026-12-22。
        def call(tool, error=None, **kw):
            return client.call(tool, {**base, **kw}, error)

        # 用途：每个动作重新定位，防止沿用过期节点；日期：2026-12-22。
        def ref(selector, **kwargs):
            return call("page_locate", selector=selector, **kwargs)["ref"]

        # 用途：用业务计数证明点到正确按钮；日期：2026-12-22。
        def check(expected):
            assert call("page_text", ref=ref("#count"))["text"] == expected

        call("browser_navigate", url=url)
        call("page_click", ref=ref("#normal"))
        check("1/0/0")
        call("page_locate", "ELEMENT_NOT_FOUND", selector="#portal xhs-publish-btn #publish")
        report["checks"].append("ordinary-click-and-css-isolation")
        if args.baseline:
            result = call("page_click", ref=ref("#portal"))
            assert result["dispatched"] and result["businessOutcome"] == "not-asserted"
            check("1/0/0")
            report["checks"].append("host-dispatched-zero-publications")
        else:
            hosts = ["#portal", "xhs-publish-btn"]
            scope = {"shadowHostPath": hosts}
            assert client.call("capabilities")["openShadowDom"]
            call("page_locate", "INVALID_ARGUMENTS", selector="button", shadowHostPath=["a"] * 9)
            call("page_locate", "LOCATOR_AMBIGUOUS", selector="button", **scope)
            call("page_locate", "LOCATOR_AMBIGUOUS", selector="button", shadowHostPath=["button"])
            call("page_locate", "LOCATOR_INVALID", selector="[", **scope)
            call("page_locate", "SHADOW_SCOPE_UNSUPPORTED", selector="button", shadowHostPath=["closed-panel"])
            report["checks"].append("bounded-unique-open-only")
            call("page_click", "SHADOW_SCOPE_UNSUPPORTED", ref=ref("closed-panel"))
            assert call("page_discover", query="发布", role="button")["matched"] == 1
            discovery = call("page_discover", query="发布", role="button", includeOpenShadow=True)
            assert discovery["matched"] == 2 and not discovery["executed"], discovery
            assert {(item["selector"], tuple(item["shadowHostPath"])) for item in discovery["candidates"]} == {
                ("#normal", ()), ("#publish", tuple(hosts))}
            report["checks"].append("discovery-default-and-explicit-open-roots")
            old = ref("#normal")
            snap = call("page_snapshot")
            buttons = [n for n in snap["nodes"] if n["role"] == "button" and n["name"] == "发布"]
            assert len(buttons) == 2 and not snap["truncated"], (buttons, snap["truncationReasons"])
            inner = next(n for n in buttons if n["scope"] == "open-shadow")
            assert inner["shadowHostPath"] == hosts and inner["clickReady"], inner
            # 用途：封闭组件仅通过快照引用操作，预览不得触发点击；日期：2026-12-22。
            closed, = [n for n in snap["nodes"] if n["name"] == "封闭" and n["role"] == "button"]
            assert closed["scope"] == "closed-shadow" and closed["clickReady"], closed
            assert call("page_preview", ref=closed["ref"], action="click")["readyNow"]
            assert call("page_text", ref=closed["ref"])["text"] == "封闭"
            assert call("page_click", ref=closed["ref"])["hitVerified"]
            assert call("page_text", ref=closed["ref"])["text"] == "已点击"
            report["checks"].append("closed-shadow-snapshot-preview-trusted-click")
            assert any(n.get("selector") == "#calendar" for n in snap["nodes"])
            single = {"shadowHostPath": ["single-panel"]}
            call("page_fill", ref=ref("#note", **single), value="单层验证")
            call("page_click", ref=ref("#save", **single))
            assert call("page_text", ref=ref("#saved", **single))["text"] == "单层验证"
            report["checks"].append("native-date-and-single-open-root")
            call("page_preview", "STALE_ELEMENT_REFERENCE", ref=old, action="click")
            assert call("page_preview", ref=inner["ref"], action="click")["readyNow"]
            report["checks"].append("semantic-snapshot-actionable-scoped-refs")
            for _ in range(2):
                call("page_pick_start")
                subprocess.run(["node", str(Path(__file__).with_name("recording_gestures.mjs")),
                                str(out / "profiles" / identity), "shadow", origin], check=True, timeout=20)
                picked = call("page_pick_read")
                assert picked["selector"] == "#publish" and picked["shadowHostPath"] == hosts, picked
                assert picked["pageActionsDispatched"] == 0 and picked["inspection"]["clickReady"]
            call("page_pick_start")
            assert client.call("page_pick_stop", {"profileId": identity})["replayedClicks"] == 0
            check("1/0/0")
            report["checks"].append("picker-twice-stop-zero-submits")
            for selector in ["#hidden", "#disabled", "#zero", "#full"]:
                target = ref(selector, **scope)
                assert not call("page_preview", ref=target, action="click")["readyNow"]
                call("page_click", "ELEMENT_NOT_ACTIONABLE", ref=target)
            call("page_click", "ELEMENT_NOT_ACTIONABLE", ref=ref("#portal"))
            call("page_click", "ELEMENT_NOT_ACTIONABLE", ref=ref(hosts[1], shadowHostPath=hosts[:1]))
            info = call("page_inspect", selector="#part", **scope)
            assert info["clickReady"] and info["geometry"]["centerX"] != info["hitPoint"]["x"], info
            assert call("page_click", ref=info["ref"])["hitVerified"]
            off = ref("#off", **scope)
            assert "requires-scroll" in call("page_preview", ref=off, action="click")["blockedBy"]
            call("page_click", ref=off)
            call("page_fill", ref=ref("#title", **scope), value="本地稿件")
            call("page_click", ref=ref("#replace"))
            call("page_click", "STALE_ELEMENT_REFERENCE", ref=inner["ref"])
            report["checks"].append("hidden-disabled-covered-partial-scroll-spa-fill")
            target = ref("#publish", **scope)
            condition = {**scope, "selector": "#result", "expected": "已发布1", "timeoutMs": 1000}
            clicked = call("page_click", ref=target, postcondition=condition)
            assert clicked["businessOutcome"] == "confirmed" and clicked["hitVerified"]
            call("page_click", "POSTCONDITION_ALREADY_MET", ref=target, postcondition=condition)
            call("page_click", "ACTION_OUTCOME_UNKNOWN", ref=ref("#idle", **scope),
                 postcondition={**condition, "expected": "没有结果", "timeoutMs": 120})
            check("1/0/1")
            report["checks"].append("exactly-once-confirmed-preexisting-refused-unknown")
            file = out / "cover.txt"
            file.write_bytes(b"local")
            upload = {"ref": ref("#media"), "path": str(file)}
            call("page_upload", "ELEMENT_NOT_FILE_INPUT", **upload)
            call("page_upload", "UPLOAD_ASSOCIATION_INVALID", labelSelector="#wrong", **upload)
            call("page_upload", "LOCATOR_AMBIGUOUS", labelSelector="label", **upload)
            call("page_upload", "ELEMENT_NOT_FILE_INPUT", ref=ref("#wrong"), path=str(file), labelSelector="#choose")
            call("page_upload", "UPLOAD_FILE_INVALID", ref=upload["ref"], path=str(out), labelSelector="#choose")
            call("page_click", "ELEMENT_NOT_ACTIONABLE", ref=upload["ref"])
            call("page_upload", "UPLOAD_ASSOCIATION_INVALID", ref=ref("#many"), path=str(file), labelSelector="#first")
            call("page_upload", "ACTION_OUTCOME_UNKNOWN", ref=ref("#cleared"), path=str(file),
                 labelSelector="#clearLabel")
            assert call("page_upload", labelSelector="#choose", **upload)["fileBindingVerified"]
            report["checks"].append("hidden-file-label-and-file-verified")
            call("page_pick_start")
            call("browser_navigate", url=url + "?large")
            call("page_pick_read", "PICKER_DOCUMENT_CHANGED")
            call("page_text", "STALE_ELEMENT_REFERENCE", ref=target)
            snap = call("page_snapshot")
            assert snap["truncated"] and len(snap["nodes"]) <= 500 and snap["truncationReasons"]
            report["checks"].append("navigation-invalidation-and-budget-" + str(len(snap["nodes"])))
            call("browser_navigate", url=url + "?deep")
            deep = call("page_snapshot")
            assert deep["truncated"] and "depth" in deep["truncationReasons"], deep["truncationReasons"]
            assert call("page_inspect", selector="#publish", **scope)["clickReady"]
            report["checks"].append("depth-limit-explicit-locator-still-works")
            call("browser_navigate", url=url + "?changing")
            changing = call("page_snapshot")
            assert changing["truncated"] and "changed" in changing["truncationReasons"], changing["truncationReasons"]
            assert call("page_inspect", selector="#publish", **scope)["clickReady"]
            report["checks"].append("changing-elements-truncated-stable-target-available")
            sample = Path(__file__).parent / "fixtures" / "workflow-shadow-publish.json"
            flow = json.loads(sample.read_text(encoding="utf-8").replace("http://127.0.0.1:3000", origin))
            data = {"account": "本地作者", "title": "本地稿件", "cover": str(file), "confirmPublish": True}
            for change in [{"confirmPublish": False}, {"title": ""}]:
                valid = client.call("workflow_validate", {"definition": flow, "input": {**data, **change}})
                assert not valid["valid"], valid
            wrong = wait(client, start(client, base, flow, {**data, "account": "其他人"})[0])
            assert wrong["state"] == "failed", wrong
            check("0/0/0")
            result = wait(client, start(client, base, flow, data)[0])
            assert result["state"] == "succeeded", result
            assert result["steps"][4]["businessOutcome"] == "confirmed", result
            check("0/0/1")
            report["checks"].append("workflow-explicit-confirmation-account-title-file-publish")
            post = flow["steps"][4]["postcondition"]
            post.update(expected="待发布", timeoutMs=200)
            prior = wait(client, start(client, base, flow, data)[0])
            assert prior["errorCode"] == "POSTCONDITION_ALREADY_MET", prior
            check("0/0/0")
            post["expected"] = "状态未返回"
            unknown = wait(client, start(client, base, flow, data)[0])
            assert unknown["state"] == "outcome-unknown" and unknown["outcomeUnknown"], unknown
            assert unknown["errorCode"] == "WORKFLOW_POSTCONDITION_UNCONFIRMED", unknown
            assert unknown["steps"][4]["dispatched"] and unknown["steps"][4]["businessOutcome"] == "unknown"
            check("0/0/1")
            report["checks"].append("workflow-prior-refused-unknown-no-replay")
        report["result"] = "passed"
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        report["events"] = client.report["requests"] if args.transport == "HTTP" else client.events
        (out / "report.json").write_bytes(json.dumps(report, ensure_ascii=False, indent=2).encode())
        print(report["result"], report["checks"])


if __name__ == "__main__":
    main()
