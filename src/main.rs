use std::{env, error::Error, fs};

fn main() -> Result<(), Box<dyn Error>> {
    let arguments: Vec<String> = env::args().collect();
    if arguments.len() != 4 {
        return Err("Usage: persian-stt-engine MODEL VAD MANIFEST".into());
    }
    let asr = fs::read(&arguments[1])?;
    let vad = fs::read(&arguments[2])?;
    let mut models = tinyasr::Models::load(tinyasr::Files { asr: &asr, vad: &vad })
        .map_err(std::io::Error::other)?;
    models.set_threads(4);
    let manifest = fs::read_to_string(&arguments[3])?;
    for line in manifest.lines() {
        let (id, path) = line.split_once('\t').ok_or("Invalid manifest")?;
        let mut reader = hound::WavReader::open(path)?;
        let spec = reader.spec();
        if spec.sample_rate != 16000 || spec.channels != 1 || spec.bits_per_sample != 16 {
            return Err("Expected mono 16-bit 16 kHz WAV".into());
        }
        let samples: Vec<f32> = reader.samples::<i16>()
            .map(|sample| sample.map(|value| value as f32 / 32768.0))
            .collect::<Result<_, _>>()?;
        let mut text = String::new();
        for word in tinyasr::Transcription::new(&models, &samples, &["fa"], 4).flatten() {
            if !text.is_empty() && !word.join {
                text.push(' ');
            }
            text.push_str(&word.text);
        }
        println!("{}\t{}", id, text.replace(['\n', '\r', '\t'], " "));
    }
    Ok(())
}
