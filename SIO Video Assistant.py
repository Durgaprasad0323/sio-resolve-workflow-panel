"""SIO Resolve panel: local analysis plus a signed-in assistant CLI adapter."""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

DEFAULT_SIO_ROOT = r"%USERPROFILE%\OneDrive\Documents\ChatGPT\split it of"
SIO_ROOT = Path(os.path.expandvars(os.environ.get("SIO_PACKAGE_DIR", DEFAULT_SIO_ROOT))).resolve()
START_HELPER = SIO_ROOT / "integrations" / "davinci" / "start_analysis.py"
PLAN_HELPER = SIO_ROOT / "integrations" / "davinci" / "start_edit_plan.py"
ASSISTANT_SETUP_HELPER = (
    Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    / "Blackmagic Design"
    / "DaVinci Resolve"
    / "Support"
    / "Workflow Integration Plugins"
    / "open-ai-assistant-setup.ps1"
)
JOBS_DIR = SIO_ROOT / "output" / "resolve-jobs"
PREFERENCES_PATH = JOBS_DIR / "preferences.json"
PROVIDER_COMMANDS = {"Claude Code": "claude", "Codex": "codex", "Google Antigravity": "agy"}
ACTIVE_JOB_ID = ""
LAST_REFRESH = 0
INTEGRATED = False
CURRENT_PROVIDER = ""
INTEGRATION_PROCESS = None


