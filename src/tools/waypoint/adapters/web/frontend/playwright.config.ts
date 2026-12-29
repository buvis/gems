import { defineConfig } from '@playwright/test';

const phone = { browserName: 'webkit', isMobile: true, hasTouch: true, deviceScaleFactor: 3 } as const;

export default defineConfig({
	testDir: 'e2e',
	forbidOnly: !!process.env.CI,
	use: { baseURL: 'http://127.0.0.1:4173' },
	projects: [
		{ name: '375 by 812', use: { ...phone, viewport: { width: 375, height: 812 } } },
		{ name: '430 by 932', use: { ...phone, viewport: { width: 430, height: 932 } } }
	],
	webServer: {
		command: 'npx vite preview --host 127.0.0.1 --port 4173 --strictPort',
		url: 'http://127.0.0.1:4173/'
	}
});
