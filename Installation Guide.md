Installed project: `C:\Users\DELL\Documents\NewbornCardiacProject`

The local dashboard is running at http://127.0.0.1:5075/ and has been opened in Chrome.

To start it later:

1. Open the project folder in File Explorer.
2. Double-click **Start Cardiac Project.cmd**. It opens the dashboard when ready.
3. Keep the console window open while using the project. Press Ctrl+C to stop, or double-click **Stop Cardiac Project.cmd**. The stop shortcut also stops the background server started during installation.

If the launcher says port 5075 is in use, the demo may already be running. Open the dashboard URL, or stop the existing demo before starting another instance.

Try the fictional workflow:

1. Choose **Continue as Remote User**.
2. Enter `PAT-001` and click **Load one patient**, then **Predict**.
3. Review the four classifier votes and the individual pie and line charts.
4. Use **View Individual Prediction Results** for history and download links.
5. Log out and choose **Continue as Service Provider** to train models, inspect metrics, or download and re-upload the fictional sample CSV.

The workbook is `assets\fictional-patients.xlsx`, with 100 fictional cases (`PAT-001` to `PAT-100`). This is a reconstructed demonstration using fictional labels, not a clinically validated model. Use fictional data only. Accounts, training results, and prediction history are stored in RAM and reset when the server restarts. The source uses Asia/Kolkata timestamps (IST).

Installation details:

- Source: https://github.com/bathinisrivardhan-bit/Early-detection-of-cardiac-arrest-in-new-born-babies.git
- Verified source commit: `f06eeb46ab6bafa7a8dd9df6ffc59040b68300aa`
- Source files were extracted from the verified local staging clone; no GitHub changes were made.
- Private CPython 3.12.16 runtime in `.python`, isolated packages in `.venv`. No global Python/PATH/registry installation was performed.
- Installed dependency versions are recorded in `installed-versions.txt` in the project folder.
- Added Windows launcher, browser-opening helper, stop shortcut, and this guide. Original application source remains unchanged.
- The server listens only on `127.0.0.1:5075`. No deployment or real patient data was used.

Verification completed successfully:

- Django system check: no issues.
- Real HTTP requests with sessions and CSRF protection: login, fictional record lookup, prediction, history, CSV exports, training, and sample CSV upload/retraining all passed.
- Four model metrics were exported. Training used 100 fictional rows with 20 held-out cases.
- Provider charts, remote users, profile, background image, and Excel download returned HTTP 200.
- Chrome independently loaded PAT-001, submitted it, and displayed four model votes plus rendered pie and line charts.

Permission approvals used: network access to obtain runtime/dependencies, project-folder write access, and parent Documents write access after Windows denied creating the new directory with only the project-folder grant. Installation writes outside the Codex workspace stayed within the new project folder.

The Windows start launcher and stop helper were also exercised successfully. The dashboard was restarted through Start Cardiac Project.cmd and the full HTTP verification passed again. The stop helper validates the recorded server PID against this project's Python executable before terminating it.
