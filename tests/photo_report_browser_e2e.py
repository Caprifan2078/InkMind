"""Real Chromium E2E for local OCR report import. Synthetic data only."""
import argparse,json,threading,functools,http.server
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from journal_browser_e2e import run_journal

ROOT=Path(__file__).resolve().parents[1]
def main(output):
    output.mkdir(parents=True,exist_ok=True)
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(ROOT/'app/src/main/assets')))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    checks=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='chrome',headless=True,args=['--no-sandbox'])
            context=browser.new_context(viewport={'width':1280,'height':900})
            page=context.new_page();errors=[];external=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('request',lambda r:external.append(r.url) if not r.url.startswith(('http://127.0.0.1:', 'data:', 'blob:')) else None)
            page.on('dialog',lambda dialog:dialog.accept())
            page.goto(f'http://127.0.0.1:{server.server_port}/index.html')
            expect(page.locator('#saveState')).to_contain_text('Сохранено локально',timeout=20000)
            page.locator('#addNote').click()
            expect(page.locator('#modalTitle')).to_have_text('Новая лекция')
            page.locator('#modalContent input').fill('QA · локальный OCR')
            page.locator('#modalOk').click()
            expect(page.locator('#noteTitle')).to_have_value('QA · локальный OCR')
            # Exercise actual canvas pointer events, not direct state mutation.
            canvas=page.locator('#ink');canvas.scroll_into_view_if_needed()
            b=canvas.bounding_box();assert b and b['width']>80 and b['height']>80
            page.mouse.move(b['x']+30,b['y']+30);page.mouse.down()
            page.mouse.move(b['x']+75,b['y']+52,steps=8);page.mouse.up()
            page.wait_for_function('curPage().strokes.length > 0')
            original=page.evaluate('JSON.stringify(curPage().strokes)')
            page.locator('#textTab').click()
            text=page.locator('#transcript');text.fill('Исходный конспект')
            report={'model':'Medium','model_sha256':'a'*64,'review_required':True,'text':'Привет мир','alternative':'мир Привет'}
            def open_import():
                page.locator('#importPhotoReport').click()
                expect(page.locator('#modalTitle')).to_have_text('Импорт текста с фотографии')
            def load(payload):
                raw=payload if isinstance(payload,bytes) else json.dumps(payload,ensure_ascii=False).encode()
                page.locator('#modalContent input[type=file]').set_input_files({'name':'test.json','mimeType':'application/json','buffer':raw})
            def area():return page.locator('#modalContent textarea')
            open_import();load(report);expect(area()).to_have_value('Привет мир')
            page.get_by_role('button',name='Другой порядок',exact=True).click()
            expect(area()).to_have_value('мир Привет')
            area().fill('Проверено вручную')
            page.locator('#modalOk').click()
            expect(text).to_have_value('Исходный конспект\n\nПроверено вручную')
            assert page.evaluate('JSON.stringify(curPage().strokes)')==original
            checks.append('manual review, alternate order, append and original stroke preservation')
            open_import();load({**report,'text':'Проверено вручную','alternative':None});expect(area()).to_have_value('Проверено вручную')
            page.locator('#modalOk').click();expect(text).to_have_value('Исходный конспект\n\nПроверено вручную')
            checks.append('repeat report does not append twice')
            open_import();load({**report,'review_required':False})
            expect(page.locator('#modalContent [role=status]')).to_contain_text('Не удалось открыть')
            page.locator('#modalOk').click();expect(page.locator('#modal')).to_be_visible()
            page.locator('#cancelModal').click();expect(text).to_have_value('Исходный конспект\n\nПроверено вручную')
            checks.append('malformed report cannot save')
            open_import();load(report);expect(area()).to_have_value('Привет мир');area().fill('Не сохранять')
            page.locator('#cancelModal').click();expect(text).to_have_value('Исходный конспект\n\nПроверено вручную')
            checks.append('cancel does not change note')
            open_import();load(report);expect(area()).to_have_value('Привет мир')
            expect(page.get_by_role('button',name='Исходный порядок',exact=True)).to_have_attribute('aria-pressed','true')
            area().fill('Моя несохранённая правка')
            expect(page.get_by_role('button',name='Исходный порядок',exact=True)).to_have_attribute('aria-pressed','false')
            load({**report,'review_required':False})
            expect(page.locator('#modalContent [role=status]')).to_contain_text('Предыдущий текст сохранён')
            expect(area()).to_have_value('Моя несохранённая правка');expect(area()).to_be_enabled()
            page.get_by_role('button',name='Другой порядок',exact=True).click()
            expect(area()).to_have_value('мир Привет')
            expect(page.get_by_role('button',name='Другой порядок',exact=True)).to_have_attribute('aria-pressed','true')
            page.locator('#cancelModal').click()
            checks.append('invalid replacement preserves manual text and variant state')
            open_import();load(report);expect(area()).to_have_value('Привет мир')
            area().fill('Сохранить ручную правку 😀')
            malformed=json.dumps({**report,'text':'QA_BAD_UTF8','alternative':None},ensure_ascii=False).encode().replace(b'QA_BAD_UTF8',b'\xc3\x28')
            load(malformed)
            expect(page.locator('#modalContent [role=status]')).to_contain_text('повреждённый UTF-8')
            expect(area()).to_have_value('Сохранить ручную правку 😀');expect(area()).to_be_enabled()
            lone=json.dumps({**report,'text':'QA_LONE_SURROGATE','alternative':None},ensure_ascii=False).encode().replace(b'QA_LONE_SURROGATE',br'\ud800')
            load(lone)
            expect(page.locator('#modalContent [role=status]')).to_contain_text('Некорректный')
            expect(area()).to_have_value('Сохранить ручную правку 😀')
            page.locator('#cancelModal').click();checks.append('malformed UTF-8 and lone surrogate preserve reviewed text')

            open_import();load(report);expect(area()).to_have_value('Привет мир')
            page.evaluate("curPage().text += '\\nПараллельная правка'; changed()")
            page.locator('#modalOk').click()
            expect(page.locator('#modalContent [role=status]')).to_contain_text('Текст страницы изменился')
            page.locator('#cancelModal').click();page.evaluate('render()')
            expect(text).to_have_value('Исходный конспект\n\nПроверено вручную\nПараллельная правка')
            checks.append('external text change does not get overwritten')
            # Actual File.arrayBuffer asynchronous completion after the dialog is cancelled.
            page.evaluate("""() => {window.qaResolve=null;window.qaOriginalText=File.prototype.arrayBuffer;
              File.prototype.arrayBuffer=function(){const file=this;return new Promise(resolve=>{window.qaResolve=()=>window.qaOriginalText.call(file).then(resolve)})}}""")
            open_import();load(report);page.wait_for_function('typeof window.qaResolve === "function"')
            page.locator('#cancelModal').click();open_import()
            page.evaluate('window.qaResolve()')
            expect(area()).to_be_disabled();expect(area()).to_have_value('')
            page.evaluate('() => {File.prototype.arrayBuffer=window.qaOriginalText}')
            page.locator('#cancelModal').click()
            checks.append('late file read cannot update a replacement dialog')
            page.evaluate('window.inkFlush()')
            expect(page.locator('#saveState')).to_contain_text('Сохранено локально',timeout=20000)
            page.reload();expect(page.locator('#noteTitle')).to_have_value('QA · локальный OCR',timeout=20000)
            page.locator('#textTab').click()
            expect(text).to_have_value('Исходный конспект\n\nПроверено вручную\nПараллельная правка')
            assert page.evaluate('JSON.stringify(curPage().strokes)')==original
            checks.append('IndexedDB save and reload preserves text and ink')
            for width,height,name in [(1280,900,'desktop'),(390,844,'mobile')]:
                page.set_viewport_size({'width':width,'height':height})
                open_import();load(report);expect(area()).to_have_value('Привет мир')
                modal=page.locator('#modal');bounds=modal.bounding_box()
                assert bounds and bounds['x']>=-1 and bounds['x']+bounds['width']<=width+1,(name,bounds)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                expect(page.get_by_role('button',name='Выбрать отчёт JSON',exact=True)).to_be_visible()
                expect(page.locator('#modalContent input[type=file]')).to_be_hidden()
                for selector in ('#modalOk','#cancelModal','.photo-report-dialog button'):
                    for button in page.locator(selector).all():
                        assert button.bounding_box()['height']>=44

                page.screenshot(path=str(output/f'{name}.png'))
                page.locator('#cancelModal').click()
                checks.append(name+' actual modal viewport')
            # Guided practice: actual controls, RU/EN, boundaries, download, mobile layout.
            page.locator('#textTab').click()
            details=page.locator('details.aicontrols')
            if not details.evaluate('(e)=>e.open'):
                details.locator('summary').click()
            page.locator('#inkPractice').click()
            expect(page.locator('#modalTitle')).to_have_text('Тренировка почерка')
            modal=page.locator('#modal');kind=modal.get_by_label('Тип упражнений');language=modal.get_by_label('Язык тренировки')
            sheet=modal.get_by_label('Лист тренировки');preview=modal.get_by_label('Текст для переписывания')
            prev=modal.get_by_role('button',name='Предыдущий лист',exact=True);nxt=modal.get_by_role('button',name='Следующий лист',exact=True)
            language.select_option('ru');kind.select_option('letters')
            expect(preview).to_have_value('а\\nб\\nв\\nг\\nд\\nе')
            expect(prev).to_be_disabled();expect(nxt).to_be_enabled()
            nxt.click();expect(sheet).to_have_value('1');expect(preview).to_have_value('ё\\nж\\nз\\nи\\nй\\nк')
            prev.click();expect(sheet).to_have_value('0')
            sheet.select_option('10');expect(nxt).to_be_disabled();expect(prev).to_be_enabled()
            expect(preview).to_have_value('Ъ\\nЫ\\nЬ\\nЭ\\nЮ\\nЯ')
            language.select_option('en');expect(sheet).to_have_value('0');expect(preview).to_have_value('a\\nb\\nc\\nd\\ne\\nf')
            sheet.select_option('8');expect(nxt).to_be_disabled();expect(preview).to_have_value('W\\nX\\nY\\nZ')
            kind.select_option('joins');expect(sheet).to_have_value('0');expect(preview).to_have_value('mi\\nim\\nnn\\nmn\\nin\\nni')
            with page.expect_download() as downloaded:
                modal.get_by_role('button',name='Сохранить все задания TXT',exact=True).click()
            file=downloaded.value
            assert file.suggested_filename=='inkmind-practice-en-joins.txt'
            text_file=Path(file.path()).read_text(encoding='utf-8')
            assert text_file.count('Лист ')==5 and 'minimum' in text_file and 'between' in text_file
            assert preview.evaluate('(e)=>e.readOnly')
            for width,height,name in [(390,844,'mobile'),(1280,900,'desktop')]:
                page.set_viewport_size({'width':width,'height':height})
                bounds=modal.bounding_box();assert bounds and bounds['x']>=-1 and bounds['x']+bounds['width']<=width+1
                assert modal.evaluate('(e)=>e.scrollWidth<=e.clientWidth+1')
                assert prev.bounding_box()['height']>=44 and nxt.bounding_box()['height']>=44
                page.screenshot(path=str(output/f'practice-{name}.png'))
            page.locator('#cancelModal').click()
            assert page.evaluate('JSON.stringify(curPage().strokes)')==original
            expect(text).to_have_value('Исходный конспект\\n\\nПроверено вручную\\nПараллельная правка')
            checks.append('guided practice RU/EN letter and join navigation, real TXT export, mobile/desktop layout, no note mutation')
            # Independent synthetic database: never inject faults into a user's real library.
            storage=page.evaluate((ROOT/'tests/storage_faults_browser.js').read_text(encoding='utf-8'))
            (output/'storage-faults.json').write_text(json.dumps(storage,ensure_ascii=False,indent=2),encoding='utf-8')
            assert not storage['failures'],storage
            assert len(storage['checks'])==11,storage
            print('PASS: 11 real IndexedDB fault and recovery scenarios (separate synthetic database)')
            journal_checks=run_journal(page)
            (output/'journal-checks.json').write_text(json.dumps({'checks':journal_checks,'count':len(journal_checks)},ensure_ascii=False,indent=2),encoding='utf-8')
            assert len(journal_checks)==4,journal_checks
            print('PASS: 4 real browser ordinary/private diary and password rotation scenarios')
            assert not errors,errors
            assert not external,external
            checks.append('no JS exceptions or external network requests')
            (output/'report.json').write_text(json.dumps({'checks':checks,'count':len(checks),'browser':browser.version,'scope':'Real Chromium browser, synthetic note and report, no Android WebView or physical device claim'},ensure_ascii=False,indent=2),encoding='utf-8')
            print('PASS: '+str(len(checks))+' real browser E2E scenarios; IndexedDB reload; desktop/mobile screenshots')
            context.close();browser.close()
    finally:server.shutdown();server.server_close()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);main(parser.parse_args().output)
