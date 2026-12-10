import { APPS } from './engine-discovery.js';
import { nativeTools, validCall } from './native-tools.mjs';

const pause = () => new Promise(resolve => setTimeout(resolve, 100));
async function until(read, deadline) {
  while (Date.now() < deadline) {
    const value = await read();
    if (value) return value;
    await pause();
  }
  throw Error('native_timeout');
}

function decode(base64) {
  if (typeof base64 !== 'string' || base64.length > 32 * 1024 * 1024) throw Error('native_output_invalid');
  return Uint8Array.from(atob(base64), char => char.charCodeAt(0));
}

export async function runNative(call, file, executePhoto) {
  if (!validCall(call, file?.name)) throw Error('unsupported_operation');
  const [app, , , name] = nativeTools[call.name];
  if (call.name === 'photocraft_invert') return { name, app, blob: await executePhoto(file, 'invert') };

  const id = app.toLowerCase();
  const hosted = ['WordCraft', 'DeckCraft', 'GridCraft'].includes(app);
  const url = new URL(APPS[id], location.href);
  if (url.origin !== location.origin) throw Error('native_origin_mismatch');
  url.searchParams.set('control', '');
  if (hosted) url.searchParams.set('host', 'parent');

  const frame = document.createElement('iframe');
  frame.title = app;
  frame.tabIndex = -1;
  frame.setAttribute('aria-hidden', 'true');
  frame.style.cssText = 'position:fixed;left:-1400px;top:0;width:1280px;height:800px;border:0';
  let ready = false;
  let failure;
  let output;
  let exporting = false;
  const receive = event => {
    if (event.origin !== url.origin || event.source !== frame.contentWindow) return;
    if (event.data?.type === id + ':ready') ready = true;
    if (event.data?.type === id + ':failed') failure = Error('native_execution_failed');
    if (exporting && event.data?.type === id + ':save' && event.data.name === name) output = event.data.bytes;
  };
  window.addEventListener('message', receive);
  const deadline = Date.now() + 120000;
  let timer;
  frame.src = url.href;
  document.body.append(frame);

  async function execute() {
    const api = await until(() => {
      if (failure) throw failure;
      const value = frame.contentWindow[id];
      return typeof value?.execute === 'function' && (!hosted || ready) ? value : null;
    }, deadline);

    switch (call.name) {
      case 'vectorcraft_pdf':
        await api.openFile('input.svg', new Uint8Array(await file.arrayBuffer()));
        return decode((await api.execute('document.exportPdf', {})).dataBase64);
      case 'figcraft_pdf':
        await api.openFile('input.' + file.name.split('.').at(-1).toLowerCase(), new Uint8Array(await file.arrayBuffer()));
        return decode((await api.execute('file.exportFramesPdf', {})).data);
      case 'effectcraft_frame':
        await api.addFile(file, 'input.ecproj');
        return decode((await api.renderFrame({ max_side: 1920 })).png);
      case 'filmcraft_audio': {
        const { items } = await api.importFiles([file]);
        if (!items?.length) throw Error('native_import_failed');
        await api.execute('file.newSequence', { fromItem: items[0], name: 'Craft AI' });
        const path = '/exports/audio.wav';
        const { job } = await api.execute('file.exportMedia', { format: 'wav', path });
        await until(async () => (await api.execute('jobs.list')).find(entry => entry.id === job && entry.finished), deadline);
        return await api.readFile(path);
      }
      default:
        if (file) {
          const bytes = await file.arrayBuffer();
          const extension = file.name.split('.').at(-1).toLowerCase();
          frame.contentWindow.postMessage({ type: id + ':open', name: 'input.' + extension, bytes }, url.origin, [bytes]);
          // Wait for the host to report that the requested file became the active document.
          await until(() => {
            if (failure) throw failure;
            return api.uiInspect({}).then(state =>
              state.title === 'input' || state.documents?.some(doc => doc.title === 'input' || doc.title === 'input.' + extension));
          }, deadline);
        } else {
          await api.execute('file.new', {});
          await api.execute('text.insert', { text: call.args.text });
        }
        if (call.name === 'deckcraft_pdf') {
          return decode((await api.execute('file.saveBytes', { format: 'pdf' })).data);
        }
        if (call.name === 'gridcraft_pdf') {
          return decode((await api.execute('file.exportPdf', {})).base64);
        }
        exporting = true;
        await api.execute('file.exportPdf', { path: name });
        return await until(() => {
          if (failure) throw failure;
          return output;
        }, deadline);
    }
  }

  try {
    const bytes = await Promise.race([
      execute(),
      new Promise((_, reject) => { timer = setTimeout(() => reject(Error('native_timeout')), deadline - Date.now()); }),
    ]);
    const blob = new Blob([bytes], { type: name.endsWith('.pdf') ? 'application/pdf' : name.endsWith('.wav') ? 'audio/wav' : 'image/png' });
    const signature = new Uint8Array(await blob.slice(0, 12).arrayBuffer());
    const ascii = String.fromCharCode(...signature);
    const valid = name.endsWith('.pdf') ? ascii.startsWith('%PDF-')
      : name.endsWith('.wav') ? ascii.startsWith('RIFF') && ascii.slice(8) === 'WAVE'
      : ascii.startsWith('\x89PNG\r\n\x1a\n');
    if (!valid || blob.size > 24 * 1024 * 1024) throw Error('native_output_invalid');
    return { name, app, blob };
  } finally {
    clearTimeout(timer);
    window.removeEventListener('message', receive);
    frame.remove();
  }
}
