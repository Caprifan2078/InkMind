"""Actual browser UI tests of ordinary/private diary. Synthetic data only."""
import json
from playwright.sync_api import expect

def run_journal(page):
    checks=[]
    page.set_viewport_size({'width':1280,'height':900})
    q=page.locator
    def stored(key):
        return page.evaluate("""key=>new Promise((resolve,reject)=>{
          const r=db.transaction('library').objectStore('library').get(key);
          r.onsuccess=()=>resolve(r.result||null);r.onerror=()=>reject(r.error);
        })""",key)
    def import_bytes(raw):
        q('#jImport').set_input_files({'name':'journal.json','mimeType':'application/json','buffer':raw})
    def close():
        q('#jClose').click();expect(q('#journalDialog')).to_be_hidden()
    def save(title,text):
        q('#jTitle').fill(title);q('#jText').fill(text)
        q('#jSave').click()
        expect(q('#jStatus')).to_have_text('Сохранено локально',timeout=20000)
    q('#openDiary').click();expect(q('#jEditor')).to_be_visible()
    save('Обычная QA-запись','Сохранить без изменений 😀')
    original=stored('journal-v1');assert len(original['entries'])==1
    backup={'format':'inkmind-journal','version':1,'rev':'qa-import','entries':[{'id':'qa','date':'2026-12-07','title':'QA','text':'QA_BAD_UTF8'}]}
    raw=json.dumps(backup,ensure_ascii=False).encode()
    import_bytes(raw.replace(b'QA_BAD_UTF8',b'\xc3\x28'))
    expect(q('#jStatus')).to_contain_text('повреждённый UTF-8')
    assert stored('journal-v1')==original
    expect(q('#jText')).to_have_value('Сохранить без изменений 😀')
    import_bytes(raw.replace(b'QA_BAD_UTF8',br'\ud800'))
    expect(q('#jStatus')).to_contain_text('повреждённый текст')
    assert stored('journal-v1')==original
    checks.append('invalid UTF-8 and unpaired surrogate preserve the ordinary diary')
    backup['entries'][0]['text']='Корректный импорт 😀'
    import_bytes(json.dumps(backup,ensure_ascii=False).encode())
    expect(q('#jList')).to_contain_text('QA',timeout=20000)
    q('#jList button').first.click();expect(q('#jText')).to_have_value('Корректный импорт 😀')
    checks.append('valid UTF-8 diary backup restores through UI')
    close()
    q('#openVault').click();expect(q('#jAuth')).to_be_visible()
    old='synthetic-qa-password-1';new='synthetic-qa-password-2'
    q('#jPassword').fill(old);q('#jConfirm').fill(old);q('#jUnlock').click()
    expect(q('#jEditor')).to_be_visible(timeout=20000)
    save('Секретная QA-запись','Синтетический текст тайника 😀')
    private=stored('private-journal-v1')
    assert private['format']=='inkmind-private-journal' and private['iterations']==600000
    assert 'entries' not in private and 'Синтетический текст' not in json.dumps(private,ensure_ascii=False)
    assert old not in json.dumps(private)
    close();q('#openVault').click();expect(q('#jAuth')).to_be_visible()
    q('#jPassword').fill('incorrect-qa-password');q('#jUnlock').click()
    expect(q('#jStatus')).to_contain_text('Неверный пароль',timeout=20000)
    expect(q('#jEditor')).to_be_hidden()
    q('#jPassword').fill(old);q('#jUnlock').click()
    expect(q('#jEditor')).to_be_visible(timeout=20000)
    q('#jList button').first.click();expect(q('#jText')).to_have_value('Синтетический текст тайника 😀')
    checks.append('AES-GCM private diary stored encrypted, wrong password rejected, right password restores')
    q('#jChangePassword').click();expect(q('#jPasswordPanel')).to_be_visible()
    q('#jOldPassword').fill(old);q('#jNewPassword').fill(new);q('#jRepeatPassword').fill(new);q('#jApplyPassword').click()
    expect(q('#jStatus')).to_contain_text('Пароль изменён',timeout=20000)
    rotated=stored('private-journal-v1');assert rotated['salt']!=private['salt'] and rotated['data']!=private['data']
    close();q('#openVault').click();expect(q('#jAuth')).to_be_visible()
    q('#jPassword').fill(old);q('#jUnlock').click();expect(q('#jStatus')).to_contain_text('Неверный пароль',timeout=20000)
    q('#jPassword').fill(new);q('#jUnlock').click();expect(q('#jEditor')).to_be_visible(timeout=20000)
    q('#jList button').first.click();expect(q('#jText')).to_have_value('Синтетический текст тайника 😀')
    checks.append('password rotation re-encrypts data and preserves journal text')
    close()
    return checks
