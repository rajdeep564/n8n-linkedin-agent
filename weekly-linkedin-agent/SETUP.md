# Your running Docker setup

Open the [draft review page](http://localhost:18787/) to review this week's carousel. You can edit the caption, approve or reject it, and download the slides or the PDF. After posting it yourself, click **Mark as posted**. Replace the `[MY TAKE]` line with your own words and save before approving. A post marked **NEEDS_REVIEW** lists what the critic found and can't be approved; fix its spec and queue it again. How topics are chosen and checked is explained in [decks/README.md](decks/README.md).

The [weekly n8n workflow](http://localhost:5678/workflow/RjWeekContent01) uses your existing Docker container and calls a Windows helper bound to loopback. The helper reads the local profile in `agent/profile.json`, fetches recent official releases, calls your installed Ollama model for writing and review, and opens Edge in headless mode only to render the files. Assets are in `drafts/YYYY-MM-DD`, keyed by the Monday of each week. Rerunning the workflow returns the existing batch.

Keep Windows awake, your user signed in, and Docker Desktop running at 09:00 India time on Mondays. The helper starts at sign-in and can start your installed Ollama app on demand. To recover after downtime, open the workflow and choose **Execute workflow**. To start the review helper manually, run `local-setup.cmd start` from this folder. Local state is under `%LOCALAPPDATA%\RajdeepLinkedInAgent`. Keep that folder private. Telegram delivery, Google Sheets sync, and LinkedIn API posting require their own account connections.

## Alternative setup on a new PC

By the end of this phase, n8n will record a successful execution on Mondays at **9:00 AM in India**. The two-node workflow runs locally, needs no account with an AI provider and uses no publishing credentials. Content generation and approval come in later phases.

## 1. Install n8n on Windows 11

1. Install the **24.x LTS** release of Node.js using the Windows installer for your processor. On a typical Intel or AMD PC, select the latest `node-v24…-x64.msi`. Keep npm and the PATH option selected. [Official Node.js 24 downloads](https://nodejs.org/dist/latest-v24.x/)
2. Open a new **Windows PowerShell** window from Start. Run these commands on separate lines.

   ```powershell
   node --version
   npm.cmd --version
   ```

   The first command should show `v24.x.x`. This setup uses n8n Community Edition from the supported npm 2.x line. The installation below selects the newest published 2.x patch at setup and saves that exact version locally. [n8n installation guide](https://docs.n8n.io/hosting/installation/npm/)

3. Create a private app directory under your Windows account, then install n8n there. Use this block once. Allow time for npm to download its dependencies.

   ```powershell
   $agentFolder = Join-Path $env:LOCALAPPDATA 'weekly-linkedin-agent'
   New-Item -ItemType Directory -Path $agentFolder -Force | Out-Null
   Set-Location -LiteralPath $agentFolder
   npm.cmd init -y
   npm.cmd install --save-exact n8n@2
   .\node_modules\.bin\n8n.cmd --version
   ```

4. Run this start block now and each time you start a fresh PowerShell session. Leave this window open while the agent is running.

   ```powershell
   $agentFolder = Join-Path $env:LOCALAPPDATA 'weekly-linkedin-agent'
   Set-Location -LiteralPath $agentFolder
   $env:N8N_USER_FOLDER = $agentFolder
   $env:N8N_LISTEN_ADDRESS = '127.0.0.1'
   $env:N8N_HOST = 'localhost'
   $env:GENERIC_TIMEZONE = 'Asia/Kolkata'
   $env:TZ = 'Asia/Kolkata'
   .\node_modules\.bin\n8n.cmd start
   ```

5. Open [your local n8n editor](http://localhost:5678) and create the local owner account. You can close the browser tab after setup. Press **Ctrl+C** in the terminal when you want to stop n8n. Workflows and the generated credential encryption key live under `%LOCALAPPDATA%\weekly-linkedin-agent\.n8n`. Back up that folder privately with n8n stopped. [n8n environment settings](https://docs.n8n.io/hosting/configuration/environment-variables/deployment/)

## 2. Import and run the check

1. In the editor, select **Create workflow**. Open the upper-right **…** menu, choose **Import from File**, and select the supplied `phase-1-monday-check.json`. Save the workflow.
2. Click **Execute Workflow**. A Schedule Trigger can be run manually at any time. Click **Show setup result** and select the JSON output. One item should have `status` equal to `ready` and a `ranAtIST` timestamp ending in `+05:30`. This tests the nodes immediately. [Schedule Trigger](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/)
3. Open the workflow's **Settings**, confirm the timezone is **Asia/Kolkata**, then click **Publish**. Publishing registers the timer inside n8n. The only action connected to it writes the two fields to the execution record.

### Exact node settings

| Canvas name | Built-in node | Settings |
| --- | --- | --- |
| Monday at 09.00 IST | Schedule Trigger | Trigger Interval **Weeks**, Weeks Between Triggers **1**, Trigger on Weekdays **Monday**, Trigger at Hour **9am**, Trigger at Minute **0** |
| Show setup result | Edit Fields (Set) | Mode **Manual Mapping**. String field `status` has fixed value `ready`. String field `ranAtIST` uses expression `{{ $now.setZone('Asia/Kolkata').toISO() }}`. Include Other Input Fields is off. |

Connect the trigger's main output to Edit Fields. Workflow settings save successful production executions to make the timer visible in **Executions**. [Edit Fields](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.set/)

## 3. Test checklist

- [ ] The local editor opens, and the manual run produces one item with both expected fields.
- [ ] To test the actual scheduler today, change **Monday at 09.00 IST** to **Minutes**, interval **1**, save and publish. Wait for one successful **production** run under **Executions**. Allow up to two minutes. Open its output and check the timestamp.
- [ ] Restore **Weeks**, **1**, **Monday**, **9am**, **0 minutes**, then save and **publish the change**. Reopen the node to check the final settings.
- [ ] On Monday, open **Executions**. Look for a production execution with output around 09:00 `+05:30`. The equivalent UTC time is 03:30.

## Common errors

| Symptom | Fix |
| --- | --- |
| PowerShell blocks npm.ps1 | Use `npm.cmd` as shown. If Windows cannot find Node, reopen the terminal after the Node 24 installation. |
| npm reports an unsupported Node engine | Check `node --version` and `where.exe node`. Install the newest 24.x patch and open a fresh terminal that resolves to that installation. |
| The editor cannot open | Keep the start window open and wait for the editor URL to appear. If port 5678 is already occupied, set `$env:N8N_PORT = '5680'` before the start command, then open `http://localhost:5680`. Keep using this port on subsequent launches. |
| Manual test works, scheduled test is missing | Verify the workflow was published, n8n is running and Windows is awake. Check **Executions** in the editor. Confirm the workflow timezone and republish after changing the interval. |
| The editor asks for a new owner after restart | Stop n8n and rerun the complete start block under the original Windows user so it finds the same data folder. |

**If the PC sleeps or is off on Monday**, it cannot execute at 09:00. After restart, check **Executions** for this week's run. The default missed-run behavior can skip an overdue occurrence once its grace period passes. If the run is missing, click **Execute Workflow** once to catch up manually. An existing always-on home PC can run the same n8n instance without a hosting subscription, provided it has power and connectivity. This setup uses the foreground process, so after a Windows restart you must start n8n again. [n8n scheduler behavior](https://docs.n8n.io/deploy/host-n8n/configure-n8n/durable-scheduler/)

Phase 1 is complete when you've seen the test execution and restored the Monday schedule. Reply **next** for profile memory.
