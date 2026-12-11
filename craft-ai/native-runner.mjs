import { APPS } from './engine-discovery.js?v=20261211-2';
import { nativeTools, validCall } from './native-tools.mjs?v=20261211-2';

const pause = () => new Promise(resolve => setTimeout(resolve, 100));
async function until(read, deadline) {
  while (Date.now() < deadline) {
    const value = await read();
    if (value) return value;
    await pause();
  }
  throw Error('native_timeout');
}

async function encode(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let i = 0; i < bytes.length; i += 16384) binary += String.fromCharCode(...bytes.subarray(i, i + 16384));
  return btoa(binary);
}

function decode(base64) {
  if (typeof base64 !== 'string' || base64.length > 32 * 1024 * 1024) throw Error('native_output_invalid');
  return Uint8Array.from(atob(base64), char => char.charCodeAt(0));
}

export async function runNative(call, file, executePhoto) {
  if (!validCall(call, file?.name)) throw Error('unsupported_operation');
  const [app, , , name] = nativeTools[call.name];
  if (call.name === 'photocraft_invert') return verifiedResult(app, name, await executePhoto(file, 'invert'));

  if (call.name === 'designcraft_pdf') {
    const input = await file.arrayBuffer();
    const worker = new Worker('./design-worker.js', { type: 'module' });
    let timer;
    try {
      const bytes = await new Promise((resolve, reject) => {
        timer = setTimeout(() => reject(Error('native_timeout')), 120000);
        worker.onerror = () => reject(Error('native_execution_failed'));
        worker.onmessage = ({ data }) => {
          if (data.error) return reject(Error(data.error));
          try { resolve(decode(data.pdf)); } catch (error) { reject(error); }
        };
        worker.postMessage({ name: file.name, input }, [input]);
      });
      return await verifiedResult(app, name, bytes);
    } finally {
      clearTimeout(timer);
      worker.terminate();
    }
  }

  const id = app.toLowerCase();
  const hosted = ['wordcraft', 'pdfcraft', 'lightcraft'].includes(id);
  const url = new URL(APPS[id], location.href);
  if (url.origin !== location.origin) throw Error('native_origin_mismatch');
  url.searchParams.set('control', '');
  if (hosted) url.searchParams.set('host', 'parent');
  if (id === 'lightcraft') url.searchParams.set('store', 'memory');
  if (id === 'effectcraft') {
    url.searchParams.set('webgl', '');
    url.searchParams.set('empty', '');
  }
  if (id === 'filmcraft') {
    url.searchParams.set('webgl', '');
    url.searchParams.set('cpu', '');
    url.searchParams.set('fresh', '');
  }
  if (id === 'soundcraft') url.searchParams.set('empty', '');

  const frame = document.createElement('iframe');
  frame.title = app;
  frame.tabIndex = -1;
  frame.setAttribute('aria-hidden', 'true');
  frame.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;opacity:0.01;pointer-events:none;border:0';
  let ready = false;
  let failure;
  let output;
  let expectedOutput;
  const receive = event => {
    if (event.origin !== url.origin || event.source !== frame.contentWindow) return;
    if (event.data?.type === id + ':ready') ready = true;
    if (event.data?.type === id + ':failed') failure = Error('native_execution_failed');
    if (expectedOutput && event.data?.type === id + ':save' && event.data.name === expectedOutput) output = event.data.bytes;
  };
  window.addEventListener('message', receive);
  const deadline = Date.now() + 120000;
  let timer;
  frame.src = url.href;
  document.body.append(frame);

  async function execute() {
    const extension = file?.name.split('.').at(-1).toLowerCase();
    const inputName = file ? 'input.' + extension : null;
    async function openHosted() {
      const bytes = await file.arrayBuffer();
      frame.contentWindow.postMessage({ type: id + ':open', name: inputName, bytes }, url.origin, [bytes]);
    }
    const api = await until(() => {
      if (failure) throw failure;
      const value = frame.contentWindow[id];
      const available = id === 'lightcraft' ? typeof value?.command === 'function' : typeof value?.execute === 'function';
      if (!available || (hosted && !ready)) return null;
      if (['filmcraft', 'effectcraft'].includes(id) && !frame.contentWindow[id + 'Load']?.readyMs) return null;
      return value;
    }, deadline);

    switch (call.name) {
      case 'cadcraft_pdf':
        await api.execute('open', { name: inputName, data: await encode(file) });
        return decode((await api.execute('exportpdf', {})).data);
      case 'pdfcraft_rotate':
        await openHosted();
        await until(async () => {
          if (failure) throw failure;
          return (await api.docInspect({})).documents?.some(doc => doc.name === inputName && doc.active);
        }, deadline);
        await api.execute('page.rotate', {});
        expectedOutput = inputName;
        await api.execute('file.save', {});
        return await until(() => {
          if (failure) throw failure;
          return output;
        }, deadline);
      case 'lightcraft_exposure': {
        const command = async (name, params = {}) => JSON.parse(await api.command(name, JSON.stringify(params)));
        await openHosted();
        const photo = await until(async () => {
          if (failure) throw failure;
          const { photos } = await command('catalog.query', { filter: {} });
          return photos?.find(photo => photo.name === inputName || photo.fileName === inputName);
        }, deadline);
        await command('develop.set', { id: photo.id, control: 'light.exposure', value: call.args.stops });
        expectedOutput = name;
        await command('app.export', { id: photo.id, path: name, format: 'png' });
        return await until(() => {
          if (failure) throw failure;
          return output;
        }, deadline);
      }
      case 'soundcraft_normalize': {
        const win = frame.contentWindow;
        let bounce;
        const click = win.HTMLAnchorElement.prototype.click;
        win.HTMLAnchorElement.prototype.click = function () {
          if (this.download === name && this.href.startsWith('blob:')) {
            bounce = win.fetch(this.href).then(response => response.arrayBuffer());
            return;
          }
          click.call(this);
        };
        const items = new win.DataTransfer();
        items.items.add(new win.File([await file.arrayBuffer()], 'input.wav', { type: 'audio/wav' }));
        win.document.querySelector('canvas').dispatchEvent(new win.DragEvent('drop', { dataTransfer: items, bubbles: true, cancelable: true }));
        const clip = await until(async () => {
          const state = await api.execute('session.inspect', {});
          return state.tracks?.flatMap(track => track.clips ?? []).find(clip => clip.length > 0);
        }, deadline);
        await api.execute('file.bounce_mix', { path: name, start: clip.start, length: clip.length, normalize: true });
        return await until(() => bounce, deadline);
      }
      case 'vectorcraft_pdf':
        await api.execute('document.open', { name: inputName, dataBase64: await encode(file) });
        return decode((await api.execute('document.exportPdf', {})).dataBase64);
      case 'figcraft_pdf':
        await api.openFile('input.' + file.name.split('.').at(-1).toLowerCase(), new Uint8Array(await file.arrayBuffer()));
        return decode((await api.execute('file.exportFramesPdf', {})).data);
      case 'effectcraft_frame':
        await api.addFile(file, 'input.ecproj');
        return decode((await api.renderFrame({ max_side: 1920 })).png);
      case 'filmcraft_audio': {
        const FrameFile = frame.contentWindow.File;
        const media = new FrameFile([await file.arrayBuffer()], inputName, { type: 'video/mp4' });
        const { items } = await api.importFiles([media]);
        if (!items?.length) throw Error('native_import_failed');
        await api.execute('file.newSequence', { fromItem: items[0], name: 'Craft AI' });
        const path = '/exports/audio.wav';
        const { job } = await api.execute('file.exportMedia', { format: 'wav', path });
        await until(async () => (await api.execute('jobs.list')).find(entry => entry.id === job && entry.finished), deadline);
        return await api.readFile(path);
      }
      case 'deckcraft_pdf':
        await api.execute('file.openBytes', { name: inputName, data: await encode(file) });
        return decode((await api.execute('file.saveBytes', { format: 'pdf' })).data);
      case 'gridcraft_pdf':
        await api.execute('file.open', { name: inputName, base64: await encode(file) });
        return decode((await api.execute('file.exportPdf', {})).base64);
      case 'wordcraft_pdf':
        if (file) {
          await api.execute('file.open', { path: inputName, data: await encode(file) });
        } else {
          await api.execute('file.new', {});
          await api.execute('text.insert', { text: call.args.text, paragraphs: true });
        }
        expectedOutput = name;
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
    return await verifiedResult(app, name, bytes);
  } finally {
    clearTimeout(timer);
    window.removeEventListener('message', receive);
    frame.remove();
  }
}

async function verifiedResult(app, name, bytes) {
  const blob = new Blob([bytes], { type: name.endsWith('.pdf') ? 'application/pdf' : name.endsWith('.wav') ? 'audio/wav' : 'image/png' });
  const signature = new Uint8Array(await blob.slice(0, 12).arrayBuffer());
  const ascii = String.fromCharCode(...signature);
  const valid = name.endsWith('.pdf') ? ascii.startsWith('%PDF-')
    : name.endsWith('.wav') ? ascii.startsWith('RIFF') && ascii.slice(8) === 'WAVE'
    : ascii.startsWith('\x89PNG\r\n\x1a\n');
  if (!valid || blob.size > 24 * 1024 * 1024) throw Error('native_output_invalid');
  return { name, app, blob };
}
