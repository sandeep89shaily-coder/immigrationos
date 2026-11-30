"""Chromium UI contract smoke with synthetic API responses, not full-stack E2E."""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
const S={org:'org-a',caseId:'case-a',orgs:[{id:'org-a',role:'owner'}]};
const calls=[], messages=[];
let ready=false;
const q=()=>'/api/v1/orgs/'+S.org;
const h=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const d=x=>String(x);
const chip=x=>'<span class="chip">'+h(x)+'</span>';
const btn=(label,action,extra='')=>'<button class="'+h(extra)+'" data-action="'+h(action)+'">'+h(label)+'</button>';
const panel=(title,inner)=>'<section><h2>'+h(title)+'</h2>'+inner+'</section>';
function toast(msg){messages.push(msg);}
async function api(path,opts={}){
 if(opts.method==='POST'){calls.push({path,body:opts.body});return {id:'saved-a'};}
 if(path.endsWith('/package'))return {initialized:true,filing_context:'outside_canada',profile_version:'synthetic',forms:[],sources_need_recheck:false,open_evidence_issue_count:0,all_selected_form_copies_staff_reviewed:false};
 if(path.endsWith('/requirements'))return {requirements:[],unresolved_requirements:[]};
 if(path.endsWith('/form-preparation/preview'))return {form_code:'IMM1294',source_revision:'fictional',fields:[],blockers:[],verified_subset_complete:true};
 if(path.endsWith('/form-preparation/packets'))return [];
 if(path.endsWith('/repeat-collection-review'))return {collections:[]};
 if(path.endsWith('/internal-review'))return {current:{case_id:'case-a',org_id:'org-a',snapshot_sha256:'a'.repeat(64),internal_checkpoint_ready:ready,blockers:ready?[]:['form_copy_review_required:<img src=x onerror=alert(1)>']},history:[]};
 throw Error('Unexpected API: '+path);
}
async function render(){document.getElementById('main').innerHTML=await renderPackage();}
document.addEventListener('click',async e=>{
 const button=e.target.closest('[data-action]');
 if(button)await pkgAction(button.dataset.action);
});
"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content('<main id="main"></main>')
        page.add_script_tag(content=HARNESS)
        page.add_script_tag(path=str(ROOT / "app/static/application_package.js"))
        page.evaluate("render()")
        button = page.get_by_role("button", name="Record internal package checkpoint")
        assert button.count() == 0
        assert page.locator("#main").inner_text().find("form copy review required") >= 0
        assert page.locator("#main img").count() == 0
        page.evaluate("ready=true; render()")
        assert button.count() == 1
        page.once("dialog", lambda dialog: dialog.dismiss())
        button.click()
        assert page.evaluate("calls.length") == 0
        page.once("dialog", lambda dialog: dialog.accept())
        button.click()
        page.wait_for_function("calls.length===1 && messages.some(x=>x.includes('checkpoint saved'))")
        assert page.evaluate("calls[0]") == {
            "path": "/api/v1/orgs/org-a/cases/case-a/package/internal-review",
            "body": {"expected_sha256": "a"*64, "acknowledge_review_only": True,
                     "independently_reviewed_current_sources": True},
        }
        page.evaluate("S.caseId='case-b'")
        button.click()
        assert page.evaluate("calls.length") == 1
        page.evaluate("S.caseId='case-a'; S.orgs[0].role='assistant'; render()")
        assert button.count() == 0
        assert not errors, errors
        browser.close()
    print("PASS: Chromium package checkpoint rendering, dismissal, capture, stale-case and role guard")


if __name__ == "__main__":
    main()
