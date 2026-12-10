// The model selects an operation. App commands, paths, and import methods are fixed in the browser.
const operations = {
  photocraft_invert: ['PhotoCraft', 'Invert the colors of the attached PNG', /\.png$/i, 'inverted.png'],
  vectorcraft_pdf: ['VectorCraft', 'Convert the attached SVG to PDF', /\.svg$/i, 'vector.pdf'],
  figcraft_pdf: ['FigCraft', 'Export the visible frames of the attached FigCraft or Figma design to PDF', /\.(figcraft|fig)$/i, 'frames.pdf'],
  effectcraft_frame: ['EffectCraft', 'Render a PNG frame from the attached EffectCraft project', /\.ecproj$/i, 'frame.png'],
  filmcraft_audio: ['FilmCraft', 'Extract WAV audio from the attached MP4', /\.mp4$/i, 'audio.wav'],
  wordcraft_pdf: ['WordCraft', 'Convert an attached Word document to PDF, or create a PDF from supplied plain text', /\.(docx|odt|rtf|txt)$/i, 'document.pdf'],
  deckcraft_pdf: ['DeckCraft', 'Convert the attached presentation to PDF', /\.(pptx|deckcraft)$/i, 'slides.pdf'],
  gridcraft_pdf: ['GridCraft', 'Convert the attached workbook to PDF', /\.(xlsx|ods|csv)$/i, 'workbook.pdf'],
};
export const nativeTools = Object.freeze(operations);

export function declarations(filename) {
  return Object.entries(nativeTools).flatMap(([name, [, description, input]]) => {
    if (filename ? !input.test(filename) : name !== 'wordcraft_pdf') return [];
    const text = name === 'wordcraft_pdf' && !filename;
    return [{
      name, description,
      parameters: text
        ? { type: 'OBJECT', properties: { text: { type: 'STRING', description: 'Complete plain-text document to write' } }, required: ['text'] }
        : { type: 'OBJECT', properties: {} },
    }];
  });
}

export function validCall(call, filename) {
  if (!call || !declarations(filename).some(tool => tool.name === call.name)) return false;
  const args = call.args ?? {};
  if (typeof args !== 'object' || Array.isArray(args)) return false;
  return call.name === 'wordcraft_pdf' && !filename
    ? Object.keys(args).length === 1 && typeof args.text === 'string' && args.text.trim().length > 0 && args.text.length <= 8000
    : Object.keys(args).length === 0;
}
