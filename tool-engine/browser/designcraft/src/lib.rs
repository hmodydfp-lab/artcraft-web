use designcraft_engine::{Session, cmd::base64_encode};
use serde_json::json;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn export_pdf(name: &str, bytes: &[u8]) -> Result<String, JsError> {
    let mut session = Session::new();
    session.execute("file.openBytes", &json!({"name": name, "base64": base64_encode(bytes)}))
        .map_err(|error| JsError::new(&error.to_string()))?;
    let result = session.execute("file.exportPdf", &json!({}))
        .map_err(|error| JsError::new(&error.to_string()))?;
    result["base64"].as_str().map(str::to_owned).ok_or_else(|| JsError::new("missing PDF bytes"))
}
