from playwright.sync_api import sync_playwright
from PIL import Image
import sqlite3, pathlib, os
from tempfile import TemporaryDirectory
BASE=os.environ.get('FEEDBACK_DEMO_URL','http://127.0.0.1:18284')
DB=os.environ.get('FEEDBACK_DB','var/test.sqlite3')
with TemporaryDirectory() as temp:
 fixture=pathlib.Path(temp)/'image.png';Image.new('RGB',(220,140),'#c9afa0').save(fixture)
 with sync_playwright() as p:
  opts={'headless':True,'args':['--no-sandbox']}
  if os.environ.get('CHROMIUM_PATH'): opts['executable_path']=os.environ['CHROMIUM_PATH']
  b=p.chromium.launch(**opts);page=b.new_page(viewport={"width":393,"height":852});errs=[];page.on("pageerror",lambda e:errs.append(str(e)))
  page.goto(BASE+"/flags");page.get_by_role('button',name='Feedback on the chart').click();page.locator('textarea').fill('Separate the weeks in the chart, please.');page.locator('input[type=file]').set_input_files(fixture);page.locator('report-composer [data-image-preview]').wait_for(state='visible',timeout=5000);page.screenshot(path=str(pathlib.Path(temp)/'feedback-demo.png'));page.locator('report-composer button[type=submit]').click();page.locator('report-composer dialog').wait_for(state='hidden');page.get_by_text('Feedback saved to local SQLite.').wait_for()
  page.get_by_role('button',name='Online shop').click();page.get_by_role('button',name='Feedback on the description').click();page.locator('textarea').fill('Include the product measurements in the description.');page.locator('report-composer button[type=submit]').click();page.locator('report-composer dialog').wait_for(state='hidden');page.get_by_text('Feedback saved to local SQLite.').wait_for()
  page.get_by_role('button',name='Recommendations').click();page.screenshot(path=str(pathlib.Path(temp)/'examples-mobile.png'));print('Page errors:',errs);assert not errs;b.close()
 with sqlite3.connect(DB) as c:
  targets=c.execute('select component_id,body from reports').fetchall();print(targets)
  assert c.execute('select count(*) from reports').fetchone()[0]==2
  assert c.execute('select count(*) from report_images').fetchone()[0]==1
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 print('PASS: distinct targets, persisted text+image, SQLite integrity')
