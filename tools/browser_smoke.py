"""Browser integration smoke test; requires Playwright and an installed Chromium."""
import asyncio,csv,io,json,time,os
from playwright.async_api import async_playwright

async def ready(page):
    await page.wait_for_function("Array.from(document.querySelectorAll('button')).some(b=>b.textContent.includes('Schaubild herunterladen')&&!b.disabled)",timeout=60000)

async def stats(page):
    return await page.locator('table').get_by_role('row').filter(has_text='Anzahl Messungen').inner_text()

async def timeframe(page,label):
    previous = await page.locator('.q-img img').first.get_attribute('src')
    await page.get_by_label('Zeitraum',exact=True).first.click()
    await page.get_by_role('option',name=label,exact=True).click()
    await page.wait_for_function('(previous) => document.querySelector(".q-img img").src !== previous', arg=previous, timeout=60000)
    await ready(page)

async def main():
    async with async_playwright() as pw:
        options = {'headless': True}
        if os.environ.get('BROWSER_EXECUTABLE'):
            options['executable_path'] = os.environ['BROWSER_EXECUTABLE']
        browser=await pw.chromium.launch(**options)
        context=await browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True)
        page=await context.new_page(); errors=[]; frames=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('console',lambda message:errors.append(message.text) if message.type=='error' else None)
        page.on('websocket',lambda ws:ws.on('framesent',lambda payload:frames.append(len(payload))))
        await page.goto(os.environ.get('BREITBAND_TEST_URL','http://127.0.0.1:19191'));await ready(page)
        total = int((await stats(page)).split('\t')[1])
        checkbox=page.get_by_role('checkbox').nth(1)
        await checkbox.check()
        async with page.expect_download(timeout=60000) as immediate:
            await page.get_by_role('button',name='Als CSV exportieren',exact=True).click()
        exported = await immediate.value
        assert len(list(csv.DictReader(io.StringIO(open(await exported.path(),encoding='utf-8').read())))) == 1
        await page.wait_for_function("[...document.querySelectorAll('table tr')].some(r=>r.textContent.includes('Anzahl Messungen')&&r.lastElementChild.textContent.trim()==='1')")
        await ready(page)
        print(json.dumps({'selection_one':True,'stats':await stats(page)}),flush=True)
        await checkbox.uncheck()
        await page.wait_for_function("[...document.querySelectorAll('table tr')].some(r=>r.textContent.includes('Anzahl Messungen')&&Number(r.lastElementChild.textContent.trim())>1)")
        await ready(page)
        await page.evaluate('(total) => window.expectedTotal = total',total)
        start=time.perf_counter();await timeframe(page,'Alle Daten')
        await page.wait_for_function("[...document.querySelectorAll('table tr')].some(r=>r.textContent.includes('Anzahl Messungen')&&r.lastElementChild.textContent.trim()===String(window.expectedTotal))")
        await ready(page)
        print(json.dumps({'all_data_seconds':time.perf_counter()-start,'stats':await stats(page)}),flush=True)
        before=len(frames);start=time.perf_counter()
        await page.get_by_role('checkbox').first.check()
        await ready(page)
        await page.wait_for_timeout(500)
        async with page.expect_download(timeout=60000) as info:
            await page.get_by_role('button',name='Als CSV exportieren',exact=True).click()
        download=await info.value
        data=open(await download.path(),encoding='utf-8').read()
        count=sum(1 for _ in csv.DictReader(io.StringIO(data)))
        assert count==total,count
        print(json.dumps({'all_selected_csv_rows':count,'selection_export_seconds':time.perf_counter()-start,'largest_sent_frame_bytes':max(frames[before:],default=0)}),flush=True)
        await page.get_by_role('checkbox').first.uncheck()
        await timeframe(page,'Letzte 30 Tage')
        await page.get_by_role('checkbox').nth(1).check()
        await page.wait_for_function("[...document.querySelectorAll('table tr')].some(r=>r.textContent.includes('Anzahl Messungen')&&r.lastElementChild.textContent.trim()==='1')")
        async with page.expect_download(timeout=60000) as info:
            await page.get_by_role('button',name='Als PDF exportieren',exact=True).click()
        download=await info.value
        assert open(await download.path(),'rb').read(4)==b'%PDF'
        print(json.dumps({'pdf_download':True}),flush=True)
        await page.get_by_role('button',name='Minderleistungsprüfung',exact=True).click()
        async with page.expect_download(timeout=60000) as info:
            await page.get_by_role('button',name='Prüfen',exact=True).click()
        download=await info.value
        assert open(await download.path(),'rb').read(4)==b'%PDF'
        print(json.dumps({'bnetza_download':True}),flush=True)
        second=await context.new_page();await second.goto(os.environ.get('BREITBAND_TEST_URL','http://127.0.0.1:19191'));await ready(second)
        assert 'Letzte 7 Tage' in await second.locator('body').inner_text()
        assert 'Letzte 30 Tage' in await page.locator('body').inner_text()
        print(json.dumps({'tab_isolation':True,'errors':errors}),flush=True)
        assert not errors,errors
        await browser.close()

asyncio.run(main())
