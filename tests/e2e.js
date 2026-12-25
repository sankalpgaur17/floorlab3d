// Drives the real app in a browser: upload, build, look, export.
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const root = path.join(__dirname, '..');
const out = path.join(__dirname, 'e2e-output');
const py = path.join(root, '.venv', 'bin', 'python');
const port = 8765;

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const dxf = path.join(out, 'plan.dxf');
  execFileSync(py, ['-c', `import sys; sys.path.insert(0,'tests'); from fixtures import write_dxf; write_dxf(r'${dxf}')`], { cwd: root });
  const server = spawn(py, ['-m', 'uvicorn', 'floorlab3d.server:app', '--port', String(port)], { cwd: root, stdio: 'ignore' });
  let browser;
  try {
    for (let i = 0; i < 100; i++) {
      try { await fetch(`http://127.0.0.1:${port}/`); break; } catch { await new Promise(r => setTimeout(r, 100)); }
    }
    browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
    const page = await browser.newPage({ viewport: { width: 1500, height: 900 }, acceptDownloads: true });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(`http://127.0.0.1:${port}/`);
    await page.setInputFiles('#file', dxf);
    await page.waitForSelector('#layers input');
    assert(await page.isChecked('input[data-kind="walls"][value="A-WALL"]'), 'wall layer guessed');
    await page.click('#build');
    await page.waitForSelector('.room-label', { state: 'attached' });
    assert(!(await page.isVisible('.room-label')), 'room names are off until asked for');
    await page.check('#show-labels');
    const rooms = await page.$$eval('.room-label', els => els.map(e => e.textContent).sort());
    assert.deepStrictEqual(rooms, ['Bedroom 1', 'Bedroom 2', 'Kitchen', 'Living']);
    const report = await page.textContent('#report');
    for (const text of ['Walls 7', 'Doors 4', 'Windows 4']) assert(report.includes(text), `report has ${text}: ${report}`);
    const colours = await page.evaluate(() => {
      const c = document.querySelector('#view canvas'), t = document.createElement('canvas');
      t.width = c.width; t.height = c.height;
      const g = t.getContext('2d'); g.drawImage(c, 0, 0);
      const d = g.getImageData(0, 0, t.width, t.height).data, seen = new Set();
      for (let i = 0; i < d.length; i += 4 * 97) seen.add(`${d[i]},${d[i + 1]},${d[i + 2]}`);
      return seen.size;
    });
    assert(colours > 3, `3D view is not blank (${colours} colours)`);
    await page.click('.room-label:has-text("Living")');
    assert((await page.textContent('#info')).includes('17.5'), 'room area shown');
    const [download] = await Promise.all([page.waitForEvent('download'), page.click('#export')]);
    const glb = path.join(out, 'plan.glb');
    await download.saveAs(glb);
    assert(fs.readFileSync(glb).slice(0, 4).toString() === 'glTF', 'valid glb');
    await page.screenshot({ path: path.join(out, 'screen.png') });

    for (const [button, magic] of [['#png', '89504e47'], ['#jpg', 'ffd8ff'], ['#pdf', '25504446']]) {
      const [file] = await Promise.all([page.waitForEvent('download'), page.click(button)]);
      const saved = path.join(out, `view-${button.slice(1)}.${button.slice(1)}`);
      await file.saveAs(saved);
      const bytes = fs.readFileSync(saved);
      assert(bytes.toString('hex').startsWith(magic), `${button} saves the right kind of file`);
      assert(bytes.length > 5000, `${button} file holds a picture`);
    }

    // PDF with one misread label: correct it on the drawing
    const write = (name, args) => {
      const file = path.join(out, name);
      execFileSync(py, ['-c', `import sys; sys.path.insert(0,'tests'); from fixtures import write_pdf; write_pdf(r'${file}', ${args})`], { cwd: root });
      return file;
    };
    await page.setInputFiles('#file', write('wrong.pdf', "labels={4:'4800'}"));
    await page.waitForSelector('.dim.flagged');
    assert.strictEqual(await page.textContent('.dim.flagged'), '4800');
    assert(!(await page.isVisible('#units-row')), 'DXF units box hidden for PDF');
    await page.click('.dim.flagged');
    await page.fill('#entry-value', '4500');
    await page.click('#entry-save');
    await page.waitForSelector('.dim.flagged', { state: 'detached' });
    assert((await page.textContent('#check')).includes('4500'));
    await page.click('#build');
    await page.waitForSelector('.room-label', { state: 'attached' });
    assert((await page.textContent('#report')).includes('Walls 7'), 'PDF walls');
    await page.screenshot({ path: path.join(out, 'pdf.png') });

    // PDF with no numbers: set the scale from two points
    await page.setInputFiles('#file', write('blank.pdf', 'no_dimensions=True'));
    await page.waitForSelector('#calibrate', { state: 'visible' });
    await page.click('#build');
    await page.waitForFunction(() => document.querySelector('#error').textContent.includes('scale'));
    await page.click('#calibrate');
    const nine = 9 * 72 / 25.4 * 1000 / 50;
    for (const x of [170, 170 + nine]) {
      const at = await page.evaluate(([x, y]) => {
        const p = new DOMPoint(x, -y).matrixTransform(document.querySelector('#check').getScreenCTM());
        return [p.x, p.y];
      }, [x, 170]);
      await page.mouse.click(at[0], at[1]);
    }
    await page.fill('#entry-value', '9000');
    await page.click('#entry-save');
    await page.waitForFunction(() => document.querySelector('#scale-state').textContent.includes('Scale set'));
    await page.click('#build');
    await page.waitForSelector('.room-label', { state: 'attached' });
    assert((await page.textContent('#report')).includes('Walls 7'), 'calibrated PDF walls');
    assert.deepStrictEqual(errors, []);
    console.log('e2e: PASS');
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
})().catch(e => { console.error('e2e: FAIL', e.message); process.exitCode = 1; });
