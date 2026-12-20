# SIO Video Assistant for DaVinci Resolve Studio

The Resolve-hosted SIO window runs the local SIO analyzer on the source video in the active timeline. It sends SIO's timestamped observations to a selected, already signed-in AI command-line assistant for the written summary and optional edit plan. The assistant response is shown inside the SIO window.

## One-time setup

1. Install and sign in to one supported assistant CLI:
   - Claude Code CLI (`claude`)
   - Codex CLI (`codex`), signed in with a ChatGPT account or API key
   - Google Antigravity CLI (`agy`)
2. Confirm the local SIO prerequisites are installed: Node.js 22+, package dependencies (`npm install`), Ollama, and the configured vision model.
3. Double-click **Install SIO Video Assistant.vbs** and approve the Windows administrator prompt. The launcher runs the installer for you; you do not need to type PowerShell commands.
4. Restart DaVinci Resolve Studio.
5. Open **Workspace > Workflow Integrations > SIO Video Assistant**.
6. Click the single **Integrate** button to open **File > Setup AI Assistants**. Resolve writes the MCP configuration into the assistant apps you select. Restart those assistant apps after Resolve confirms setup.

We did not find a documented public API call for invoking this File-menu command in Resolve's workflow-integration or scripting references. The helper therefore activates Resolve and targets **Setup AI Assistants** by its accessible menu name, with a Resolve 21 keyboard fallback if Windows UI Automation cannot expose that menu item. It confirms the visible **AI Assistants Configured** dialog before reporting success. If the dialog cannot be confirmed, the helper reports a failure and leaves the SIO panel open. Repeated clicks while the helper is running are ignored. The analysis panel's assistant CLI handoff remains a separate integration step.

## Workflow

- **Start Analysis:** SIO scans the active timeline source, selects frames, removes near-identical samples, and describes selected frames with the configured local Ollama vision model. The selected assistant turns those notes into a chronological text summary.
- **Pause at next checkpoint / Resume:** writes a pause request. The current FFmpeg/model operation finishes first; the worker pauses at the next SIO stage or completed frame batch. Resume removes the request so the same worker continues. This is an in-process checkpoint, not crash recovery after a computer restart.
- **Show / hide timestamped details:** expands or collapses SIO's timestamped observations.
- **Get Edit Plan:** sends the observations and optional user instruction to the selected assistant and displays a proposed plan.
- **Approve / Reject:** records the user's decision. Applying an approved plan to the Resolve timeline is not implemented yet; Resolve's source timeline is not edited by this panel.

You do this setup once per computer. After setup, open the panel from Resolve whenever you need it. You do not reinstall it for each video.

## Install an update

When you receive a new SIO version, close Resolve, double-click **Install SIO Video Assistant.vbs** from that version's folder, approve the administrator prompt, and restart Resolve. The installer replaces the installed panel script with the new version. A future signed installer can automate updates; this MVP currently uses a one-click updater rather than automatic updates.

## Current limitations

- Opening **Setup AI Assistants** does not itself prove that a selected assistant can run the SIO summary workflow. The assistant CLI handoff still needs to be configured and tested separately.
- The analysis progress is stage-based. Frame-by-frame progress is shown while the local vision model is describing selected frames; FFmpeg's full-video scan currently reports its stage, not a precise live percentage.
- Pause takes effect at the next safe checkpoint, not in the middle of an FFmpeg decode or model request. Paused work resumes only while its worker process and machine remain running.
- AI descriptions and summaries can be wrong or omit events between sampled frames. The timestamped SIO observations remain visible for review.