def read_json(file_path):
    try:
        return json.loads(Path(file_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run_helper(helper_path, extra_globals):
    if not helper_path.is_file():
        return {"status": "setup_required", "message": "SIO helper is missing: " + str(helper_path)}
    helper_globals = {"resolve": resolve, **extra_globals}
    try:
        source = helper_path.read_text(encoding="utf-8")
        exec(compile(source, str(helper_path), "exec"), helper_globals)
        return helper_globals.get("result", {"status": "error", "message": "SIO returned no result."})
    except Exception as error:
        return {"status": "error", "message": str(error)}


def selected_provider():
    return CURRENT_PROVIDER


def configured_assistant_names():
    """Return assistant apps whose local config already contains Resolve MCP."""
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    local_appdata = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    config_paths = [
        ("Claude Code", home / ".claude.json"),
        ("Codex", home / ".codex" / "config.toml"),
        ("Google Antigravity", home / ".gemini" / "config" / "mcp_config.json"),
        ("Google Antigravity", home / ".gemini" / "antigravity" / "mcp_config.json"),
        ("Claude Desktop", appdata / "Claude" / "claude_desktop_config.json"),
    ]
    packages_dir = local_appdata / "Packages"
    if packages_dir.is_dir():
        config_paths.extend(
            ("Claude Desktop", path)
            for path in packages_dir.glob("Claude_*/LocalCache/Roaming/Claude/claude_desktop_config.json")
        )

    configured = []
    for assistant, config_path in config_paths:
        try:
            contents = config_path.read_text(encoding="utf-8").lower()
        except (OSError, UnicodeError):
            continue
        if "resolvemcp" in contents or "davinci_resolve" in contents or "davinci-resolve" in contents:
            if assistant not in configured:
                configured.append(assistant)
    return configured


def on_integrate_clicked(_event):
    global INTEGRATION_PROCESS
    if INTEGRATION_PROCESS is not None and INTEGRATION_PROCESS.poll() is None:
        items["connection"].Text = "Resolve's assistant setup is already being opened."
        return
    configured = configured_assistant_names()
    if configured:
        names = ", ".join(configured)
        items["connection"].Text = (
            "Resolve MCP is configured for {}. Opening Resolve's assistant setup...".format(names)
        )
    else:
        items["connection"].Text = "Opening Resolve's AI Assistant setup..."
    if not ASSISTANT_SETUP_HELPER.is_file():
        items["connection"].Text = "Setup helper is missing: " + str(ASSISTANT_SETUP_HELPER)
        return
    try:
        INTEGRATION_PROCESS = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ASSISTANT_SETUP_HELPER)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        items["connection"].Text = "Opening Resolve's Setup AI Assistants dialog..."
        items["status"].Text = "SIO will stay open while Resolve opens its assistant setup dialog."
    except Exception as error:
        INTEGRATION_PROCESS = None
        items["connection"].Text = "Could not open AI Assistant setup: " + str(error)
        items["status"].Text = "SIO stayed open because the setup helper could not start."


def on_start_clicked(_event):
    global ACTIVE_JOB_ID
    if not INTEGRATED:
        items["status"].Text = "Assistant setup opened. The assistant-to-SIO analysis handoff needs its next setup step before analysis can run."
        return
    provider = selected_provider()
    items["start"].Enabled = False
    items["status"].Text = "Starting local SIO analysis..."
    result = run_helper(START_HELPER, {"SIO_ASSISTANT_PROVIDER": provider})
    if result.get("status") == "running":
        ACTIVE_JOB_ID = str(result.get("jobId", ""))
        items["job"].Text = "Job: " + ACTIVE_JOB_ID
        items["status"].Text = result.get("message", "Analysis started.")
        items["pauseResume"].Enabled = True
        items["editPlan"].Enabled = False
        items["decisionRow"].Hidden = True
        items["summary"].PlainText = "Analysis is running. Progress and results will appear here."
        items["details"].PlainText = "Timestamped SIO observations will appear when frame analysis is complete."
    else:
        items["status"].Text = result.get("message", "SIO could not start.")
        items["start"].Enabled = True


def job_directory():
    if not ACTIVE_JOB_ID:
        return None
    return JOBS_DIR / ACTIVE_JOB_ID


def on_pause_resume_clicked(_event):
    folder = job_directory()
    if folder is None:
        return
    pause_file = folder / "pause.requested"
    try:
        if pause_file.exists():
            pause_file.unlink()
            items["pauseResume"].Text = "Pause at next checkpoint"
            items["status"].Text = "Resume requested. SIO will continue at its next safe checkpoint."
        else:
            pause_file.write_text("pause requested", encoding="utf-8")
            items["pauseResume"].Text = "Resume"
            items["status"].Text = "Pause requested. Current frame/model operation will finish before pausing."
    except OSError as error:
        items["status"].Text = "Could not change pause state: " + str(error)


def on_edit_plan_clicked(_event):
    folder = job_directory()
    if folder is None:
        return
    items["editPlan"].Enabled = False
    items["status"].Text = "Starting edit-plan request..."
    result = run_helper(PLAN_HELPER, {
        "SIO_JOB_ID": ACTIVE_JOB_ID,
        "SIO_ASSISTANT_PROVIDER": selected_provider(),
        "SIO_EDIT_INSTRUCTION": str(items["instruction"].Text or "").strip(),
    })
    items["status"].Text = result.get("message", "Edit-plan request did not start.")
    items["editPlan"].Enabled = result.get("status") != "planning"


def on_approve_clicked(_event):
    folder = job_directory()
    if folder is None:
        return
    (folder / "plan-decision.json").write_text(json.dumps({"decision": "approved", "approvedAt": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=2), encoding="utf-8")
    items["status"].Text = "Plan approved. Applying timeline edits is a separate step and is not automatic yet."
    items["approve"].Enabled = False


def on_reject_clicked(_event):
    folder = job_directory()
    if folder is None:
        return
    (folder / "plan-decision.json").write_text(json.dumps({"decision": "rejected", "rejectedAt": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=2), encoding="utf-8")
    items["status"].Text = "Plan rejected. Add instructions above and request a revised plan."
    items["approve"].Enabled = False
    items["reject"].Enabled = False


def refresh_job(_event=None):
    global LAST_REFRESH, INTEGRATION_PROCESS
    now = time.time()
    if now - LAST_REFRESH < 0.8:
        return
    LAST_REFRESH = now
    if INTEGRATION_PROCESS is not None:
        exit_code = INTEGRATION_PROCESS.poll()
        if exit_code is not None:
            INTEGRATION_PROCESS = None
            if exit_code == 0:
                items["connection"].Text = "Resolve's AI Assistants Configured dialog is open."
                items["status"].Text = "SIO is still open. Finish or close the Resolve dialog when ready."
            else:
                items["connection"].Text = "Resolve did not confirm that assistant setup opened."
                items["status"].Text = "SIO stayed open. Check the setup warning or %TEMP%\\sio-ai-assistant-setup.log, then try Integrate again."
    folder = job_directory()
    if folder is None:
        return
    state = read_json(folder / "job.json")
    if not state:
        return
    status = state.get("status", "running")
    progress = state.get("progress", 0)
    stage = state.get("stage", "working")
    message = state.get("message", stage)
    counts = ""
    if state.get("completedFrames") is not None and state.get("totalFrames"):
        counts = " ({}/{})".format(state["completedFrames"], state["totalFrames"])
    items["progress"].Text = "Progress: {}% — {}{}".format(progress, stage.replace("_", " "), counts)
    items["status"].Text = message
    if status == "paused":
        items["pauseResume"].Text = "Resume"
        items["pauseResume"].Enabled = True
    elif status in ("running", "summarizing", "planning"):
        items["pauseResume"].Text = "Pause at next checkpoint"
        items["pauseResume"].Enabled = status != "planning"
    elif status == "completed":
        items["start"].Enabled = True
        items["pauseResume"].Enabled = False
        items["editPlan"].Enabled = True
        summary_path = state.get("summaryPath")
        if summary_path:
            try:
                items["summary"].PlainText = Path(summary_path).read_text(encoding="utf-8")
            except OSError:
                pass
        notes_path = state.get("notesPath")
        notes = read_json(notes_path) if notes_path else None
        if notes:
            lines = []
            for note in notes.get("notes", []):
                text = note.get("visualDescription", "").strip()
                visible = note.get("visibleText", "").strip()
                lines.append("{}  {}{}".format(note.get("time", ""), text, ("\n  On-screen text: " + visible) if visible else ""))
            items["details"].PlainText = "\n\n".join(lines) or "No timestamped observations were returned."
        if state.get("planPath"):
            try:
                items["plan"].PlainText = Path(state["planPath"]).read_text(encoding="utf-8")
                items["decisionRow"].Hidden = False
                items["approve"].Enabled = True
                items["reject"].Enabled = True
            except OSError:
                pass
    elif status == "review_required":
        items["editPlan"].Enabled = True
        items["decisionRow"].Hidden = False
        try:
            items["plan"].PlainText = Path(state["planPath"]).read_text(encoding="utf-8")
            items["approve"].Enabled = True
            items["reject"].Enabled = True
            items["editPlan"].Enabled = True
        except (OSError, TypeError):
            pass
    elif status == "failed":
        items["start"].Enabled = True
        items["pauseResume"].Enabled = False
        items["editPlan"].Enabled = True
        items["status"].Text = "Assistant/SIO error: " + message


ui = fusion.UIManager
if ui is None:
    raise RuntimeError("Resolve did not provide Fusion UIManager. Confirm DaVinci Resolve Studio is running.")
dispatcher = bmd.UIDispatcher(ui)

window = dispatcher.AddWindow(
    {"ID": "SIOVideoAssistant", "WindowTitle": "SIO Video Assistant", "Geometry": [100, 80, 680, 760]},
    [
        ui.VGroup([
            ui.Label({"ID": "heading", "Text": "SIO Video Assistant"}),
            ui.Label({"ID": "subheading", "Text": "Analyze the active timeline locally, then show the connected assistant's response here."}),
            ui.Button({"ID": "integrate", "Text": "Integrate"}),
            ui.Label({"ID": "connection", "Text": "Click Integrate to open Resolve's AI Assistant setup."}),
            ui.HGroup([
                ui.Button({"ID": "start", "Text": "Start Analysis", "Enabled": False}),
                ui.Button({"ID": "pauseResume", "Text": "Pause at next checkpoint", "Enabled": False}),
            ]),
            ui.Label({"ID": "job", "Text": "No active SIO job."}),
            ui.Label({"ID": "progress", "Text": "Progress: waiting"}),
            ui.Label({"ID": "status", "Text": "Ready. Integrate an assistant to enable analysis and summary."}),
            ui.Label({"Text": "AI summary"}),
            ui.TextEdit({"ID": "summary", "ReadOnly": True, "Text": ""}),
            ui.Label({"Text": "Timestamped frame observations"}),
            ui.Button({"ID": "toggleDetails", "Text": "Show / hide timestamped details"}),
            ui.TextEdit({"ID": "details", "ReadOnly": True, "Text": ""}),
            ui.Label({"Text": "Edit-plan instructions (optional)"}),
            ui.LineEdit({"ID": "instruction", "PlaceholderText": "Example: make a 30-second teaser focused on the ceremony."}),
            ui.HGroup([
                ui.Button({"ID": "editPlan", "Text": "Get Edit Plan", "Enabled": False}),
            ]),
            ui.HGroup({"ID": "decisionRow"}, [
                ui.Button({"ID": "approve", "Text": "Approve Plan"}),
                ui.Button({"ID": "reject", "Text": "Reject Plan"}),
            ]),
            ui.TextEdit({"ID": "plan", "ReadOnly": True, "Text": "The edit plan will appear here for review."}),
        ])
    ],
)

items = window.GetItems()
preferences = read_json(PREFERENCES_PATH)
if preferences and preferences.get("provider") in PROVIDER_COMMANDS:
    saved_provider = preferences["provider"]
    if shutil.which(PROVIDER_COMMANDS[saved_provider]):
        CURRENT_PROVIDER = saved_provider
        INTEGRATED = True
        items["start"].Enabled = True
        items["connection"].Text = "Assistant CLI available: {}. Click Integrate to open Resolve's assistant setup.".format(saved_provider)
    else:
        items["connection"].Text = "Click Integrate to open Resolve's assistant setup. The saved assistant CLI is not available."
items["approve"].Enabled = False
items["reject"].Enabled = False
items["decisionRow"].Hidden = True
items["details"].Hidden = True


def on_toggle_details(_event):
    items["details"].Hidden = not items["details"].Hidden

window.On.integrate.Clicked = on_integrate_clicked
window.On.start.Clicked = on_start_clicked
window.On.pauseResume.Clicked = on_pause_resume_clicked
window.On.editPlan.Clicked = on_edit_plan_clicked
window.On.approve.Clicked = on_approve_clicked
window.On.reject.Clicked = on_reject_clicked
window.On.toggleDetails.Clicked = on_toggle_details
window.On.SIOVideoAssistant.Close = lambda _event: dispatcher.ExitLoop()

try:
    poll_timer = dispatcher.AddTimer(1000)
    dispatcher.On.Timeout = refresh_job
except Exception:
    poll_timer = None

window.Show()
dispatcher.RunLoop()
