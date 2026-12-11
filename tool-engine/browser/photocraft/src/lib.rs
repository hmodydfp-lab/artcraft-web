use wasm_bindgen::prelude::*;

fn error(e: impl std::fmt::Display) -> JsValue { JsValue::from_str(&e.to_string()) }

/// Original upstream PhotoCraft import, command registry and export.
#[wasm_bindgen]
pub fn invert_png(input: &[u8]) -> Result<Vec<u8>, JsValue> {
    if input.len() < 24 || input.len() > 100 * 1024 * 1024
        || &input[..8] != b"\x89PNG\r\n\x1a\n"
        || &input[12..16] != b"IHDR" {
        return Err(error("PNG input required (up to 100 MiB)"));
    }
    let w = u32::from_be_bytes(input[16..20].try_into().map_err(error)?);
    let h = u32::from_be_bytes(input[20..24].try_into().map_err(error)?);
    if w == 0 || h == 0 || u64::from(w) * u64::from(h) > 50_000_000 {
        return Err(error("Image exceeds 50 megapixels"));
    }
    photocraft_engine::install().map_err(error)?;
    let imported = photocraft_io::import("input.png", input).map_err(error)?;
    let mut session = photocraft_engine::Session::new();
    session.add_document(imported.document, None);
    session.execute("image.adjustments.invert", serde_json::json!({})).map_err(error)?;
    let doc = &session.active().ok_or_else(|| error("No active document"))?.doc;
    let result = photocraft_io::export(doc, "output.png", &Default::default()).map_err(error)?;
    if result.bytes.len() > 64 * 1024 * 1024 { return Err(error("Output exceeds limit")); }
    Ok(result.bytes)
}
