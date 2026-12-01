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

The context-specific internal manifest (105 fields for IMM1294 and 112 for IMM5709) includes intended level/field and institution address, and seven conditional highest prior education details. The dates use year-month, not fabricated days. These paths are internal only: school/field dropdown membership, actual highest qualification and optional student identifiers are not independently validated. Existing reusable education history records are not automatically selected as the highest qualification. For an affirmative prior education declaration, enter the education record, link documentary evidence for every populated field, record the reviewed collection completeness declaration, and explicitly select the highest prior record with a separately reviewed supporting document. All seven mapped details must agree (full record dates are compared at month precision). If recorded periods exist but the declaration is negative, a separate reviewed none-post-secondary selection is required. Changing any education record version invalidates the prior selection. This is a consistency review, not an independently established ranking of credentials.

The package checkpoint is a record of the reviewed internal subset, not professional eligibility, a validated government form, or authorization to file. Full browser end-to-end with real OIDC and PDF engine remains outstanding; the Chromium smoke is limited to checkpoint interactions.

## Source references

- https://www.canada.ca/en/immigration-refugees-citizenship/services/application/application-forms-guides/imm1294.html
- https://www.canada.ca/en/immigration-refugees-citizenship/services/application/application-forms-guides/imm5709.html

Consult the current instructions before any future professional use. The remaining work includes student identifier applicability, inside-Canada-specific fields, independent professional medical and credential assessment, authentic PDF control mapping and licensed validation.


## Personal and correspondence evidence

Both internal manifests now include birthplace, US lawful permanent residence with a valid card (conditional number and expiry), native and communication language, designated language test declaration, and primary telephone and correspondence email. Email/phone applicability are internal review conventions, not official PDF control mappings. A no declaration with live dependent facts blocks the reviewed subset. Phone syntax and email syntax are conservative local checks, not proof of ownership, deliverability, or official field constraints. The primary telephone region grouping is internal only. Secondary phones, extensions, fax, mailing and residential address components, language-use follow-up and full dropdown membership remain unmapped.

When a representative appointment form is selected, the current package checkpoint requires the independently reviewed application correspondence email to agree exactly with the representative email. The applicant's own contact email is not overwritten. This does not send mail, grant authority, or establish consent for actual correspondence. Both synthetic journeys use the fictional representative's email for this reason.


## Mailing and residential address review

The internal address inventory distinguishes mailing street/PO-box branches and a separate reviewed residential-same-as-mailing declaration. A PO box cannot establish a residential address; the separate residential branch is required. Inactive live address evidence blocks preparation instead of being silently hidden. The internal token `not_applicable` is reserved for reviewed absence of optional unit, region or postal-code information; it is not a value approved for an official PDF. Canadian postal-code syntax and the Canadian mailing destination for the IMM5709 subset are checked conservatively. These checks do not prove postal deliverability, residence, legal status or eligibility.

When an appointment of a representative is included, the package checkpoint also compares the independently reviewed mailing street, number, unit, city, country, region and postal code against the representative evidence. Postal-code spacing and case are normalized only for that comparison. No values are copied automatically, and unreviewed or inconsistent destinations block the checkpoint. PO-box representatives, optional district fields, nonstandard addresses and official PDF field applicability still need professional assessment and expanded mappings. The synthetic tests exercise both same-address and separate-address declarations and the stale checkpoint after a mailing destination changes.


## Health declaration review

Both IRCC instruction guides (Background information Q1) distinguish pulmonary TB history or recent close contact involving the applicant/family, and conditions requiring social or health services beyond medication during the Canadian stay. The internal inventory adds two independent yes/no/unsure declarations and two separate conditional follow-ups. These split follow-ups are an internal review convention for the combined official Q1c; they are not authentic PDF bindings. Uncertainty, missing affirmative details and live details contradicting a negative declaration block preparation. The system does not infer a medical answer from a diagnosis, medication, disability, document extraction or family history. A positive answer is not an eligibility or admissibility decision. Only fictional test information is permitted. Intake success responses have no-store cache headers; clinical privacy assessment, production storage protection, access audit, retention and professional review remain prerequisites for real use.


## Current marital status and immigration status

The current internal subset records marital status, explicit partner-detail applicability, partner names and relationship start date, current residence country, immigration status, Other details, and reviewed date applicability and dates. The two applicability flags are internal review conventions, not official controls. Married/common-law declarations require the partner-detail branch; contrary evidence must be reconciled rather than hidden. Separated status requires professional review of applicability. For the IMM5709 restoration scenario, the independently reviewed Other text is exactly `Out of status, restoration` and the status dates must remain blank. The fictional inside-Canada journey exercises this branch solely as an internal consistency test. This is not a finding that the applicant qualifies for restoration or can submit an application.

Previous partner record details, reconciliation of current spouse with family records, spouse Canadian citizenship/permanent residence question, common-law declaration and marriage-certificate requirements, additional residence history, application country, and Canadian entry details remain separate outstanding mappings. No real-client use or official PDF export.


## Previous relationships and Canadian entry

Both forms now map one reviewed former-partner record: name, date of birth, relationship type, start and end date. An affirmative declaration requires those details; contradictory active evidence is not silently suppressed. This is not full coverage of multiple former relationships: reconciliation with supplemental history records and an explicit selection/completeness checkpoint remain outstanding.

Only IMM5709 maps the first and most recent entry dates and locations, original visit purpose, conditional Other details, and latest visitor-record/study/work-permit number. The questionnaire requires these when the inside-Canada route is selected. Live entry facts in an outside-Canada preparation case are conservatively flagged for scope review, not included in its manifest. Reversed dates, entry before birth, and overlapping relationship periods require reconciliation. Same-day entries at different locations are a review flag, not proof of an impossible event. Missing document-number applicability and special entry circumstances need professional review. The fictional inside-Canada journey tests a previous marriage and entry history. No claim of lawful admission, legal status, eligibility, official PDF validity or submission authorization is made.


## Supplemental history reconciliation

The former-relationship and foreign-residence collections now use the same case-scoped completeness digest and independently reviewed, scan-cleared field evidence as family, education and employment. Each record version is bound to the review. A positive declaration without records blocks preparation. A negative declaration with existing records requires professional reconciliation; this conservative implementation does not decide which foreign residence periods are within the applicable lookback or exclude them automatically.

For a former relationship, import each fictional client proposal, link the supporting worksheet to each populated record field, review each pending fact, then record the collection completeness proof. Select the former relationship for the single mapped set of form details using a separately reviewed selection fact. All six details must match the selected record. Additional former partners remain in the reviewed collection; no arbitrary record is selected automatically and no official continuation sheet is generated. Record correction invalidates the collection and selection. Use reviewed replacements or retire genuinely absent record fields through the audited evidence controls. The existing single former-partner internal mapping remains limited to one record; the broader history is reviewed but not mapped to official PDF controls.

The consultant can correct a supplemental record by expected version and link evidence from a scan-cleared document in the same case. Neither action verifies the claim. No live-client records, automatic legal relevance classification, official PDF generation or filing authorization.
