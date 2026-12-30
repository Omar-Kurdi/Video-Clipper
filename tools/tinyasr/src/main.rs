//! Reads Arabic clips with tinyasr, for shorts/tinyasr.py:
//!   tinyasr-run <ar.tzf> <silero_vad.onnx> <threads>
//! stdin: each clip as a little-endian u32 sample count, then that many f32 samples (16 kHz mono).
//! stdout: one line of text per clip, in order.
use std::io::{self, Read, Write};

fn main() {
    let a: Vec<String> = std::env::args().collect();
    if a.len() != 4 {
        eprintln!("usage: tinyasr-run <ar.tzf> <silero_vad.onnx> <threads> < clips");
        std::process::exit(2);
    }
    if let Err(e) = run(&a[1], &a[2], a[3].parse().unwrap_or(1)) {
        eprintln!("{e}");
        std::process::exit(1);
    }
}

fn run(asr: &str, vad: &str, threads: usize) -> Result<(), String> {
    let mut m = tinyasr::Models::load_file(asr, vad)?;
    m.set_threads(threads);
    let (mut input, mut out) = (io::stdin().lock(), io::stdout().lock());
    let mut n = [0u8; 4];
    while input.read_exact(&mut n).is_ok() {
        let mut raw = vec![0u8; u32::from_le_bytes(n) as usize * 4];
        input.read_exact(&mut raw).map_err(|e| e.to_string())?;
        let pcm: Vec<f32> = raw.chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])).collect();
        let mut t = tinyasr::Transcription::new(&m, "ar", tinyasr::DEFAULT_BEAM)?;
        t.push(&pcm);
        t.finish();
        let words: Vec<String> = t.flatten().map(|w| w.text).collect();
        writeln!(out, "{}", words.join(" ").replace(['\n', '\r'], " ")).map_err(|e| e.to_string())?;
    }
    Ok(())
}
