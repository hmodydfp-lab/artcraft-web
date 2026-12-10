// The model selects an operation. App commands, paths, and import methods are fixed in the browser.
const operations = {
  lightcraft_exposure: ['LightCraft', 'Adjust exposure of the attached photo by the requested number of stops', /\.(png|jpe?g|webp)$/i, 'exposure.png'],
  designcraft_pdf: ['DesignCraft', 'Convert the attached DesignCraft document or IDML layout to PDF', /\.(designcraft|idml)$/i, 'layout.pdf'],
  soundcraft_normalize: ['SoundCraft', 'Normalize the attached WAV audio and export a WAV copy', /\.wav$/i, 'normalized.wav'],
  cadcraft_pdf: ['CADCraft', 'Plot the attached DWG or DXF drawing to PDF', /\.(dwg|dxf)$/i, 'drawing.pdf'],
  pdfcraft_rotate: ['PdfCraft', 'Rotate the first page of the attached PDF clockwise by 90 degrees', /\.pdf$/i, 'rotated.pdf'],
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
      parameters: name === 'lightcraft_exposure'
        ? { type: 'OBJECT', properties: { stops: { type: 'NUMBER', description: 'Exposure change in stops, from -3 to 3' } }, required: ['stops'] }
        : text
        ? { type: 'OBJECT', properties: { text: { type: 'STRING', description: 'Complete plain-text document to write' } }, required: ['text'] }
        : { type: 'OBJECT', properties: {} },
    }];
  });
}

export function validCall(call, filename) {
  if (!call || !declarations(filename).some(tool => tool.name === call.name)) return false;
  const args = call.args ?? {};
  if (typeof args !== 'object' || Array.isArray(args)) return false;
  if (call.name === 'lightcraft_exposure') return Object.keys(args).length === 1 && Number.isFinite(args.stops) && Math.abs(args.stops) <= 3 && args.stops !== 0;
  return call.name === 'wordcraft_pdf' && !filename
    ? Object.keys(args).length === 1 && typeof args.text === 'string' && args.text.trim().length > 0 && args.text.length <= 8000
    : Object.keys(args).length === 0;
}
