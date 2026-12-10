import init, { export_pdf } from './engines/designcraft/craft_design_browser.js';
self.onmessage = async ({ data: { name, input } }) => {
  try {
    await init();
    self.postMessage({ pdf: export_pdf(name, new Uint8Array(input)) });
  } catch {
    self.postMessage({ error: 'native_execution_failed' });
  }
};
