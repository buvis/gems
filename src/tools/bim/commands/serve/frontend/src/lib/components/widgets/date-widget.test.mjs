import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { compile } from 'svelte/compiler';
import { render } from 'svelte/server';

const here = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(here, '../../../..');
const componentFile = path.join(here, 'DateWidget.svelte');

// The compiled module imports the bare specifier `svelte/internal/server`, so
// it must live where Node can see the frontend's node_modules (not os.tmpdir()).
const cacheRoot = path.join(frontendRoot, 'node_modules', '.cache');
fs.mkdirSync(cacheRoot, { recursive: true });
const workDir = fs.mkdtempSync(path.join(cacheRoot, 'date-widget-test-'));

after(() => {
	fs.rmSync(workDir, { recursive: true, force: true });
});

async function loadDateWidget() {
	const source = fs.readFileSync(componentFile, 'utf8');
	const { js } = compile(source, { generate: 'server', filename: componentFile });
	const modulePath = path.join(workDir, 'DateWidget.server.mjs');
	fs.writeFileSync(modulePath, js.code);
	return (await import(pathToFileURL(modulePath).href)).default;
}

function renderBody(component, value) {
	return render(component, { props: { value, onchange() {} } }).body;
}

test('date_widget_shows_configured_calendar_date', async () => {
	const DateWidget = await loadDateWidget();

	const prague = renderBody(DateWidget, '2026-12-01T00:00:00+01:00');
	assert.match(prague, /value="2026-12-01"/);
	assert.doesNotMatch(prague, /value="2026-11-30"/);

	const praguePastUtcMidnight = renderBody(DateWidget, '2026-12-02T00:30:00+01:00');
	assert.match(praguePastUtcMidnight, /value="2026-12-02"/);
	assert.doesNotMatch(praguePastUtcMidnight, /value="2026-12-01"/);
});

test('date_widget_shows_utc_calendar_date_for_unlocalized_value', async () => {
	// Documents why serve must localize: the widget takes the first 10 characters
	// of the ISO string, so a UTC value for Prague midnight shows the previous day.
	const DateWidget = await loadDateWidget();

	const utc = renderBody(DateWidget, '2026-11-30T23:00:00+00:00');
	assert.match(utc, /value="2026-11-30"/);
	assert.doesNotMatch(utc, /value="2026-12-01"/);
});
