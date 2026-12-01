# Fictional consultant demonstration — study permits

Development preview only. Never enter actual client data, credentials, identity documents, or signatures. No submission or official PDF generation.

## Reproducible automated demonstration

From an isolated development checkout with the test dependencies installed:

    pytest -q tests/test_fictional_application_journey.py -vv

This executes two real HTTP API journeys in isolated test databases and temporary encrypted stores. The outside-Canada fixture uses an applicant without post-secondary history and a scholarship sponsor; the inside-Canada fixture uses prior post-secondary education and a previous Canadian application. These are fabricated scenarios, not eligibility examples. The external scanner result is simulated in this test; the separate live-clamav CI job tests an actual local daemon against a harmless fixture signature.

The journeys exercise invitation, questionnaire submission, quarantine and release, evidence review, family and employment collection checkpoints, study and representative preparation packets, reviewed supporting documents, package checkpoint capture and subsequent invalidation after changed or missing evidence. No government-valid PDF is produced.

## Guided manual demonstration

Use an isolated local Docker development installation, not a production or shared client environment. Follow README.md for startup and development identities. Open http://localhost:8000/app for the staff workspace and http://localhost:8000/client for the fictional client. Use separate browser profiles for staff and client. Create a new fictional study-permit case, choose the filing context, issue a manual invitation to the configured fictional client email, and complete the questionnaire.

Use a synthetic evidence worksheet containing the exact facts claimed. Upload it via the client portal. Configure the isolated scanner as documented, and obtain a real scan result before reviewing the evidence. Do not manually simulate scan clearance in a demonstration database. Staff acceptance creates pending facts; review each against the actual synthetic worksheet. The preparation view shows active, inactive and unresolved internal fields. An uncertain prior education declaration or contradictory details blocks the preparation receipt. Correct the evidence using the normal review process.

The 67-field manifest includes intended level/field and institution address, and seven conditional highest prior education details. The dates use year-month, not fabricated days. These paths are internal only: school/field dropdown membership, actual highest qualification and optional student identifiers are not independently validated. Existing reusable education history records are not automatically selected as the highest qualification. For an affirmative prior education declaration, enter the education record, link documentary evidence for every populated field, record the reviewed collection completeness declaration, and explicitly select the highest prior record with a separately reviewed supporting document. All seven mapped details must agree (full record dates are compared at month precision). If recorded periods exist but the declaration is negative, a separate reviewed none-post-secondary selection is required. Changing any education record version invalidates the prior selection. This is a consistency review, not an independently established ranking of credentials.

The package checkpoint is a record of the reviewed internal subset, not professional eligibility, a validated government form, or authorization to file. Full browser end-to-end with real OIDC and PDF engine remains outstanding; the Chromium smoke is limited to checkpoint interactions.

## Source references

- https://www.canada.ca/en/immigration-refugees-citizenship/services/application/application-forms-guides/imm1294.html
- https://www.canada.ca/en/immigration-refugees-citizenship/services/application/application-forms-guides/imm5709.html

Consult the current instructions before any future professional use. The remaining work includes student identifier applicability, inside-Canada-specific fields, health declarations, independent professional credential assessment, authentic PDF control mapping and licensed validation.


## Personal and correspondence evidence

Both internal manifests now include birthplace, US lawful permanent residence with a valid card (conditional number and expiry), native and communication language, designated language test declaration, and primary telephone and correspondence email. Email/phone applicability are internal review conventions, not official PDF control mappings. A no declaration with live dependent facts blocks the reviewed subset. Phone syntax and email syntax are conservative local checks, not proof of ownership, deliverability, or official field constraints. The primary telephone region grouping is internal only. Secondary phones, extensions, fax, mailing and residential address components, language-use follow-up and full dropdown membership remain unmapped.

When a representative appointment form is selected, the current package checkpoint requires the independently reviewed application correspondence email to agree exactly with the representative email. The applicant's own contact email is not overwritten. This does not send mail, grant authority, or establish consent for actual correspondence. Both synthetic journeys use the fictional representative's email for this reason.
