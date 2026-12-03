# Windows native IMM 5476 XFA technical experiment

**Fictional test data only.** This is not an IRCC-approved PDF form-filling
feature and does not validate Adobe usage rights or submission readiness.

## Easiest local test

1. Install the **.NET 8 SDK** and **Python 3.12**.
2. From PowerShell run `python -m pip install "pypdf>=6,<7"`.
3. Obtain the official November 2025 IMM 5476 blank PDF from IRCC and
   keep it in Downloads, Desktop or Documents (including common OneDrive
   equivalents). The script accepts only SHA-256
   `aca5c476b93d1c496b1afbc2cfe843499e852e31dcf0c192153bd01f8d6c56c4`.
4. Double-click **`scripts/RUN_IMM5476_TRIAL_WINDOWS.cmd`**. The launcher
   searches for exactly one matching official blank and will refuse
   unverified or ambiguous files. Alternatively, drag the actual PDF
   onto the launcher to specify its exact path.
5. If a trial runs, report only the fictional technical diagnostics:
   `aspose-native-report.json`, `independent-readback.json` and the
   terminal messages. The generated fictional output remains explicitly
   **unvalidated**.

The launcher uses `powershell.exe -ExecutionPolicy Bypass` **for its own
process**, not a permanent machine-wide execution-policy change.

The experiment never overwrites the original PDF and will not use real
applicant data. Keep output PDFs outside any real-client case directory.
The native program needs all four fixed fictional fields to match; the
independent verifier must find those values in both AcroForm and XFA
datasets and preserve the original signed byte prefix.

A technical pass does **not** establish usable Adobe Reader interactions,
form JavaScript, signature preservation in the Adobe UI, legal rights to
modify official forms, or acceptance by IRCC. Review those separately
before integrating anything into the live application.

If the GitHub Actions job fails while acquiring the official PDF, it
**does not indicate whether the Aspose engine works**: the writer is
skipped and the local test is the intended diagnostic fallback.
